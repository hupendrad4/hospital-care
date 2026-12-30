"""CARE's test settings with a database name of our own."""

import os
from copy import deepcopy

from config.settings.test import *  # noqa: F403
from config.settings.test import DATABASES as CORE_DATABASES

DATABASES = deepcopy(CORE_DATABASES)
DATABASES["default"]["TEST"] = {
    "NAME": os.environ.get("CARE_ROLES_TEST_DB", "test_care_hospital_roles")
}
