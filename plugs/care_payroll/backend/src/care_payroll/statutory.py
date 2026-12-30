"""Provident fund, ESI, professional tax and income tax for one month.

No database, no clock. Rates have a start date, so an old month keeps its old rates.
A hospital can add its own dated rows (see `RateRow`); the newest row that has started
wins, and the hospital's own row wins over a built-in one of the same date.

These are the rates as published in 2026. An accountant must confirm them: this
program works them out but does not know every exception in the law.
"""

import math
from datetime import date, timedelta
from fractions import Fraction

from care_payroll.pay import money, month_days, text

ZERO = Fraction(0)
HALF = Fraction(1, 2)

# The names on the payslip. The screens translate them by their code.
NAMES = {
    "pf": "Provident fund (PF)",
    "esi": "ESI",
    "pt": "Professional tax",
    "tds": "Income tax (TDS)",
}

PF = (
    (
        date(2014, 9, 1),
        {"ceiling": "15000", "employee": "12", "employer": "12", "pension": "8.33",
         "insurance": "0.5", "admin": "0.5", "admin_least": "500"},
    ),
    # S.O. 5109(E): from 17 September 2026.
    (
        date(2026, 9, 17),
        {"ceiling": "25000", "employee": "12", "employer": "12", "pension": "8.33",
         "insurance": "0.5", "admin": "0.5", "admin_least": "500"},
    ),
)  # fmt: skip
ESI = (
    (
        date(2019, 7, 1),
        {"ceiling": "21000", "ceiling_disabled": "25000", "employee": "0.75",
         "employer": "3.25", "free_daily": "176"},
    ),
)  # fmt: skip
# Each row: who, up to this pay (None: no end), a month, and in the special month.
STATES = {
    "MH": {
        "name": "Maharashtra",
        "from": date(2023, 7, 1),
        "special_month": 2,
        "slabs": [
            {"who": "men", "up_to": "7500", "amount": "0", "special": "0"},
            {"who": "men", "up_to": "10000", "amount": "175", "special": "175"},
            {"who": "men", "up_to": None, "amount": "200", "special": "300"},
            {"who": "women", "up_to": "25000", "amount": "0", "special": "0"},
            {"who": "women", "up_to": None, "amount": "200", "special": "300"},
        ],
    }
}

LAKH = 100_000
FIRST_TAX_YEAR = 2025
# The last tax year these income tax rules were checked for (April 2026 to March 2027).
LAST_CHECKED_TAX_YEAR = 2026
NEW = {
    "slabs": ((4, 0), (8, 5), (12, 10), (16, 15), (20, 20), (24, 25), (None, 30)),
    "standard": 75_000,
    "surcharge": ((50, 10), (100, 15), (200, 25)),
}
OLD_NIL = {"under_60": Fraction(5, 2), "60_to_79": 3, "80_up": 5}
OLD_STANDARD = 50_000
OLD_SURCHARGE = ((50, 10), (100, 15), (200, 25), (500, 37))
OLD_REBATE_LIMIT, OLD_REBATE = 5 * LAKH, 12_500
NEW_REBATE_LIMIT = 12 * LAKH
CESS = Fraction(4, 100)
LIMIT_80C = 150_000


def rupees(value):
    """To the whole rupee, half a rupee up."""
    return Fraction(math.floor(Fraction(value) + HALF))


def percent(value, rate):
    return Fraction(value) * Fraction(rate) / 100


def row_on(rows, day):
    """The newest row that has started, from (start, data). Later ones win a tie."""
    started = [(start, i, data) for i, (start, data) in enumerate(rows) if start <= day]
    return max(started, key=lambda row: row[:2])[2] if started else None


def tax_year(month):
    """2026 for April 2026 to March 2027."""
    return month.year if month.month >= 4 else month.year - 1  # noqa: PLR2004


def next_month(month):
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1)


def months_between(first, last):
    while first <= last:
        yield first
        first = next_month(first)


# --- Wages -------------------------------------------------------------------


def wages(basic, everything):
    """The Labour Codes: at least half of all pay counts as wages."""
    return max(Fraction(basic), Fraction(everything) / 2)


# --- Provident fund ----------------------------------------------------------


def pf_ceiling_base(rows, month, amount):
    """Wages up to the ceiling. When it changes inside a month, each part of the
    month has its own ceiling."""
    days = month_days(month)
    total = ZERO
    ceilings = [Fraction(row_on(rows, day)["ceiling"]) for day in days]
    for ceiling in set(ceilings):
        share = Fraction(ceilings.count(ceiling), len(days))
        total += min(Fraction(amount), ceiling) * share
    return total


