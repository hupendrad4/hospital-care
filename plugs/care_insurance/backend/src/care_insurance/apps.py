from django.apps import AppConfig


class CareInsuranceConfig(AppConfig):
    name = "care_insurance"
    verbose_name = "CARE Insurance"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from . import signals  # noqa: F401
        from .permissions import InsuranceAccess, InsurancePermissions

        PermissionController.register_permission_handler(InsurancePermissions)
        AuthorizationController.register_override_controller(InsuranceAccess)
