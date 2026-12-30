from django.apps import AppConfig


class CareKitchenConfig(AppConfig):
    name = "care_kitchen"
    verbose_name = "Kitchen"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from care_kitchen.authorization import KitchenAccess
        from care_kitchen.permissions import KitchenPermissions

        PermissionController.register_permission_handler(KitchenPermissions)
        AuthorizationController.register_override_controller(KitchenAccess)
