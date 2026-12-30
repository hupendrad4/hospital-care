"""Finds what statutory.py needs for each person: rates, choices and the year so far."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction

from care_payroll import statutory as law
from care_payroll.models import Payslip, RateRow, Salary, StaffDetails, TaxYear
from care_payroll.pay import money, month_days, salary_on, text

ITEMS = tuple(law.NAMES)
BUILT_IN = {"pf": law.PF, "esi": law.ESI}
USUAL_BASIC = "50"


def rate_rows(facility, state):
    """{kind: [(start, data)]}, the hospital's own rows after the built-in ones."""
    rows = {kind: list(found) for kind, found in BUILT_IN.items()}
    preset = law.STATES.get(state)
    rows["pt"] = [(preset["from"], preset)] if preset else []
    for row in RateRow.objects.filter(facility=facility).order_by("start"):
        rows[row.kind].append((row.start, row.data))
    return rows


def is_on(settings, item, month):
    """Each item is switched on from a month, written as 2026-12."""
    start = settings.statutory.get(item)
    return bool(start) and start <= f"{month:%Y-%m}"


def adds_up(rows, key):
    return sum((Fraction(r["amount"]) for r in rows if key(r)), Fraction(0))


def is_income(row):
    return row["direction"] == "add" and not row.get("not_taxable")


