from care.security.authorization.base import AuthorizationHandler

from care_payroll.permissions import PayrollPermissions


class PayrollAccess(AuthorizationHandler):
    """CARE dispatches handlers by method name, so these names must stay unique."""

    def check_payroll(self, user, facility, permission):
        return self.check_permission_in_facility_organization(
            [permission.name], user, facility=facility
        )

    def can_mark_attendance_in_facility(self, user, facility):
        return self.check_payroll(
            user, facility, PayrollPermissions.can_mark_attendance
        )

    def can_view_payroll_in_facility(self, user, facility):
        return self.check_payroll(user, facility, PayrollPermissions.can_view_payroll)

    def can_manage_payroll_in_facility(self, user, facility):
        return self.check_payroll(user, facility, PayrollPermissions.can_manage_payroll)
