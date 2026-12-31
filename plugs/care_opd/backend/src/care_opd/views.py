from contextlib import contextmanager
from decimal import Decimal
from typing import Annotated, Literal

from care.emr.api.viewsets.base import EMRBaseViewSet
from care.emr.models import Patient
from care.emr.models.scheduling import TokenBooking
from care.emr.models.scheduling.schedule import SchedulableResource
from care.emr.models.scheduling.token import Token, TokenSubQueue
from care.emr.resources.scheduling.slot.spec import BookingStatusChoices
from care.facility.models import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.lock import Lock
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from django.db import DatabaseError, transaction
from django.utils.decorators import method_decorator
from django.utils.timezone import localdate
from pydantic import UUID4, BaseModel, ConfigDict, Field, model_validator
from rest_framework.decorators import action
from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.response import Response

from care_opd import fees, opd
from care_opd.models import Call, Screen, new_key

Name = Annotated[str, Field(min_length=1, max_length=60)]


class Spec(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class CallSpec(Spec):
    finish_current: bool = False


class PhoneSpec(Spec):
    phone_number: str = Field(max_length=20)


class WalkInSpec(Spec):
    """By id from the patient's page, or by phone as in CARE's own search."""

    doctor: UUID4
    patient: UUID4 | None = None
    phone_number: str | None = None
    partial_id: str | None = Field(None, min_length=5, max_length=5)
    # The patient pays before joining the queue. Without a fee the token comes at once.
    pay_first: bool = False

    @model_validator(mode="after")
    def one_way(self):
        if not self.patient and not (self.phone_number and self.partial_id):
            raise ValueError("Choose a patient")
        return self


class PaySpec(Spec):
    method: Literal["cash", "upi"]
    # What the screen showed: another amount means that the screen is old.
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=6)
    reference: str = Field("", max_length=60)


class ScreenSpec(Spec):
    name: Name
    doctors: list[UUID4] = Field(default_factory=list, max_length=60)
    show_names: bool = False
    speak: bool = True
    language: Literal["en", "hi", "mr"] = "hi"


class RoomSpec(Spec):
    name: Name


@contextmanager
def one_at_a_time(resource):
    """Holds until the whole request is saved; the lock above ends just before that."""
    with transaction.atomic():
        SchedulableResource.objects.select_for_update(no_key=True).get(pk=resource.pk)
        yield


class OpdViewSet(EMRBaseViewSet):
    """Every request is scoped to, and authorized for, the hospital in its URL."""

    lookup_field = "external_id"

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.facility = get_object_or_404(
            Facility, external_id=kwargs["facility_external_id"]
        )

    def may(self, name, *args):
        return bool(AuthorizationController.call(name, *args))

    def manages(self):
        return self.may(
            "can_manage_opd_screen_in_facility", self.request.user, self.facility
        )

    def takes_fees(self):
        return self.may(
            "can_take_opd_fee_in_facility", self.request.user, self.facility
        )

    def require_fees(self):
        if not self.takes_fees():
            raise PermissionDenied("You do not have permission to do this")

    def fee_data(self, state, amount):
        return {"state": state, "amount": amount}

    def all_doctors(self):
        return (
            SchedulableResource.objects.filter(
                facility=self.facility,
                resource_type=opd.PRACTITIONER,
                user__deleted=False,
                user__is_active=True,
            )
            .select_related("user", "facility")
            .order_by("user__first_name", "user__last_name")
        )

    def doctors(self):
        """Those whose list this person may see."""
        user = self.request.user
        found = list(self.all_doctors())
        if self.may("can_list_every_opd_token", user, self.facility):
            return found
        return [x for x in found if self.may("can_list_token", x, user)]

    def require_write(self, resource):
        user = self.request.user
        if not self.may("can_write_token", resource, user) or not self.may(
            "can_write_booking", resource, user
        ):
            raise PermissionDenied("You do not have permission to do this")

    def require_manage(self):
        if not self.manages():
            raise PermissionDenied("You do not have permission to do this")


