"""One demo login per hospital role in the demo hospital. For local use only. Safe to repeat."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from care.emr.models import FacilityLocation, FacilityLocationOrganization
from care.emr.models.organization import FacilityOrganization, FacilityOrganizationUser
from care.facility.models.facility import Facility
from care.security.models import RoleModel

# As loaded by CARE, and after this project renamed it.
FACILITY = ("OHC General Hospital", "Demo General Hospital")
STORE = "Central Store"
# Username, first name, last name, department, role. "Administration" is the top level, which
# CARE needs for seeing every doctor's bookings, choosing where a payment was taken, and adding
# a product batch.
PEOPLE = (
    ("care-reception", "Riya", "Reception", "Administration", "Receptionist"),
    ("care-billing", "Bala", "Billing", "Administration", "Billing"),
    ("care-insurance", "Isha", "Insurance", "Administration", "Insurance Desk"),
    ("care-accounts", "Arun", "Accounts", "Administration", "Accounts"),
    ("care-lab", "Leena", "Lab", "Laboratory", "Lab Technician"),
    ("care-pharmacy", "Pooja", "Pharmacy", "Administration", "Pharmacist"),
    ("care-store", "Sunil", "Store", "Administration", "Store Manager"),
    ("care-duty", "Divya", "Duty", "Nursing Office", "Duty Manager"),
    ("care-payroll", "Pavan", "Payroll", "Administration", "Payroll Officer"),
    ("care-kitchen", "Kiran", "Kitchen", "Kitchen", "Kitchen Staff"),
    ("care-ambulance", "Amit", "Ambulance", "Administration", "Ambulance Desk"),
    ("care-approver", "Anil", "Approver", "Administration", "Accounts Approver"),
    ("care-blood", "Bina", "Bloodbank", "Laboratory", "Blood Bank Technician"),
    ("care-blood2", "Binoy", "Bloodbank", "Laboratory", "Blood Bank Technician"),
)


class Command(BaseCommand):
    help = "Add a demo login for each hospital role."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("This adds known passwords, so it needs DEBUG=True")
        user_model = get_user_model()
        like = user_model.objects.filter(username="care-staff").first()
        facility = Facility.objects.filter(name__in=FACILITY).first()
        if not like or not facility:
            raise CommandError("Load CARE's demo data (load_fixtures) first")
        root = FacilityOrganization.objects.get(facility=facility, org_type="root")
        for username, first, last, department, role_name in PEOPLE:
            role = RoleModel.objects.filter(name=role_name).first()
            if not role:
                raise CommandError("Run apply_hospital_roles first")
            org = FacilityOrganization.objects.filter(
                facility=facility, name=department
            ).first() or FacilityOrganization.objects.create(
                facility=facility, name=department, org_type="dept", parent=root
            )
            user = user_model.objects.filter(username=username).first()
            if not user:
                user = user_model(
                    username=username,
                    first_name=first,
                    last_name=last,
                    email=f"{username}@care.test",
                    phone_number=like.phone_number,
                    gender=like.gender,
                    user_type=like.user_type,
                    geo_organization=like.geo_organization,
                )
                user.set_password("Ohcn@123")
                user.save()
            FacilityOrganizationUser.objects.get_or_create(
                organization=org, user=user, defaults={"role": role}
            )
            self.stdout.write(f"{username}: {role_name} in {department}")
        self.add_store(facility)

    def add_store(self, facility):
        """Stock work follows a location's departments, so Central Stores needs a location."""
        if store := FacilityLocation.objects.filter(
            facility=facility, name=STORE
        ).first():
            # Without this the app hides the stock screens.
            store.inventory_usage = "store"
            store.save()
            return
        store = FacilityLocation.objects.create(
            facility=facility,
            name=STORE,
            description="Main stock room",
            status="active",
            operational_status="O",
            mode="instance",
            form="ro",
            inventory_usage="store",
        )
        FacilityLocationOrganization.objects.create(
            location=store,
            organization=FacilityOrganization.objects.get(
                facility=facility, name="Central Stores"
            ),
        )
        self.stdout.write(f"Location: {STORE}")
