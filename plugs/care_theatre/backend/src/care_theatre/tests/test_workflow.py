from datetime import timedelta

from care.utils.time_util import care_now

from care_theatre.checklists import STAGES
from care_theatre.constants import TRANSITIONS, CaseStatus
from care_theatre.models import ChecklistSignoff, SurgeryCase
from care_theatre.tests.base import (
    ANAESTHESIA_NOTE,
    OPERATION_NOTE,
    TheatreTestBase,
)


class TransitionTests(TheatreTestBase):
    def test_full_course_records_times_and_audit_trail(self):
        case = self.booked_case()
        done = self.advance(case["id"], "completed")
        self.assertEqual(done["status"], "completed")
        self.assertIsNotNone(done["actual_start"])
        self.assertIsNotNone(done["actual_end"])
        moves = [
            (e["from_status"], e["to_status"], e["created_by"]["id"])
            for e in done["events"]
            if e["from_status"] != e["to_status"]
        ]
        user = str(self.surgeon.external_id)
        self.assertEqual(
            moves,
            [
                ("", "requested", user),
                ("requested", "scheduled", user),
                ("scheduled", "ready", user),
                ("ready", "anaesthesia", user),
                ("anaesthesia", "in_progress", user),
                ("in_progress", "completed", user),
            ],
        )

    def test_every_transition_not_in_the_map_is_refused(self):
        case = SurgeryCase.objects.get(external_id=self.booked_case()["id"])
        for current in CaseStatus:
            SurgeryCase.objects.filter(pk=case.pk).update(status=current.value)
            for target in set(CaseStatus) - TRANSITIONS[current]:
                with self.subTest(current=current.value, target=target.value):
                    self.move(case.external_id, target.value, 409, reason="Synthetic")

    def test_status_cannot_be_written_through_create_or_update(self):
        case = self.new_case(status="completed")
        self.assertEqual(case["status"], "requested")
        self.assertEqual(
            self.edit(case["id"], status="completed")["status"], "requested"
        )

    def test_cancel_needs_a_reason_and_is_final(self):
        case = self.booked_case()
        self.move(case["id"], "cancelled", 400)
        self.move(case["id"], "cancelled", reason="Synthetic")
        self.move(case["id"], "scheduled", 409, reason="Synthetic")
        self.edit(case["id"], 409)

    def test_surgeon_cannot_also_be_the_anaesthetist(self):
        same = str(self.surgeon.external_id)
        self.post(self.url("cases/"), self.payload(anaesthetist=same), 400)
        self.assertEqual(SurgeryCase.objects.count(), 0)
        case = self.new_case(anaesthetist=str(self.other_surgeon.external_id))
        self.edit(case["id"], 400, anaesthetist=same)

    def test_only_one_case_occupies_a_room(self):
        first = self.booked_case()
        self.advance(first["id"], "anaesthesia")
        second = self.booked_case(start=self.start + timedelta(hours=3))
        self.advance(second["id"], "ready")
        self.sign(second["id"], "before_anaesthesia")
        self.move(second["id"], "anaesthesia", 409)

    def test_recorded_time_cannot_be_future_or_before_the_signoff(self):
        case = self.booked_case()
        self.advance(case["id"], "anaesthesia")
        self.sign(case["id"], "before_incision")
        for delta in (timedelta(hours=1), timedelta(hours=-1)):
            when = (care_now() + delta).isoformat()
            self.move(case["id"], "in_progress", 400, occurred_at=when)

    def test_delete_and_patch_are_not_offered(self):
        url = self.case_url(self.new_case()["id"])
        self.assertEqual(self.client.delete(url).status_code, 405)
        self.assertEqual(self.client.patch(url, {}, format="json").status_code, 405)

    def test_optional_fields_can_be_cleared(self):
        case = self.new_case(anaesthetist=str(self.other_surgeon.external_id))
        response = self.edit(case["id"], indication="", laterality="not_applicable")
        self.assertIsNone(response["anaesthetist"])
        self.assertEqual(response["indication"], "")
        self.assertEqual(response["laterality"], "not_applicable")