def provident_fund(rows, month, amount, *, pension=True, full=False):
    """`full`: on all wages, not only up to the ceiling. The pension part and the
    insurance always stop at the ceiling."""
    rates = row_on(rows, month_days(month)[-1])
    limited = pf_ceiling_base(rows, month, amount)
    base = Fraction(amount) if full else limited
    employer = rupees(percent(base, rates["employer"]))
    to_pension = rupees(percent(limited, rates["pension"])) if pension else ZERO
    return {
        "wages": base,
        "pension_wages": limited if pension else ZERO,
        "insurance_wages": limited,
        "employee": rupees(percent(base, rates["employee"])),
        "pension": to_pension,
        "fund": employer - to_pension,
        "insurance": rupees(percent(limited, rates["insurance"])),
        "admin": rupees(percent(base, rates["admin"])),
    }


# --- ESI ---------------------------------------------------------------------


def esi_period(month):
    """The first month of the six this month belongs to: April or October."""
    if 4 <= month.month <= 9:  # noqa: PLR2004
        return date(month.year, 4, 1)
    return date(month.year if month.month >= 10 else month.year - 1, 10, 1)  # noqa: PLR2004


def esi_covered(rows, month, full_wages, *, disabled=False):
    """`full_wages(month)`: a whole month's wages, or None when not employed.

    Once someone is covered they stay so to the end of the six months, also when
    their pay goes above the limit.
    """
    for one in months_between(esi_period(month), month):
        amount, rates = full_wages(one), row_on(rows, one)
        limit = rates and rates["ceiling_disabled" if disabled else "ceiling"]
        if amount is not None and limit and amount <= Fraction(limit):
            return True
    return False


def esi(rows, month, amount, paid_days):
    """Each share goes up to the next whole rupee."""
    rates = row_on(rows, month)
    daily = Fraction(amount) / paid_days if paid_days else ZERO
    free = daily <= Fraction(rates["free_daily"])
    return {
        "wages": Fraction(amount),
        "employee": ZERO
        if free
        else Fraction(math.ceil(percent(amount, rates["employee"]))),
        "employer": Fraction(math.ceil(percent(amount, rates["employer"]))),
    }


# --- Professional tax --------------------------------------------------------


def professional_tax(rule, month, gross, *, woman):
    who = ("women" if woman else "men", "all")
    rows = [row for row in rule["slabs"] if row["who"] in who]
    rows.sort(key=lambda row: math.inf if row["up_to"] is None else float(row["up_to"]))
    for row in rows:
        if row["up_to"] is None or gross <= Fraction(row["up_to"]):
            special = month.month == rule.get("special_month")
            return Fraction(row["special"] if special else row["amount"])
    return ZERO


# --- Income tax --------------------------------------------------------------


def by_slabs(income, slabs):
    total, below = ZERO, ZERO
    for up_to, rate in slabs:
        top = income if up_to is None else min(income, Fraction(up_to) * LAKH)
        if top > below:
            total += percent(top - below, rate)
            below = top
    return total


def with_surcharge(income, tax_of, steps):
    """Going over a limit never costs more than the income above that limit."""
    result, before = tax_of(income), 0
    for limit, step in steps:
        if income > limit * LAKH:
            at_limit = tax_of(Fraction(limit * LAKH)) * (1 + Fraction(before, 100))
            result = min(
                tax_of(income) * (1 + Fraction(step, 100)),
                at_limit + income - limit * LAKH,
            )
            before = step
    return result


def new_tax(taxable):
    def before_surcharge(income):
        tax = by_slabs(income, NEW["slabs"])
        if income <= NEW_REBATE_LIMIT:
            return ZERO
        return min(tax, income - NEW_REBATE_LIMIT)

    return with_surcharge(taxable, before_surcharge, NEW["surcharge"])


def old_tax(taxable, age):
    slabs = [(OLD_NIL[age], 0), (5, 5), (10, 20), (None, 30)]

    def before_surcharge(income):
        tax = by_slabs(income, slabs)
        if income <= OLD_REBATE_LIMIT:
            return max(tax - OLD_REBATE, ZERO)
        return tax

    return with_surcharge(taxable, before_surcharge, OLD_SURCHARGE)


def year_tax(gross, *, regime="new", age="under_60", section_80c=0, other=0):
    """(taxable income, tax with cess) for a whole year's gross salary."""
    gross = Fraction(gross)
    if regime == "old":
        less = OLD_STANDARD + min(Fraction(section_80c), LIMIT_80C) + Fraction(other)
        taxable = max(gross - less, ZERO)
        tax = old_tax(taxable, age)
    else:
        taxable = max(gross - NEW["standard"], ZERO)
        tax = new_tax(taxable)
    return taxable, tax * (1 + CESS)


def month_tax(tax, deducted, months_left):
    """The tax still open, spread over the months that are left."""
    return max(rupees((Fraction(tax) - Fraction(deducted)) / max(months_left, 1)), ZERO)


def shown(values):
    return {
        key: text(money(value)) if isinstance(value, Fraction | int) else value
        for key, value in values.items()
    }