class ConfigViewSet(OpdViewSet):
    def list(self, request, *args, **kwargs):
        doctors = self.doctors()
        if not doctors and not self.manages():
            raise PermissionDenied("You do not have permission to do this")
        me = next((x for x in doctors if x.user_id == request.user.pk), None)
        return Response(
            {
                "manage": self.manages(),
                "me": me and me.external_id,
                "hospital": self.facility.name,
                "can_move": any(
                    self.may("can_write_token", x, request.user) for x in doctors[:1]
                ),
                "take_fee": self.takes_fees(),
                "upi": fees.upi_of(self.facility),
                "online": bool(fees.company()),
            }
        )


class TodayViewSet(OpdViewSet):
    def list(self, request, *args, **kwargs):
        doctors = self.doctors()
        rooms = {}
        for room in TokenSubQueue.objects.filter(
            resource__in=doctors, status=opd.ACTIVE
        ).order_by("-created_date"):
            rooms[room.resource_id] = room.name
        ids = {x.pk: x.external_id for x in doctors}
        rows = sorted(opd.todays(doctors), key=opd.order)
        due = fees.fees_of([booking for _, _, booking, _ in rows if booking])
        return Response(
            {
                "day": localdate(),
                "doctors": [
                    {
                        "id": x.external_id,
                        "name": opd.doctor_name(x.user),
                        "room": rooms.get(x.pk),
                    }
                    for x in doctors
                ],
                "patients": [
                    {
                        "doctor": ids[resource_id],
                        "state": state,
                        "token": token and token.external_id,
                        "queue": token and token.queue.external_id,
                        "label": token and opd.label(token),
                        "again": bool(token and token.status == opd.RECALL),
                        "booking": booking and booking.external_id,
                        "time": booking and booking.token_slot.start_datetime,
                        # Booked by the patient on the hospital's own page.
                        "online": bool(booking and booking.booked_by_id is None),
                        "since": token and token.created_date,
                        "fee": booking and self.fee_data(*due[booking.pk]),
                        "name": patient.name if patient else None,
                        "phone": patient.phone_number if patient else None,
                    }
                    for resource_id, token, booking, state in rows
                    for patient in [(token or booking).patient]
                ],
            }
        )


class BookingViewSet(OpdViewSet):
    def booking(self):
        return get_object_or_404(
            TokenBooking,
            external_id=self.kwargs["external_id"],
            token_slot__resource__facility=self.facility,
            token_slot__resource__resource_type=opd.PRACTITIONER,
        )

    def join(self, resource, booking):
        """Into the queue once paid. Someone already there keeps their number."""
        token = opd.live(booking.token)
        if opd.state_of(token, booking) in (opd.EXPECTED, opd.MISSED):
            token = opd.give_token(
                resource, booking.patient, booking, self.request.user
            )
        return {"label": token and opd.label(token), "paid": True}

    def act(self, change, *states):
        booking = self.booking()
        resource = booking.token_slot.resource
        self.require_write(resource)
        with Lock(f"opd:doctor:{resource.pk}"), one_at_a_time(resource):
            booking = TokenBooking.objects.select_for_update(of=("self",)).get(
                pk=booking.pk
            )
            if localdate(booking.token_slot.start_datetime) != localdate():
                raise ValidationError("This appointment is not for today")
            if opd.state_of(opd.live(booking.token), booking) not in states:
                raise opd.Conflict
            return Response(change(resource, booking) or {})

    @action(detail=True, methods=["POST"])
    def arrive(self, request, *args, **kwargs):
        def change(resource, booking):
            token = opd.give_token(resource, booking.patient, booking, request.user)
            return {"label": opd.label(token)}

        # Someone who comes after all, late, keeps the booking and its fee.
        return self.act(change, opd.EXPECTED, opd.MISSED)

    @action(detail=True, methods=["POST"])
    def missed(self, request, *args, **kwargs):
        def change(resource, booking):
            booking.status = BookingStatusChoices.noshow.value
            booking.updated_by = request.user
            booking.save(update_fields=["status", "updated_by", "modified_date"])

        return self.act(change, opd.EXPECTED)

    @action(detail=True, methods=["POST"])
    def pay(self, request, *args, **kwargs):
        self.require_fees()
        data = PaySpec.model_validate(request.data)

        def change(resource, booking):
            fees.take(
                booking,
                method=data.method,
                amount=data.amount,
                reference=data.reference,
                user=request.user,
            )
            bill = booking.charge_item.paid_invoice_id
            # After saving: the payment company is not asked while others wait.
            transaction.on_commit(lambda: fees.stop_links(bill), robust=True)
            return self.join(resource, booking)

        return self.act(change, *opd.EVERY)


