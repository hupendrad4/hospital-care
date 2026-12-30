"""Sends SMS through Fast2SMS, an Indian provider, on its route for registered senders.

India's rules (DLT) allow only wording registered beforehand. So CARE's text is not
sent as it is: it holds a kind and the values for that wording, as in "login|12345".
https://docs.fast2sms.com/reference/dlt-sms
"""

import os
import re

import requests
from care.utils.sms.backend.base import SmsBackendBase

URL = "https://www.fast2sms.com/dev/bulkV2"
# A registered wording takes at most this many letters for each value.
LONGEST_VALUE = 30
SECONDS = 15


class SmsError(Exception):
    """Its text is kept and shown to staff, so it never holds the key or a value."""


def wording(kind):
    """The provider's number for a registered wording, empty when there is none."""
    return os.environ.get(f"SMS_ID_{kind.upper()}", "").strip()


def ready(kind):
    return all(
        (
            os.environ.get("FAST2SMS_KEY", "").strip(),
            os.environ.get("SMS_SENDER", "").strip(),
            wording(kind),
        )
    )


def content(kind, *values):
    """Values are parted by a bar, so one inside a name must not add a value."""
    return "|".join(
        [
            kind,
            *(
                re.sub(r"[|\s]+", " ", str(x)).strip()[:LONGEST_VALUE].strip() or "-"
                for x in values
            ),
        ]
    )


def indian_mobile(number):
    found = re.fullmatch(r"(?:\+?91)?([6-9]\d{9})", re.sub(r"[\s-]", "", number or ""))
    return found and found[1]


class Fast2Sms(SmsBackendBase):
    def send_message(self, message):
        kind, _, values = message.content.partition("|")
        if not ready(kind):
            msg = f"SMS is not set up for: {kind}"
            raise SmsError(msg)
        numbers = [indian_mobile(x) for x in message.recipients]
        if not all(numbers):
            raise SmsError("Not an Indian mobile number")
        try:
            answer = requests.get(
                URL,
                headers={"Authorization": os.environ["FAST2SMS_KEY"].strip()},
                params={
                    "route": "dlt",
                    "sender_id": os.environ["SMS_SENDER"].strip(),
                    "message": wording(kind),
                    "variables_values": values,
                    "numbers": ",".join(numbers),
                },
                timeout=SECONDS,
            )
            data = answer.json()
        except requests.exceptions.JSONDecodeError:
            raise SmsError("The SMS service gave an unreadable answer") from None
        except requests.RequestException:
            # The error itself names the address, with the code and the number in it.
            raise SmsError("Could not reach the SMS service") from None
        if not (answer.ok and isinstance(data, dict) and data.get("return") is True):
            msg = f"The SMS service refused it (answer {answer.status_code})"
            raise SmsError(msg)
        return len(numbers)
