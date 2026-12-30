from django.apps import AppConfig


class CareShiftsConfig(AppConfig):
    name = "care_shifts"
    verbose_name = "Staff duty"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from care_shifts.authorization import RosterAccess
        from care_shifts.permissions import RosterPermissions

        PermissionController.register_permission_handler(RosterPermissions)
        AuthorizationController.register_override_controller(RosterAccess)
