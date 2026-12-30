import json
from unittest.mock import patch

import requests
from care.emr.models import Encounter
from care.emr.models.diagnostic_report import DiagnosticReport
from care.emr.models.medication_dispense import MedicationDispense
from care.emr.models.specimen import Specimen
from care.utils.tests.base import CareAPITestBase
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from django.urls import resolve, reverse
from rest_framework.exceptions import PermissionDenied

from care_features import features
from care_features.catalogue import PACKAGES, PARTS, complete, package_of, without
from care_features.gate import STAYS_OPEN
from care_features.models import Plan
from care_features.plan import Code, PlanError, new_key, public_key, sign

KEY = new_key()
CODE = Code("https://panel.example", "h-1", "token", public_key(KEY))
HTTP_403 = 403
ID = "0b375f8c-d6f9-476c-8255-117f24de3b73"


class CatalogueTests(SimpleTestCase):
    def test_needed_parts_come_along(self):
        self.assertEqual(complete(["payroll", "nonsense"]), {"payroll", "shifts"})
        self.assertEqual(without({"beds", "kitchen", "opd"}, "beds"), {"opd"})

    def test_packages_are_complete(self):
        for key, (_, parts) in PACKAGES.items():
            self.assertEqual(parts, complete(parts))
            self.assertEqual(package_of(parts), key)

    def test_code_survives_the_trip(self):
        self.assertEqual(Code.read(f" {CODE.text()}\n"), CODE)
        for bad in ("", "x", CODE.text()[:-9], CODE.text()[4:]):
            with self.assertRaises(PlanError):
                Code.read(bad)