# Each step saves by itself: the payment company is asked between them.
@method_decorator(transaction.non_atomic_requests, name="dispatch")
class OnlineFeeViewSet(BookingViewSet):
    """The payment company's own code. It tells us itself when the money has arrived."""

    def ready(self):
        self.require_fees()
        company = fees.company()
        if not company:
            raise ValidationError("Online payment is not set up")
        return company

    @action(detail=True, methods=["POST"])
    def start(self, request, *args, **kwargs):
        company, found = self.ready(), {}

        def change(resource, booking):
            if fees.fee_of(booking)[0] != fees.DUE:
                raise opd.Conflict
            found["bill"] = fees.issue(booking, request.user)

        self.act(change, *opd.EVERY)
        link = company.start(found["bill"], user=request.user)
        return Response(
            {"url": link.url, "amount": link.amount, "is_test": link.is_test}
        )

    @action(detail=True, methods=["POST"])
    def check(self, request, *args, **kwargs):
        company = self.ready()
        booking = self.booking()
        bill = booking.charge_item and booking.charge_item.paid_invoice
        for link in company.links_of(bill) if bill else ():
            try:
                company.settle(link)
            except (company.ProviderError, APIException, DatabaseError):
                # Asked again in a few seconds.
                continue

        def change(resource, booking):
            if not fees.close_if_paid(booking, request.user):
                return {"label": None, "paid": False}
            return self.join(resource, booking)

        return self.act(change, *opd.EVERY)


class TokenViewSet(OpdViewSet):
    def act(self, change):
        token = get_object_or_404(
            Token.objects.select_related("queue__resource"),
            external_id=self.kwargs["external_id"],
            facility=self.facility,
            queue__resource__resource_type=opd.PRACTITIONER,
        )
        resource = token.queue.resource
        self.require_write(resource)
        if token.queue.date != localdate():
            raise ValidationError("This token is not for today")
        with Lock(f"opd:doctor:{resource.pk}"), one_at_a_time(resource):
            token = Token.objects.select_for_update(of=("self",)).get(pk=token.pk)
            change(token, resource)
        return Response({"label": opd.label(token)})

    @action(detail=True, methods=["POST"])
    def call(self, request, *args, **kwargs):
        data = CallSpec.model_validate(request.data)
        return self.act(
            lambda token, doctor: opd.call(
                token, doctor, request.user, data.finish_current
            )
        )

    @action(detail=True, methods=["POST"])
    def call_again(self, request, *args, **kwargs):
        def change(token, _):
            if token.status != opd.IN_PROGRESS:
                raise opd.Conflict
            Call.objects.create(token=token)

        return self.act(change)

    @action(detail=True, methods=["POST"])
    def done(self, request, *args, **kwargs):
        def change(token, _):
            if token.status != opd.IN_PROGRESS:
                raise opd.Conflict
            opd.finish(token, request.user)

        return self.act(change)

    @action(detail=True, methods=["POST"])
    def back(self, request, *args, **kwargs):
        return self.act(lambda token, _: opd.back_to_waiting(token, request.user))

    @action(detail=True, methods=["POST"])
    def left(self, request, *args, **kwargs):
        return self.act(lambda token, _: opd.left(token, request.user))


