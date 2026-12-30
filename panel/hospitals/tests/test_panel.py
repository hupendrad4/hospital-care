import json

from care_features.catalogue import PACKAGES, PARTS
from care_features.plan import Code, PlanError, check
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import get_resolver, reverse

from hospitals.models import Hospital


class PanelTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("seller", password="a-good-long-one")
        self.client.force_login(self.user)

    def add(self, package="clinic"):
        answer = self.client.post(
            reverse("new"),
            {"name": "City", "place": "Pune", "package": package},
            follow=True,
        )
        return Hospital.objects.latest("created_at"), Code.read(answer.context["code"])

    def ask(self, code, serial=0, asked=()):
        return self.client.post(
            reverse("plan"),
            json.dumps({"serial": serial, "asked": list(asked)}),
            content_type="application/json",
            headers={"Authorization": f"Bearer {code.token}"},
        )

    def switch(self, hospital, part, on):
        path = reverse("set-part", args=[hospital.pk])
        answer = self.client.post(path, {"part": part, "on": on}, follow=True)
        hospital.refresh_from_db()
        return answer

    def test_only_signed_in_people_get_in(self):
        hospital, _ = self.add()
        self.client.logout()
        for route in get_resolver().url_patterns:
            if route.name in ("login", "plan"):
                continue
            args = [hospital.pk] if "pk" in route.pattern.converters else []
            for method in ("get", "post"):
                answer = getattr(self.client, method)(reverse(route.name, args=args))
                if route.name == "logout":
                    self.assertIn(answer.status_code, (302, 405))
                    continue
                self.assertEqual(answer.status_code, 302, route.name)
                self.assertIn("/login/", answer["Location"])
        self.assertEqual(hospital.changes.count(), 1)

    def test_too_many_wrong_passwords(self):
        self.client.logout()
        data = {"username": "seller", "password": "wrong"}
        for _ in range(10):
            self.assertEqual(self.client.post(reverse("login"), data).status_code, 200)
        data["password"] = "a-good-long-one"
        self.assertEqual(self.client.post(reverse("login"), data).status_code, 429)

    def test_a_hospital_gets_its_own_signed_plan(self):
        hospital, code = self.add("small")
        answer = self.ask(code).json()
        plan = check(code, **answer)
        self.assertEqual(set(plan["parts"]), PACKAGES["small"][1])
        self.assertEqual(plan["serial"], hospital.serial)
        _, other = self.add()
        with self.assertRaises(PlanError):
            check(other, **answer)

    def test_the_code_is_not_kept(self):
        hospital, code = self.add()
        self.assertNotIn(
            code.token, json.dumps(Hospital.objects.values()[0], default=str)
        )
        page = self.client.get(reverse("hospital", args=[hospital.pk]))
        self.assertNotContains(page, code.token)

    def test_wrong_and_old_codes(self):
        hospital, code = self.add()
        self.assertEqual(self.ask(code._replace(token="x")).status_code, 401)
        self.assertEqual(self.client.post(reverse("plan")).status_code, 401)
        self.client.post(reverse("new-code", args=[hospital.pk]))
        self.assertEqual(self.ask(code).status_code, 401)

    def test_switches_history_and_state(self):
        hospital, code = self.add()
        self.assertEqual(hospital.state, "new")
        self.ask(code, hospital.serial)
        hospital.refresh_from_db()
        self.assertEqual(hospital.state, "done")
        first = hospital.serial
        self.switch(hospital, "payroll", 1)
        self.assertIn("shifts", hospital.parts)
        self.assertGreater(hospital.serial, first)
        self.assertEqual(hospital.state, "waiting")
        change = hospital.changes.first()
        self.assertEqual(change.who, "seller")
        self.assertIn("Also on: Staff duty", change.text)
        answer = self.switch(hospital, "shifts", 0)
        self.assertNotIn("payroll", hospital.parts)
        self.assertContains(answer, "Salary went off too")
        count = hospital.changes.count()
        self.switch(hospital, "nonsense", 1)
        self.switch(hospital, "shifts", 0)  # already off
        self.assertEqual(hospital.changes.count(), count)

    def test_package(self):
        hospital, _ = self.add()
        path = reverse("set-package", args=[hospital.pk])
        self.client.post(path, {"package": "big"})
        hospital.refresh_from_db()
        self.assertEqual(hospital.package, "Big hospital")
        self.switch(hospital, "ambulance", 1)
        self.assertEqual(hospital.package, "Own choice")

    def test_a_hospital_can_ask_but_not_take(self):
        hospital, code = self.add()
        for _ in range(2):
            self.ask(code, asked=["beds", "nonsense", "opd"])
        hospital.refresh_from_db()
        self.assertEqual(hospital.asked, ["beds"])
        self.assertNotIn("beds", hospital.parts)
        self.assertEqual(hospital.changes.filter(who="Hospital").count(), 1)
        self.assertContains(self.client.get("/"), "Asks for Beds and admission")
        self.switch(hospital, "beds", 1)
        self.assertEqual(hospital.asked, [])

    def test_pages_name_every_part(self):
        hospital, _ = self.add()
        page = self.client.get(reverse("hospital", args=[hospital.pk]))
        for part in PARTS.values():
            self.assertContains(page, part.name)
        self.assertEqual(self.client.get(reverse("new")).status_code, 200)

    def test_nonsense_from_a_hospital(self):
        _, code = self.add()
        for body in (
            "",
            "[]",
            '{"serial":"x","asked":[]}',
            '{"serial":1,"asked":[[]]}',
        ):
            answer = self.client.post(
                reverse("plan"),
                body,
                content_type="application/json",
                headers={"Authorization": f"Bearer {code.token}"},
            )
            self.assertEqual(answer.status_code, 400, body)
