# Run by "local/nashik.sh today". Gives the doctors a full day of places with a consultation
# fee, and books a few patients for later today. Safe to run again on the same day.
from care.emr.models import ChargeItemDefinition, Encounter, FacilityLocation, FacilityOrganization, HealthcareService, Patient
from care.emr.models.scheduling.schedule import SchedulableResource, Schedule
from care.facility.models import Facility
from care.users.models import User
from care_hospital_roles.management.commands import load_hospital_roles_demo as roles
from care_opd import opd
from care_opd.management.commands.load_opd_demo import Command

hospital = Facility.objects.get(name__endswith="Multispeciality Hospital")
roles.FACILITY = (hospital.name,)
roles.Command().handle()  # adds any demo login that is still missing
desk = User.objects.get(username="care-reception")
price = lambda slug: ChargeItemDefinition.objects.get(slug=f"f-{hospital.external_id}-{slug}")
first, again = price("demo-outpatient-consultation"), price("demo-follow-up")
department = FacilityOrganization.objects.filter(facility=hospital, name="General Medicine").first()
doctors = list(SchedulableResource.objects.filter(facility=hospital, resource_type=opd.PRACTITIONER, user__deleted=False).order_by("user__first_name")[:4])
# Not someone who is lying in a bed, or is with a doctor already.
busy = Encounter.objects.filter(status__in=["in_progress", "on_hold", "planned"]).values("patient")
# Without this the store manager has no button that leads to the stock.
if not HealthcareService.objects.filter(facility=hospital, internal_type="store").exists():
    HealthcareService.objects.create(
        facility=hospital, name="Central Stores", internal_type="store", styling_metadata={},
        extra_details="Main stock of medicines and supplies: what is left, what expires and what to order.",
        locations=[FacilityLocation.objects.get(facility=hospital, name="Central Stores").pk],
        managing_organization=FacilityOrganization.objects.get(facility=hospital, name="Central Stores"),
    )
people = list(Patient.objects.exclude(pk__in=busy).exclude(name__contains=" Demo ").order_by("pk")[4:16])
for number, doctor in enumerate(doctors):
    if not Schedule.objects.filter(resource=doctor, name="General OPD").exists():
        Command().timetable(doctor)
        Schedule.objects.filter(resource=doctor, name="Demo OPD, all day").update(name="General OPD")
    timetable = Schedule.objects.get(resource=doctor, name="General OPD")
    timetable.charge_item_definition, timetable.revisit_charge_item_definition = first, again
    timetable.encounter_type = "amb"
    timetable.organizations = [department.pk] if department else []
    timetable.save()
    for part in timetable.availability_set.all():
        part.name = part.name.replace("Demo OPD, all day", "General OPD"); part.save(update_fields=["name"])
    # Tokens given before the fee was set are left alone; only people still to come are added.
    if any(state == opd.EXPECTED for *_, state in opd.todays([doctor])): continue
    for patient in people[number * 3 : number * 3 + 3]:
        opd.book_now(doctor, patient, desk)
print("Booked and waiting to come:", sum(state == opd.EXPECTED for *_, state in opd.todays(doctors)), "| fee", first.title)
