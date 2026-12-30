from care.emr.resources.encounter.constants import StatusChoices
from care.security.permissions.base import PermissionController

from care_theatre.models import SurgeryCase
from care_theatre.permissions import TheatrePermissions
from care_theatre.tests.base import ENCOUNTER_PERMISSIONS, TheatreTestBase


class PermissionTests(TheatreTestBase):
    def as_user(self, *permissions, organization=None):
        role = self.create_role_with_permissions(list(permissions))
        user = self.member(role, organization)
        self.client.force_authenticate(user=user)
        return user

    def test_permissions_are_registered_with_care(self):
        registered = PermissionController.get_permissions()
        for permission in TheatrePermissions:
            self.assertIn(permission.name, registered)

    def test_anonymous_is_rejected(self):
        self.client.force_authenticate(user=None)
        for path in ("config/", "rooms/", "cases/"):
            self.assertIn(self.client.get(self.url(path)).status_code, (401, 403))

    def test_member_without_theatre_permission_is_denied(self):
        case = self.new_case()
        self.as_user(*ENCOUNTER_PERMISSIONS)
        for path in ("rooms/", "cases/", f"cases/{case['id']}/"):
            self.assertEqual(self.client.get(self.url(path)).status_code, 403, path)
        self.post(self.url("cases/"), self.payload(), 403)

    def test_reader_sees_schedule_but_cannot_change_anything(self):
        case = self.booked_case()
        self.as_user("can_read_theatre_schedule", *ENCOUNTER_PERMISSIONS)
        self.assertEqual(self.client.get(self.url("cases/")).json()["count"], 1)
        self.assertEqual(self.client.get(self.case_url(case["id"])).status_code, 200)
        self.post(self.url("cases/"), self.payload(), 403)
        self.post(self.case_url(case["id"], "schedule/"), self.slot(), 403)
        self.sign(case["id"], "preoperative", 403)
        self.move(case["id"], "cancelled", 403, reason="No")
        self.post(
            self.case_url(case["id"], "notes/"),
            {"kind": "operation", "content": {}},
            403,
        )
        self.post(
            self.case_url(case["id"], "items/"),
            {"kind": "consumable", "name": "Suture", "quantity": "1"},
            403,
        )
        self.post(self.case_url(case["id"], "charge/"), {}, 403)
        location = self.new_location("Theatre C")
        self.post(self.url("rooms/"), {"location": str(location.external_id)}, 403)

    def test_schedule_reader_without_chart_access_cannot_open_the_case(self):
        case = self.booked_case()
        self.as_user("can_read_theatre_schedule")
        listed = self.client.get(self.url("cases/")).json()["results"][0]
        self.assertNotIn("indication", listed)
        self.assertNotIn("phone_number", listed["patient"])
        self.assertEqual(self.client.get(self.case_url(case["id"])).status_code, 403)

    def test_named_team_member_can_open_the_case_without_chart_access(self):
        user = self.as_user("can_read_theatre_schedule")
        self.client.force_authenticate(user=self.surgeon)
        case = self.new_case(
            team=[{"user": str(user.external_id), "role": "scrub_nurse"}]
        )
        self.client.force_authenticate(user=user)
        self.assertEqual(self.client.get(self.case_url(case["id"])).status_code, 200)

    def test_case_needs_write_access_to_an_open_encounter(self):
        self.as_user(*[p.name for p in TheatrePermissions])
        self.post(self.url("cases/"), self.payload(), 403)
        self.client.force_authenticate(user=self.surgeon)
        closed = self.new_encounter()
        closed.status = StatusChoices.completed.value
        closed.save()
        self.post(
            self.url("cases/"), self.payload(encounter=str(closed.external_id)), 403
        )

    def test_clinicians_lists_only_people_who_can_sign_notes(self):
        self.member(self.create_role_with_permissions([]))
        results = self.client.get(self.url("clinicians/")).json()["results"]
        self.assertEqual(
            {user["id"] for user in results},
            {str(u.external_id) for u in (self.surgeon, self.other_surgeon)},
        )
        self.assertNotIn("phone_number", results[0])

    def test_surgeon_must_be_able_to_write_theatre_notes(self):
        clerk = self.member(self.create_role_with_permissions([]))
        self.post(self.url("cases/"), self.payload(surgeon=str(clerk.external_id)), 400)


class CrossFacilityTests(TheatreTestBase):
    def setUp(self):
        super().setUp()
        self.elsewhere = self.create_facility(user=self.create_user())
        self.elsewhere.refresh_from_db()
        self.outsider = self.member(
            self.role, self.elsewhere.default_internal_organization
        )

    def test_outsider_cannot_reach_another_facility(self):
        case = self.booked_case()
        self.client.force_authenticate(user=self.outsider)
        for path in ("config/", "rooms/", "cases/", f"cases/{case['id']}/"):
            self.assertEqual(self.client.get(self.url(path)).status_code, 403, path)
        self.move(case["id"], "cancelled", 403, reason="No")
        self.sign(case["id"], "preoperative", 403)

    def test_case_is_not_found_through_the_wrong_facility(self):
        case = self.booked_case()
        self.client.force_authenticate(user=self.outsider)
        url = self.url(f"cases/{case['id']}/", self.elsewhere)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.post(f"{url}transition/", {"status": "cancelled", "reason": "No"}, 404)
        self.assertEqual(
            SurgeryCase.objects.get(external_id=case["id"]).status, "scheduled"
        )

    def test_references_from_another_facility_are_rejected(self):
        encounter = self.new_encounter(self.elsewhere)
        room = self.new_room("Foreign", self.elsewhere)
        outsider = str(self.outsider.external_id)
        self.post(
            self.url("cases/"), self.payload(encounter=str(encounter.external_id)), 404
        )
        for change in (
            {"surgeon": outsider},
            {"anaesthetist": outsider},
            {"team": [{"user": outsider, "role": "scrub_nurse"}]},
        ):
            self.post(self.url("cases/"), self.payload(**change), 400)
        case = self.new_case()
        self.post(self.case_url(case["id"], "schedule/"), self.slot(room), 404)
        self.post(self.url("rooms/"), {"location": str(room.location.external_id)}, 404)
