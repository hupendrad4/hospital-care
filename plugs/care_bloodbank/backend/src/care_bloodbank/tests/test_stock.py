from datetime import timedelta
from unittest.mock import patch

from care.utils.tests.base import CareAPITestBase
from django.db import IntegrityError, transaction
from django.utils.timezone import localdate

from care_bloodbank.constants import MANDATORY_TESTS
from care_bloodbank.models import Donation, Donor, Setup, Unit
from care_bloodbank.tests.base import CLEAN, BloodFixtures


class StockTests(BloodFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def page(self, unit, by=None):
        return self.send(by or self.tech, "get", f"units/{unit.external_id}/")

    def test_a_new_bag_waits_until_a_second_person_confirms(self):
        (unit,) = self.receive()
        self.assertEqual(self.status(unit), "quarantine")
        self.confirm(unit, code=409)
        self.screen(unit)
        self.assertEqual(self.status(unit), "quarantine")
        self.confirm(unit)
        self.assertEqual(self.status(unit), "available")
        self.confirm(unit, self.third, code=409)

    def test_each_of_the_five_tests_is_needed(self):
        self.assertEqual(
            set(MANDATORY_TESTS), {"hiv", "hbsag", "hcv", "syphilis", "malaria"}
        )
        for left_out in MANDATORY_TESTS:
            (unit,) = self.receive()
            self.screen(unit, **{k: v for k, v in CLEAN.items() if k != left_out})
            answer = self.confirm(unit, code=409)
            self.assertIn(MANDATORY_TESTS[left_out], str(answer))
            self.assertEqual(self.status(unit), "quarantine")

    def test_nobody_confirms_a_bag_they_received_tested_or_corrected(self):
        (unit,) = self.receive()
        self.screen(unit, self.second)
        self.confirm(unit, self.tech, code=403)
        self.confirm(unit, self.second, code=403)
        self.post(
            self.third,
            f"units/{unit.external_id}/correct/",
            {"group": "A+", "reason": "Typing mistake"},
        )
        self.confirm(unit, self.third, "A+", code=403)
        fourth = self.member(["can_confirm_bloodbank_checks"])
        self.confirm(unit, fourth, "A+")
        self.assertEqual(Unit.objects.get().group, "A+")
        self.post(
            self.third,
            f"units/{unit.external_id}/correct/",
            {"group": "O+", "reason": "Too late"},
            409,
        )

    def test_even_a_superuser_cannot_confirm_alone(self):
        self.tech.is_superuser = True
        self.tech.save()
        (unit,) = self.receive()
        self.screen(unit)
        self.confirm(unit, self.tech, code=403)
        donation = Donation.objects.get()
        donation.released_by = self.tech
        with self.assertRaises(IntegrityError), transaction.atomic():
            donation.save()

    def test_a_different_group_keeps_the_bag_in_quarantine(self):
        (unit,) = self.receive()
        self.screen(unit)
        self.confirm(unit, group="A+", code=409)
        self.assertEqual(self.status(unit), "quarantine")

    def test_one_reactive_result_stops_every_bag_of_the_donation_for_good(self):
        units = self.receive(self.bag_body(), self.bag_body("plasma"))
        self.screen(units[0])
        self.confirm(units[0])
        self.assertEqual({self.status(u) for u in units}, {"available"})
        self.screen(units[1], hiv="reactive")
        self.assertEqual({self.status(u) for u in units}, {"quarantine"})
        # A later good result changes nothing.
        self.screen(units[0], hiv="non_reactive", code=409)
        self.confirm(units[0], self.third, code=409)
        for unit in units:
            self.post(
                self.tech, f"units/{unit.external_id}/discard/", {"reason": "Reactive"}
            )
            self.assertEqual(self.status(unit), "discarded")

    def test_a_reactive_result_takes_a_kept_bag_from_the_patient(self):
        sample = self.know_group("O+")
        unit = self.new_unit()
        self.new_match(unit, sample)
        request = self.ask()
        self.reserve(request, unit)
        self.screen(unit, malaria="reactive")
        self.assertEqual(self.status(unit), "quarantine")
        self.issue(request, unit, 409)

    def test_a_missing_result_is_never_taken_as_good(self):
        (unit,) = self.receive()
        for results in ({}, {"hiv": ""}, {"hiv": None}, {"hiv": "fine"}, {"zz": "x"}):
            self.post(
                self.tech,
                f"units/{unit.external_id}/tests/",
                {"results": results, "from_label": True},
                400,
            )
        self.screen(unit, unknown="non_reactive", code=400)

    def test_an_extra_test_is_needed_too_and_cannot_replace_the_law(self):
        Setup.objects.create(
            facility=self.facility, extra_tests={"x-nat": "NAT", "hiv": "Nothing"}
        )
        (unit,) = self.receive()
        self.screen(unit)
        self.assertIn("NAT", str(self.confirm(unit, code=409)))
        self.screen(unit, **{"x-nat": "non_reactive"})
        self.assertEqual(self.page(unit)["donation"]["tests"][0]["name"], "HIV 1 and 2")
        self.confirm(unit)

    def test_bag_numbers_are_unique_however_they_are_typed(self):
        self.receive(self.bag_body(bag_number="ab 12"))
        self.receive(self.bag_body(bag_number="AB12"), code=409)
        # The refused donation left nothing behind.
        self.assertEqual(Donation.objects.count(), 1)

    def test_dates_that_cannot_be_right_are_refused(self):
        for component, days in (
            ("whole_blood", 35),
            ("red_cells", 42),
            ("platelets", 5),
            ("plasma", 365),
            ("cryo", 365),
        ):
            # Collected yesterday, so the last allowed midnight ends day `days`.
            self.receive(self.bag_body(component, days=days - 1))
            self.receive(self.bag_body(component, days=days + 1), code=400)
        self.receive(self.bag_body(days=-0.5), code=400)
        self.receive(self.bag_body(days=-3), code=400)
        future = (self.now + timedelta(hours=1)).isoformat()
        self.receive(collected_at=future, code=400)

    def test_where_a_bag_came_from_is_needed(self):
        self.receive(source_name="", code=400)
        self.receive(licence="", code=400)
        self.receive(source="own", code=409)
        Setup.objects.filter(facility=self.facility).update(licence="MH/123")
        (unit,) = self.receive(source="own")
        self.assertEqual(unit.donation.licence, "MH/123")

    def test_donors_wait_between_donations_and_may_be_deferred(self):
        self.receive()
        Setup.objects.update(licence="MH/123")
        today = localdate()
        body = {"name": "Asha", "phone": "9000000001", "sex": "female"}
        for sex, days, code in (
            ("female", 119, 409),
            ("female", 121, 200),
            ("male", 89, 409),
            ("male", 91, 200),
        ):
            last = str(today - timedelta(days=days + 1))
            donor = self.post(
                self.tech, "donors/", {**body, "sex": sex, "last_donation": last}
            )
            self.receive(source="own", donor=donor["id"], code=code)
        saved = Donor.objects.get(external_id=donor["id"])
        self.assertEqual(saved.last_donation, today - timedelta(days=1))
        self.post(self.tech, "donors/", {**body, "deferred": True}, 400)
        for until, code in (
            (None, 409),
            (str(today + timedelta(days=9)), 409),
            (str(today - timedelta(days=9)), 200),
        ):
            donor = self.post(
                self.tech,
                "donors/",
                {
                    **body,
                    "deferred": True,
                    "deferred_until": until,
                    "deferral_reason": "Low haemoglobin",
                },
            )
            self.receive(source="own", donor=donor["id"], code=code)

    def test_a_reactive_donation_stops_the_donor(self):
        Setup.objects.create(facility=self.facility, licence="MH/1")
        donor = Donor.objects.create(
            facility=self.facility, name="Asha", phone="9000000001", sex="female"
        )
        (unit,) = self.receive(source="own", donor=str(donor.external_id))
        row = self.send(self.tech, "get", "donors/")["results"][0]
        collected = localdate(self.now - timedelta(days=1))
        self.assertFalse(row["may_give"])
        self.assertEqual(row["gives_from"], str(collected + timedelta(days=120)))
        self.screen(unit, hcv="reactive")
        row = self.send(self.tech, "get", "donors/")["results"][0]
        self.assertEqual((row["deferred"], row["gives_from"]), (True, None))
        self.assertFalse(row["may_give"])
        self.assertIn("reactive", row["deferral_reason"])

    def test_a_discarded_bag_is_the_end(self):
        unit = self.new_unit()
        path = f"units/{unit.external_id}/discard/"
        self.post(self.tech, path, {"reason": " "}, 400)
        self.post(self.tech, path, {"reason": "Leaking"})
        self.post(self.tech, path, {"reason": "Again"}, 409)
        self.assertEqual(self.page(unit)["discard_reason"], "Leaking")

    def test_a_kept_bag_is_not_discarded_by_mistake(self):
        self.know_group("O+")
        unit = self.new_unit()
        request = self.ask()
        self.reserve(request, unit)
        path = f"units/{unit.external_id}/discard/"
        self.post(self.tech, path, {"reason": "Old"}, 409)
        Unit.objects.update(expires_at=self.now)
        self.post(self.tech, path, {"reason": "Expired"})

    def test_the_grid_counts_only_what_can_be_used_now(self):
        Setup.objects.create(
            facility=self.facility,
            low_levels={"red_cells": {"O-": 2, "O+": 1}, "plasma": {"AB+": 1}},
        )
        self.new_unit("O-")
        self.new_unit("O+", expires_at=self.now + timedelta(days=20))
        self.new_unit("O+", expires_at=self.now - timedelta(seconds=1))
        self.new_unit("O+", released=False)
        stock = self.send(self.nurse, "get", "stock/")
        self.assertEqual(
            {(r["component"], r["group"]): r["count"] for r in stock["free"]},
            {("red_cells", "O-"): 1, ("red_cells", "O+"): 1},
        )
        self.assertEqual(
            {(r["component"], r["group"]) for r in stock["low"]},
            {("red_cells", "O-"), ("plasma", "AB+")},
        )
        self.assertEqual(len(stock["expiring"]), 1)
        self.assertEqual((stock["expired"], stock["waiting"]), (1, 1))

    def test_a_bag_expires_exactly_at_the_moment_written_on_it(self):
        sample = self.know_group("O+")
        moment = self.now + timedelta(days=3)
        for step, code in ((-1, 200), (0, 409), (1, 409)):
            unit = self.new_unit(expires_at=moment)
            self.new_match(unit, sample, valid_until=moment + timedelta(days=1))
            request = self.ask()
            self.reserve(request, unit)
            at = moment + timedelta(microseconds=step)
            with patch("care_bloodbank.bank.care_now", return_value=at):
                self.issue(request, unit, code)
            with patch("care_bloodbank.views.care_now", return_value=at):
                self.assertEqual(self.page(unit)["expired"], step >= 0)

    def test_the_story_of_a_bag_names_everyone(self):
        (unit,) = self.receive()
        self.screen(unit)
        self.confirm(unit)
        page = self.page(unit)
        self.assertEqual(
            [event["action"] for event in page["events"]],
            ["received", "received", "tested", "confirmed", "released"],
        )
        self.assertTrue(all(event["who"] for event in page["events"]))

    def test_filters(self):
        bag = self.new_unit("A+", "plasma")
        self.new_unit("O+")

        def found(**params):
            rows = self.send(self.tech, "get", "units/", params)["results"]
            return [row["bag_number"] for row in rows]

        self.assertEqual(len(found()), 2)
        self.assertEqual(found(component="plasma"), [bag.bag_number])
        self.assertEqual(found(group="A+"), [bag.bag_number])
        self.assertEqual(found(search=bag.bag_number.lower()), [bag.bag_number])
        self.assertEqual(found(status="discarded"), [])
