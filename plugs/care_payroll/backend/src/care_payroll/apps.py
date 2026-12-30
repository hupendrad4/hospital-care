from django.apps import AppConfig


class CarePayrollConfig(AppConfig):
    name = "care_payroll"
    verbose_name = "Attendance and pay"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.conf import settings

        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from care_payroll.authorization import PayrollAccess
        from care_payroll.models import StaffDetails
        from care_payroll.permissions import PayrollPermissions

        PermissionController.register_permission_handler(PayrollPermissions)
        AuthorizationController.register_override_controller(PayrollAccess)
        # The audit log says that a bank account changed, not what it is.
        settings.AUDIT_LOG["models"]["exclude"]["fields"][
            "care_payroll.StaffDetails"
        ] = list(StaffDetails.PRIVATE)