class ClosingTests(TheatreTestBase):
    def test_surgery_cannot_be_closed_without_signed_notes(self):
        case = self.booked_case(anaesthetist=str(self.other_surgeon.external_id))
        self.advance(case["id"], "in_progress")
        self.sign(case["id"], "before_leaving")
        self.move(case["id"], "completed", 409)
        notes = self.case_url(case["id"], "notes/")
        note = self.post(notes, {"kind": "operation", "content": OPERATION_NOTE})
        self.move(case["id"], "completed", 409)
        self.post(f"{notes}{note['id']}/sign/", {"revision": 1})
        refused = self.move(case["id"], "completed", 409)
        self.assertIn("anaesthesia note", str(refused))
        self.write_note(case["id"], "anaesthesia", ANAESTHESIA_NOTE)
        self.move(case["id"], "completed")

    def close(self, encounter_class, status):
        self.encounter.encounter_class = encounter_class
        self.encounter.status = status
        self.encounter.updated_by = self.surgeon
        self.encounter.save()

    def status(self, case):
        return SurgeryCase.objects.get(external_id=case["id"]).status

    def test_leaving_cancels_only_surgery_that_has_not_started(self):
        started = self.booked_case(self.other_room)
        self.advance(started["id"], "in_progress")
        booked = self.booked_case(start=self.start + timedelta(hours=5))
        asked = self.new_case()
        self.close("imp", "discharged")
        self.assertEqual(self.status(started), "in_progress")
        self.assertEqual(self.status(booked), "cancelled")
        self.assertEqual(self.status(asked), "cancelled")
        event = SurgeryCase.objects.get(external_id=booked["id"]).events.last()
        self.assertIn("visit was closed", event.reason)

    def test_outpatient_visit_may_close_before_the_surgery(self):
        case = self.booked_case()
        self.close("amb", "completed")
        self.assertEqual(self.status(case), "scheduled")
        self.close("amb", "cancelled")
        self.assertEqual(self.status(case), "cancelled")


class ChecklistTests(TheatreTestBase):
    def test_each_step_is_blocked_until_its_stage_is_signed(self):
        case = self.booked_case()
        for stage, status in (
            ("preoperative", "ready"),
            ("before_anaesthesia", "anaesthesia"),
            ("before_incision", "in_progress"),
            ("before_leaving", "completed"),
        ):
            with self.subTest(stage=stage):
                self.move(case["id"], status, 409)
                self.sign(case["id"], stage)
                if status == "completed":
                    self.write_note(case["id"], "operation", OPERATION_NOTE)
                self.move(case["id"], status)

    def test_stages_cannot_be_signed_early(self):
        case = self.booked_case()
        for stage in ("before_anaesthesia", "before_incision", "before_leaving"):
            self.sign(case["id"], stage, 409)

    def test_signoff_records_who_when_and_the_wording(self):
        case = self.booked_case()
        before = care_now()
        signed = self.sign(case["id"], "preoperative")
        self.assertEqual(signed["signed_by"]["id"], str(self.surgeon.external_id))
        row = ChecklistSignoff.objects.get(external_id=signed["id"])
        self.assertGreaterEqual(row.signed_at, before)
        self.assertEqual(
            row.items[0]["text"], STAGES["preoperative"]["items"][0]["text"]
        )
        self.sign(case["id"], "preoperative", 409)

    def test_answers_must_be_complete_and_exceptions_explained(self):
        case = self.booked_case()
        data = self.answers("preoperative")
        data["responses"].pop()
        url = self.case_url(case["id"], "checklists/")
        self.post(url, data, 400)
        self.sign(case["id"], "preoperative", 400, identity={"response": "not_done"})
        self.sign(case["id"], "preoperative", 400, fasting={"response": "not_done"})
        self.sign(
            case["id"],
            "preoperative",
            fasting={"response": "not_done", "note": "Synthetic emergency"},
        )

    def test_changing_the_operation_voids_the_preoperative_signoff(self):
        case = self.booked_case()
        self.sign(case["id"], "preoperative")
        self.edit(case["id"], laterality="right")
        self.move(case["id"], "ready", 409)

    def test_operation_is_locked_once_ready(self):
        case = self.booked_case()
        self.advance(case["id"], "ready")
        self.edit(case["id"], 409, laterality="right")
        member = {"user": str(self.other_surgeon.external_id), "role": "other"}
        self.edit(case["id"], team=[member])

    def test_an_out_of_date_form_cannot_undo_a_changed_side(self):
        case = self.new_case(laterality="left")
        self.edit(case["id"], laterality="right")
        self.edit(case["id"], 409, modified_date=case["modified_date"])
        self.edit(case["id"], 400, modified_date=None)
        current = self.client.get(self.case_url(case["id"])).json()
        self.assertEqual(current["laterality"], "right")

    def test_returning_to_scheduled_requires_fresh_signoffs(self):
        case = self.booked_case()
        self.advance(case["id"], "ready")
        self.sign(case["id"], "before_anaesthesia")
        self.move(case["id"], "scheduled", 400)
        self.move(case["id"], "scheduled", reason="Synthetic delay")
        self.move(case["id"], "ready", 409)
        rows = ChecklistSignoff.objects.filter(case__external_id=case["id"])
        self.assertEqual(rows.filter(voided_at__isnull=False).count(), 2)
