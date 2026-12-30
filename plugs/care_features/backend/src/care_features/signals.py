"""Parts that belong to CARE itself. New work is refused; old records stay as they are."""

from care.emr.models import Encounter
from care.emr.models.diagnostic_report import DiagnosticReport
from care.emr.models.medication_dispense import MedicationDispense
from care.emr.models.specimen import Specimen
from django.db.models.signals import pre_save
from django.dispatch import receiver

from care_features.features import is_off, require

INPATIENT = ("imp", "obsenc")


@receiver(pre_save, sender=Encounter)
def admission(sender, instance, raw=False, **kwargs):
    if raw or instance.encounter_class not in INPATIENT or not is_off("beds"):
        return
    # Someone who was admitted before can still be treated and discharged.
    if not Encounter.objects.filter(
        pk=instance.pk, encounter_class__in=INPATIENT
    ).exists():
        require("beds")


@receiver(pre_save, sender=MedicationDispense)
def pharmacy(sender, instance, raw=False, **kwargs):
    if not raw and instance._state.adding:  # noqa: SLF001
        require("pharmacy")


@receiver(pre_save, sender=Specimen)
@receiver(pre_save, sender=DiagnosticReport)
def laboratory(sender, instance, raw=False, **kwargs):
    if not raw and instance._state.adding:  # noqa: SLF001
        require("lab")
