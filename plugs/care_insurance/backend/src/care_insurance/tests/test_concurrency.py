"""Real threads and committed rows: these need TransactionTestCase."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

from django.db import connections, transaction
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from care.emr.locks.billing import AccountLock
from care.emr.models.payment_reconciliation import PaymentReconciliation
from care.utils.tests.base import CareAPITestBase
from care_insurance.models import Claim, ClaimInvoice

from .base import InsuranceFixtures

WORKERS = 4


class _Helpers(InsuranceFixtures):
    pass


for _name in (
    "create_user",
    "create_patient",
    "create_facility",
    "create_facility_organization",
    "create_encounter",
    "create_role_with_permissions",
    "attach_role_facility_organization_user",
    "fake",
):
    setattr(_Helpers, _name, getattr(CareAPITestBase, _name))


class TestConcurrency(_Helpers, TransactionTestCase):
    client_class = APIClient

    def setUp(self):
        super().setUp()
        self.build()

    def race(self, path, bodies):
        barrier = Barrier(len(bodies))

        def call(body):
            try:
                client = APIClient()
                client.force_authenticate(self.user)
                barrier.wait(timeout=20)
                return client.post(self.url(path), body, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(len(bodies)) as pool:
            codes = list(pool.map(call, bodies))
        self.assertTrue(set(codes) <= {200, 400, 423}, codes)
        return codes

    def test_one_invoice_one_claim(self):
        invoice, policy = self.make_invoice(), self.policy()
        body = {
            "policy": policy["id"],
            "items": [{"invoice": str(invoice.external_id), "claimed_amount": "10"}],
        }
        codes = self.race("claim/", [body] * WORKERS)
        self.assertEqual(codes.count(200), 1, codes)
        self.assertEqual(ClaimInvoice.objects.filter(active=True).count(), 1)
        self.assertEqual(Claim.objects.count(), 1)

    def test_parallel_settlements_stay_within_approval(self):
        claim = self.approved(["900"])
        bodies = [self.settlement("600", f"UTR-{n}") for n in range(WORKERS)]
        codes = self.race(f"claim/{claim['id']}/settle/", bodies)
        self.assertEqual(codes.count(200), 1, codes)
        paid = sum(p.amount for p in PaymentReconciliation.objects.all())
        self.assertEqual(paid, Decimal(600))
        self.assertEqual(Claim.objects.get().settled_amount, Decimal(600))

    def test_loser_is_told_to_retry_then_refused(self):
        claim = self.approved(["900"])
        path = f"claim/{claim['id']}/settle/"
        body = self.settlement("600")

        def call(reference):
            try:
                client = APIClient()
                client.force_authenticate(self.user)
                data = {**body, "reference_number": reference}
                return client.post(self.url(path), data, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(1) as pool:
            with transaction.atomic(), AccountLock(self.account):
                self.assertEqual(pool.submit(call, "A").result(timeout=20), 423)
            self.assertEqual(pool.submit(call, "B").result(timeout=20), 200)
            self.assertEqual(pool.submit(call, "C").result(timeout=20), 400)
        self.assertEqual(PaymentReconciliation.objects.count(), 1)
