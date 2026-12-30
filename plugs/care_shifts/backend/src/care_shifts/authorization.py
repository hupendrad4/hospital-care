from care.security.authorization.base import AuthorizationHandler

from care_shifts.permissions import RosterPermissions


class RosterAccess(AuthorizationHandler):
    """CARE dispatches handlers by method name, so these names must stay unique."""

    def check_roster(self, user, facility, permission):
        return self.check_permission_in_facility_organization(
            [permission.name], user, facility=facility
        )

    def can_view_roster_in_facility(self, user, facility):
        return self.check_roster(user, facility, RosterPermissions.can_view_roster)

    def can_manage_roster_in_facility(self, user, facility):
        return self.check_roster(user, facility, RosterPermissions.can_manage_roster)

    def can_decide_leave_in_facility(self, user, facility):
        return self.check_roster(user, facility, RosterPermissions.can_decide_leave)
