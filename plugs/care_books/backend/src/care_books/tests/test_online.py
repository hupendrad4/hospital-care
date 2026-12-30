import base64
import hashlib
import hmac
import json
import os
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from care.emr.models.payment_reconciliation import PaymentReconciliation
from care.security.permissions.payment_reconciliation import (
    PaymentReconciliationPermissions,
)
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from django.test import override_settings
from django.urls import resolve

from care_books import gateway, ledger
from care_books.cashfree import LIVE, TEST, Cashfree
from care_books.models import OnlinePayment
from care_books.tests.base import BooksFixtures, day
from care_insurance.models import Claim, ClaimInvoice, PatientPolicy, Payer
from config.patient_otp_token import PatientToken

KEYS = {
    "CASHFREE_ID": "test-id",
    "CASHFREE_SECRET": "test-key",
    "CASHFREE_MODE": "test",
    "CASHFREE_URL": "",
}


class Company:
    """Answers as Cashfree's documents describe."""

    def __init__(self):
        self.links, self.sent, self.down = {}, [], False

    def __call__(self, method, url, json=None, **kwargs):
        self.sent.append((method, url, json, kwargs))
        if self.down:
            raise gateway.ProviderError("down")
        path = url.split("/pg", 1)[1].strip("/").split("/")
        if method == "POST" and path == ["links"]:
            self.links[json["link_id"]] = {
                "link_id": json["link_id"],
                "link_url": f"https://payments.example/{json['link_id']}",
                "link_status": "ACTIVE",
                "link_amount": json["link_amount"],
                "link_amount_paid": 0,
                "link_currency": "INR",
            }
            return Answer(self.links[json["link_id"]])
        if path[0] == "orders":
            return Answer(
                [
                    {"payment_status": "FAILED", "cf_payment_id": "1"},
                    {
                        "payment_status": "SUCCESS",
                        "cf_payment_id": f"cf-{path[1]}",
                        "bank_reference": "UTR123",
                    },
                ]
            )
        link = self.links.get(path[1])
        if not link:
            return Answer({"code": "link_not_found"}, 404)
        if path[-1] == "orders":
            return Answer([{"order_id": f"o-{path[1]}"}])
        if path[-1] == "cancel":
            if link["link_status"] != "ACTIVE":
                return Answer({"code": "link_post_failed"}, 409)
            link["link_status"] = "CANCELLED"
        return Answer(link)

    def pay(self, amount=None):
        link = list(self.links.values())[-1]
        link["link_status"] = "PAID"
        link["link_amount_paid"] = amount or link["link_amount"]


class Answer:
    def __init__(self, data, status_code=200):
        self.data, self.status_code = data, status_code
        self.ok = status_code < 400  # noqa: PLR2004

    def json(self):
        return self.data


