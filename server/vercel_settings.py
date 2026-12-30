"""Settings for the online demo on Vercel: the real server's settings, without a program that runs all the time."""

from config.settings.production import *  # noqa: F403

# No worker runs there, so a job such as making a report is done at once instead of waiting in a queue for ever.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"
# Neon shares connections between requests and closes them when it sleeps.
DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True  # noqa: F405
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True  # noqa: F405
