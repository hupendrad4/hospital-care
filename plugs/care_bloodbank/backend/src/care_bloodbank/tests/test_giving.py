from datetime import date, timedelta
from unittest.mock import patch

from care.emr.models import ChargeItem
from care.emr.models.invoice import Invoice
from care.utils.tests.base import CareAPITestBase
from django.db import IntegrityError, transaction
from django.utils.timezone import localdate

from care_bloodbank.models import (
    BedsideCheck,
    BloodRequest,
    CrossMatch,
    GroupTest,
    Issue,
    Sample,
    Setup,
    Unit,
)
from care_bloodbank.tests.base import GOOD_RETURN, BloodFixtures


class GivingTestBase(BloodFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def tab(self, encounter=None, by=None):
        encounter = encounter or self.encounter
        return self.send(by or self.nurse, "get", f"visits/{encounter.external_id}/")

    def add_sample(self, by, code=200, **extra):
        body = {
            "number": self.number("T"),
            "collected_at": (self.now - timedelta(hours=1)).isoformat(),
            **extra,
        }
        path = f"visits/{self.encounter.external_id}/samples/"
        return self.post(by, path, body, code).get("id")

    def group(self, sample, by, group="O+", code=200):
        return self.post(by, f"samples/{sample}/group/", {"group": group}, code)

    def match(self, unit, sample, compatible=True, code=200):
        body = {
            "unit": str(unit.external_id),
            "sample": str(getattr(sample, "external_id", sample)),
            "compatible": compatible,
        }
        return self.post(self.tech, "matches/", body, code)

    def give_back(self, issue, code=200, **answers):
        return self.at_bed(issue, "return", self.tech, {**GOOD_RETURN, **answers}, code)


class GroupTests(GivingTestBase):
    def state(self):
        blood = self.tab()["blood"]
        return blood["state"], blood["group"]

    def test_two_samples_by_different_people_are_needed(self):
        self.assertEqual(self.state(), ("none", None))
        first = self.add_sample(self.nurse)
        self.group(first, self.tech)
        self.assertEqual(self.state(), ("one", None))
        # The same tube again, by someone else, proves nothing about the patient.
        self.group(first, self.second)
        self.assertEqual(self.state(), ("one", None))
        # Another tube, but taken by the same nurse.
        same_nurse = self.add_sample(self.nurse)
        self.group(same_nurse, self.second)
        self.assertEqual(self.state(), ("one", None))
        other = self.add_sample(self.nurse2)
        self.group(other, self.second)
        self.assertEqual(self.state(), ("confirmed", "O+"))

    def test_one_person_testing_both_samples_is_not_enough(self):
        for nurse in (self.nurse, self.nurse2):
            self.group(self.add_sample(nurse), self.tech)
        self.assertEqual(self.state(), ("one", None))

    def test_one_result_that_disagrees_undoes_the_group(self):
        self.know_group("O+")
        self.assertEqual(self.state(), ("confirmed", "O+"))
        wrong = self.add_sample(self.nurse)
        self.group(wrong, self.third, "A+")
        self.assertEqual(self.state(), ("conflict", None))
        test = GroupTest.objects.get(group="A+")
        path = f"groups/{test.external_id}/void/"
        self.post(self.third, path, {"reason": "Mixed up tubes"}, 403)
        self.post(self.second, path, {"reason": "Mixed up tubes"})
        self.post(self.second, path, {"reason": "Again"}, 409)
        self.assertEqual(self.state(), ("confirmed", "O+"))

    def test_a_single_sample_can_be_accepted_by_someone_else_with_a_reason(self):
        self.group(self.add_sample(self.nurse), self.tech)
        path = f"groups/{GroupTest.objects.get().external_id}/accept/"
        self.post(self.tech, path, {"reason": "Newborn"}, 403)
        self.post(self.second, path, {"reason": ""}, 400)
        self.post(self.second, path, {"reason": "No second sample possible"})
        self.assertEqual(self.state(), ("confirmed", "O+"))
        test = GroupTest.objects.get()
        test.accepted_by = test.tested_by
        with self.assertRaises(IntegrityError), transaction.atomic():
            test.save()

    def test_the_registration_field_is_never_used_only_compared(self):
        patient = self.encounter.patient
        patient.blood_group = "A_negative"
        patient.save()
        self.assertEqual(self.state(), ("none", None))
        self.assertEqual(self.tab()["blood"]["warnings"], [])
        self.know_group("O+")
        self.assertEqual(self.state(), ("confirmed", "O+"))
        self.assertIn("A-", self.tab()["blood"]["warnings"][0])

    def test_a_very_young_child_gets_a_warning(self):
        patient = self.encounter.patient
        patient.date_of_birth = localdate() - timedelta(days=5)
        patient.save()
        self.assertIn("newborn", self.tab()["blood"]["warnings"][0])
        patient.date_of_birth = date(1980, 1, 1)
        patient.save()
        self.assertEqual(self.tab()["blood"]["warnings"], [])

    def test_only_the_bank_can_say_who_else_took_a_sample(self):
        other = str(self.nurse2.external_id)
        self.add_sample(self.nurse, collected_by=other, code=403)
        self.add_sample(self.tech, collected_by=other)
        outsider = str(self.create_user().external_id)
        self.add_sample(self.tech, collected_by=outsider, code=404)

    def test_old_and_future_samples_are_refused(self):
        for hours, code in ((-1, 400), (24 * 7 + 1, 400), (24 * 6, 200)):
            at = (self.now - timedelta(hours=hours)).isoformat()
            self.add_sample(self.nurse, collected_at=at, code=code)


class IssueTests(GivingTestBase):
    def test_from_request_to_transfused(self):
        issue = self.started()
        self.assertEqual(self.status(issue.unit), "issued")
        self.at_bed(issue, "end", self.nurse, {"given_ml": 251}, 400)
        self.at_bed(issue, "end", self.nurse, {"given_ml": 250})
        self.at_bed(issue, "end", self.nurse, {}, 409)
        self.assertEqual(self.status(issue.unit), "transfused")
        row = self.tab()["issues"][0]
        self.assertEqual((row["given_ml"], row["problems"]), (250, []))
        self.assertEqual(len(row["checks"]), 2)
        page = self.send(self.tech, "get", f"units/{issue.unit.external_id}/")
        self.assertEqual(page["issues"][0]["patient"]["name"], "Test Patient")

    def test_no_bag_without_a_cross_match_of_this_patient(self):
        self.know_group("O+")
        unit = self.new_unit()
        # A good match with somebody else is worth nothing here.
        other = self.new_visit("Someone Else")
        self.new_match(unit, self.know_group("O+", other))
        request = self.ask()
        self.reserve(request, unit)
        self.assertIn("no cross-match", str(self.issue(request, unit, 409)))

    def test_a_cross_match_counts_from_the_sample_and_runs_out(self):
        self.know_group("O+")
        unit = self.new_unit()
        fresh = self.new_sample(collected_at=self.now - timedelta(hours=47))
        old = self.new_sample(collected_at=self.now - timedelta(hours=49))
        self.match(unit, old, code=409)
        self.match(unit, fresh)
        until = CrossMatch.objects.get().valid_until
        self.assertEqual(until, fresh.collected_at + timedelta(hours=48))
        request = self.ask()
        self.reserve(request, unit)
        with patch("care_bloodbank.bank.care_now", return_value=until):
            self.assertIn("too old", str(self.issue(request, unit, 409)))
        before = until - timedelta(microseconds=1)
        with patch("care_bloodbank.bank.care_now", return_value=before):
            self.issue(request, unit)

    def test_a_bad_cross_match_beats_every_good_one(self):
        sample = self.know_group("O+")
        unit = self.new_unit()
        request = self.ask()
        self.reserve(request, unit)
        self.match(unit, sample)
        self.match(unit, sample, compatible=False)
        self.assertEqual(self.status(unit), "available")
        self.match(unit, sample)
        self.reserve(request, unit, 409)
        self.issue(request, unit, 409, emergency=self.emergency())
        # A mistake is crossed out by someone else.
        bad = CrossMatch.objects.get(compatible=False)
        path = f"matches/{bad.external_id}/void/"
        self.post(self.tech, path, {"reason": "Wrong tube"}, 403)
        self.post(self.second, path, {"reason": "Wrong tube"})
        self.reserve(request, unit)
        self.issue(request, unit)

    def test_a_cross_match_cannot_be_accepted_like_a_group(self):
        match = self.new_match(self.new_unit(), self.know_group("O+"))
        self.client.force_authenticate(self.second)
        path = self.url(f"matches/{match.external_id}/accept/")
        self.assertEqual(self.client.post(path, {"reason": "x"}).status_code, 404)

    def test_a_kept_bag_belongs_to_one_request(self):
        sample = self.know_group("O+")
        unit = self.new_unit()
        self.new_match(unit, sample)
        mine = self.ask()
        self.reserve(mine, unit)
        other = self.new_visit("Someone Else")
        self.new_match(unit, self.know_group("O+", other))
        theirs = self.ask(other)
        self.reserve(theirs, unit, 409)
        self.issue(theirs, unit, 409)
        self.issue(theirs, unit, 409, emergency=self.emergency())
        self.issue(mine, unit)
        self.issue(mine, unit, 409)

    def test_a_bag_must_be_kept_first_and_its_number_read(self):
        sample = self.know_group("O+")
        unit = self.new_unit()
        self.new_match(unit, sample)
        request = self.ask()
        self.issue(request, unit, 409)
        self.reserve(request, unit)
        self.issue(request, unit, 409, bag_number="OTHER")
        self.issue(request, unit, 400, looks_normal=False)
        self.issue(request, unit, 400, taken_by=" ")
        self.issue(request, unit)

    def test_never_an_unconfirmed_expired_or_discarded_bag(self):
        sample = self.know_group("O+")
        for fields in (
            {"released": False},
            {"expires_at": self.now},
            {"status": "discarded", "discard_reason": "Leaking"},
            {"status": "returned"},
        ):
            unit = self.new_unit(**fields)
            self.new_match(unit, sample)
            request = self.ask()
            self.reserve(request, unit, 409)
            self.issue(request, unit, 409, emergency=self.emergency())
            self.issue(
                request, unit, 409, emergency=self.emergency(accept_rh_positive=True)
            )

    def test_no_more_bags_than_were_asked_for(self):
        sample = self.know_group("O+")
        units = [self.new_unit() for _ in range(3)]
        for unit in units:
            self.new_match(unit, sample)
        request = self.ask(units=2)
        self.reserve(request, units[0])
        self.reserve(request, units[1])
        self.reserve(request, units[2], 409)
        self.issue(request, units[0])
        self.reserve(request, units[2], 409)
        self.issue(request, units[1])
        self.reserve(request, units[2], 409)

    def test_the_wrong_kind_is_refused(self):
        self.know_group("O+")
        self.reserve(self.ask(component="plasma"), self.new_unit(), 409)

    def test_cancelling_frees_the_bags(self):
        self.know_group("O+")
        unit = self.new_unit()
        request = self.ask()
        self.reserve(request, unit)
        self.post(self.nurse, f"requests/{request}/cancel/", {"reason": "Not needed"})
        self.assertEqual(self.status(unit), "available")
        self.reserve(request, unit, 409)

    def test_a_request_names_a_real_doctor_and_consent(self):
        self.ask(doctor=str(self.nurse.external_id), code=400)
        self.ask(consent=False, code=400)
        self.ask(consent=False, consent_note="Unconscious, no family here")
        self.ask(units=0, code=400)
        self.encounter.status = "completed"
        self.encounter.save()
        self.ask(code=409)

    def test_platelets_with_red_cells_need_a_cross_match(self):
        sample = self.know_group("O+")
        unit = self.new_unit("O+", "platelets")
        request = self.ask(component="platelets")
        self.reserve(request, unit)
        self.issue(request, unit, 409, red_cells_seen=True)
        self.match(unit, sample)
        self.issue(request, unit, red_cells_seen=True)

    def test_platelets_of_another_group_as_the_hospital_chose(self):
        self.know_group("A+")
        unit = self.new_unit("O+", "platelets")
        request = self.ask(component="platelets")
        self.reserve(request, unit, 409)
        Setup.objects.update(strict_platelets=False)
        self.reserve(request, unit)
        self.assertIn("do not match", self.issue(request, unit).warnings[0])


class EmergencyTests(GivingTestBase):
    def test_unknown_group_gets_o_negative_red_cells_only(self):
        request = self.ask(urgency="emergency", units=9)
        for group in ("O+", "A-", "A+", "B-", "B+", "AB-", "AB+"):
            unit = self.new_unit(group)
            self.issue(request, unit, 409, emergency=self.emergency())
        unit = self.new_unit("O-")
        self.issue(request, unit, 409)
        issue = self.issue(request, unit, emergency=self.emergency())
        self.assertTrue(issue.emergency)
        self.assertEqual(issue.authorised_by, self.doctor)
        self.assertEqual(len(issue.accepted), 2)

    def test_o_positive_only_when_there_is_no_o_negative(self):
        request = self.ask(units=9)
        negative, positive = self.new_unit("O-"), self.new_unit("O+")
        yes = self.emergency(accept_rh_positive=True)
        self.issue(request, positive, 409, emergency=yes)
        self.issue(request, negative, emergency=self.emergency())
        self.issue(request, positive, 409, emergency=self.emergency())
        self.issue(request, positive, emergency=yes)
        self.issue(request, self.new_unit("A+"), 409, emergency=yes)

    def test_rh_positive_for_an_rh_negative_patient(self):
        self.know_group("A-")
        request = self.ask(units=9)
        yes = self.emergency(accept_rh_positive=True)
        unit = self.new_unit("A+")
        self.reserve(request, unit, 409)
        self.issue(request, unit, 409, emergency=self.emergency())
        spare = self.new_unit("O-")
        self.issue(request, unit, 409, emergency=yes)
        Unit.objects.filter(pk=spare.pk).update(expires_at=self.now)
        self.issue(request, unit, emergency=yes)
        self.issue(request, self.new_unit("B-"), 409, emergency=yes)

    def test_it_needs_a_reason_a_real_doctor_and_a_signature(self):
        request, unit = self.ask(), self.new_unit("O-")
        for change in (
            {"reason": " "},
            {"doctor": str(self.nurse.external_id)},
            {"doctor": str(self.tech.external_id)},
            {"signed_request": False},
        ):
            self.issue(request, unit, 400, emergency=self.emergency(**change))
        issue = self.issue(request, unit, emergency=self.emergency())
        issue.authorised_by = None
        with self.assertRaises(IntegrityError), transaction.atomic():
            issue.save()

    def test_it_is_not_used_when_nothing_is_missing(self):
        unit = self.new_unit()
        self.new_match(unit, self.know_group("O+"))
        request = self.ask()
        self.reserve(request, unit)
        self.issue(request, unit, 409, emergency=self.emergency())

    def test_plasma_for_an_unknown_group_is_ab(self):
        request = self.ask(component="plasma", units=9)
        self.issue(
            request, self.new_unit("O-", "plasma"), 409, emergency=self.emergency()
        )
        self.issue(request, self.new_unit("AB+", "plasma"), emergency=self.emergency())

    def test_the_late_cross_match_raises_the_alarm(self):
        """NBTC 8.19.8.4: do it promptly, and stop if it does not match."""
        request, unit = self.ask(), self.new_unit("O-")
        issue = self.issue(request, unit, emergency=self.emergency())
        self.check(issue, self.nurse)
        self.check(issue, self.nurse2)
        self.assertTrue(self.tab()["issues"][0]["needs_match"])
        self.match(unit, self.new_sample(), compatible=False)
        row = self.tab()["issues"][0]
        self.assertFalse(row["needs_match"])
        self.assertIn("does not match", row["problems"][0])
        self.at_bed(issue, "start", self.nurse, code=409)

    def test_the_late_sample_and_match_after_a_complete_request(self):
        """The request is complete at once, but the lab work still comes."""
        unit = self.new_unit("O-")
        request = self.ask()
        self.issue(request, unit, emergency=self.emergency())
        page = self.send(self.tech, "get", f"requests/{request}/")
        self.assertEqual(page["status"], "done")
        self.assertTrue(page["issues"][0]["needs_match"])
        self.assertEqual(page["issues"][0]["request"], request)
        self.post(
            self.tech,
            f"visits/{self.encounter.external_id}/samples/",
            {
                "number": "LATE",
                "collected_at": self.now.isoformat(),
                "collected_by": str(self.nurse.external_id),
            },
        )
        sample = Sample.objects.get(number="LATE")
        self.post(
            self.tech,
            "matches/",
            {
                "unit": str(unit.external_id),
                "sample": str(sample.external_id),
                "compatible": True,
            },
        )
        page = self.send(self.tech, "get", f"requests/{request}/")
        self.assertFalse(page["issues"][0]["needs_match"])

    def test_the_alarm_also_shows_during_the_transfusion(self):
        request, unit = self.ask(), self.new_unit("O-")
        issue = self.issue(request, unit, emergency=self.emergency())
        self.started(issue)
        self.match(unit, self.new_sample(), compatible=False)
        self.assertTrue(self.tab()["issues"][0]["problems"])
        self.at_bed(issue, "end", self.nurse)
        self.assertTrue(self.tab()["issues"][0]["problems"])

    def test_a_group_learned_later_that_does_not_fit_stops_it(self):
        request, unit = self.ask(), self.new_unit("O+")
        issue = self.issue(
            request, unit, emergency=self.emergency(accept_rh_positive=True)
        )
        # Rh positive was accepted for this patient, so O negative is no surprise.
        self.know_group("O-")
        self.check(issue, self.nurse)
        plasma = self.new_unit("AB+", "plasma")
        other = self.ask(component="plasma")
        self.reserve(other, plasma)


class BedsideTests(GivingTestBase):
    def test_two_different_people_must_check(self):
        issue = self.given_out()
        self.at_bed(issue, "start", self.nurse, code=409)
        self.check(issue, self.nurse)
        self.check(issue, self.nurse)
        self.at_bed(issue, "start", self.nurse, code=409)
        self.check(issue, self.nurse2)
        self.at_bed(issue, "start", self.doctor, code=403)
        self.at_bed(issue, "start", self.nurse2)
        self.at_bed(issue, "start", self.nurse, code=409)
        self.check(issue, self.nurse, code=409)

    def test_the_wrong_bag_or_an_unconfirmed_patient(self):
        issue = self.given_out()
        self.check(issue, self.nurse, 409, bag_number="BAG-999")
        for part in (
            "name_confirmed",
            "second_id_confirmed",
            "group_and_expiry_confirmed",
        ):
            self.check(issue, self.nurse, 400, **{part: False})
        self.assertEqual(BedsideCheck.objects.count(), 0)

    def test_an_old_check_does_not_count(self):
        issue = self.given_out()
        self.check(issue, self.nurse)
        self.check(issue, self.nurse2)
        BedsideCheck.objects.filter(checked_by=self.nurse2).update(
            checked_at=self.now - timedelta(minutes=31)
        )
        self.at_bed(issue, "start", self.nurse, code=409)

    def test_a_bag_that_became_unsafe_does_not_start(self):
        issue = self.given_out()
        self.check(issue, self.nurse)
        self.check(issue, self.nurse2)
        Unit.objects.update(expires_at=self.now)
        self.at_bed(issue, "start", self.nurse, code=409)
        Unit.objects.update(expires_at=self.now + timedelta(days=1))
        self.screen(issue.unit, hbsag="reactive")
        self.at_bed(issue, "start", self.nurse, code=409)
        self.assertFalse(self.give_back(issue)["usable"])

    def test_a_cross_match_crossed_out_or_too_old_stops_the_start(self):
        issue = self.given_out()
        CrossMatch.objects.update(valid_until=self.now)
        self.check(issue, self.nurse, 409)
        CrossMatch.objects.update(valid_until=self.now + timedelta(hours=1))
        self.check(issue, self.nurse)
        self.check(issue, self.nurse2)
        match = f"matches/{issue.crossmatch.external_id}/void/"
        self.post(self.second, match, {"reason": "Wrong tube"})
        self.at_bed(issue, "start", self.nurse, code=409)

    def test_a_group_that_came_into_doubt_does_not_start(self):
        issue = self.given_out()
        self.check(issue, self.nurse)
        self.check(issue, self.nurse2)
        self.group(self.add_sample(self.nurse), self.third, "B+")
        self.at_bed(issue, "start", self.nurse, code=409)

    def test_a_reaction_stops_and_the_bag_never_comes_back_to_stock(self):
        issue = self.started()
        self.give_back(issue, 409)
        body = {
            "kind": "febrile",
            "action_taken": "Stopped, saline started, doctor called",
            "stop": True,
            "given_ml": 40,
        }
        self.at_bed(issue, "reaction", self.nurse, {**body, "kind": "x"}, 400)
        self.at_bed(issue, "reaction", self.nurse, {**body, "action_taken": ""}, 400)
        self.at_bed(issue, "reaction", self.nurse, body)
        self.assertEqual(self.status(issue.unit), "transfused")
        self.assertFalse(self.give_back(issue)["usable"])
        self.assertEqual(self.status(issue.unit), "returned")
        self.reserve(self.ask(), issue.unit, 409)
        self.post(
            self.tech,
            f"units/{issue.unit.external_id}/discard/",
            {"reason": "Kept for tests, then discarded"},
        )

    def test_a_reaction_can_be_noticed_later(self):
        issue = self.given_out()
        body = {"kind": "allergic", "action_taken": "Medicine given", "stop": False}
        self.at_bed(issue, "reaction", self.nurse, body, 409)
        self.started(issue)
        self.at_bed(issue, "reaction", self.nurse, body)
        self.at_bed(issue, "end", self.nurse)
        self.at_bed(issue, "reaction", self.nurse, {**body, "stop": True})
        self.assertEqual(len(self.tab()["issues"][0]["reactions"]), 2)
        self.assertEqual(self.status(issue.unit), "transfused")


class ReturnTests(GivingTestBase):
    def test_a_good_bag_back_in_time_can_be_used_again(self):
        issue = self.given_out()
        self.assertTrue(self.give_back(issue)["usable"])
        self.assertEqual(self.status(issue.unit), "available")
        self.give_back(issue, 409)
        self.check(issue, self.nurse, 409)
        request = str(BloodRequest.objects.get().external_id)
        self.reserve(request, issue.unit)
        self.issue(request, issue.unit)
        self.assertEqual(Issue.objects.count(), 2)

    def test_every_bad_answer_discards_the_bag(self):
        for answer in (
            {"kept_cold": False},
            {"unopened": False},
            {"looks_normal": False},
            {"thawed": True},
        ):
            issue = self.given_out()
            self.assertFalse(self.give_back(issue, **answer)["usable"])
            self.assertEqual(self.status(issue.unit), "discarded")
        # Saying nothing is a bad answer too.
        issue = self.given_out()
        self.assertFalse(self.at_bed(issue, "return", self.tech, {})["usable"])

    def test_too_late_by_a_moment(self):
        for extra, usable in ((0, True), (1, False)):
            issue = self.given_out()
            at = issue.issued_at + timedelta(minutes=30, microseconds=extra)
            with patch("care_bloodbank.bank.care_now", return_value=at):
                self.assertEqual(self.give_back(issue)["usable"], usable)

    def test_expired_while_it_was_out(self):
        issue = self.given_out()
        Unit.objects.update(expires_at=self.now)
        self.assertFalse(self.give_back(issue)["usable"])


class ChargeTests(GivingTestBase):
    def charge(self):
        return ChargeItem.objects.get()

    def test_charged_when_given_out_and_cancelled_when_unused(self):
        self.price()
        issue = self.given_out()
        item = self.charge()
        self.assertEqual((item.status, item.total_price), ("billable", 1450))
        self.assertEqual(item.encounter, self.encounter)
        self.give_back(issue, kept_cold=False)
        self.assertEqual(self.charge().status, "aborted")

    def test_a_used_bag_stays_on_the_bill(self):
        self.price()
        issue = self.started()
        self.at_bed(issue, "end", self.nurse)
        self.give_back(issue)
        self.assertEqual(self.charge().status, "billable")

    def bill(self, status):
        item = self.charge()
        invoice = Invoice.objects.create(
            facility=self.facility,
            patient=item.patient,
            account=item.account,
            status=status,
            charge_items=[item.pk],
        )
        ChargeItem.objects.update(status="billed", paid_invoice=invoice)
        return invoice

    def test_a_final_bill_stays_and_billing_is_told(self):
        self.price()
        issue = self.given_out()
        self.bill("issued")
        with self.assertLogs("care_bloodbank.billing", "ERROR"):
            answer = self.give_back(issue)
        self.assertTrue(answer["usable"])
        self.assertIn("still on the bill", answer["charge_problem"])
        self.assertEqual(self.charge().status, "billed")

    def test_an_unused_bag_is_taken_off_a_draft_bill(self):
        self.price()
        issue = self.given_out()
        invoice = self.bill("draft")
        self.assertEqual(self.give_back(issue)["charge_problem"], "")
        self.assertEqual(self.charge().status, "aborted")
        invoice.refresh_from_db()
        self.assertEqual(invoice.charge_items, [])

    def test_no_price_no_charge(self):
        self.given_out()
        self.assertEqual(ChargeItem.objects.count(), 0)

    def test_a_billing_problem_never_stops_blood(self):
        self.price()
        broken = {"side_effect": RuntimeError}
        with (
            patch("care_bloodbank.billing.apply_charge_item_definition", **broken),
            self.assertLogs("care_bloodbank.billing", "ERROR"),
        ):
            issue = self.given_out()
        self.assertTrue(issue.charge_problem)
        self.assertEqual(self.status(issue.unit), "issued")
        other = self.given_out()
        with (
            patch("care_bloodbank.billing.handle_charge_item_cancel", **broken),
            self.assertLogs("care_bloodbank.billing", "ERROR"),
        ):
            self.assertTrue(self.give_back(other)["usable"])
