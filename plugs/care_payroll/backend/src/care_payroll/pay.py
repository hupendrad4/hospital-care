"""The pay sum for one person and one month. No database, no clock.

1. Every calendar day is worth the salary in force that day / days in the month.
   Days before joining, or after pay has stopped, are worth nothing.
2. A day of unpaid leave costs that day. An absent shift costs its day, a half day
   costs half. With two shifts on one day, each counts for half of the day, so one
   date never costs more than one day. Leave wins over a shift on the same day.
3. Late, left early, paid leave, days off and shifts not marked cost nothing.
4. Percent lines are taken from the salary left after unpaid days. Fixed lines and
   one-off amounts are never cut.
5. Each amount is rounded once, to the paisa, and the total adds the rounded amounts.
6. PF, ESI, professional tax and income tax come last, from `legal`. See statutory.py.
"""

from calendar import monthrange
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from fractions import Fraction

COST = {"absent": Fraction(1), "half": Fraction(1, 2), "worked": Fraction(0)}


def money(value):
    """To the paisa, half a paisa up. Exact: no division before rounding."""
    scaled = Fraction(value) * 100
    sign = -1 if scaled < 0 else 1
    return Decimal(sign * int(abs(scaled) + Fraction(1, 2))) / 100


def text(value):
    return f"{value:.2f}"


def day_count(value):
    """2, 0.5 or 0.33: short enough to read."""
    return f"{money(value):.2f}".rstrip("0").rstrip(".")


def month_days(month):
    size = monthrange(month.year, month.month)[1]
    return [month.replace(day=1) + timedelta(days=i) for i in range(size)]


def salary_on(salaries, day):
    """The amount in force on a day, from (start, amount) rows, oldest first."""
    return next((amount for start, amount in reversed(salaries) if start <= day), 0)


def flags(line):
    """Only what is not usual, so old payslips and new ones look alike."""
    found = {}
    if line["direction"] == "add" and not line.get("is_taxable", True):
        found["not_taxable"] = True
    if line.get("is_wages"):
        found["wages"] = True
    return found


def work_out(month, salaries, leave, duties, lines, extras, legal=None):
    """
    salaries: (start, amount), oldest first. leave: (first, last, unpaid).
    duties: (day, outcome or None). lines: name, direction, is_percent, value.
    extras: name, direction, amount.
    legal: gets (earned, rows, days paid) and gives more rows and what they rest on.
    """
    days = month_days(month)
    shifts = defaultdict(list)
    for day, outcome in duties:
        shifts[day].append(outcome)
    full, cut, unpaid = Fraction(0), Fraction(0), Fraction(0)
    count = dict.fromkeys(
        ("employed", "paid_leave", "unpaid_leave", "absent", "half", "not_marked"), 0
    )
    parts = []
    for day in days:
        amount = salary_on(salaries, day)
        if not amount:
            continue
        count["employed"] += 1
        if parts and parts[-1]["amount"] == text(amount):
            parts[-1]["days"] += 1
            parts[-1]["last"] = str(day)
        else:
            parts.append(
                {
                    "amount": text(amount),
                    "days": 1,
                    "first": str(day),
                    "last": str(day),
                }
            )
        away = [is_unpaid for first, last, is_unpaid in leave if first <= day <= last]
        if away:
            count["unpaid_leave" if any(away) else "paid_leave"] += 1
            missed = Fraction(any(away))
        else:
            outcomes = shifts[day]
            count["absent"] += outcomes.count("absent")
            count["half"] += outcomes.count("half")
            count["not_marked"] += outcomes.count(None)
            missed = sum(
                (Fraction(COST.get(o, 0)) for o in outcomes), Fraction(0)
            ) / max(len(outcomes), 1)
        rate = Fraction(amount) / len(days)
        full += rate
        cut += rate * missed
        unpaid += missed
    salary, cut = money(full), money(cut)
    earned = salary - cut
    rows = []
    # Nobody employed this month gets the regular lines, only one-off amounts.
    for line in lines if count["employed"] else ():
        amount = money(
            Fraction(earned) * Fraction(line["value"]) / 100
            if line["is_percent"]
            else line["value"]
        )
        rows.append(
            {
                "name": line["name"],
                "direction": line["direction"],
                "percent": f"{line['value'].normalize():f}"
                if line["is_percent"]
                else None,
                "amount": text(amount),
                **flags(line),
            }
        )
    rows += [
        {
            "name": extra["name"],
            "direction": extra["direction"],
            "percent": None,
            "once": True,
            "amount": text(money(extra["amount"])),
            **flags(extra),
        }
        for extra in extras
    ]
    basis = None
    if legal:
        more, basis = legal(earned, rows, count["employed"] - unpaid)
        rows += more

    def total(direction):
        return sum(
            (Decimal(r["amount"]) for r in rows if r["direction"] == direction),
            Decimal(0),
        )

    added, deducted = total("add"), total("deduct")
    return {
        "days": {
            "month": len(days),
            **count,
            "unpaid": day_count(unpaid),
            "paid": day_count(count["employed"] - unpaid),
        },
        "salary_parts": parts,
        "salary": text(salary),
        "cut": text(cut),
        "earned": text(earned),
        "lines": rows,
        "added": text(added),
        "deducted": text(deducted),
        "net": text(earned + added - deducted),
        **({"legal": basis} if basis else {}),
    }