class OnlineTests(BooksFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()
        self.company = Company()
        for change in (
            patch("care_books.cashfree.requests.request", self.company),
            patch.dict(os.environ, KEYS),
            # These views have no transaction of their own, only the test's has one.
            patch("rest_framework.views.set_rollback"),
            patch.object(gateway, "PAUSE", timedelta(0)),
            override_settings(DEBUG=True, CURRENT_DOMAIN="https://hospital.example"),
        ):
            change.enable() if hasattr(change, "enable") else change.start()
            self.addCleanup(
                change.disable if hasattr(change, "disable") else change.stop
            )
        self.patient = self.account.patient
        self.patient.phone_number = "+919812345678"
        self.patient.save()
        self.invoice = self.bill("A/7")
        names = PaymentReconciliationPermissions
        self.cashier = self.member(
            [
                names.can_write_payment_reconciliation.name,
                names.can_read_payment_reconciliation.name,
            ]
        )

    def start(self, code=200, by=None):
        body = {"invoice": str(self.invoice.external_id)}
        return self.send(by or self.cashier, "post", "online/", body, code)

    def check(self, link, code=200):
        return self.send(self.cashier, "post", f"online/{link['id']}/check/", {}, code)

    def payments(self):
        return PaymentReconciliation.objects.filter(account=self.account)

    def test_paid_bill(self):
        link = self.start()
        self.assertEqual((link["status"], link["amount"]), ("open", 1000))
        self.assertTrue(link["is_test"])
        self.assertEqual(self.check(link)["status"], "open")
        self.company.pay()
        self.assertEqual(self.check(link)["status"], "paid")
        self.check(link)
        gateway.watch()
        payment = self.payments().get()
        self.assertEqual(
            (payment.amount, payment.kind, payment.method, payment.target_invoice),
            (1000, "online", "ddpo", self.invoice),
        )
        self.assertEqual(payment.reference_number, "UTR123")
        self.assertIn("TEST", payment.note)
        self.account.refresh_from_db()
        self.assertEqual(self.account.total_balance, 0)
        self.start(code=409)
        found = ledger.balances(ledger.entries(self.facility, day()))
        self.assertEqual((found["gateway"], found["bank"]), (1000, 0))

    def test_what_the_company_is_told(self):
        self.start()
        _, url, body, options = self.company.sent[0]
        self.assertTrue(url.startswith(TEST))
        self.assertEqual(body["customer_details"], {"customer_phone": "9812345678"})
        self.assertEqual(body["link_purpose"], "Bill A/7")
        self.assertFalse(body["link_notify"]["send_sms"])
        self.assertFalse(options["allow_redirects"])
        self.assertNotIn("Private Name", json.dumps(body))
        self.assertEqual(
            body["link_meta"],
            {"notify_url": "https://hospital.example/api/care_books/online/message/"},
        )

    def test_the_same_link_until_the_amount_changes(self):
        first = self.start()
        self.assertEqual(self.start()["id"], first["id"])
        self.receive(400, target_invoice=self.invoice)
        second = self.start()
        self.assertEqual(second["amount"], 600)
        states = [x["link_status"] for x in self.company.links.values()]
        self.assertEqual(states, ["CANCELLED", "ACTIVE"])
        self.assertEqual(self.check(first)["status"], "cancelled")

    def test_paid_at_the_counter_and_online(self):
        link = self.start()
        self.receive(1000, target_invoice=self.invoice)
        self.company.pay()
        self.assertTrue(self.check(link)["is_extra"])
        extra = self.payments().get(kind="online")
        self.assertIsNone(extra.target_invoice)
        self.assertEqual(extra.reconciliation_type, "advance")
        self.assertIn("Give this money back", extra.note)

    def test_a_cancelled_bill_keeps_the_money(self):
        link = self.start()
        self.invoice.status = "cancelled"
        self.invoice.save()
        self.company.pay()
        self.assertTrue(self.check(link)["is_extra"])
        self.start(code=409)

    def test_links_of_bills_paid_otherwise_are_stopped(self):
        self.start()
        self.receive(1000, target_invoice=self.invoice)
        gateway.watch()
        self.assertEqual(OnlinePayment.objects.get().status, "cancelled")
        self.assertEqual(self.payments().count(), 1)

    def test_paid_after_the_link_stopped(self):
        self.start()
        OnlinePayment.objects.update(
            status="expired", expires_at=care_now() - timedelta(hours=5)
        )
        self.company.pay()
        gateway.watch()
        self.assertEqual(OnlinePayment.objects.get().status, "paid")

    def test_no_answer_from_the_company(self):
        self.company.down = True
        self.start(code=503)
        row = OnlinePayment.objects.get()
        self.assertEqual(row.status, "new")
        # Pressed twice: no second link while the first may exist.
        self.start(code=409)
        self.company.down = False
        OnlinePayment.objects.update(
            created_date=care_now() - timedelta(minutes=5),
        )
        self.start()
        OnlinePayment.objects.filter(pk=row.pk).update(
            expires_at=care_now() - timedelta(days=9)
        )
        gateway.watch()
        row.refresh_from_db()
        self.assertEqual(row.status, "failed")

    def test_a_check_without_an_answer_changes_nothing(self):
        link = self.start()
        self.company.down = True
        self.check(link, code=503)
        self.assertEqual(OnlinePayment.objects.get().status, "open")

    def message(self, link_id, key="test-key"):
        body = json.dumps({"type": "PAYMENT_LINK_EVENT", "data": {"link_id": link_id}})
        signature = base64.b64encode(
            hmac.new(key.encode(), b"17" + body.encode(), hashlib.sha256).digest()
        ).decode()
        self.client.force_authenticate(None)
        return self.client.generic(
            "POST",
            "/api/care_books/online/message/",
            body,
            content_type="application/json",
            headers={"x-webhook-signature": signature, "x-webhook-timestamp": "17"},
        ).status_code

    def test_messages_from_the_company(self):
        self.start()
        link_id = OnlinePayment.objects.get().link_id
        self.assertEqual(self.message(link_id, key="wrong"), 403)
        # The message alone is not believed.
        self.assertEqual(self.message(link_id), 200)
        self.assertEqual(self.payments().count(), 0)
        self.company.pay()
        self.company.down = True
        self.assertEqual(self.message(link_id), 503)
        self.company.down = False
        for _ in range(2):
            self.assertEqual(self.message(link_id), 200)
        self.assertEqual(self.payments().count(), 1)
        self.assertEqual(self.message("unknown"), 200)
        with patch.dict(os.environ, {"CASHFREE_SECRET": ""}):
            self.assertEqual(self.message(link_id, key="x"), 403)

    def test_test_money_is_refused_on_a_real_server(self):
        with override_settings(DEBUG=False):
            self.start(code=503)
            with patch.dict(os.environ, {"CASHFREE_TEST_ON_SERVER": "true"}):
                self.start()
            with patch.dict(os.environ, {"CASHFREE_MODE": "live"}):
                self.assertTrue(Cashfree().ready())
                self.assertEqual(Cashfree().address(), LIVE)
                # A test link is not looked up with live keys.
                gateway.watch()
        with patch.dict(os.environ, {"CASHFREE_ID": ""}):
            self.start(code=503)

    def test_who_may(self):
        self.start(code=403, by=self.nobody)
        self.start(code=403, by=self.clerk)
        link = self.start()
        self.assertEqual(
            self.send(self.clerk, "get", "online/")["payments"][0]["bill"], "A/7"
        )
        self.send(self.nobody, "get", "online/", code=403)
        path = f"online/{link['id']}/cancel/"
        self.assertEqual(self.send(self.cashier, "post", path)["status"], "cancelled")

    def test_a_phone_abroad(self):
        self.patient.phone_number = "+14155550100"
        self.patient.save()
        self.start(code=400)

    def test_steps_are_saved_one_by_one(self):
        """Otherwise a lost connection would forget a link that can be paid."""
        for path in ("online/", f"online/{uuid4()}/check/"):
            view = resolve(self.url(path)).func
            self.assertTrue(view._non_atomic_requests)  # noqa: SLF001

    # The patient's own account

    def as_patient(self, method, path, phone="+919812345678", code=200, **data):
        token = PatientToken()
        token["phone_number"] = phone
        self.client.force_authenticate(None)
        response = getattr(self.client, method)(
            f"/api/care_books/my/bills/{path}",
            data,
            headers={"authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def test_a_patient_pays(self):
        bills = self.as_patient("get", "")["bills"]
        self.assertEqual([(b["number"], b["due"]) for b in bills], [("A/7", 1000)])
        path = f"{self.invoice.external_id}/"
        link = self.as_patient("post", f"{path}pay/")
        self.assertTrue(link["url"])
        self.assertEqual(
            self.company.sent[0][2]["link_meta"]["return_url"],
            f"https://hospital.example/patient/bills/{self.invoice.external_id}",
        )
        self.company.pay()
        self.assertEqual(self.as_patient("post", f"{path}check/")["status"], "paid")
        found = self.as_patient("get", path)
        self.assertEqual((found["due"], found["payment"]["status"]), (0, "paid"))
        self.assertIsNone(self.payments().get().created_by)

    def test_bills_of_others_are_hidden(self):
        path = f"{self.invoice.external_id}/"
        other = "+919800000000"
        self.assertEqual(self.as_patient("get", "", phone=other)["bills"], [])
        self.as_patient("get", path, phone=other, code=404)
        self.as_patient("post", f"{path}pay/", phone=other, code=404)
        self.client.force_authenticate(None)
        self.assertIn(
            self.client.get("/api/care_books/my/bills/").status_code, (401, 403)
        )
        self.invoice.status = "draft"
        self.invoice.save()
        self.as_patient("get", path, code=404)

    def test_a_bill_with_the_insurer_is_not_paid_by_the_patient(self):
        path = f"{self.invoice.external_id}/"
        own = {"facility": self.facility, "patient": self.patient}
        payer = Payer.objects.create(facility=self.facility, name="P", payer_type="tpa")
        day = care_now().date()
        policy = PatientPolicy.objects.create(
            **own, payer=payer, member_number="1", valid_from=day, valid_to=day
        )
        claim = Claim.objects.create(
            **own, account=self.account, policy=policy, invoiced_amount=1000
        )
        ClaimInvoice.objects.create(
            claim=claim, invoice=self.invoice, invoice_total=1000, claimed_amount=1000
        )
        for status in ("draft", "submitted", "approved", "partially_settled"):
            claim.status = status
            claim.save()
            self.assertEqual(self.as_patient("get", path)["insurance"], "claimed")
            self.as_patient("post", f"{path}pay/", code=409)
        self.start()
        claim.status = "rejected"
        claim.save()
        self.assertEqual(self.as_patient("get", path)["insurance"], "")
        self.as_patient("post", f"{path}pay/")

    def test_amounts_are_the_bills(self):
        self.invoice.total_gross = Decimal("99.50")
        self.invoice.save()
        self.assertEqual(self.start()["amount"], float(gateway.due(self.invoice)))
