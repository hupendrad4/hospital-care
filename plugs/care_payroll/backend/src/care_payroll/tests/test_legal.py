from datetime import date
from decimal import Decimal

from care.utils.tests.base import CareAPITestBase
from django.conf import settings as django_settings

from care_payroll.models import PayLine, PayRun, Payslip, StaffDetails, TaxYear
from care_payroll.payroll import draft, finalise, stamp
from care_payroll.tests.test_payroll import PayrollFixtures

APR, JUL, OCT, NOV, DEC = (date(2026, month, 1) for month in (4, 7, 10, 11, 12))
START = date(2026, 4, 1)
ALL_ON = {"pf": "2026-04", "esi": "2026-04", "pt": "2026-04", "tds": "2026-04"}


class LegalTests(PayrollFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def turn_on(self, code=200, **settings):
        return self.send(
            self.payer, "post", "legal/", {"state": "MH", **settings}, code
        )

    def slip(self, month=DEC, user=None):
        user = user or self.nurse
        slips, _ = draft(self.facility, month)
        return next((s for s in slips if s["pk"] == user.pk), None)

    def taken(self, slip):
        return {r["code"]: r["amount"] for r in slip["lines"] if r.get("code")}

    def close(self, month):
        return finalise(
            self.facility, month, self.boss, stamp(draft(self.facility, month)[0])
        )

    def line(self, **data):
        return PayLine.objects.create(
            facility=self.facility,
            **{"name": "Extra", "direction": "add", "value": 0, "for_everyone": True}
            | data,
        )

    def tax_facts(self, user=None, **data):
        return TaxYear.objects.create(
            facility=self.facility, user=user or self.nurse, year=2026, **data
        )

    # Off and on

    def test_off_changes_nothing(self):
        self.salary(amount=20000)
        slip = self.slip()
        self.assertNotIn("legal", slip)
        self.assertEqual(slip["net"], "20000.00")

    def test_each_item_starts_in_its_own_month(self):
        self.salary(amount=20000)
        self.turn_on(pf="2026-12")
        self.assertEqual(self.taken(self.slip(NOV)), {})
        self.assertEqual(self.taken(self.slip(DEC)), {"pf": "1200.00"})

    def test_everything_on_one_payslip(self):
        self.salary(amount=20000, start=START)
        self.turn_on(**ALL_ON)
        slip = self.slip()
        # Half of the pay is basic: PF on 10,000 and ESI on 10,000.
        self.assertEqual(
            self.taken(slip), {"pf": "1200.00", "esi": "75.00", "pt": "200.00"}
        )
        self.assertEqual(slip["net"], "18525.00")
        employer = slip["legal"]["employer"]
        self.assertEqual(
            (employer["pf_pension"], employer["pf_fund"], employer["esi"]),
            ("833.00", "367.00", "325.00"),
        )
        # What the hospital pays on top never changes what the person gets.
        self.assertEqual(employer["total"], "1625.00")

    # Wages

    def test_basic_part_of_a_person_and_of_the_hospital(self):
        row = self.salary(amount=20000)
        self.turn_on(pf="2026-04", basic_percent="80")
        self.assertEqual(self.slip()["legal"]["wages"], "16000.00")
        row.basic_percent = 100
        row.save()
        self.assertEqual(self.slip()["legal"]["wages"], "20000.00")
        row.basic_percent = 20
        row.save()
        self.assertEqual(self.slip()["legal"]["wages"], "10000.00")

    def test_costs_paid_back_are_not_income(self):
        self.salary(amount=20000)
        self.line(value=4000, name="Allowance")
        self.line(value=1000, name="Travel paid back", is_taxable=False)
        self.turn_on(pf="2026-04")
        slip = self.slip()
        self.assertEqual(slip["legal"]["gross"], "24000.00")
        self.assertEqual(slip["legal"]["wages"], "12000.00")

    def test_unpaid_days_lower_pf(self):
        self.salary(amount=31000)
        self.turn_on(pf="2026-04", basic_percent="100")
        self.leave_for(self.nurse, date(2026, 12, 1), date(2026, 12, 21))
        self.assertEqual(self.taken(self.slip()), {"pf": "1200.00"})

    def test_a_person_outside_pf(self):
        self.salary(amount=20000)
        self.turn_on(pf="2026-04")
        StaffDetails.objects.create(facility=self.facility, user=self.nurse, pf=False)
        self.assertEqual(self.taken(self.slip()), {})

    def test_esi_stays_after_a_raise_until_the_period_ends(self):
        self.salary(amount=30000, start=START)
        self.salary(amount=60000, start=date(2026, 11, 1))
        self.turn_on(esi="2026-04")
        self.assertIn("esi", self.taken(self.slip(DEC)))
        self.assertNotIn("esi", self.taken(self.slip(date(2027, 4, 1))))

    # Professional tax

    def test_women_have_their_own_amounts(self):
        self.nurse.gender = "female"
        self.nurse.save()
        self.salary(amount=20000)
        self.turn_on(pt="2026-04")
        self.assertEqual(self.taken(self.slip()), {})

    def test_another_state_needs_its_amounts_first(self):
        self.turn_on(400, state="", pt="2026-04")
        slabs = [
            {"who": "all", "up_to": "15000", "amount": "0", "special": "0"},
            {"who": "all", "up_to": None, "amount": "130", "special": "130"},
        ]
        self.send(
            self.payer,
            "post",
            "rates/",
            {"kind": "pt", "start": "2026-04-01", "data": {"slabs": slabs}},
        )
        self.turn_on(state="", pt="2026-04")
        self.salary(amount=20000)
        self.assertEqual(self.taken(self.slip()), {"pt": "130.00"})
        rates = self.send(self.payer, "get", "legal/")["rates"]
        row = next(r for r in rates if r["kind"] == "pt")
        self.send(self.payer, "delete", f"rates/{row['id']}/", code=400)

    # Income tax

    def test_whole_year_here(self):
        self.salary(amount=125000, start=START)
        self.turn_on(tds="2026-04")
        self.assertEqual(self.taken(self.slip(APR)), {"tds": "8125.00"})
        for month in range(4, 10):
            self.close(date(2026, month, 1))
        self.salary(amount=140000, start=OCT)
        slip = self.slip(OCT)
        self.assertEqual(self.taken(slip), {"tds": "10465.00"})
        self.assertEqual(slip["legal"]["tax"]["before"], "48750.00")

    def test_starting_in_december_needs_the_months_before(self):
        self.salary(amount=125000, start=START)
        self.turn_on(tds="2026-11")
        slip = self.slip(NOV)
        self.assertEqual(len(slip["legal"]["tax"]["gaps"]), 7)
        self.send(
            self.payer,
            "post",
            "months/2026-11/finalise/",
            {"stamp": stamp(draft(self.facility, NOV)[0])},
            409,
        )
        self.tax_facts(before_until=OCT, before_income=875000, before_tds=56875)
        slip = self.slip(NOV)
        self.assertEqual(slip["legal"]["tax"]["gaps"], [])
        self.assertEqual(self.taken(slip), {"tds": "8125.00"})
        self.close(NOV)

    def test_no_tax_to_pay_needs_nothing(self):
        self.salary(amount=30000, start=START)
        self.turn_on(tds="2026-11")
        self.assertEqual(self.slip(NOV)["legal"]["tax"]["gaps"], [])
        self.close(NOV)

    def test_joining_with_pay_from_another_employer(self):
        self.salary(amount=125000, start=OCT)
        self.turn_on(tds="2026-04")
        self.assertEqual(self.taken(self.slip(OCT)), {})
        self.tax_facts(other_income=750000, other_tds=48750)
        self.assertEqual(self.taken(self.slip(OCT)), {"tds": "8125.00"})

    def test_a_bonus_is_taxed_once(self):
        self.salary(amount=125000, start=START)
        self.turn_on(tds="2026-04")
        body = {"user": str(self.nurse.external_id), "month": "2026-04"}
        extra = {**body, "direction": "add", "amount": "120000", "note": "Bonus"}
        self.send(self.payer, "post", "adjustments/", extra)
        self.assertEqual(self.slip(APR)["legal"]["tax"]["income"], "1620000.00")
        # A loan paid back does not make the income smaller.
        back = {**extra, "direction": "deduct", "amount": "50000", "note": "Loan"}
        self.send(self.payer, "post", "adjustments/", back)
        self.assertEqual(self.slip(APR)["legal"]["tax"]["income"], "1620000.00")

    def test_someone_leaving_pays_the_rest_before(self):
        self.salary(amount=250000, start=START)
        self.salary(amount=0, start=JUL)
        self.turn_on(tds="2026-04")
        tax = self.slip(APR)["legal"]["tax"]
        self.assertEqual((tax["income"], tax["months_left"]), ("750000.00", 3))

    def test_the_accountants_own_amount(self):
        self.salary(amount=125000, start=START)
        self.turn_on(tds="2026-11")
        self.tax_facts(fixed_tds=5000)
        slip = self.slip(NOV)
        self.assertEqual(self.taken(slip), {"tds": "5000.00"})
        self.assertEqual(slip["legal"]["tax"]["gaps"], [])

    def test_a_reopened_month_is_a_gap_again(self):
        self.salary(amount=125000, start=START)
        self.turn_on(tds="2026-04")
        self.close(APR)
        may = date(2026, 5, 1)
        self.assertEqual(self.slip(may)["legal"]["tax"]["gaps"], [])
        self.send(self.payer, "post", "months/2026-04/reopen/", {"reason": "Mistake"})
        self.assertEqual(self.slip(may)["legal"]["tax"]["gaps"], ["2026-04"])

    # Settings

    def test_own_lines_would_take_the_money_twice(self):
        self.line(name="PF 12%", direction="deduct", value=1200)
        self.line(name="Pfizer camp", direction="deduct", value=10)
        self.turn_on(409, pf="2026-12")
        self.turn_on(esi="2026-12")
        self.turn_on(pf="2026-12", lines_checked=True)
        found = self.send(self.payer, "get", "legal/")["similar"]
        self.assertEqual(found, {"pf": ["PF 12%"]})

    def test_own_rates_from_a_date(self):
        self.salary(amount=40000)
        self.turn_on(pf="2026-04", basic_percent="100")
        rates = {
            "ceiling": "30000", "employee": "10", "employer": "12",
            "pension": "8.33", "insurance": "0.5", "admin": "0.5", "admin_least": "500",
        }  # fmt: skip
        body = {"kind": "pf", "start": "2026-12-01", "data": rates}
        self.send(self.payer, "post", "rates/", body)
        self.assertEqual(self.taken(self.slip(DEC)), {"pf": "3000.00"})
        self.assertEqual(self.taken(self.slip(NOV)), {"pf": "3000.00"})
        self.assertEqual(self.slip(DEC)["legal"]["pf"]["wages"], "30000.00")
        bad = {**rates, "pension": "13"}
        self.send(self.payer, "post", "rates/", {**body, "data": bad}, 400)
        self.send(self.payer, "post", "rates/", {**body, "data": {"x": 1}}, 400)

    def test_final_months_keep_their_rates(self):
        self.salary(amount=20000)
        self.turn_on(pf="2026-04")
        self.close(NOV)
        self.turn_on(pf="")
        data = Payslip.objects.get(user=self.nurse).data
        self.assertEqual(self.taken(data), {"pf": "1200.00"})

    # Private numbers

    def details(self, by=None, user=None, code=200, **data):
        user = user or self.nurse
        path = f"details/{user.external_id}/"
        return self.send(by or self.payer, "put", path, data, code)

    def test_details_are_checked_and_private(self):
        self.details(pan="abcde1234f", uan="1000 2000 3000", bank_account="123456789")
        path = f"details/{self.nurse.external_id}/"
        found = self.send(self.payer, "get", path)
        self.assertEqual(found["details"]["pan"], "ABCDE1234F")
        self.assertEqual(found["details"]["uan"], "100020003000")
        # The history says that it changed, not what it is.
        self.assertNotIn("ABCDE1234F", str(found["changes"]))
        listed = self.send(self.payer, "get", "details/")
        self.assertNotIn("ABCDE1234F", str(listed))
        self.assertIn("pan", listed["people"][str(self.nurse.external_id)])
        for bad in ({"pan": "123"}, {"uan": "12"}, {"ifsc": "ABCD123"}):
            self.details(code=400, **bad)
        self.assertIn(
            "pan",
            django_settings.AUDIT_LOG["models"]["exclude"]["fields"][
                "care_payroll.StaffDetails"
            ],
        )

    def test_who_may_see_and_change_details(self):
        viewer = self.member(["can_view_payroll"])
        for user in (viewer, self.nurse, self.marker):
            self.send(user, "get", "details/", code=403)
            self.send(user, "get", f"details/{self.nurse.external_id}/", code=403)
            self.details(by=user, code=403)
            self.send(user, "post", "legal/", {}, 403)
        self.details(user=self.payer, code=403)

    def test_tax_year_input(self):
        path = f"details/{self.nurse.external_id}/tax/"
        good = {"year": 2026, "before_until": "2026-11", "before_income": "10"}
        self.send(self.payer, "post", path, good)
        self.assertEqual(TaxYear.objects.get().before_until, NOV)
        for bad in (
            {"year": 2026, "before_until": "2027-04"},
            {"year": 2026, "before_income": "10"},
        ):
            self.send(self.payer, "post", path, bad, 400)

    # Papers

    def test_returns_of_a_final_month(self):
        self.salary(amount=20000, start=START)
        self.salary(self.other, amount=60000, start=START)
        self.turn_on(pf="2026-04", esi="2026-04", pt="2026-04", tds="2026-04")
        path = "months/2026-11/returns/"
        self.send(self.payer, "get", path, code=409)
        self.close(NOV)
        self.details(uan="100020003000", bank_account="123456789", ifsc="ABCD0123456")
        found = self.send(self.payer, "get", path)
        self.assertEqual(found["totals"]["pf"]["employee"], "4200.00")
        # 50 + 125 is less than the least a hospital pays.
        self.assertEqual(found["totals"]["pf"]["admin"], "500.00")
        self.assertEqual(len(found["rows"]["esi"]), 1)
        self.assertEqual(found["totals"]["pt"]["total"], "400.00")
        line = next(x for x in found["ecr"].splitlines() if x.startswith("1000"))
        self.assertEqual(
            line.split("#~#")[2:],
            ["20000", "10000", "10000", "10000", "1200", "833", "367", "0", "0"],
        )
        net = sum(slip.net for slip in PayRun.objects.get().slips.all())
        self.assertEqual(Decimal(found["totals"]["bank"]["total"]), net)
        self.assertEqual(found["due"]["tds"], "2026-12-07")
        self.send(self.member(["can_view_payroll"]), "get", path, code=403)