class WalkInViewSet(OpdViewSet):
    @action(detail=False, methods=["POST"])
    def find(self, request, *args, **kwargs):
        """As much as CARE's own phone search tells: no full id, no address."""
        data = PhoneSpec.model_validate(request.data)
        if not any(
            self.may("can_write_token", x, request.user) for x in self.doctors()
        ):
            raise PermissionDenied("You do not have permission to do this")
        found = Patient.objects.filter(phone_number=data.phone_number).order_by("name")
        return Response(
            [
                {
                    "partial_id": str(x.external_id)[:5],
                    "name": x.name,
                    "gender": x.gender,
                }
                for x in found[:50]
            ]
        )

    def patient(self, data):
        if data.patient:
            patient = get_object_or_404(Patient, external_id=data.patient)
            if not self.may("can_view_patient_obj", self.request.user, patient):
                raise PermissionDenied("You do not have permission to do this")
            return patient
        for patient in Patient.objects.filter(phone_number=data.phone_number):
            if str(patient.external_id)[:5] == data.partial_id:
                return patient
        raise NotFound("Patient not found")

    def create(self, request, *args, **kwargs):
        data = WalkInSpec.model_validate(request.data)
        resource = get_object_or_404(self.all_doctors(), external_id=data.doctor)
        self.require_write(resource)
        if not self.may("can_create_booking", resource, request.user):
            raise PermissionDenied("You do not have permission to do this")
        patient = self.patient(data)
        with Lock(f"opd:doctor:{resource.pk}"), one_at_a_time(resource):
            pay_first = data.pay_first and self.takes_fees()
            for _, token, booking, state in opd.todays([resource]):
                if (token or booking).patient_id != patient.pk:
                    continue
                if state in (opd.EXPECTED, opd.MISSED):
                    # Already booked for today: that is the visit they came for.
                    return self.answer(resource, patient, booking, pay_first)
                if state in (opd.WAITING, opd.INSIDE):
                    raise opd.Conflict(
                        f"{patient.name} already has a token today"
                        + (f": {opd.label(token)}" if token else "")
                    )
            booking = opd.book_now(resource, patient, request.user)
            return self.answer(resource, patient, booking, pay_first)

    def answer(self, resource, patient, booking, pay_first):
        due = fees.fee_of(booking) if booking else (fees.NONE, 0)
        if pay_first and due[0] == fees.DUE:
            # No token yet: the number is given when the fee is paid.
            return Response(
                {
                    "label": None,
                    "fee": True,
                    "booking": booking.external_id,
                    "due": due[1],
                }
            )
        given = opd.give_token(resource, patient, booking, self.request.user)
        # Without a place in the doctor's timetable CARE has no fee to add.
        fee = bool(booking and booking.charge_item_id)
        return Response(
            {"label": opd.label(given), "fee": fee, "paid": due[0] == fees.PAID}
        )


class ScreenViewSet(OpdViewSet):
    def screens(self):
        self.require_manage()
        return Screen.objects.filter(facility=self.facility).order_by("name")

    def one(self):
        return get_object_or_404(self.screens(), external_id=self.kwargs["external_id"])

    def show(self, screen):
        return {
            "id": screen.external_id,
            "name": screen.name,
            "doctors": list(screen.doctors.values_list("external_id", flat=True)),
            "show_names": screen.show_names,
            "speak": screen.speak,
            "language": screen.language,
            "path": f"/api/care_opd/tv/{screen.key}/",
        }

    def save(self, screen):
        data = ScreenSpec.model_validate(self.request.data)
        doctors = list(self.all_doctors().filter(external_id__in=data.doctors))
        if len(doctors) != len(set(data.doctors)):
            raise ValidationError("Doctor not found")
        for field in ("name", "show_names", "speak", "language"):
            setattr(screen, field, getattr(data, field))
        screen.updated_by = self.request.user
        with transaction.atomic():
            screen.save()
            screen.doctors.set(doctors)
        return Response(self.show(screen))

    def list(self, request, *args, **kwargs):
        return Response([self.show(screen) for screen in self.screens()])

    def create(self, request, *args, **kwargs):
        self.require_manage()
        return self.save(Screen(facility=self.facility, created_by=request.user))

    def update(self, request, *args, **kwargs):
        return self.save(self.one())

    def destroy(self, request, *args, **kwargs):
        screen = self.one()
        screen.deleted = True
        screen.updated_by = request.user
        screen.save(update_fields=["deleted", "updated_by", "modified_date"])
        return Response(status=204)

    @action(detail=True, methods=["POST"])
    def new_link(self, request, *args, **kwargs):
        """The old link stops working at once."""
        screen = self.one()
        screen.key = new_key()
        screen.updated_by = request.user
        screen.save(update_fields=["key", "updated_by", "modified_date"])
        return Response(self.show(screen))


class DoctorViewSet(OpdViewSet):
    @action(detail=True, methods=["POST"])
    def room(self, request, *args, **kwargs):
        self.require_manage()
        data = RoomSpec.model_validate(request.data)
        resource = get_object_or_404(
            self.all_doctors(), external_id=kwargs["external_id"]
        )
        room = opd.room_of(resource, create=True)
        room.name = data.name
        room.save(update_fields=["name", "modified_date"])
        return Response({"name": room.name, "at": care_now()})
