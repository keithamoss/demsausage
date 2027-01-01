from django.apps import AppConfig


class MyAppConfig(AppConfig):
    name = "demsausage.app"

    def ready(self):
        from corsheaders.signals import check_request_enabled

        import demsausage.app.signals  # noqa
        from demsausage.app.public_cors import allow_public_site_origin

        check_request_enabled.connect(allow_public_site_origin)
