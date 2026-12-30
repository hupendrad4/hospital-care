from care.security.authorization.base import AuthorizationHandler

from care_ambulance.permissions import AmbulancePermissions


class AmbulanceAccess(AuthorizationHandler):
    """CARE dispatches handlers by method name, so these names must stay unique."""

    def check_ambulance(self, user, facility, permission):
        return self.check_permission_in_facility_organization(
            [permission.name], user, facility=facility
        )

    def can_view_ambulance_in_facility(self, user, facility):
        return self.check_ambulance(
            user, facility, AmbulancePermissions.can_view_ambulance
        )

    def can_run_ambulance_desk_in_facility(self, user, facility):
        return self.check_ambulance(
            user, facility, AmbulancePermissions.can_run_ambulance_desk
        )

    def can_manage_ambulance_in_facility(self, user, facility):
        return self.check_ambulance(
            user, facility, AmbulancePermissions.can_manage_ambulance
        )
