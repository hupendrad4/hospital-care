"""Cashfree Payment Links. The only file that knows this payment company.

To use another one, write a class with the same three functions and choose it in
gateway.provider(). Nothing else changes.

https://www.cashfree.com/docs/api-reference/payments/latest/payment-links/create-payment-link.md
"""

import base64
import hashlib
import hmac
import json
import os
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

import requests
from django.conf import settings

TEST = "https://sandbox.cashfree.com/pg"
LIVE = "https://api.cashfree.com/pg"
VERSION = "2026-01-01"
SECONDS = 20


class ProviderError(Exception):
    """Its text goes to the log, so it never holds a key or a phone number."""


@dataclass
class Found:
    """What the company says about one link."""

    status: str  # "open", "paid", "expired" or "cancelled"
    paid: Decimal = Decimal(0)
    # Its number for the payment, and the bank's own, for finding it again.
    payment_id: str = ""
    bank_reference: str = ""


STATUSES = {
    "ACTIVE": "open",
    "PAID": "paid",
    "PARTIALLY_PAID": "paid",
    "EXPIRED": "expired",
    "CANCELLED": "cancelled",
}


def setting(name):
    return os.environ.get(name, "").strip()


class Cashfree:
    name = "cashfree"

    @property
    def is_test(self):
        return setting("CASHFREE_MODE").lower() != "live"

    def ready(self):
        if not (setting("CASHFREE_ID") and setting("CASHFREE_SECRET")):
            return False
        # On a real server, test money would mark real bills as paid.
        return (
            not self.is_test
            or settings.DEBUG
            or setting("CASHFREE_TEST_ON_SERVER").lower() == "true"
        )

    def address(self):
        # Another address only for a stand-in while developing.
        if settings.DEBUG and setting("CASHFREE_URL"):
            return setting("CASHFREE_URL")
        return TEST if self.is_test else LIVE

    def call(self, method, path, body=None):
        try:
            answer = requests.request(
                method,
                f"{self.address()}{path}",
                json=body,
                headers={
                    "x-client-id": setting("CASHFREE_ID"),
                    "x-client-secret": setting("CASHFREE_SECRET"),
                    "x-api-version": VERSION,
                },
                timeout=SECONDS,
                allow_redirects=False,
            )
            data = answer.json()
        except (requests.RequestException, ValueError) as error:
            message = f"No answer: {type(error).__name__}"
            raise ProviderError(message) from error
        if not answer.ok:
            code = data.get("code") if isinstance(data, dict) else ""
            code = re.sub(r"[^\w.-]", "", str(code))[:60]
            message = f"Refused with {answer.status_code} {code}"
            raise ProviderError(message)
        return data

    def create(self, *, link_id, amount, phone, purpose, expires, back, notify):
        """The address where the patient pays."""
        meta = {"return_url": back, "notify_url": notify}
        data = self.call(
            "POST",
            "/links",
            {
                "link_id": link_id,
                "link_amount": float(amount),
                "link_currency": "INR",
                "link_purpose": purpose,
                "customer_details": {"customer_phone": phone},
                "link_partial_payments": False,
                "link_auto_reminders": False,
                "link_notify": {"send_sms": False, "send_email": False},
                "link_expiry_time": expires.isoformat(timespec="seconds"),
                "link_meta": {key: value for key, value in meta.items() if value},
            },
        )
        url = data.get("link_url") if isinstance(data, dict) else None
        if not str(url or "").startswith(("https://", "http://localhost:")):
            raise ProviderError("No address in the answer")
        return url

    def find(self, link_id):
        path = f"/links/{quote(link_id, safe='')}"
        data = self.call("GET", path)
        try:
            status = STATUSES[data["link_status"]]
            paid = Decimal(str(data.get("link_amount_paid") or 0))
            if not paid.is_finite() or data["link_currency"] != "INR":
                raise ProviderError("The answer has no amount in rupees")
        except (KeyError, TypeError, InvalidOperation) as error:
            raise ProviderError("The answer is not understood") from error
        found = Found(status, paid)
        if paid > 0:
            found.payment_id, found.bank_reference = self.numbers(path)
        return found

    def numbers(self, path):
        """Good to have for the hospital, but money is recorded without them too."""
        try:
            orders = [
                str(row["order_id"]) for row in self.call("GET", f"{path}/orders")
            ]
            for order in orders:
                order_path = f"/orders/{quote(order, safe='')}/payments"
                for row in self.call("GET", order_path):
                    if row.get("payment_status") == "SUCCESS":
                        return (
                            str(row.get("cf_payment_id") or order)[:100],
                            str(row.get("bank_reference") or "")[:100],
                        )
        except (ProviderError, KeyError, TypeError, AttributeError):
            pass
        return "", ""

    def cancel(self, link_id):
        self.call("POST", f"/links/{quote(link_id, safe='')}/cancel")

    def link_of(self, request):
        """The link a message is about, or None when it is not from the company."""
        key = setting("CASHFREE_SECRET")
        signature = request.headers.get("x-webhook-signature", "")
        stamp = request.headers.get("x-webhook-timestamp", "")
        if not key:
            return None
        wanted = base64.b64encode(
            hmac.new(
                key.encode(), stamp.encode() + request.body, hashlib.sha256
            ).digest()
        )
        if not hmac.compare_digest(wanted, signature.encode()):
            return None
        try:
            return str(json.loads(request.body)["data"]["link_id"])
        except (ValueError, KeyError, TypeError):
            return ""
