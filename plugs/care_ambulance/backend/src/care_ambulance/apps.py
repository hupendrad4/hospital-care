from django.apps import AppConfig


class CareAmbulanceConfig(AppConfig):
    name = "care_ambulance"
    verbose_name = "Ambulance"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from care_ambulance.authorization import AmbulanceAccess
        from care_ambulance.permissions import AmbulancePermissions

        PermissionController.register_permission_handler(AmbulancePermissions)
        AuthorizationController.register_override_controller(AmbulanceAccess)
