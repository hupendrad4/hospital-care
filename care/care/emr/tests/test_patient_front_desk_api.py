from rest_framework import status

from care.security.permissions.patient import PatientPermissions
from care.utils.tests.base import CareAPITestBase


class PatientFrontDeskTests(CareAPITestBase):
    """Staff who may edit patients but not see clinical data."""

    def setUp(self):
        super().setUp()
        self.facility = self.create_facility(user=self.create_user())
        self.facility.refresh_from_db()
        self.organization = self.facility.default_internal_organization
        # As after booking by phone: no area.
        self.patient = self.create_patient(name="Meera", geo_organization=None)
        self.url = f"/api/v1/patient/{self.patient.external_id}/"

    def sign_in(self, *permissions):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            self.organization, user, self.create_role_with_permissions(permissions)
        )
        self.client.force_authenticate(user=user)

    def open_visit(self, visit_status="in_progress"):
        self.create_encounter(
            patient=self.patient,
            facility=self.facility,
            organization=self.organization,
            status=visit_status,
        )

    def test_details_can_be_corrected_during_a_visit(self):
        self.sign_in(PatientPermissions.can_write_patient.name)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.open_visit()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        response = self.client.put(
            self.url,
            {
                "name": "Meera Nair",
                "gender": "female",
                "phone_number": "+919000000123",
                "address": "5 Demo Lane",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.patient.refresh_from_db()
        self.assertEqual(self.patient.address, "5 Demo Lane")
        response = self.client.get(f"{self.url}get_appointments/")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)

    def test_others_still_cannot(self):
        self.open_visit()
        self.sign_in()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.sign_in(PatientPermissions.can_write_patient.name)
        questions = self.client.get(f"{self.url}questionnaire_response/")
        self.assertIn(questions.status_code, (403, 404))

    def test_not_after_the_visit(self):
        self.open_visit("completed")
        self.sign_in(PatientPermissions.can_write_patient.name)
        self.assertEqual(self.client.get(self.url).status_code, 404)
