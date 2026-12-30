from unittest.mock import Mock, patch

from django.core.management import CommandError, call_command
from django.test import override_settings

from care_insurance.models import (
    Claim,
    InsuranceEvent,
    PatientPolicy,
    Payer,
    PreAuthorization,
    Settlement,
)

from .base import InsuranceTestBase

MODELS = (Claim, InsuranceEvent, PatientPolicy, Payer, PreAuthorization, Settlement)


class TestDemoCommand(InsuranceTestBase):
    def test_refuses_without_debug(self):
        with self.assertRaises(CommandError):
            call_command("load_insurance_demo")
        self.assertFalse(Payer.objects.exists())

    @patch("care.emr.utils.file_manager.S3FilesManager.put_object", Mock())
    @override_settings(DEBUG=True)
    def test_is_idempotent(self):
        self.create_super_user(username="admin")
        for _ in range(9):
            account = self.make_account(encounter=self.encounter)
            self.make_invoice("1200", account=account)
        # Left with more free invoices than the first facility after one run.
        elsewhere = self.create_facility(user=self.user)
        account = self.make_account(facility=elsewhere)
        for _ in range(3):
            self.make_invoice("1200", account=account)
        call_command("load_insurance_demo")
        first = [model.objects.count() for model in MODELS]
        self.assertTrue(all(first), first)
        call_command("load_insurance_demo")
        self.assertEqual([model.objects.count() for model in MODELS], first)
