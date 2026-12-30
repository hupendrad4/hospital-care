import hashlib
import secrets
import time
import uuid
from datetime import timedelta

from care_features.catalogue import PACKAGES, PARTS, complete, package_of
from care_features.plan import Code, public_key, sign
from django.conf import settings
from django.db import models
from django.utils import timezone

# Hospitals ask every minute. Longer silence than this is worth a look.
SILENT = timedelta(minutes=10)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Hospital(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    place = models.CharField(max_length=120, blank=True)
    parts = models.JSONField(default=list)
    # Grows with every change, so a hospital can tell a newer list from an older one.
    serial = models.BigIntegerField(default=0)
    token = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    seen_at = models.DateTimeField(null=True)
    applied = models.BigIntegerField(default=0)
    asked = models.JSONField(default=list)

    class Meta:
        ordering = ("name", "created_at")

    def __str__(self):
        return self.name

    def put(self, parts):
        """Give the hospital these parts and whatever they need."""
        parts = complete(parts)
        self.parts = [key for key in PARTS if key in parts]
        self.asked = [key for key in self.asked if key not in parts]
        # The clock, so that a restored backup does not start with old numbers.
        self.serial = max(self.serial + 1, int(time.time()))

    def connect(self):
        """A new code for the hospital's server. An earlier one stops working."""
        token = secrets.token_urlsafe(32)
        self.token = digest(token)
        self.seen_at, self.applied = None, 0
        key = public_key(settings.SIGNING_KEY)
        return Code(settings.HOSPITALS_USE, str(self.pk), token, key).text()

    def signed(self):
        return sign(
            settings.SIGNING_KEY,
            {"hospital": str(self.pk), "serial": self.serial, "parts": self.parts},
        )

    @property
    def package(self):
        key = package_of(self.parts)
        return PACKAGES[key][0] if key else "Own choice"

    @property
    def state(self):
        if not self.seen_at:
            return "new"
        if timezone.now() - self.seen_at > SILENT:
            return "silent"
        return "done" if self.applied == self.serial else "waiting"

    @property
    def asked_names(self):
        return [PARTS[key].name for key in self.asked if key in PARTS]


class Change(models.Model):
    """Who changed what. Rows are only ever added."""

    hospital = models.ForeignKey(
        Hospital, on_delete=models.PROTECT, related_name="changes"
    )
    at = models.DateTimeField(auto_now_add=True)
    who = models.CharField(max_length=150)
    text = models.CharField(max_length=500)

    class Meta:
        ordering = ("-at", "-pk")

    def __str__(self):
        return self.text
