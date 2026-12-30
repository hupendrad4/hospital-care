"""Settings for running the plugin's tests.

CARE's test settings replace DATABASES and so lose ATOMIC_REQUESTS, which the
real application has on. Restore it so tests see production's transactions.
"""

from config.settings.test import *  # noqa: F403
from config.settings.test import DATABASES as CORE_DATABASES

DATABASES = {"default": {**CORE_DATABASES["default"], "ATOMIC_REQUESTS": True}}
