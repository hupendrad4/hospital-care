from datetime import date
from fractions import Fraction
from unittest import TestCase

from care_payroll.statutory import (
    ESI,
    PF,
    STATES,
    esi,
    esi_covered,
    esi_period,
    month_tax,
    professional_tax,
    provident_fund,
    row_on,
    tax_year,
    wages,
    year_tax,
)

AUG, SEP, OCT = date(2026, 8, 1), date(2026, 9, 1), date(2026, 10, 1)
DEC, FEB = date(2026, 12, 1), date(2027, 2, 1)


class WagesTests(TestCase):
    def test_at_least_half_of_all_pay_counts(self):
        self.assertEqual(wages(8000, 20000), 10000)
        self.assertEqual(wages(15000, 20000), 15000)


class ProvidentFundTests(TestCase):
    def parts(self, result):
        keys = ("employee", "pension", "fund", "insurance", "admin")
        return [int(result[key]) for key in keys]

    def test_at_and_above_the_new_ceiling(self):
        for amount in (25000, 90000):
            self.assertEqual(
                self.parts(provident_fund(PF, OCT, amount)), [3000, 2083, 917, 125, 125]
            )

    def test_the_old_ceiling_still_holds_for_old_months(self):
        self.assertEqual(
            self.parts(provident_fund(PF, AUG, 25000)), [1800, 1250, 550, 75, 75]
        )

    def test_september_2026_has_both_ceilings(self):
        result = provident_fund(PF, SEP, 20000)
        self.assertEqual(round(float(result["wages"]), 2), 17333.33)
        self.assertEqual(self.parts(result)[:3], [2080, 1444, 636])
        # Below both ceilings the change does not matter.
        self.assertEqual(provident_fund(PF, SEP, 12000)["wages"], 12000)

    def test_on_all_wages_the_pension_part_still_stops(self):
        result = provident_fund(PF, OCT, 50000, full=True)
        self.assertEqual(self.parts(result), [6000, 2083, 3917, 125, 250])

    def test_without_pension_all_goes_to_the_fund(self):
        result = provident_fund(PF, OCT, 25000, pension=False)
        self.assertEqual(self.parts(result), [3000, 0, 3000, 125, 125])
        self.assertEqual(result["pension_wages"], 0)

    def test_a_hospital_row_wins_from_its_date(self):
        own = (*PF, (date(2026, 10, 1), {**PF[-1][1], "ceiling": "30000"}))
        self.assertEqual(provident_fund(own, OCT, 40000)["wages"], 30000)
        self.assertEqual(provident_fund(own, SEP, 40000)["wages"], Fraction(59000, 3))


class EsiTests(TestCase):
    def test_periods(self):
        found = [esi_period(m) for m in (AUG, OCT, DEC, FEB)]
        october = date(2026, 10, 1)
        self.assertEqual(found, [date(2026, 4, 1), october, october, october])

    def test_both_shares_round_up(self):
        result = esi(ESI, DEC, 20001, 31)
        self.assertEqual((result["employee"], result["employer"]), (151, 651))

    def test_very_low_pay_has_no_own_share(self):
        result = esi(ESI, DEC, 5000, 31)
        self.assertEqual((result["employee"], result["employer"]), (0, 163))

    def test_cover_lasts_to_the_end_of_the_period(self):
        def raised(month):
            return 20000 if month < date(2026, 11, 1) else 30000

        self.assertTrue(esi_covered(ESI, DEC, raised))
        self.assertTrue(esi_covered(ESI, date(2027, 3, 1), raised))
        self.assertFalse(esi_covered(ESI, date(2027, 4, 1), raised))

    def test_the_limit_and_the_higher_one_for_a_disability(self):
        self.assertTrue(esi_covered(ESI, DEC, lambda _: 21000))
        self.assertFalse(esi_covered(ESI, DEC, lambda _: 21001))
        self.assertTrue(esi_covered(ESI, DEC, lambda _: 25000, disabled=True))

    def test_joining_during_the_period(self):
        self.assertTrue(
            esi_covered(ESI, DEC, lambda month: 15000 if month == DEC else None)
        )


class ProfessionalTaxTests(TestCase):
    def test_maharashtra(self):
        for month, gross, woman, expected in (
            (DEC, 7500, False, 0),
            (DEC, 7501, False, 175),
            (DEC, 10000, False, 175),
            (DEC, 10001, False, 200),
            (FEB, 10001, False, 300),
            (DEC, 25000, True, 0),
            (DEC, 25001, True, 200),
            (FEB, 25001, True, 300),
        ):
            with self.subTest(gross=gross, woman=woman, month=month):
                self.assertEqual(
                    professional_tax(STATES["MH"], month, gross, woman=woman), expected
                )


class IncomeTaxTests(TestCase):
    def test_new_rules(self):
        for gross, tax in (
            (1200000, 0),
            (1275000, 0),
            (1500000, 97500),
            (1800000, 150800),
            (2100000, 214500),
            (2400000, 292500),
            (1659000 + 75000, 137072),
        ):
            with self.subTest(gross=gross):
                self.assertEqual(year_tax(gross)[1], tax)

    def test_just_over_twelve_lakh_costs_no_more_than_the_extra(self):
        self.assertEqual(year_tax(1200000 + 75000 + 10000)[1], 10400)

    def test_just_over_fifty_lakh_has_a_limit_too(self):
        at, over = (year_tax(5075000 + extra)[1] for extra in (0, 1000))
        self.assertEqual(over - at, 1040)
        # Far above it the full 10% applies: 60 lakh taxable, 13.8 lakh before it.
        self.assertEqual(
            year_tax(6075000)[1], (300000 + 1080000) * Fraction(1144, 1000)
        )

    def test_old_rules(self):
        self.assertEqual(year_tax(550000, regime="old")[1], 0)
        # 10 lakh taxable: 12,500 + 1,00,000, and 4%.
        self.assertEqual(year_tax(1050000, regime="old")[1], 117000)
        self.assertEqual(year_tax(1050000, regime="old", age="60_to_79")[1], 114400)
        self.assertEqual(year_tax(1050000, regime="old", age="80_up")[1], 104000)
        # No more than 1.5 lakh counts under 80C.
        self.assertEqual(
            year_tax(1250000, regime="old", section_80c=900000, other=50000)[1], 117000
        )

    def test_spread_over_the_months_left(self):
        self.assertEqual(month_tax(97500, 0, 12), 8125)
        self.assertEqual(month_tax(150800, 0, 12), 12567)
        # A raise in October: only what is still open is spread.
        higher = year_tax(125000 * 6 + 140000 * 6)[1]
        self.assertEqual(month_tax(higher, 48750, 6), 10465)
        self.assertEqual(month_tax(1000, 5000, 3), 0)

    def test_the_year_starts_in_april(self):
        self.assertEqual((tax_year(DEC), tax_year(FEB), tax_year(AUG)), (2026,) * 3)
        self.assertEqual(tax_year(date(2027, 4, 1)), 2027)


class RateRowTests(TestCase):
    def test_before_the_first_row_there_is_nothing(self):
        self.assertIsNone(row_on(ESI, date(2010, 1, 1)))
