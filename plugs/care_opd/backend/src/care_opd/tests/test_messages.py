import os
from datetime import timedelta
from http import HTTPStatus
from unittest.mock import Mock, patch

import requests
from care.emr.models.scheduling.booking import TokenBooking, TokenSlot
from care.utils.sms import send_text_message
from care.utils.time_util import care_now
from django.test import SimpleTestCase, override_settings
from django.utils.timezone import localtime

from care_opd import messages, sms
from care_opd.models import Message
from care_opd.tests.test_opd import OpdTests as _Base

ON = {
    "FAST2SMS_KEY": "secret-key",
    "SMS_SENDER": "HOSPTL",
    **{
        f"SMS_ID_{x}": f"id-{x.lower()}"
        for x in ("LOGIN", "BOOKED", "CANCELLED", "REMINDER")
    },
}
BACKEND = "care_opd.sms.Fast2Sms"


def answer(data, status=200):
    return Mock(
        ok=status == HTTPStatus.OK, status_code=status, json=Mock(return_value=data)
    )


YES = {"return": True, "request_id": "x", "message": ["ok"]}


@patch.dict(os.environ, ON)
@override_settings(SMS_BACKEND=BACKEND)
class ProviderTests(SimpleTestCase):
    def send(self, content="login|12345", to="+919000000123", **get):
        with patch("care_opd.sms.requests.get", **get) as call:
            result = send_text_message(content, recipients=[to])
        return result, call

    def test_request_follows_the_providers_page(self):
        result, call = self.send(return_value=answer(YES))
        self.assertEqual(result, 1)
        self.assertEqual(call.call_args.args, ("https://www.fast2sms.com/dev/bulkV2",))
        self.assertEqual(
            call.call_args.kwargs["headers"], {"Authorization": "secret-key"}
        )
        self.assertEqual(
            call.call_args.kwargs["params"],
            {
                "route": "dlt",
                "sender_id": "HOSPTL",
                "message": "id-login",
                "variables_values": "12345",
                "numbers": "9000000123",
            },
        )

    def test_refusals_are_errors_and_say_nothing_secret(self):
        for get in (
            {"return_value": answer({"return": False, "message": "bad key"}, 401)},
            {"return_value": answer({"return": False})},
            {"return_value": answer(["odd"])},
            {"side_effect": requests.ConnectTimeout("secret-key 12345 9000000123")},
        ):
            with self.assertRaises(sms.SmsError) as caught:
                self.send(**get)
            for secret in ("secret-key", "12345", "9000000123"):
                self.assertNotIn(secret, str(caught.exception))

    def test_only_indian_mobiles_and_only_registered_wording(self):
        for content, to in (("login|1", "+14155550100"), ("reset|1", "+919000000123")):
            with self.assertRaises(sms.SmsError):
                self.send(content, to, return_value=answer(YES))

    def test_a_bar_in_a_name_adds_no_value(self):
        self.assertEqual(
            sms.content("booked", "A|B  C", "x" * 40, ""), f"booked|A B C|{'x' * 30}|-"
        )


@override_settings(USE_SMS=True, SMS_BACKEND=BACKEND)
class MessageTests(_Base):
    def setUp(self):
        super().setUp()
        env = patch.dict(os.environ, ON)
        env.start()
        self.addCleanup(env.stop)
        provider = patch("care_opd.sms.requests.get", return_value=answer(YES))
        self.provider = provider.start()
        self.addCleanup(provider.stop)

    def new(self, hours=48, status="booked"):
        start = care_now() + timedelta(hours=hours)
        slot = TokenSlot.objects.create(
            resource=self.asha,
            start_datetime=start,
            end_datetime=start + timedelta(minutes=10),
        )
        with self.captureOnCommitCallbacks(execute=True):
            return TokenBooking.objects.create(
                token_slot=slot, patient=self.patient, status=status
            )

    def cancel(self, booking):
        booking.status = "cancelled"
        with self.captureOnCommitCallbacks(execute=True):
            booking.save()

    def states(self):
        return list(Message.objects.order_by("pk").values_list("kind", "state"))

    def test_booking_and_cancelling_tell_the_patient_once(self):
        booking = self.new()
        sent = self.provider.call_args.kwargs["params"]
        self.assertEqual(sent["message"], "id-booked")
        self.assertEqual(
            sent["variables_values"].split("|")[1:],
            [
                f"{localtime(booking.token_slot.start_datetime):%d %b %I:%M %p}",
                "Dr Asha Menon",
            ],
        )
        self.cancel(booking)
        self.cancel(booking)
        self.assertEqual(self.states(), [("booked", "sent"), ("cancelled", "sent")])
        self.assertEqual(self.provider.call_count, 2)

    def test_no_sms_at_the_desk_or_when_switched_off(self):
        self.new(hours=0.5)
        self.new(status="checked_in")
        with override_settings(USE_SMS=False):
            self.new()
        with patch.dict(os.environ, {"SMS_ID_BOOKED": ""}):
            self.new()
        self.assertEqual(self.states(), [])

    def test_a_failure_keeps_the_booking(self):
        self.provider.side_effect = requests.ReadTimeout("x")
        booking = self.new()
        self.assertTrue(TokenBooking.objects.filter(pk=booking.pk).exists())
        self.assertEqual(self.states(), [("booked", "failed")])
        messages.send(Message.objects.get().pk)
        self.assertEqual(self.provider.call_count, 1)

    def test_a_dead_queue_keeps_the_booking_and_sends_later(self):
        with patch("care_opd.tasks.send_message.delay", side_effect=OSError):
            self.new()
        self.assertEqual(self.states(), [("booked", "waiting")])
        messages.send_waiting()
        self.assertEqual(self.states(), [("booked", "waiting")])
        Message.objects.update(at=care_now() - timedelta(minutes=6))
        messages.send_waiting()
        self.assertEqual(self.states(), [("booked", "sent")])

    def test_old_waiting_messages_are_dropped(self):
        with patch("care_opd.tasks.send_message.delay", side_effect=OSError):
            self.new()
        Message.objects.update(at=care_now() - timedelta(hours=4))
        messages.send_waiting()
        self.assertEqual(self.states(), [("booked", "failed")])
        self.provider.assert_not_called()

    def test_reminder_the_evening_before_and_once(self):
        noon = localtime().replace(hour=12, minute=0)
        hours = (noon + timedelta(days=1) - localtime()).total_seconds() / 3600
        with override_settings(USE_SMS=False):
            due, today = self.new(hours), self.new(hours)
            self.new(hours + 24)
            gone = self.new(hours, status="cancelled")
        old = care_now() - timedelta(days=2)
        TokenBooking.objects.exclude(pk=today.pk).update(booked_on=old)
        for _ in range(2):
            with self.captureOnCommitCallbacks(execute=True):
                messages.remind()
        self.assertEqual(
            list(Message.objects.values_list("booking", "kind", "state")),
            [(due.pk, "reminder", "sent")],
        )
        self.assertEqual(gone.status, "cancelled")


# The base class brings its own tests along; they already run in test_opd.
for _name in [x for x in dir(_Base) if x.startswith("test_")]:
    setattr(MessageTests, _name, None)
del _Base