class Legal:
    """One hospital and month, with everything read once for all people."""

    def __init__(self, facility, month, settings):
        self.month, self.settings = month, settings
        self.on = {item for item in ITEMS if is_on(settings, item, month)}
        if not self.on:
            return
        self.rates = rate_rows(facility, settings.statutory.get("state"))
        self.year = law.tax_year(month)
        self.first = date(self.year, 4, 1)
        self.last = date(self.year + 1, 3, 1)
        self.salaries, self.basic = defaultdict(list), defaultdict(list)
        # Also those that start later this tax year: a raise or an end already known.
        for row in Salary.objects.filter(
            facility=facility, start__lte=month_days(self.last)[-1]
        ).order_by("start"):
            self.salaries[row.user_id].append((row.start, row.amount))
            self.basic[row.user_id].append((row.start, row.basic_percent))
        self.details = {
            row.user_id: row for row in StaffDetails.objects.filter(facility=facility)
        }
        self.years = {
            row.user_id: row
            for row in TaxYear.objects.filter(facility=facility, year=self.year)
        }
        self.slips = {
            (user, start): data
            for user, start, data in Payslip.objects.filter(
                run__facility=facility,
                run__reopened_at__isnull=True,
                run__month__gte=self.first,
                run__month__lt=month,
            ).values_list("user", "run__month", "data")
        }

    # What someone would earn in a whole month, without absences.

    def regular(self, user, month, lines):
        """(pay, additions, salary on the first day), or None in a month without any."""
        days = month_days(month)
        amounts = [Fraction(salary_on(self.salaries[user], day)) for day in days]
        employed = [amount for amount in amounts if amount]
        if not employed:
            return None
        pay = sum(employed) / len(days)
        return pay, self.additions(pay, lines), employed[0]

    @staticmethod
    def additions(pay, lines):
        return [
            {
                "direction": line["direction"],
                "amount": law.percent(pay, Fraction(line["value"]))
                if line["is_percent"]
                else Fraction(line["value"]),
                "not_taxable": not line.get("is_taxable", True),
                "wages": line.get("is_wages", False),
            }
            for line in lines
        ]

    def basic_part(self, user, month):
        last = month_days(month)[-1]
        own = next(
            (part for start, part in reversed(self.basic[user]) if start <= last), None
        )
        usual = self.settings.statutory.get("basic_percent") or USUAL_BASIC
        return Fraction(own if own is not None else usual)

    def wages(self, user, month, pay, rows):
        basic = law.percent(pay, self.basic_part(user, month))
        return law.wages(
            basic + adds_up(rows, lambda r: is_income(r) and r.get("wages")),
            pay + adds_up(rows, is_income),
        )

    def full_wages(self, user, month, lines):
        """A whole month at the salary of the first day there, for the ESI limit."""
        found = self.regular(user, month, lines)
        if found is None:
            return None
        amount = found[2]
        return self.wages(user, month, amount, self.additions(amount, lines))

    # The month

    def of(self, person, lines):
        """The function that `work_out` calls for one person, or None."""
        if not self.on:
            return None
        details = self.details.get(person.pk) or StaffDetails()

        def legal(earned, rows, paid_days):
            earned = Fraction(earned)
            gross = earned + adds_up(rows, is_income)
            wages = self.wages(person.pk, self.month, earned, rows)
            basis = {"gross": text(money(gross)), "wages": text(money(wages))}
            taken, employer = {}, {}
            if "pf" in self.on and details.pf and wages:
                pf = law.provident_fund(
                    self.rates["pf"],
                    self.month,
                    wages,
                    pension=details.pension,
                    full=details.pf_full,
                )
                taken["pf"] = pf["employee"]
                for key in ("pension", "fund", "insurance", "admin"):
                    employer[f"pf_{key}"] = pf[key]
                basis["pf"] = law.shown(pf)
            if (
                "esi" in self.on
                and wages
                and law.esi_covered(
                    self.rates["esi"],
                    self.month,
                    lambda month: self.full_wages(person.pk, month, lines),
                    disabled=details.esi_disabled,
                )
            ):
                esi = law.esi(self.rates["esi"], self.month, wages, paid_days)
                taken["esi"], employer["esi"] = esi["employee"], esi["employer"]
                basis["esi"] = law.shown(esi)
            if "pt" in self.on and gross:
                rule = law.row_on(self.rates["pt"], self.month)
                if rule:
                    taken["pt"] = law.professional_tax(
                        rule, self.month, gross, woman=person.gender == "female"
                    )
            if "tds" in self.on:
                taken["tds"], basis["tax"] = self.income_tax(
                    person.pk, details, gross, lines
                )
            if employer:
                total = sum(employer.values())
                basis["employer"] = law.shown({**employer, "total": total})
            return [
                {
                    "code": code,
                    "name": law.NAMES[code],
                    "direction": "deduct",
                    "percent": None,
                    "amount": text(money(amount)),
                }
                for code, amount in taken.items()
                if amount
            ], basis

        return legal

    def income_tax(self, user, details, gross, lines):
        """This month's income tax, and the year's numbers it comes from."""
        facts = self.years.get(user) or TaxYear()
        income = Fraction(facts.other_income) + Fraction(facts.before_income)
        paid = Fraction(facts.other_tds) + Fraction(facts.before_tds)
        gaps, left = [], 0
        for month in law.months_between(self.first, self.last):
            if month == self.month:
                income += gross
                left += 1
                continue
            if facts.before_until and month <= facts.before_until:
                continue
            slip = self.slips.get((user, month))
            basis = slip and slip.get("legal")
            if basis and "tax" in basis:
                income += Fraction(basis["gross"])
                paid += Fraction(basis["tax"]["month"])
                continue
            planned = self.regular(user, month, lines)
            if slip:
                income += Fraction(slip["earned"]) + Fraction(slip["added"])
            elif planned:
                income += planned[0] + adds_up(planned[1], is_income)
            if month > self.month:
                left += bool(planned)
            elif slip or planned:
                gaps.append(f"{month:%Y-%m}")
        taxable, tax = law.year_tax(
            income,
            regime=facts.regime,
            age=details.age_group,
            section_80c=facts.section_80c,
            other=facts.other_deductions,
        )
        fixed = facts.fixed_tds is not None
        now = Fraction(facts.fixed_tds) if fixed else law.month_tax(tax, paid, left)
        return now, {
            **law.shown(
                {
                    "income": income,
                    "taxable": taxable,
                    "year_tax": tax,
                    "before": paid,
                    "month": now,
                }
            ),
            "year": self.year,
            "regime": facts.regime,
            "months_left": left,
            "fixed": fixed,
            # Months nobody told this program about. They only matter with tax to pay.
            "gaps": gaps if tax and not fixed else [],
        }


# --- The papers for a final month -----------------------------------------------


def two(value):
    return Decimal(value or 0)


