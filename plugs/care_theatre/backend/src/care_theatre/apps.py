from django.apps import AppConfig


class CareTheatreConfig(AppConfig):
    name = "care_theatre"
    verbose_name = "CARE Operating Theatre"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from care_theatre import signals  # noqa: F401
        from care_theatre.authorization import TheatreAccess
        from care_theatre.permissions import TheatrePermissions

        PermissionController.register_permission_handler(TheatrePermissions)
        AuthorizationController.register_override_controller(TheatreAccess)
