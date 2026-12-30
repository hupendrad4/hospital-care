from unittest.mock import patch

from model_bakery import baker

from care.emr.resources.account.sync_items import rebalance_account_task
from care.utils.lock import ObjectLocked
from care.utils.tests.base import CareAPITestBase


class TestAccountBillableTotal(CareAPITestBase):
    """The account's unbilled total follows its charge items."""

    def setUp(self):
        self.user = self.create_super_user()
        self.facility = self.create_facility(user=self.user)
        self.patient = self.create_patient()
        self.account = baker.make(
            "emr.Account",
            facility=self.facility,
            patient=self.patient,
            status="active",
            billing_status="open",
        )

    def make_charge(self, price=550):
        with self.captureOnCommitCallbacks(execute=True):
            return baker.make(
                "emr.ChargeItem",
                facility=self.facility,
                patient=self.patient,
                account=self.account,
                status="billable",
                total_price=price,
            )

    def assert_billable(self, amount):
        self.account.refresh_from_db()
        self.assertEqual(self.account.total_billable_charge_items, amount)

    def test_total_follows_added_and_cancelled_charges(self):
        charge = self.make_charge()
        self.assert_billable(550)
        self.make_charge(100)
        self.assert_billable(650)
        with self.captureOnCommitCallbacks(execute=True):
            charge.status = "aborted"
            charge.save()
        self.assert_billable(100)

    def test_locked_account_is_retried_in_the_background(self):
        with (
            patch(
                "care.emr.signals.charge_item.rebalance_account_task",
                side_effect=ObjectLocked,
            ) as task,
        ):
            self.make_charge()
        task.apply_async.assert_called_once()
        self.assertEqual(task.apply_async.call_args.args, ((self.account.id,),))
        rebalance_account_task(self.account.id)
        self.assert_billable(550)
