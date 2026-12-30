from io import StringIO

from django.core.management import CommandError, call_command
from django.test import override_settings

from care_theatre.models import SurgeryCase, TheatreRoom
from care_theatre.tests.base import TheatreTestBase


class DemoCommandTests(TheatreTestBase):
    def run_demo(self):
        call_command(
            "load_theatre_demo",
            facility=str(self.facility.external_id),
            stdout=StringIO(),
        )

    @override_settings(DEBUG=False)
    def test_refuses_without_debug(self):
        with self.assertRaises(CommandError):
            self.run_demo()
        self.assertEqual(SurgeryCase.objects.count(), 0)

    @override_settings(DEBUG=True)
    def test_is_idempotent(self):
        self.new_encounter()
        self.run_demo()
        counts = (SurgeryCase.objects.count(), TheatreRoom.objects.count())
        self.assertGreater(counts[0], 0)
        self.run_demo()
        self.assertEqual(
            counts, (SurgeryCase.objects.count(), TheatreRoom.objects.count())
        )
