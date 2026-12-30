from care.security.authorization.base import (
    AuthorizationController,
    AuthorizationHandler,
)

from care_theatre.permissions import TheatrePermissions


class TheatreAccess(AuthorizationHandler):
    """CARE dispatches handlers by method name, so these names must stay unique."""

    def check_theatre(self, user, facility, permission):
        return self.check_permission_in_facility_organization(
            [permission.name], user, facility=facility
        )

    def can_view_theatre_schedule_in_facility(self, user, facility):
        return self.check_theatre(
            user, facility, TheatrePermissions.can_read_theatre_schedule
        )

    def can_manage_theatre_room_in_facility(self, user, facility):
        return self.check_theatre(
            user, facility, TheatrePermissions.can_manage_theatre_room
        )

    def can_write_theatre_case_in_facility(self, user, facility):
        return self.check_theatre(
            user, facility, TheatrePermissions.can_write_theatre_case
        )

    def can_progress_theatre_case_in_facility(self, user, facility):
        return self.check_theatre(
            user, facility, TheatrePermissions.can_progress_theatre_case
        )

    def can_sign_theatre_checklist_in_facility(self, user, facility):
        return self.check_theatre(
            user, facility, TheatrePermissions.can_sign_theatre_checklist
        )

    def can_write_theatre_note_in_facility(self, user, facility):
        return self.check_theatre(
            user, facility, TheatrePermissions.can_write_theatre_note
        )

    def can_open_theatre_case(self, user, case):
        """A facility-wide theatre role alone must not open every patient's chart."""
        if not self.can_view_theatre_schedule_in_facility(user, case.facility):
            return False
        if user.id in {case.surgeon_id, case.anaesthetist_id, *case.team_users}:
            return True
        return AuthorizationController.call(
            "can_view_encounter_clinical_data", user, case.encounter
        )
