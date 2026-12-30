from django.apps import AppConfig


class CareFeaturesConfig(AppConfig):
    name = "care_features"
    verbose_name = "Plan and features"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from care_features import signals  # noqa: F401
