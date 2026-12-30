from care.security.authorization.base import AuthorizationHandler

from care_bloodbank.permissions import BloodbankPermissions


class BloodbankAccess(AuthorizationHandler):
    """CARE dispatches handlers by method name, so these names must stay unique."""

    def check_bloodbank(self, user, facility, permission):
        return self.check_permission_in_facility_organization(
            [permission.name], user, facility=facility
        )

    def can_view_bloodbank_in_facility(self, user, facility):
        return self.check_bloodbank(
            user, facility, BloodbankPermissions.can_view_bloodbank
        )

    def can_manage_bloodbank_units_in_facility(self, user, facility):
        return self.check_bloodbank(
            user, facility, BloodbankPermissions.can_manage_bloodbank_units
        )

    def can_confirm_bloodbank_checks_in_facility(self, user, facility):
        return self.check_bloodbank(
            user, facility, BloodbankPermissions.can_confirm_bloodbank_checks
        )

    def can_request_bloodbank_blood_in_facility(self, user, facility):
        return self.check_bloodbank(
            user, facility, BloodbankPermissions.can_request_bloodbank_blood
        )

    def can_give_bloodbank_blood_in_facility(self, user, facility):
        return self.check_bloodbank(
            user, facility, BloodbankPermissions.can_give_bloodbank_blood
        )

    def can_setup_bloodbank_in_facility(self, user, facility):
        return self.check_bloodbank(
            user, facility, BloodbankPermissions.can_setup_bloodbank
        )
