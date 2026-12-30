from care.emr.models import Encounter
from django.db.models.signals import post_save
from django.dispatch import receiver

from care_theatre.services import cancel_not_started

NEVER_HAPPENED = ("cancelled", "entered_in_error")
LEFT = ("discharged", "completed", "discontinued")
# An outpatient visit is often closed long before the surgery it planned.
STAYS = ("imp", "obsenc", "emer")


@receiver(post_save, sender=Encounter)
def cancel_surgery_when_patient_leaves(sender, instance, raw=False, **kwargs):
    if raw:
        return
    if instance.status in NEVER_HAPPENED or (
        instance.status in LEFT and instance.encounter_class in STAYS
    ):
        cancel_not_started(instance)
