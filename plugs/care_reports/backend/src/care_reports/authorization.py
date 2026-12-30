from care.security.authorization.base import AuthorizationHandler

from care_reports.permissions import ReportPermissions


class ReportAccess(AuthorizationHandler):
    """CARE dispatches handlers by method name, so these names must stay unique."""

    def check_report(self, user, facility, permission):
        return self.check_permission_in_facility_organization(
            [permission.name], user, facility=facility
        )

    def can_view_hospital_report_in_facility(self, user, facility):
        return self.check_report(
            user, facility, ReportPermissions.can_view_hospital_report
        )

    def can_view_money_report_in_facility(self, user, facility):
        return self.check_report(
            user, facility, ReportPermissions.can_view_money_report
        )

    def can_view_stock_report_in_facility(self, user, facility):
        return self.check_report(
            user, facility, ReportPermissions.can_view_stock_report
        )

    def can_set_stock_level_in_facility(self, user, facility):
        return self.check_report(user, facility, ReportPermissions.can_set_stock_level)
