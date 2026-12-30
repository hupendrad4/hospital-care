from django.apps import AppConfig


class CareBloodbankConfig(AppConfig):
    name = "care_bloodbank"
    verbose_name = "Blood bank"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from care_bloodbank.authorization import BloodbankAccess
        from care_bloodbank.permissions import BloodbankPermissions

        PermissionController.register_permission_handler(BloodbankPermissions)
        AuthorizationController.register_override_controller(BloodbankAccess)
