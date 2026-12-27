from django.apps import AppConfig


class StaysConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "stays"
    verbose_name = "Short stays"

    def ready(self):
        from . import services  # noqa: F401  registers the payment effects
