from io import StringIO

from care.emr.models import ChargeItem
from care.utils.tests.base import CareAPITestBase
from django.core.management import CommandError, call_command
from django.test import override_settings

from care_bloodbank.models import BloodRequest, Donor, Event, Issue, Unit
from care_bloodbank.tests.base import BloodFixtures


class DemoTests(BloodFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def run_demo(self):
        out = StringIO()
        call_command(
            "load_bloodbank_demo", facility=str(self.facility.external_id), stdout=out
        )
        return out.getvalue()

    def counts(self):
        return [
            model.objects.count()
            for model in (Unit, BloodRequest, Donor, Event, Issue, ChargeItem)
        ]

    @override_settings(DEBUG=False)
    def test_only_for_development(self):
        with self.assertRaises(CommandError):
            self.run_demo()
        self.assertEqual(Unit.objects.count(), 0)

    @override_settings(DEBUG=True)
    def test_a_second_run_adds_nothing(self):
        for name in ("Two", "Three", "Four"):
            self.new_visit(name)
        self.assertIn("4 requests", self.run_demo())
        before = self.counts()
        self.assertEqual(before[4:], [2, 2])
        self.assertIn("nothing added", self.run_demo())
        self.assertEqual(self.counts(), before)
        # Every page can show it.
        for path in ("stock/", "units/", "requests/", "issues/", "donors/"):
            self.send(self.tech, "get", path)
        for request in BloodRequest.objects.all():
            self.send(self.tech, "get", f"requests/{request.external_id}/")
            self.send(self.tech, "get", f"visits/{request.encounter.external_id}/")
        for unit in Unit.objects.all():
            self.send(self.tech, "get", f"units/{unit.external_id}/")
        self.assertTrue(Issue.objects.filter(emergency=True).exists())
