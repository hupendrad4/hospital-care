from datetime import date
from decimal import Decimal
from fractions import Fraction
from unittest import TestCase

from care_payroll.pay import money, work_out

DEC = date(2026, 12, 1)  # 31 days
FEB = date(2026, 2, 1)  # 28 days


def pay(month=DEC, salaries=((date(2020, 1, 1), 31000),), **given):
    parts = {"leave": (), "duties": (), "lines": (), "extras": (), **given}
    return work_out(
        month,
        [(start, Decimal(amount)) for start, amount in salaries],
        parts["leave"],
        parts["duties"],
        parts["lines"],
        parts["extras"],
    )


def line(value, *, percent=False, direction="add", name="Line"):
    return {
        "name": name,
        "direction": direction,
        "is_percent": percent,
        "value": Decimal(value),
    }


class PayTests(TestCase):
    def test_a_full_month_is_exactly_the_salary(self):
        for month in (DEC, FEB):
            for amount in ("10000", "9999.99", "33333.33"):
                result = pay(month, [(date(2020, 1, 1), amount)])
                self.assertEqual(Decimal(result["net"]), Decimal(amount))

    def test_joining_during_the_month(self):
        result = pay(salaries=[(date(2026, 12, 11), 31000)])
        self.assertEqual((result["days"]["employed"], result["net"]), (21, "21000.00"))

    def test_before_joining_nothing_counts(self):
        result = pay(
            salaries=[(date(2026, 12, 11), 31000)],
            duties=[(date(2026, 12, 5), "absent"), (date(2026, 12, 6), None)],
            leave=[(date(2026, 12, 9), date(2026, 12, 11), True)],
        )
        self.assertEqual(result["net"], "20000.00")
        self.assertEqual(
            (result["days"]["absent"], result["days"]["not_marked"]), (0, 0)
        )

    def test_a_salary_change_during_the_month(self):
        result = pay(
            salaries=[(date(2020, 1, 1), 31000), (date(2026, 12, 11), 62000)],
            duties=[(date(2026, 12, 2), "absent"), (date(2026, 12, 20), "absent")],
        )
        self.assertEqual([p["days"] for p in result["salary_parts"]], [10, 21])
        self.assertEqual(
            (result["salary"], result["cut"], result["net"]),
            ("52000.00", "3000.00", "49000.00"),
        )

    def test_zero_stops_pay(self):
        result = pay(salaries=[(date(2020, 1, 1), 31000), (date(2026, 12, 16), 0)])
        self.assertEqual(result["net"], "15000.00")
        gone = pay(
            salaries=[(date(2020, 1, 1), 31000), (date(2026, 11, 16), 0)],
            lines=[line(500)],
            extras=[{"name": "Dues", "direction": "add", "amount": Decimal(700)}],
        )
        self.assertEqual((gone["days"]["employed"], gone["net"]), (0, "700.00"))

    def test_unpaid_leave_across_two_months(self):
        leave = [(date(2026, 1, 30), date(2026, 2, 2), True)]
        january = pay(date(2026, 1, 1), leave=leave)
        february = pay(FEB, [(date(2020, 1, 1), 28000)], leave=leave)
        self.assertEqual((january["days"]["unpaid"], january["net"]), ("2", "29000.00"))
        self.assertEqual(
            (february["days"]["unpaid"], february["net"]), ("2", "26000.00")
        )

    def test_paid_leave_late_and_not_marked_cost_nothing(self):
        result = pay(
            leave=[(date(2026, 12, 1), date(2026, 12, 3), False)],
            duties=[(date(2026, 12, 5), "worked"), (date(2026, 12, 6), None)],
        )
        self.assertEqual(result["net"], "31000.00")
        self.assertEqual(
            (result["days"]["paid_leave"], result["days"]["not_marked"]), (3, 1)
        )

    def test_one_date_never_costs_more_than_a_day(self):
        day = date(2026, 12, 5)
        for duties, cost in (
            (["absent"], "1000.00"),
            (["half"], "500.00"),
            (["absent", "absent"], "1000.00"),
            (["absent", "worked"], "500.00"),
            (["half", "worked"], "250.00"),
        ):
            result = pay(duties=[(day, outcome) for outcome in duties])
            self.assertEqual(result["cut"], cost, duties)
        both = pay(leave=[(day, day, True)], duties=[(day, "absent")])
        self.assertEqual((both["cut"], both["days"]["absent"]), ("1000.00", 0))
        paid = pay(leave=[(day, day, False)], duties=[(day, "absent")])
        self.assertEqual(paid["cut"], "0.00")

    def test_rounding(self):
        self.assertEqual(money(Fraction(5, 1000)), Decimal("0.01"))
        self.assertEqual(money(Fraction(4999, 1000000)), Decimal("0.00"))
        self.assertEqual(money(Fraction(-5, 1000)), Decimal("-0.01"))
        # 10000 / 31 = 322.5806…
        one = pay(
            salaries=[(date(2020, 1, 1), 10000)],
            duties=[(date(2026, 12, 5), "absent")],
        )
        self.assertEqual((one["cut"], one["net"]), ("322.58", "9677.42"))
        # 9677.42 x 12.345% = 1194.677…
        lines = [line("12.345", percent=True, direction="deduct")]
        cut = pay(
            salaries=[(date(2020, 1, 1), 10000)],
            duties=[(date(2026, 12, 5), "absent")],
            lines=lines,
        )
        self.assertEqual((cut["deducted"], cut["net"]), ("1194.68", "8482.74"))

    def test_lines_and_one_off_amounts(self):
        result = pay(
            duties=[(date(2026, 12, 5), "absent")],
            lines=[
                line(10, percent=True),
                line(400, direction="deduct"),
            ],
            extras=[{"name": "Bonus", "direction": "add", "amount": Decimal(50)}],
        )
        # Percent of the 30000 left. Fixed amounts are not cut.
        self.assertEqual(
            [r["amount"] for r in result["lines"]], ["3000.00", "400.00", "50.00"]
        )
        self.assertEqual(result["net"], "32650.00")

    def test_below_zero_is_shown_as_it_is(self):
        result = pay(
            leave=[(date(2026, 12, 1), date(2026, 12, 31), True)],
            lines=[line(200, direction="deduct")],
        )
        self.assertEqual(result["net"], "-200.00")
