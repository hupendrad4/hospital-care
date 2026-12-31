from care.security.authorization.base import AuthorizationHandler
from care.security.permissions.token import TokenPermissions

from care_opd.permissions import OpdPermissions


class OpdAccess(AuthorizationHandler):
    """CARE dispatches handlers by method name, so these names must stay unique."""

    def can_manage_opd_screen_in_facility(self, user, facility):
        return self.check_permission_in_facility_organization(
            [OpdPermissions.can_manage_opd_screen.name], user, facility=facility
        )

    def can_list_every_opd_token(self, user, facility):
        """Granted for the whole hospital, so for each doctor without asking again."""
        return self.check_permission_in_facility_organization(
            [TokenPermissions.can_list_token.name], user, facility=facility, root=True
        )

    def can_take_opd_fee_in_facility(self, user, facility):
        return self.check_permission_in_facility_organization(
            [OpdPermissions.can_take_opd_fee.name], user, facility=facility
        )
