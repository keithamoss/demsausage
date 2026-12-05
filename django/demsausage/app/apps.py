from django.apps import AppConfig


class MyAppConfig(AppConfig):
    name = "demsausage.app"

    def ready(self):
        import demsausage.app.signals  # noqa
