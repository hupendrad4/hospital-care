from django.apps import AppConfig


class CareBooksConfig(AppConfig):
    name = "care_books"
    verbose_name = "Accounts"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care.security.authorization.base import AuthorizationController
        from care.security.permissions.base import PermissionController

        from care_books.authorization import BooksAccess
        from care_books.permissions import BooksPermissions

        PermissionController.register_permission_handler(BooksPermissions)
        AuthorizationController.register_override_controller(BooksAccess)
