"""CARE's own queue and patient pages also move tokens; the screens must follow."""

from care.emr.models import Encounter
from care.emr.models.scheduling.booking import TokenBooking
from care.emr.models.scheduling.token import Token
from care.emr.resources.encounter.constants import StatusChoices
from care.emr.resources.scheduling.token.spec import TokenStatusOptions
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from care_opd import messages
from care_opd.models import Call
from care_opd.opd import finish

IN_PROGRESS = TokenStatusOptions.IN_PROGRESS.value


@receiver(pre_save, sender=Token)
def notice_call(sender, instance, raw=False, **kwargs):
    instance._opd_called = (  # noqa: SLF001
        not raw
        and instance.status == IN_PROGRESS
        and not Token.objects.filter(pk=instance.pk, status=IN_PROGRESS).exists()
    )


@receiver(post_save, sender=Token)
def announce(sender, instance, **kwargs):
    if getattr(instance, "_opd_called", False):
        instance._opd_called = False  # noqa: SLF001
        Call.objects.create(token=instance)


@receiver(post_save, sender=Encounter)
def visit_finished(sender, instance, raw=False, **kwargs):
    """The doctor closed the visit in the patient's file: that patient is done."""
    if raw or instance.status not in (
        StatusChoices.completed.value,
        StatusChoices.discharged.value,
    ):
        return
    for token in Token.objects.filter(
        status=IN_PROGRESS, booking__associated_encounter=instance
    ).select_related("booking", "queue"):
        finish(token, None)


@receiver(post_save, sender=TokenBooking)
def tell_patient(sender, instance, created, raw=False, **kwargs):
    if not raw:
        messages.booking_saved(instance, created)
