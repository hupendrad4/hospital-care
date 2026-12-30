from care.utils.tests.base import CareAPITestBase
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils.timezone import localdate

from care_bloodbank.models import Donor, Event, GroupTest, Issue, Setup
from care_bloodbank.permissions import BloodbankPermissions
from care_bloodbank.report import safe_cell, to_csv
from care_bloodbank.tests.base import CLEAN, VISIT, BloodFixtures


class AccessTests(BloodFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def every_address(self):
        """Each address with a body that would work for the right person."""
        issue = self.given_out()
        unit, sample = self.new_unit(), self.new_sample()
        test = GroupTest.objects.first()
        match = issue.crossmatch
        donor = Donor.objects.create(
            facility=self.facility, name="D", phone="9000000001", sex="male"
        )
        request = issue.request.external_id
        one, visit = unit.external_id, self.encounter.external_id
        days = {"start": str(localdate()), "end": str(localdate())}
        why = {"reason": "Because"}
        person = {"name": "Asha", "phone": "9000000001", "sex": "female"}
        return [
            ("get", "config/", {}),
            ("get", "people/", {}),
            ("get", "settings/", {}),
            ("post", "settings/", self.setup_body()),
            ("get", "stock/", {}),
            ("get", "units/", {}),
            ("post", "units/", self.receive_body()),
            ("get", f"units/{one}/", {}),
            ("post", f"units/{one}/tests/", {"results": CLEAN, "from_label": True}),
            ("post", f"units/{one}/correct/", {"group": "A+", **why}),
            ("post", f"units/{one}/confirm/", {"group": "O+"}),
            ("post", f"units/{one}/discard/", why),
            ("post", f"units/{one}/storage/", {"storage": "Shelf 2"}),
            ("get", "requests/", {}),
            ("post", "requests/", self.request_body()),
            ("get", f"requests/{request}/", {}),
            ("post", f"requests/{request}/reserve/", {"unit": str(one)}),
            ("post", f"requests/{request}/unreserve/", {"unit": str(one), **why}),
            ("post", f"requests/{request}/issue/", self.issue_body(unit)),
            ("post", f"requests/{request}/cancel/", why),
            ("get", f"visits/{visit}/", {}),
            (
                "post",
                f"visits/{visit}/samples/",
                {"number": "ZZ", "collected_at": self.now.isoformat()},
            ),
            ("post", f"samples/{sample.external_id}/group/", {"group": "O+"}),
            ("post", f"groups/{test.external_id}/void/", why),
            ("post", f"groups/{test.external_id}/accept/", why),
            (
                "post",
                "matches/",
                {
                    "unit": str(one),
                    "sample": str(sample.external_id),
                    "compatible": True,
                },
            ),
            ("post", f"matches/{match.external_id}/void/", why),
            ("get", "issues/", {}),
            *(
                ("post", f"issues/{issue.external_id}/{step}/", body)
                for step, body in (
                    (
                        "check",
                        {
                            "bag_number": issue.unit.bag_number,
                            "name_confirmed": True,
                            "second_id_confirmed": True,
                            "group_and_expiry_confirmed": True,
                        },
                    ),
                    ("start", {}),
                    ("end", {}),
                    (
                        "reaction",
                        {"kind": "febrile", "action_taken": "x", "stop": True},
                    ),
                    ("return", {}),
                )
            ),
            ("get", "donors/", {}),
            ("post", "donors/", person),
            ("put", f"donors/{donor.external_id}/", person),
            ("get", "report/", days),
            ("get", "report/file/", {**days, "kind": "issues"}),
        ]

    def setup_body(self, **extra):
        return {
            "licence": "",
            "crossmatch_hours": 48,
            "return_minutes": 30,
            "expiring_days": 7,
            "strict_platelets": True,
            "extra_tests": [],
            "low_levels": {},
            "prices": {},
            **extra,
        }

    def test_nobody_without_permission_and_nobody_from_another_hospital(self):
        facility = self.create_facility(user=self.create_user())
        facility.refresh_from_db()
        stranger = self.member(
            [*VISIT, *[p.name for p in BloodbankPermissions]],
            facility.default_internal_organization,
        )
        addresses = self.every_address()
        events = Event.objects.count()
        for user in (self.plain, stranger):
            for method, path, body in addresses:
                with self.subTest(path=path, stranger=user is stranger):
                    self.send(user, method, path, body, 403)
        self.assertEqual(Event.objects.count(), events)
        # Asking through the stranger's own hospital finds nothing either.
        self.client.force_authenticate(stranger)
        for method, path, body in addresses:
            if "-" not in path or path.startswith(("config", "people")):
                continue
            extra = {} if method == "get" else {"format": "json"}
            response = getattr(self.client, method)(
                self.url(path, facility), body, **extra
            )
            self.assertEqual(response.status_code, 404, path)

    def test_what_each_job_may_not_do(self):
        addresses = self.every_address()
        bank_only = (
            "tests/", "confirm/", "discard/", "reserve/", "issue/", "group/",
            "matches/", "return/", "donors/", "report/file/", "void/", "accept/",
        )  # fmt: skip
        for method, path, body in addresses:
            if path.endswith(bank_only):
                for user in (self.nurse, self.doctor, self.boss):
                    self.send(user, method, path, body, 403)
            if path.endswith(("check/", "start/", "end/", "reaction/")):
                # Working in the bank does not let anyone give blood.
                self.send(self.tech, method, path, body, 403)
        self.send(self.nurse, "post", "settings/", self.setup_body(), 403)
        self.send(self.tech, "post", "settings/", self.setup_body(), 403)
        self.send(self.tech, "post", "requests/", self.request_body(), 403)

    def test_a_nurse_needs_access_to_that_patient(self):
        other_ward = self.create_facility_organization(facility=self.facility)
        hidden = self.new_visit("Hidden Patient", other_ward)
        ward = self.create_facility_organization(facility=self.facility)
        nurse = self.member([*VISIT, "can_request_bloodbank_blood"], ward)
        self.send(nurse, "get", f"visits/{hidden.external_id}/", code=403)
        self.ask(hidden, nurse, 403)
        self.send(self.tech, "get", f"visits/{hidden.external_id}/")

    def test_people_who_only_see_the_stock_see_no_names_and_no_results(self):
        issue = self.given_out()
        unit = self.new_unit()
        self.screen(unit, hiv="reactive")
        for path in (
            f"units/{unit.external_id}/",
            f"units/{issue.unit.external_id}/",
            "units/",
            "stock/",
        ):
            text = str(self.send(self.nurse, "get", path)).lower()
            for secret in ("reactive", "hiv", "test patient", "donor", "events"):
                self.assertNotIn(secret, text)
        page = self.send(self.nurse, "get", f"units/{unit.external_id}/")
        self.assertFalse(page["usable"])
        self.send(self.nurse, "get", "units/", {"status": "reactive"}, 403)

    def test_the_bank_is_told_which_bags_to_take_out(self):
        self.new_unit()
        unit = self.new_unit()
        self.screen(unit, hiv="reactive")
        self.assertEqual(self.send(self.tech, "get", "stock/")["reactive"], 1)
        rows = self.send(self.tech, "get", "units/", {"status": "reactive"})["results"]
        self.assertEqual([row["bag_number"] for row in rows], [unit.bag_number])
        self.assertTrue(rows[0]["reactive"])
        self.post(
            self.tech, f"units/{unit.external_id}/discard/", {"reason": "Reactive"}
        )
        self.assertEqual(self.send(self.tech, "get", "stock/")["reactive"], 0)

    def test_more_patients_do_not_need_more_queries(self):
        def queries(path):
            with CaptureQueriesContext(connection) as seen:
                self.send(self.tech, "get", path)
            return len(seen)

        paths = ("issues/", "requests/", "units/", "stock/")
        self.given_out()
        self.ask()
        for path in paths:
            queries(path)
        before = [queries(path) for path in paths]
        for name in ("Two", "Three"):
            self.encounter = self.new_visit(name)
            self.given_out()
            self.ask()
        self.assertEqual([queries(path) for path in paths], before)

    def test_a_donors_name_is_only_for_those_who_run_the_bank(self):
        Setup.objects.create(facility=self.facility, licence="MH/1")
        donor = Donor.objects.create(
            facility=self.facility, name="Asha", phone="9000000001", sex="female"
        )
        (unit,) = self.receive(source="own", donor=str(donor.external_id))
        path = f"units/{unit.external_id}/"
        only_confirms = self.member(["can_confirm_bloodbank_checks"])
        self.assertIn("Asha", str(self.send(self.tech, "get", path)))
        self.assertNotIn("Asha", str(self.send(only_confirms, "get", path)))

    def test_the_queue_of_a_nurse_is_their_own(self):
        self.ask()
        self.assertEqual(len(self.send(self.nurse, "get", "requests/")["waiting"]), 1)
        self.assertEqual(self.send(self.nurse2, "get", "requests/")["waiting"], [])
        self.assertEqual(len(self.send(self.tech, "get", "requests/")["waiting"]), 1)

    def test_settings_cannot_go_below_the_sources(self):
        for bad in (
            {"crossmatch_hours": 73},
            {"crossmatch_hours": 0},
            {"return_minutes": 31},
            {"low_levels": {"red_cells": {"Z": 1}}},
            {"low_levels": {"other": {"O-": 1}}},
            {"extra_tests": ["NAT", "nat"]},
        ):
            self.send(self.boss, "post", "settings/", self.setup_body(**bad), 400)
        self.send(
            self.boss,
            "post",
            "settings/",
            self.setup_body(extra_tests=["HIV"], low_levels={"plasma": {"AB+": 2}}),
        )
        tests = self.send(self.tech, "get", "config/")["tests"]
        self.assertEqual(tests["hiv"], "HIV 1 and 2")
        self.assertEqual(tests["x-hiv"], "HIV")
        self.assertEqual(Event.objects.get(action="settings").who, self.boss)

    def test_prices_come_from_this_hospital(self):
        mine = str(self.price("plasma").external_id)
        saved = self.send(self.boss, "get", "settings/")
        self.assertEqual(saved["prices"], {"plasma": mine})
        self.send(self.boss, "post", "settings/", self.setup_body(prices={}))
        self.assertEqual(self.send(self.boss, "get", "settings/")["prices"], {})
        facility = self.create_facility(user=self.create_user())
        here, self.facility = self.facility, facility
        theirs = str(self.price("plasma").external_id)
        self.facility = here
        body = self.setup_body(prices={"plasma": theirs})
        self.send(self.boss, "post", "settings/", body, 404)


class ReportTests(BloodFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def days(self, **extra):
        return {"start": str(localdate()), "end": str(localdate()), **extra}

    def test_the_numbers(self):
        issue = self.started()
        self.at_bed(issue, "end", self.nurse)
        unit = self.new_unit("A+", "plasma")
        self.post(
            self.tech, f"units/{unit.external_id}/discard/", {"reason": "Leaking"}
        )
        result = self.send(self.boss, "get", "report/", self.days())
        rows = {row["component"]: row for row in result["components"]}
        self.assertEqual(rows["red_cells"]["issued"], 1)
        self.assertEqual(rows["red_cells"]["transfused"], 1)
        self.assertEqual(rows["plasma"]["discarded"], 1)
        self.assertEqual(result["discards"], [{"reason": "Leaking", "count": 1}])
        self.send(self.boss, "get", "report/", {"start": "2026-01-01"}, 400)
        self.send(
            self.boss,
            "get",
            "report/",
            {"start": "2024-01-01", "end": "2026-01-01"},
            400,
        )

    def test_the_files(self):
        patient = self.encounter.patient
        patient.name = "=HYPERLINK(1)"
        patient.save()
        self.given_out()
        for kind in ("issues", "bags"):
            answer = self.send(self.tech, "get", "report/file/", self.days(kind=kind))
            self.assertEqual(len(answer["text"].strip().splitlines()), 2)
        text = self.send(self.tech, "get", "report/file/", self.days(kind="issues"))
        self.assertIn("'=HYPERLINK", text["text"])
        self.assertNotIn(",=HYPERLINK", text["text"])
        self.assertEqual(Issue.objects.count(), 1)

    def test_a_spreadsheet_never_runs_a_cell(self):
        for bad in ("=1", "+1", "-1", "@a", " =1", "\t=1", "\r\n=1"):
            self.assertTrue(safe_cell(bad).startswith("'"), bad)
        self.assertEqual(safe_cell("O+"), "O+")
        self.assertEqual(safe_cell(None), "")
        self.assertEqual(to_csv([["a,b", 'c"d']]), '"a,b","c""d"\r\n')
