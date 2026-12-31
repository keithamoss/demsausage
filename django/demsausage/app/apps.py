from django.apps import AppConfig

from demsausage.util import get_env, make_logger

logger = make_logger(__name__)


class MyAppConfig(AppConfig):
    name = "demsausage.app"

    def ready(self):
        from corsheaders.signals import check_request_enabled

        import demsausage.app.signals  # noqa
        from demsausage.app.admin import is_production
        from demsausage.app.public_cors import allow_public_site_origin
        from demsausage.app.sausage.elections import cache_rehydration_on_init_tasks

        check_request_enabled.connect(allow_public_site_origin)

        # Otherwise this would run every time Django reloads due to code changes in development
        if is_production() is True and get_env("BUILD") != "YES":
            logger.info("Starting cache regeneration tasks from ready()")
            cache_rehydration_on_init_tasks()
