"""CARE's own screens assign beds too, so the rules are enforced on every save."""

import logging

from care.emr.models import FacilityLocationEncounter
from django.db import transaction
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from care_beds.beds import ACTIVE, check_can_take, lock_bed, uses_bed_board
from care_beds.billing import charge_encounter

logger = logging.getLogger(__name__)


def managed(instance):
    return (
        instance.status == ACTIVE
        and instance.location.form == "bd"
        and uses_bed_board(instance.location.facility_id)
    )


@receiver(pre_save, sender=FacilityLocationEncounter)
def check_bed_is_free(sender, instance, raw=False, **kwargs):
    instance._takes_bed = False  # noqa: SLF001
    if raw or instance.deleted or not managed(instance):
        return
    if (
        instance.pk
        and FacilityLocationEncounter.objects.filter(
            pk=instance.pk, status=ACTIVE, location_id=instance.location_id
        ).exists()
    ):
        return
    with transaction.atomic():
        bed = lock_bed(instance.location_id)
        instance._booking = check_can_take(  # noqa: SLF001
            bed,
            instance.encounter,
            booking=getattr(instance, "_for_booking", None),
            ignore=instance.pk,
        )
    instance._takes_bed = True  # noqa: SLF001


@receiver(post_save, sender=FacilityLocationEncounter)
def after_bed_is_taken(sender, instance, **kwargs):
    if not getattr(instance, "_takes_bed", False):
        return
    if booking := instance._booking:  # noqa: SLF001
        booking.status = "admitted"
        booking.encounter = instance.encounter
        booking.patient = instance.encounter.patient
        booking.updated_by = instance.updated_by
        booking.save()
    encounter_id = instance.encounter_id
    # After the commit: a billing problem must not stop an admission. The hourly
    # job tries again.
    transaction.on_commit(lambda: charge_encounter(encounter_id), robust=True)
