"""The signed list of parts that travels from the provider's panel to a hospital.

Used by both sides, so it must not import Django. Signing lets the hospital keep the list
and use it without internet, while nobody in the hospital can change it.
"""

import base64
import json
from typing import NamedTuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


class PlanError(ValueError):
    pass


class Code(NamedTuple):
    """What the provider gives a hospital once, as one line of text."""

    address: str
    hospital: str
    token: str
    public_key: str

    def text(self):
        raw = json.dumps(list(self), separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")

    @classmethod
    def read(cls, text):
        try:
            raw = base64.b64decode(
                text.strip() + "=" * (-len(text.strip()) % 4), b"-_", validate=True
            )
            parts = json.loads(raw)
            if not all(isinstance(part, str) and part for part in parts):
                raise ValueError
            code = cls(*parts)
            Ed25519PublicKey.from_public_bytes(base64.b64decode(code.public_key))
        except (ValueError, TypeError) as error:
            msg = "The connection code is not complete. Copy it again from the panel."
            raise PlanError(msg) from error
        return code


def new_key():
    """A private key, as text, and its public key."""
    key = Ed25519PrivateKey.generate()
    return base64.b64encode(key.private_bytes_raw()).decode()


def public_key(private):
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private))
    return base64.b64encode(key.public_key().public_bytes_raw()).decode()


def sign(private, plan):
    body = json.dumps(plan, separators=(",", ":"), sort_keys=True)
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private))
    return {
        "body": body,
        "signature": base64.b64encode(key.sign(body.encode())).decode(),
    }


def check(code, body, signature):
    """The plan inside `body`, once it is sure who wrote it and for whom."""
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(code.public_key))
        key.verify(base64.b64decode(signature), body.encode())
        plan = json.loads(body)
    except (InvalidSignature, ValueError, TypeError, AttributeError) as error:
        msg = "The plan was not signed by the provider"
        raise PlanError(msg) from error
    if plan.get("hospital") != code.hospital:
        msg = "The plan is for another hospital"
        raise PlanError(msg)
    if not isinstance(plan.get("serial"), int) or not isinstance(
        plan.get("parts"), list
    ):
        msg = "The plan is not complete"
        raise PlanError(msg)
    return plan
