"""The first hospital and its administrator, in an empty database. Runs once, on a real server.

Makes no patients, no staff and no prices: only what the hospital cannot work without.
"""

import getpass
import json
import re
import sys
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.urls import reverse
from rest_framework.test import APIClient

from care.emr.models import Patient
from care.emr.models.facility_config import FacilityMonetoryConfig
from care.emr.models.organization import Organization
from care.facility.models.facility import Facility

STATES = [
    "Andaman and Nicobar Islands",
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chandigarh",
    "Chhattisgarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jammu and Kashmir",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Ladakh",
    "Lakshadweep",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Puducherry",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
]
DEPARTMENTS = (
    "General Medicine",
    "Emergency",
    "Nursing Office",
    "Laboratory",
    "Pharmacy",
    "Operation Theatre",
    "Kitchen",
)
# General ones only. The rest of CARE's samples belong to other hospitals' programmes.
FORMS = ("ongoing_medication", "test-diagnosis", "respiratory_status-v3")
# GST allows at most 16 letters, digits, dashes and slashes, and each number only once.
BILL_NUMBER = "f'INV/{current_year_yy}/{invoice_count + 1}'"


class Command(BaseCommand):
    help = "Create the first hospital and its administrator in an empty database."

    def add_arguments(self, parser):
        for name in ("name", "address", "pincode", "phone", "state", "district"):
            parser.add_argument(f"--{name}")
        parser.add_argument("--username")
        parser.add_argument("--email")
        parser.add_argument(
            "--password-stdin",
            action="store_true",
            help="Read the password from standard input instead of asking.",
        )

    def handle(self, *args, **options):
        if Facility.objects.exists() or Patient.objects.exists():
            msg = "This database already has a hospital. Nothing was changed."
            raise CommandError(msg)

        def ask(key, question):
            value = (options[key] or "").strip()
            while not value:
                value = input(f"{question}: ").strip()
            return value

        name = ask("name", "Name of the hospital")
        address = ask("address", "Address")
        pincode = ask("pincode", "PIN code (6 digits)")
        if not (pincode.isdigit() and len(pincode) == 6):  # noqa: PLR2004
            msg = "The PIN code must have 6 digits."
            raise CommandError(msg)
        phone = ask("phone", "Phone number (10 digits)")
        phone = re.sub(r"[\s-]", "", phone)
        phone = re.sub(r"^(\+91|0)", "", phone)
        if not re.fullmatch(r"[1-9]\d{9}", phone):
            msg = "The phone number must have 10 digits, with its area code."
            raise CommandError(msg)
        phone = f"+91{phone}"
        typed = ask("state", "State (such as Maharashtra)")
        state = next((s for s in STATES if s.lower() == typed.lower()), None)
        if not state:
            msg = f"Unknown state. One of: {', '.join(STATES)}"
            raise CommandError(msg)
        district = ask("district", "District (such as Pune)")
        username = ask("username", "User name for the administrator")
        email = ask("email", "Email of the administrator")
        password = self.password(options["password_stdin"], username, email)

        with transaction.atomic():
            call_command("apply_hospital_roles", stdout=self.stdout)
            self.create(
                name, address, int(pincode), phone, state, district,
                username, email, password,
            )  # fmt: skip
        self.stdout.write(
            f"{name} is ready. Sign in as {username} at {settings.CURRENT_DOMAIN}"
        )

    def password(self, from_stdin, username, email):
        user = get_user_model()(username=username, email=email)
        while True:
            password = (
                sys.stdin.readline().rstrip("\n")
                if from_stdin
                else getpass.getpass("Password (at least 10 letters and numbers): ")
            )
            try:
                validate_password(password, user)
                if len(password) < 10:  # noqa: PLR2004
                    raise ValidationError("Use at least 10 letters and numbers.")
                if not from_stdin and getpass.getpass("Once more: ") != password:
                    raise ValidationError("The two are not the same.")
            except ValidationError as error:
                if from_stdin:
                    raise CommandError(" ".join(error.messages)) from error
                self.stderr.write(" ".join(error.messages))
                continue
            return password

    def create(self, name, address, pincode, phone, state, district, *login):
        username, email, password = login
        user = get_user_model().objects.create_superuser(
            username=username,
            email=email,
            password=password,
            first_name="Hospital",
            last_name="Administrator",
        )
        areas = {}
        for title in STATES:
            areas[title] = Organization.objects.create(
                name=title,
                org_type="govt",
                system_generated=True,
                metadata={"country": "India", "govt_org_type": "state"},
            )
        area = Organization.objects.create(
            name=district,
            org_type="govt",
            parent=areas[state],
            root_org=areas[state],
            system_generated=True,
            metadata={"country": "India", "govt_org_type": "district"},
        )

        # The rest goes through CARE's own checks, as if typed on the screen.
        self.api = APIClient(HTTP_HOST="localhost")
        self.api.force_authenticate(user=user)
        facility = self.post(
            reverse("facility-list"),
            {
                "name": name,
                "description": "",
                "facility_type": "Private Hospital",
                "address": address,
                "pincode": pincode,
                "phone_number": phone,
                "latitude": None,
                "longitude": None,
                "is_public": False,
                "geo_organization": str(area.external_id),
                "features": [],
            },
        )
        at = {"facility_external_id": facility["id"]}
        config = FacilityMonetoryConfig.get_monetory_config(
            Facility.objects.get(external_id=facility["id"]).pk
        )
        config.invoice_number_expression = BILL_NUMBER
        config.save()
        for title in DEPARTMENTS:
            self.post(
                reverse("facility-organization-list", kwargs=at),
                {"name": title, "org_type": "dept", "active": True, "description": ""},
            )
        self.post(
            reverse("token-category-list", kwargs=at),
            {
                "name": "General",
                "resource_type": "practitioner",
                "shorthand": "GEN",
                "default": True,
            },
        )
        everyone = self.post(
            reverse("organization-list"),
            {"name": "Hospital staff", "org_type": "role", "active": True},
        )
        path = Path(settings.BASE_DIR) / "data" / "questionnaire_fixtures.json"
        for form in json.loads(path.read_text()):
            if form.get("slug") in FORMS:
                self.post(
                    reverse("questionnaire-list"),
                    {
                        "auth_context": "instance",
                        **form,
                        "organizations": [everyone["id"]],
                    },
                )

    def post(self, url, data):
        response = self.api.post(url, data, format="json", secure=True)
        if response.status_code >= 400:  # noqa: PLR2004
            msg = f"{url}: {response.content.decode()[:500]}"
            raise CommandError(msg)
        return response.json()
