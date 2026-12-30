from io import StringIO
from unittest.mock import patch

from care.emr.models import Patient, Questionnaire
from care.emr.models.organization import FacilityOrganization, Organization
from care.emr.models.scheduling.token import TokenCategory
from care.emr.resources.invoice.default_expression_evaluator import (
    evaluate_invoice_identifier_default_expression,
)
from care.facility.models.facility import Facility
from care.utils.tests.base import CareAPITestBase
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command

ANSWERS = {
    "name": "Test Hospital",
    "address": "1 Main Road",
    "pincode": "411001",
    "phone": "9000000001",
    "state": "maharashtra",
    "district": "Pune",
    "username": "owner",
    "email": "owner@example.com",
}
PASSWORD = "a-long-Passw0rd-1"


class StartHospitalTests(CareAPITestBase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # The server does this at every start.
        call_command("sync_permissions_roles", stdout=StringIO())

    def start(self, password=PASSWORD, **changes):
        with patch("sys.stdin", StringIO(password + "\n")):
            call_command(
                "start_hospital",
                password_stdin=True,
                stdout=StringIO(),
                **{**ANSWERS, **changes},
            )

    def test_an_empty_database_gets_a_hospital_that_can_be_used(self):
        self.start()
        hospital = Facility.objects.get()
        self.assertEqual(
            (hospital.name, hospital.phone_number), ("Test Hospital", "+919000000001")
        )
        self.assertFalse(Patient.objects.exists())
        self.assertTrue(
            FacilityOrganization.objects.filter(
                facility=hospital, name="Pharmacy"
            ).exists()
        )
        self.assertTrue(
            Organization.objects.filter(
                name="Pune", parent__name="Maharashtra"
            ).exists()
        )
        self.assertTrue(TokenCategory.objects.filter(facility=hospital).exists())
        number = evaluate_invoice_identifier_default_expression(hospital)
        self.assertRegex(number, r"^INV/\d\d/1$")
        self.assertTrue(Questionnaire.objects.exists())
        owner = get_user_model().objects.get(username="owner")
        self.assertTrue(owner.check_password(PASSWORD))
        self.client.force_authenticate(owner)
        self.assertEqual(
            self.client.get(f"/api/v1/facility/{hospital.external_id}/").status_code,
            200,
        )

    def test_it_refuses_when_there_is_data(self):
        self.start()
        users = get_user_model().objects.count()
        with self.assertRaises(CommandError):
            self.start(username="second")
        self.assertEqual(Facility.objects.count(), 1)
        self.assertEqual(get_user_model().objects.count(), users)

    def test_a_wrong_answer_leaves_nothing_behind(self):
        for change in (
            {"password": "short"},
            {"pincode": "41"},
            {"state": "Nowhere"},
            {"phone": "12"},
        ):
            with self.subTest(change), self.assertRaises(CommandError):
                self.start(**change)
            self.assertFalse(Facility.objects.exists())
            self.assertFalse(get_user_model().objects.filter(username="owner").exists())
