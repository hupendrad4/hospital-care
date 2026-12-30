from datetime import datetime, timedelta
from unittest.mock import patch

from care.emr.models import Account, ChargeItem, FacilityLocationEncounter
from care.utils.tests.base import CareAPITestBase
from django.utils.timezone import make_aware

from care_beds.billing import charge_encounter, charge_everyone, due_days, stays_of
from care_beds.models import BedCategory, BedDay, LocationCategory
from care_beds.tests.base import BedFixtures


def at(day, hour=12):
    return make_aware(datetime(2026, 12, day, hour))


class DailyChargeTests(BedFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()
        BedCategory.objects.update(charge_from=at(1))

    def stay(self, start, end=None, bed=None):
        return FacilityLocationEncounter.objects.bulk_create(
            [
                FacilityLocationEncounter(
                    encounter=self.encounter,
                    location=bed or self.bed,
                    status="completed" if end else "active",
                    start_datetime=start,
                    end_datetime=end,
                )
            ]
        )[0]

    def run_on(self, day):
        with patch("care_beds.billing.today", return_value=at(day).date()):
            return charge_encounter(self.encounter.pk)

    def dates(self):
        return [
            d.day
            for d in BedDay.objects.order_by("date").values_list("date", flat=True)
        ]

    def test_first_day_is_charged_when_the_bed_is_given(self):
        BedCategory.objects.update(charge_from=self.now - timedelta(days=1))
        self.assign()
        item = ChargeItem.objects.get()
        self.assertEqual(item.total_price, 1500)
        self.assertIn("B-1", item.description)
        self.assertEqual(Account.objects.count(), 1)

    def test_one_charge_a_night_and_repeating_adds_nothing(self):
        self.stay(at(10))
        self.assertEqual(self.run_on(10), 1)
        self.assertEqual(self.run_on(10), 0)
        self.assertEqual(self.run_on(11), 0)
        self.assertEqual(self.run_on(13), 2)
        self.assertEqual(self.dates(), [10, 11, 12])

    def test_day_of_leaving_is_not_charged(self):
        self.stay(at(10), at(12, 9))
        self.run_on(20)
        self.assertEqual(self.dates(), [10, 11])

    def test_leaving_the_same_day_costs_one_day(self):
        self.stay(at(10, 9), at(10, 17))
        self.run_on(11)
        self.assertEqual(self.dates(), [10])

    def test_price_follows_the_bed_held_at_midnight(self):
        icu = self.new_category("ICU", self.price("ICU bed", 8000))
        BedCategory.objects.filter(pk=icu.pk).update(charge_from=at(1))
        LocationCategory.objects.create(location=self.other_bed, category=icu)
        self.stay(at(10), at(11, 15))
        self.stay(at(11, 15), bed=self.other_bed)
        self.run_on(12)
        self.assertEqual(
            [int(d.charge_item.total_price) for d in BedDay.objects.order_by("date")],
            [1500, 8000],
        )

    def test_days_before_the_start_date_are_not_back_billed(self):
        BedCategory.objects.update(charge_from=at(12))
        self.stay(at(5))
        self.run_on(14)
        self.assertEqual(self.dates(), [12, 13])

    def test_a_stay_from_earlier_the_same_day_is_not_back_billed(self):
        BedCategory.objects.update(charge_from=at(10, 15))
        self.stay(at(10, 9))
        self.assertEqual(self.run_on(10), 0)
        self.run_on(12)
        self.assertEqual(self.dates(), [11])

    def test_a_cancelled_charge_is_not_made_again(self):
        self.stay(at(10))
        self.run_on(10)
        ChargeItem.objects.update(status="not_billable")
        self.assertEqual(self.run_on(10), 0)

    def test_night_away_from_a_bed_is_not_charged(self):
        self.stay(at(10), at(11))
        self.stay(at(12))
        self.assertEqual(
            [day.day for day, *_ in due_days(stays_of(self.encounter), at(13).date())],
            [10, 12],
        )

    def test_no_price_no_charge(self):
        BedCategory.objects.update(charge_definition=None)
        self.stay(at(10))
        self.assertEqual(self.run_on(12), 0)

    def test_nightly_job_survives_a_bad_record(self):
        self.stay(at(10))
        with patch("care_beds.billing.charge_encounter", side_effect=ValueError):
            self.assertEqual(charge_everyone(), 0)
