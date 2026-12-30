from django.apps import AppConfig


class CareBedsConfig(AppConfig):
    name = "care_beds"
    verbose_name = "Bed board"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from care_beds import signals  # noqa: F401
        from care_beds.authorization import BedAccess
        from care_beds.permissions import BedPermissions

        PermissionController.register_permission_handler(BedPermissions)
        AuthorizationController.register_override_controller(BedAccess)