@override_settings(FEATURES_CODE=CODE.text())
class PlanTests(CareAPITestBase):
    def setUp(self):
        super().setUp()
        cache.delete(features.CACHE_KEY)
        self.addCleanup(cache.delete, features.CACHE_KEY)

    def give(self, *parts, serial=1, hospital="h-1", key=KEY):
        signed = sign(key, {"hospital": hospital, "serial": serial, "parts": parts})
        with self.captureOnCommitCallbacks(execute=True):
            features.store(**signed)

    def test_no_panel_means_everything(self):
        with override_settings(FEATURES_CODE=""):
            self.assertEqual(features.off(), frozenset())

    def test_no_plan_yet_means_only_the_basics(self):
        self.assertEqual(features.off(), set(PARTS))

    def test_a_plan_is_used_and_kept(self):
        self.give("opd", "payroll")
        self.assertEqual(features.off(), set(PARTS) - {"opd", "payroll", "shifts"})
        self.give("opd", serial=2)
        self.assertIn("payroll", features.off())

    def test_wrong_plans_are_refused(self):
        self.give("opd", serial=5)
        with self.assertRaises(PlanError):
            self.give(*PARTS, serial=4)  # an old one, sent again
        with self.assertRaises(PlanError):
            self.give(*PARTS, serial=6, hospital="h-2")
        with self.assertRaises(PlanError):
            self.give(*PARTS, serial=6, key=new_key())
        self.assertNotIn("opd", features.off())
        self.assertIn("beds", features.off())

    def test_a_plan_changed_in_the_database_gives_nothing(self):
        self.give("opd")
        row = Plan.objects.get()
        row.body = row.body.replace("opd", "beds")
        row.save()
        cache.delete(features.CACHE_KEY)
        self.assertEqual(features.off(), set(PARTS))

    def test_a_new_panel_replaces_an_old_one(self):
        self.give("opd", serial=9)
        key = new_key()
        code = Code("https://new.example", "h-9", "token", public_key(key))
        with override_settings(FEATURES_CODE=code.text()):
            self.give("beds", serial=1, hospital="h-9", key=key)
            self.assertNotIn("beds", features.off())

    def test_the_last_plan_stays_without_internet(self):
        self.give("opd")
        with patch.object(features.requests, "post", side_effect=requests.Timeout):
            features.fetch()
        self.assertNotIn("opd", features.off())
        self.assertIn("could not be reached", Plan.objects.get().problem)

    def test_fetch(self):
        signed = sign(KEY, {"hospital": "h-1", "serial": 7, "parts": ["beds"]})
        with (
            patch.object(features.requests, "post") as post,
            self.captureOnCommitCallbacks(execute=True),
        ):
            post.return_value.status_code = 200
            post.return_value.json.return_value = signed
            features.fetch()
        self.assertEqual(post.call_args.args[0], "https://panel.example/api/plan/")
        # Nothing about the hospital or its patients goes out.
        self.assertEqual(
            [call.kwargs["json"] for call in post.call_args_list],
            [{"serial": 0, "asked": []}, {"serial": 7, "asked": []}],
        )
        self.assertNotIn("beds", features.off())
        self.assertEqual(Plan.objects.get().problem, "")

    def test_the_address_must_be_safe(self):
        code = Code("http://panel.example", "h-1", "token", CODE.public_key)
        with (
            override_settings(FEATURES_CODE=code.text(), DEBUG=False),
            patch.object(features.requests, "post") as post,
        ):
            features.fetch()
        post.assert_not_called()

    # The gate

    def closed(self, path, method="get", **kwargs):
        response = getattr(self.client, method)(path, format="json", **kwargs)
        return response.status_code == HTTP_403 and b'"feature"' in response.content

    def test_every_addon_is_closed_and_opened(self):
        paths = {
            "opd": "today",
            "reports": "config",
            "books": "config",
            "beds": "board",
            "insurance": "claim",
            "theatre": "cases",
            "shifts": "today",
            "payroll": "config",
            "kitchen": "list",
            "ambulance": "board",
            "bloodbank": "stock",
        }
        self.assertEqual(set(paths), {k for k, part in PARTS.items() if part.app})
        self.client.force_authenticate(self.create_super_user())
        for key, page in paths.items():
            path = f"/api/{PARTS[key].app}/facility/{ID}/{page}/"
            resolve(path)
            self.assertTrue(self.closed(path), key)
        self.give(*PARTS)
        for key, page in paths.items():
            path = f"/api/{PARTS[key].app}/facility/{ID}/{page}/"
            self.assertFalse(self.closed(path), key)

    def test_the_refusal_is_a_sentence(self):
        response = self.client.get(f"/api/care_beds/facility/{ID}/board/")
        self.assertIn(
            "Beds and admission is not switched on", response.json()["detail"]
        )

    def test_patients_and_screens_are_closed_too(self):
        for path in (
            "/api/care_books/my/bills/",
            "/api/care_insurance/my/",
            "/api/care_opd/tv/abc/data/",
        ):
            self.assertTrue(self.closed(path), path)

    def test_a_payment_and_the_gst_number_still_get_through(self):
        paths = (
            "/api/care_books/online/message/",
            f"/api/care_books/facility/{ID}/upi/",
        )
        for path, route in zip(paths, STAYS_OPEN, strict=True):
            self.assertTrue(resolve(path).route.startswith(route))
            self.assertFalse(self.closed(path, "post"))

    def test_the_rest_of_care_is_open(self):
        self.client.force_authenticate(self.create_super_user())
        for path in ("/api/v1/facility/", "/api/v1/users/getcurrentuser/"):
            self.assertEqual(self.client.get(path).status_code, 200)

    def batch(self, url, **extra):
        return {
            "requests": [{"url": url, "method": "get", "reference_id": "1", **extra}]
        }

    def test_batches_are_checked(self):
        self.client.force_authenticate(self.create_super_user())
        address = reverse("batch-requests-list")
        beds = f"/api/care_beds/facility/{ID}/board/"
        for url in (beds, f"{beds}?a=1", beds.replace("beds", "%62eds", 1)):
            body = self.batch(url)
            self.assertTrue(self.closed(address, "post", data=body), url)
            nested = self.batch(address, body=body)
            nested["requests"][0]["method"] = "post"
            self.assertTrue(self.closed(address, "post", data=nested), url)
        fine = self.batch("/api/v1/facility/")
        self.assertFalse(self.closed(address, "post", data=fine))

    # Parts of CARE itself

    def test_admission(self):
        user = self.create_super_user()
        facility = self.create_facility(user)
        org = self.create_facility_organization(facility)
        patient = self.create_patient()
        self.give("opd")
        visit = self.create_encounter(patient, facility, org, encounter_class="amb")
        visit.encounter_class = "imp"
        with self.assertRaises(PermissionDenied):
            visit.save()
        with self.assertRaises(PermissionDenied):
            self.create_encounter(patient, facility, org, encounter_class="obsenc")
        self.give("beds", serial=2)
        visit.save()
        self.give("opd", serial=3)
        visit.status = "discharged"
        visit.save()  # the one who is already in can still leave
        self.assertEqual(Encounter.objects.get(pk=visit.pk).status, "discharged")

    def test_admission_through_the_screen(self):
        user = self.create_super_user()
        facility = self.create_facility(user)
        org = self.create_facility_organization(facility)
        self.client.force_authenticate(user)
        body = {
            "patient": str(self.create_patient().external_id),
            "facility": str(facility.external_id),
            "organizations": [str(org.external_id)],
            "status": "in_progress",
            "encounter_class": "imp",
            "priority": "routine",
            "period": {},
        }
        address = reverse("encounter-list")
        response = self.client.post(address, body, format="json")
        self.assertEqual(response.status_code, 403, response.content)
        self.assertIn("Beds and admission", json.dumps(response.json()))
        self.give("beds")
        response = self.client.post(address, body, format="json")
        self.assertEqual(response.status_code, 200, response.content)

    def test_pharmacy_and_laboratory(self):
        for model, key in (
            (MedicationDispense, "pharmacy"),
            (Specimen, "lab"),
            (DiagnosticReport, "lab"),
        ):
            with self.assertRaisesMessage(PermissionDenied, PARTS[key].name):
                model().save()

    # What the screens ask

    def test_state_needs_no_sign_in_and_says_little(self):
        self.give("opd")
        response = self.client.get("/api/care_features/state/")
        self.assertEqual(response.json(), {"off": sorted(set(PARTS) - {"opd"})})

    def test_administrators_see_and_ask_but_cannot_switch(self):
        self.give("opd", "reports")
        admin = self.create_super_user()
        facility = self.create_facility(admin)
        path = f"/api/care_features/facility/{facility.external_id}/plan/"
        self.client.force_authenticate(self.create_user())
        self.assertEqual(self.client.get(path).status_code, 403)
        self.client.force_authenticate(admin)
        self.assertEqual(self.client.get(path).json()["package"], "clinic")
        response = self.client.post(path, {"part": "beds"}, format="json")
        parts = {part["key"]: part for part in response.json()["parts"]}
        self.assertTrue(parts["beds"]["asked"])
        self.assertFalse(parts["beds"]["on"])
        self.assertIn("beds", features.off())
        for wrong in ("opd", "nonsense"):
            response = self.client.post(path, {"part": wrong}, format="json")
            self.assertEqual(response.status_code, 400)
        self.give("opd", "beds", serial=2)
        self.assertEqual(Plan.objects.get().asked, [])