def returns(run, settings):
    """Rows for each authority and the bank, from the frozen payslips.

    The numbers of people (PAN, UAN, account) are read now: a missing one can still be
    filled in after the month is final.
    """
    slips = list(run.slips.select_related("user").order_by("pk"))
    details = {
        row.user_id: row
        for row in StaffDetails.objects.filter(
            facility=run.facility, user__in=[slip.user_id for slip in slips]
        )
    }
    found = {"pf": [], "esi": [], "pt": [], "tds": [], "bank": []}
    for slip in slips:
        own = details.get(slip.user_id) or StaffDetails()
        basis = slip.data.get("legal") or {}
        taken = {
            row["code"]: row["amount"] for row in slip.data["lines"] if row.get("code")
        }
        name = slip.data["user"]["name"]
        days = slip.data["days"]
        if "pf" in basis:
            pf = basis["pf"]
            found["pf"].append(
                {
                    "uan": own.uan,
                    "name": name,
                    "gross": basis["gross"],
                    "unpaid_days": days["unpaid"],
                    **pf,
                }
            )
        if "esi" in basis:
            found["esi"].append(
                {
                    "number": own.esi_number,
                    "name": name,
                    "days": days["paid"],
                    **basis["esi"],
                }
            )
        if "pt" in taken:
            found["pt"].append(
                {"name": name, "gross": basis["gross"], "tax": taken["pt"]}
            )
        if "tax" in basis:
            found["tds"].append(
                {
                    "pan": own.pan,
                    "name": name,
                    "gross": basis["gross"],
                    "tax": basis["tax"]["month"],
                }
            )
        if slip.net:
            found["bank"].append(
                {
                    "name": own.bank_holder or name,
                    "account": own.bank_account,
                    "ifsc": own.ifsc,
                    "amount": text(slip.net),
                }
            )

    def total(kind, *keys):
        return sum((two(row[key]) for row in found[kind] for key in keys), Decimal(0))

    admin = total("pf", "admin")
    if found["pf"]:
        rates = law.row_on(
            rate_rows(run.facility, None)["pf"], month_days(run.month)[-1]
        )
        admin = max(admin, two(rates["admin_least"]))
    totals = {
        "pf": {
            "employee": total("pf", "employee"),
            "employer": total("pf", "pension", "fund"),
            "insurance": total("pf", "insurance"),
            # The least a hospital pays, however few people it has.
            "admin": admin,
        },
        "esi": {
            "employee": total("esi", "employee"),
            "employer": total("esi", "employer"),
        },
        "pt": {"tax": total("pt", "tax")},
        "tds": {"tax": total("tds", "tax")},
        "bank": {"amount": total("bank", "amount")},
    }
    return {
        "month": f"{run.month:%Y-%m}",
        "rows": found,
        "totals": {
            kind: {
                **{key: text(value) for key, value in row.items()},
                "total": text(sum(row.values())),
            }
            for kind, row in totals.items()
        },
        "due": due_dates(run.month),
        "ecr": ecr(found["pf"]),
        "numbers": {
            key: settings.statutory.get(key, "")
            for key in ("pf_code", "esi_code", "pt_number", "tan")
        },
    }


def due_dates(month):
    after = law.next_month(month)
    fifteenth = after.replace(day=15)
    return {
        "pf": fifteenth,
        "esi": fifteenth,
        # Tax taken in March may be paid until the end of April.
        "tds": date(after.year, 4, 30)
        if month.month == 3  # noqa: PLR2004
        else after + timedelta(days=6),
    }


def ecr(rows):
    """The text file for the PF website, one line for each person, in whole rupees."""

    def whole(value):
        return str(int(law.rupees(Fraction(value))))

    return "\n".join(
        "#~#".join(
            [
                row["uan"],
                row["name"].upper(),
                whole(row["gross"]),
                whole(row["wages"]),
                whole(row["pension_wages"]),
                whole(row["insurance_wages"]),
                whole(row["employee"]),
                whole(row["pension"]),
                whole(row["fund"]),
                whole(row["unpaid_days"]),
                "0",
            ]
        )
        for row in rows
    )
