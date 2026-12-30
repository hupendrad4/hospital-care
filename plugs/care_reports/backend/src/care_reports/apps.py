from django.apps import AppConfig


class CareReportsConfig(AppConfig):
    name = "care_reports"
    verbose_name = "Hospital reports"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from care_reports.authorization import ReportAccess
        from care_reports.permissions import ReportPermissions

        PermissionController.register_permission_handler(ReportPermissions)
        AuthorizationController.register_override_controller(ReportAccess)
