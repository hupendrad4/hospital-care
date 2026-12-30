"""SMS to patients about appointments: booked, cancelled, and a reminder the evening before.

They say where, when and with whom, never why. A failed SMS never stops a booking.
"""

import logging
from datetime import timedelta

from care.emr.models.scheduling.booking import TokenBooking
from care.emr.resources.scheduling.slot.spec import BookingStatusChoices
from care.utils import sms as care_sms
from care.utils.time_util import care_now
from django.apps import apps
from django.conf import settings
from django.db import transaction
from django.utils.timezone import localdate, localtime

from care_opd import sms
from care_opd.models import Message, MessageKind, MessageState
from care_opd.opd import doctor_name

logger = logging.getLogger(__name__)

BOOKED = BookingStatusChoices.booked.value
CANCELLED = BookingStatusChoices.cancelled.value
# Someone standing at the desk needs no SMS about a visit that starts now.
SOON = timedelta(hours=1)
# Later than this, a message that could not be sent would only confuse.
TOO_OLD = timedelta(hours=3)


def wanted(kind):
    if apps.is_installed("care_features"):
        from care_features.features import is_off

        if is_off("opd"):
            return False
    return settings.USE_SMS and sms.ready(kind)


def when(moment):
    return f"{localtime(moment):%d %b %I:%M %p}"


def values(booking):
    resource = booking.token_slot.resource
    return (
        resource.facility.name,
        when(booking.token_slot.start_datetime),
        doctor_name(resource.user) if resource.user else "the hospital",
    )


def queue(booking, kind):
    message, new = Message.objects.get_or_create(booking=booking, kind=kind)
    if new:
        # robust: when the queue is down, `send_waiting` picks the message up later.
        transaction.on_commit(lambda: start(message.pk), robust=True)


def start(pk):
    from care_opd.tasks import send_message

    send_message.delay(pk)


def booking_saved(booking, created):
    if booking.status == BOOKED and created:
        kind = MessageKind.BOOKED
    elif booking.status == CANCELLED and not created:
        kind = MessageKind.CANCELLED
    else:
        return
    if wanted(kind) and booking.token_slot.start_datetime > care_now() + SOON:
        queue(booking, kind)


def send(pk):
    # Only one worker gets it, and a message is never tried twice: the first try may
    # have reached the patient even when the answer was lost.
    if not Message.objects.filter(pk=pk, state=MessageState.WAITING).update(
        state=MessageState.SENDING
    ):
        return
    message = Message.objects.select_related(
        "booking__patient",
        "booking__token_slot__resource__user",
        "booking__token_slot__resource__facility",
    ).get(pk=pk)
    booking = message.booking
    expected = CANCELLED if message.kind == MessageKind.CANCELLED else BOOKED
    if booking.status != expected:
        message.state, message.problem = MessageState.FAILED, "The booking changed"
    else:
        try:
            care_sms.send_text_message(
                content=sms.content(message.kind, *values(booking)),
                recipients=[booking.patient.phone_number],
            )
            message.state = MessageState.SENT
        except Exception as error:
            known = isinstance(error, sms.SmsError)
            message.state = MessageState.FAILED
            message.problem = str(error) if known else type(error).__name__
            logger.warning("SMS %s not sent: %s", pk, message.problem)
    message.save(update_fields=["state", "problem"])


def send_waiting():
    now = care_now()
    waiting = Message.objects.filter(state=MessageState.WAITING)
    waiting.filter(at__lt=now - TOO_OLD).update(
        state=MessageState.FAILED, problem="Waited too long"
    )
    for pk in waiting.filter(at__lt=now - timedelta(minutes=5)).values_list(
        "pk", flat=True
    ):
        start(pk)


def remind():
    """Tomorrow's patients. One who booked today has just had an SMS."""
    if not wanted(MessageKind.REMINDER):
        return
    today = localdate()
    for booking in TokenBooking.objects.filter(
        status=BOOKED,
        token_slot__start_datetime__date=today + timedelta(days=1),
        booked_on__date__lt=today,
    ).iterator():
        queue(booking, MessageKind.REMINDER)
