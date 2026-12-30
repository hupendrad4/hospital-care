import secrets

from care.emr.models import EMRBaseModel
from django.db import models


def new_key():
    return secrets.token_urlsafe(24)


class Language(models.TextChoices):
    ENGLISH = "en"
    HINDI = "hi"
    MARATHI = "mr"


class Screen(EMRBaseModel):
    """A TV in a waiting room. Whoever has its link sees it, without signing in."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    name = models.CharField(max_length=60)
    # None chosen means every doctor who has patients today.
    doctors = models.ManyToManyField("emr.SchedulableResource", blank=True)
    # First name and initial beside the token number. Off unless the hospital asks.
    show_names = models.BooleanField(default=False)
    speak = models.BooleanField(default=True)
    language = models.CharField(max_length=2, choices=Language, default=Language.HINDI)
    key = models.CharField(max_length=60, unique=True, default=new_key)

    def __str__(self):
        return self.name


class Call(models.Model):
    """One announcement: a patient was called, or called again."""

    token = models.ForeignKey(
        "emr.Token", on_delete=models.CASCADE, related_name="opd_calls"
    )
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f"call {self.pk}"


class MessageKind(models.TextChoices):
    BOOKED = "booked"
    CANCELLED = "cancelled"
    REMINDER = "reminder"


class MessageState(models.TextChoices):
    WAITING = "waiting"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"


class Message(models.Model):
    """One SMS about one appointment. Each kind is sent once at most."""

    booking = models.ForeignKey(
        "emr.TokenBooking", on_delete=models.CASCADE, related_name="opd_messages"
    )
    kind = models.CharField(max_length=10, choices=MessageKind)
    state = models.CharField(
        max_length=10, choices=MessageState, default=MessageState.WAITING
    )
    problem = models.CharField(max_length=200, blank=True)
    at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["booking", "kind"], name="opd_one_message_of_a_kind"
            )
        ]

    def __str__(self):
        return f"{self.kind} {self.state}"
