from django.apps import AppConfig


class CareOpdConfig(AppConfig):
    name = "care_opd"
    verbose_name = "OPD"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from care_opd import signals  # noqa: F401
        from care_opd.authorization import OpdAccess
        from care_opd.permissions import OpdPermissions

        PermissionController.register_permission_handler(OpdPermissions)
        AuthorizationController.register_override_controller(OpdAccess)
