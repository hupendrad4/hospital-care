"""Which parts this hospital has. Everything else asks here."""

import json
import logging

import requests
from care.utils.time_util import care_now
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from rest_framework.exceptions import PermissionDenied

from care_features.catalogue import PARTS, complete
from care_features.models import Plan
from care_features.plan import Code, PlanError, check

logger = logging.getLogger(__name__)

CACHE_KEY = "care_features_off"
CACHE_SECONDS = 60


def managed():
    """Without a connection code nothing is ever switched off."""
    return bool(getattr(settings, "FEATURES_CODE", ""))


def current():
    """The stored plan if it is still good, else nothing."""
    row = Plan.objects.order_by("pk").first()
    if not row or not row.body:
        return None
    try:
        return check(Code.read(settings.FEATURES_CODE), row.body, row.signature)
    except PlanError as error:
        logger.error("The stored plan cannot be used: %s", error)
        return None


def off():
    """The parts this hospital does not have. No good plan yet: only the basic app."""
    if not managed():
        return frozenset()
    keys = cache.get(CACHE_KEY)
    if keys is None:
        plan = current()
        keys = sorted(set(PARTS) - complete(plan["parts"] if plan else ()))
        cache.set(CACHE_KEY, keys, CACHE_SECONDS)
    return frozenset(keys)


def is_off(key):
    return key in off()


def refusal(key):
    return (
        f"{PARTS[key].name} is not switched on for this hospital. "
        "Ask your administrator."
    )


def require(key):
    if is_off(key):
        raise PermissionDenied(refusal(key))


def store(body, signature):
    """Keep a newly received plan. An older one, or one that is not ours, is refused."""
    plan = check(Code.read(settings.FEATURES_CODE), body, signature)
    with transaction.atomic():
        row, _ = Plan.objects.select_for_update().get_or_create(pk=1)
        # A plan of a panel this hospital was connected to before does not count.
        kept = current()
        if kept and plan["serial"] < kept["serial"]:
            msg = "The plan is older than the one in use"
            raise PlanError(msg)
        row.body, row.signature, row.serial = body, signature, plan["serial"]
        row.asked = [key for key in row.asked if key not in complete(plan["parts"])]
        row.save()
        transaction.on_commit(lambda: cache.delete(CACHE_KEY))
    return plan


def ask(code, serial, asked):
    answer = requests.post(
        f"{code.address}/api/plan/",
        json={"serial": serial, "asked": asked},
        headers={"Authorization": f"Bearer {code.token}"},
        timeout=10,
        allow_redirects=False,
    )
    if answer.status_code != 200:  # noqa: PLR2004
        msg = f"The provider answered {answer.status_code}"
        raise PlanError(msg)
    data = answer.json()
    return store(data["body"], data["signature"])["serial"]


def fetch():
    """Ask the provider for the list. Whatever goes wrong, the last good one stays."""
    if not managed():
        return
    row, _ = Plan.objects.get_or_create(pk=1)
    problem = ""
    try:
        code = Code.read(settings.FEATURES_CODE)
        if not (code.address.startswith("https://") or settings.DEBUG):
            msg = "The provider's address must start with https"
            raise PlanError(msg)
        kept = current()
        serial = kept["serial"] if kept else 0
        new = ask(code, serial, row.asked)
        if new != serial:  # tell the panel at once that the change arrived
            row.refresh_from_db()
            ask(code, new, row.asked)
    except PlanError as error:
        problem = str(error)
    except (KeyError, TypeError, json.JSONDecodeError):
        problem = "The provider's answer could not be read"
    except requests.RequestException:
        problem = "The provider could not be reached"
    if problem:
        logger.warning("Plan not updated: %s", problem)
        Plan.objects.filter(pk=1).update(problem=problem)
    else:
        Plan.objects.filter(pk=1).update(problem="", checked_at=care_now())
