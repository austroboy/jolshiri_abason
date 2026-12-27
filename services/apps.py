from django.apps import AppConfig


class ServicesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "services"
    verbose_name = "Service marketplace"

    def ready(self):
        from . import logic  # noqa: F401  registers the payment effect
