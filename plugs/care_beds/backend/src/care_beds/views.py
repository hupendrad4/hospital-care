from collections import defaultdict
from datetime import timedelta

from care.emr.api.viewsets.base import EMRBaseViewSet
from care.emr.api.viewsets.location import FacilityLocationEncounterViewSet
from care.emr.models import (
    ChargeItemDefinition,
    Encounter,
    FacilityLocation,
    FacilityLocationEncounter,
    FacilityOrganization,
    Patient,
)
from care.facility.models import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from django.db import IntegrityError, transaction
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from care_beds import setup, specs
from care_beds.beds import (
    ACTIVE,
    BOOKED,
    CLEANING,
    CODE,
    FREE,
    MANUAL,
    OUT_OF_USE,
    CategoryFinder,
    Conflict,
    beds_of,
    check_can_take,
    is_for,
    lock_bed,
    overlapping,
    state_of,
)
from care_beds.models import (
    BedBooking,
    BedCategory,
    BedDay,
    BedStatusChange,
    LocationCategory,
)

IN_HOSPITAL = ("in_progress", "on_hold")
BED_CLASSES = ("imp", "obsenc", "emer")
PAST_TOLERANCE = timedelta(minutes=10)


def allowed(name, user, *args):
    return AuthorizationController.call(name, user, *args)


class BedsViewSet(EMRBaseViewSet):
    """Every request is scoped to, and authorized for, the facility in its URL."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.facility = get_object_or_404(
            Facility, external_id=kwargs["facility_external_id"]
        )
        self.require("can_view_bed_board_in_facility")

    def require(self, name, obj=None):
        if not allowed(name, self.request.user, obj or self.facility):
            raise PermissionDenied("You do not have permission to do this")

    def visible_beds(self):
        return allowed(
            "get_accessible_facility_locations",
            beds_of(self.facility),
            self.request.user,
            self.facility,
        )

    def visible_encounters(self):
        return allowed(
            "get_filtered_encounters",
            Encounter.objects.all(),
            self.request.user,
            self.facility,
        )

    def open_bed(self, external_id):
        """The bed, locked until this request is saved."""
        bed = get_object_or_404(self.visible_beds(), external_id=external_id)
        return lock_bed(bed.pk)


class ConfigViewSet(BedsViewSet):
    PERMISSIONS = {
        "book": "can_book_bed_in_facility",
        "set_status": "can_set_bed_status_in_facility",
        "manage": "can_manage_bed_category_in_facility",
        "admit": "can_create_encounter_obj",
    }

    def list(self, request, *args, **kwargs):
        return Response(
            {
                "permissions": {
                    key: bool(allowed(name, request.user, self.facility))
                    for key, name in self.PERMISSIONS.items()
                }
            }
        )


class BoardViewSet(BedsViewSet):
    def period(self):
        params, now = self.request.query_params, care_now()
        period = specs.PeriodSpec.model_validate(
            {
                "start": params.get("start", now),
                "end": params.get("end", now + timedelta(days=1)),
            }
        )
        return period.start, period.end

    def patient(self):
        """The patient a bed is being chosen for, who may use their own booking.

        A returning patient has no open visit, so the person admitting them often
        cannot open their record yet. All this tells them is which booking is theirs,
        and the sex on their record, so a wrong ward can be pointed out.
        """
        if not (external_id := self.request.query_params.get("patient")):
            return None
        return get_object_or_404(Patient, external_id=external_id)

    def list(self, request, *args, **kwargs):
        """Every bed, what it costs, and whether it is free for the whole period."""
        start, end = self.period()
        patient = self.patient()
        now = care_now()
        is_now = start <= now + PAST_TOLERANCE
        beds = list(
            self.visible_beds().select_related("parent").order_by("sort_index", "name")
        )
        pks = [bed.pk for bed in beds]
        taken = {
            row.location_id: row
            for row in FacilityLocationEncounter.objects.filter(
                location__in=pks, status=ACTIVE
            ).select_related("encounter__patient")
        }
        # Only those cleared to see a patient's visit are shown the name.
        named = set(
            self.visible_encounters()
            .filter(pk__in=[row.encounter_id for row in taken.values()])
            .values_list("pk", flat=True)
        )
        bookings = defaultdict(list)
        for row in (
            BedBooking.objects.filter(bed__in=pks, status=BOOKED, end__gt=now)
            .select_related("bed")
            .order_by("start")
        ):
            bookings[row.bed_id].append(row)
        reasons = {}
        for row in BedStatusChange.objects.filter(bed__in=pks).order_by("pk"):
            reasons[row.bed_id] = row.reason
        category_of = CategoryFinder(self.facility.pk)
        can_book = allowed("can_book_bed_in_facility", request.user, self.facility)

        def describe(bed):
            stay = taken.get(bed.pk)
            manual = MANUAL.get(bed.operational_status)
            held = [b for b in bookings[bed.pk] if b.start < end and b.end > start]
            own = bool(patient and held and all(is_for(b, patient) for b in held))
            state = state_of(
                bed,
                has_patient=bool(stay),
                is_held=bool(held) and not own,
                is_now=is_now,
            )
            category = category_of(bed)
            occupant = None
            if stay:
                occupant = {"since": stay.start_datetime}
                if stay.encounter_id in named:
                    occupant |= specs.encounter_json(stay.encounter)
            return {
                "id": str(bed.external_id),
                "name": bed.name,
                "ward": {"id": str(bed.parent.external_id), "name": bed.parent.name}
                if bed.parent
                else None,
                "category": str(category.external_id) if category else None,
                "state": state,
                "booked_for_patient": own and state == FREE,
                "occupant": occupant,
                "reason": reasons.get(bed.pk, "") if manual else "",
                "bookings": [
                    specs.booking_json(b)
                    if can_book
                    else {"id": str(b.external_id), "start": b.start, "end": b.end}
                    for b in bookings[bed.pk]
                ],
            }

        return Response(
            {
                "start": start,
                "end": end,
                "is_now": is_now,
                "patient_gender": patient.gender if patient else None,
                "categories": [
                    specs.category_json(c)
                    for c in BedCategory.objects.filter(facility=self.facility)
                    .select_related("charge_definition")
                    .order_by("sort_index", "name")
                ],
                "beds": [describe(bed) for bed in beds],
            }
        )


class PatientViewSet(BedsViewSet):
    def list(self, request, *args, **kwargs):
        """Patients now in the hospital who may be given, or moved to, a bed."""
        encounters = (
            self.visible_encounters()
            .filter(status__in=IN_HOSPITAL, encounter_class__in=BED_CLASSES)
            .select_related("patient", "current_location")
            .order_by("-id")
        )
        # The front desk places new patients but does not move settled ones.
        placed = FacilityLocationEncounter.objects.filter(
            status=ACTIVE, location__form="bd"
        ).values("encounter_id")
        if not allowed(
            "can_move_between_beds_in_facility", request.user, self.facility
        ):
            encounters = encounters.exclude(pk__in=placed)
        if text := request.query_params.get("search", "").strip():
            encounters = encounters.filter(patient__name__icontains=text)
        if request.query_params.get("without_bed") == "true":
            encounters = encounters.exclude(pk__in=placed)
        return Response({"results": [specs.encounter_json(e) for e in encounters[:50]]})


class StayViewSet(BedsViewSet):
    def retrieve(self, request, *args, **kwargs):
        """The beds a patient has had in one visit, and what was charged."""
        encounter = get_object_or_404(
            self.visible_encounters(), external_id=kwargs["external_id"]
        )
        category_of = CategoryFinder(self.facility.pk)
        rows = (
            FacilityLocationEncounter.objects.filter(
                encounter=encounter,
                location__form="bd",
                status__in=(ACTIVE, "completed"),
            )
            .select_related("location__parent")
            .order_by("-start_datetime")
        )
        see_money = allowed(
            "can_read_charge_item_in_facility", request.user, self.facility
        )
        days = (
            BedDay.objects.filter(encounter=encounter)
            .select_related("bed", "category", "charge_item")
            .order_by("-date")
        )

        def stay(row):
            category = category_of(row.location)
            return {
                "bed": row.location.name,
                "ward": row.location.parent.name if row.location.parent else None,
                "start": row.start_datetime,
                "end": row.end_datetime,
                "active": row.status == ACTIVE,
                "category": specs.category_json(category) if category else None,
            }

        return Response(
            {
                "stays": [stay(row) for row in rows],
                "days": [
                    {
                        "date": day.date,
                        "bed": day.bed.name,
                        "category": day.category.name,
                        "amount": str(day.charge_item.total_price),
                        "status": day.charge_item.status,
                    }
                    for day in days
                ]
                if see_money
                else None,
            }
        )


class BedViewSet(BedsViewSet):
    @action(detail=True, methods=["POST"])
    def book(self, request, *args, **kwargs):
        self.require("can_book_bed_in_facility")
        data = specs.BookingSpec.model_validate(request.data)
        now = care_now()
        if data.end <= now or data.start < now - timedelta(days=1):
            raise ValidationError("Choose dates from today onwards")
        patient = None
        if data.patient:
            patient = get_object_or_404(Patient, external_id=data.patient)
            if not allowed("can_view_patient_obj", request.user, patient):
                raise PermissionDenied("You do not have access to this patient")
        with transaction.atomic():
            bed = self.open_bed(kwargs["external_id"])
            if FacilityLocationEncounter.objects.filter(
                location=bed, status=ACTIVE
            ).exists():
                raise Conflict("Another patient is already in this bed")
            if MANUAL.get(bed.operational_status) == OUT_OF_USE:
                raise Conflict("This bed is out of use")
            if (
                BedBooking.objects.filter(bed=bed, status=BOOKED)
                .filter(overlapping(data.start, data.end))
                .exists()
            ):
                raise Conflict("This bed is already booked for those dates")
            try:
                with transaction.atomic():
                    booking = BedBooking.objects.create(
                        facility=self.facility,
                        bed=bed,
                        patient=patient,
                        patient_name=patient.name if patient else data.patient_name,
                        phone_number=patient.phone_number
                        if patient
                        else data.phone_number,
                        start=data.start,
                        end=data.end,
                        note=data.note,
                        created_by=request.user,
                        updated_by=request.user,
                    )
            except IntegrityError as exc:
                raise Conflict("This bed is already booked for those dates") from exc
        return Response(specs.booking_json(booking))

    @action(detail=True, methods=["POST"])
    def assign(self, request, *args, **kwargs):
        """Put an admitted patient in this bed now, moving them if they have one."""
        data = specs.AssignSpec.model_validate(request.data)
        with transaction.atomic():
            encounter = get_object_or_404(
                self.visible_encounters().select_for_update(of=("self",)),
                external_id=data.encounter,
            )
            if not allowed(
                "can_assign_location_to_encounter_obj", request.user, encounter
            ):
                raise PermissionDenied("You do not have permission to do this")
            if encounter.status not in IN_HOSPITAL:
                raise Conflict("This patient is not in the hospital now")
            bed = self.open_bed(kwargs["external_id"])
            booking = None
            if data.booking:
                booking = get_object_or_404(
                    BedBooking, external_id=data.booking, bed=bed, status=BOOKED
                )
            check_can_take(bed, encounter, booking=booking)
            now = care_now()
            previous = FacilityLocationEncounter.objects.filter(
                encounter=encounter, status=ACTIVE
            ).first()
            if previous:
                old = previous.location
                previous.status = "completed"
                previous.end_datetime = now
                previous.updated_by = request.user
                previous.save()
                self.refresh(old)
                if old.form == "bd":
                    set_status(old, CLEANING, request.user, "Patient moved")
            stay = FacilityLocationEncounter(
                location=bed,
                encounter=encounter,
                status=ACTIVE,
                start_datetime=now,
                created_by=request.user,
                updated_by=request.user,
            )
            stay._for_booking = booking  # noqa: SLF001
            stay.save()
            self.refresh(bed)
        return Response({"bed": bed.name, "encounter": str(encounter.external_id)})

    def refresh(self, bed):
        """CARE's one place that decides a bed's occupied status."""
        view = FacilityLocationEncounterViewSet()
        view.request = self.request
        view.reset_encounter_location_association(bed)

    @action(detail=True, methods=["POST"])
    def status(self, request, *args, **kwargs):
        self.require("can_set_bed_status_in_facility")
        data = specs.StatusSpec.model_validate(request.data)
        with transaction.atomic():
            bed = self.open_bed(kwargs["external_id"])
            if FacilityLocationEncounter.objects.filter(
                location=bed, status=ACTIVE
            ).exists():
                raise Conflict("There is a patient in this bed")
            if (
                data.status == specs.BedStatus.out_of_use
                and BedBooking.objects.filter(
                    bed=bed, status=BOOKED, end__gt=care_now()
                ).exists()
            ):
                raise Conflict("Cancel this bed's bookings first")
            set_status(bed, data.status.value, request.user, data.reason)
        return Response({"status": data.status.value})


def set_status(bed, status, user, reason=""):
    bed.operational_status = CODE[status]
    bed.updated_by = user
    bed.save(update_fields=["operational_status", "updated_by", "modified_date"])
    BedStatusChange.objects.create(
        bed=bed, status=status, reason=reason, created_by=user, updated_by=user
    )


class BookingViewSet(BedsViewSet):
    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        self.require("can_book_bed_in_facility")
        data = specs.CancelSpec.model_validate(request.data)
        with transaction.atomic():
            booking = get_object_or_404(
                BedBooking.objects.select_for_update(of=("self",)).select_related(
                    "bed"
                ),
                external_id=kwargs["external_id"],
                facility=self.facility,
            )
            if booking.status != BOOKED:
                raise Conflict("This booking is already closed")
            booking.status = "cancelled"
            booking.cancel_reason = data.reason
            booking.updated_by = request.user
            booking.save()
        return Response(specs.booking_json(booking))


class CategoryViewSet(BedsViewSet):
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.require("can_manage_bed_category_in_facility")

    def list(self, request, *args, **kwargs):
        """Everything the set-up screen needs."""
        links = {
            link.location_id: str(link.category.external_id)
            for link in LocationCategory.objects.filter(
                location__facility=self.facility
            ).select_related("category")
        }
        beds = list(beds_of(self.facility).select_related("parent").order_by("name"))
        wards = {bed.parent_id: bed.parent for bed in beds if bed.parent}
        places = FacilityLocation.objects.filter(
            facility=self.facility, mode="kind", status="active"
        )
        # A new ward has no beds yet, and is where the first ones are added.
        wards |= {ward.pk: ward for ward in places.filter(form=setup.WARD)}

        def row(location):
            return {
                "id": str(location.external_id),
                "name": location.name,
                "category": links.get(location.pk),
            }

        def names(rows, field="name"):
            return [
                {"id": str(row.external_id), "name": getattr(row, field)}
                for row in rows.order_by(field)
            ]

        return Response(
            {
                "permissions": {
                    "price": self.may_price(),
                    "places": allowed(
                        "can_create_facility_location_obj",
                        request.user,
                        None,
                        self.facility,
                    ),
                },
                "places": names(places.filter(form__in=setup.PLACES)),
                "departments": names(
                    FacilityOrganization.objects.filter(facility=self.facility).exclude(
                        org_type="root"
                    )
                ),
                "categories": [
                    specs.category_json(c)
                    for c in BedCategory.objects.filter(facility=self.facility)
                    .select_related("charge_definition")
                    .order_by("sort_index", "name")
                ],
                "wards": [
                    {**row(w), "beds": [row(b) for b in beds if b.parent_id == w.pk]}
                    for w in sorted(wards.values(), key=lambda w: w.name)
                ],
                "prices": [
                    {
                        "id": str(d.external_id),
                        "title": d.title,
                        "price": specs.base_price(d),
                    }
                    for d in ChargeItemDefinition.objects.filter(
                        facility=self.facility, status="active"
                    ).order_by("title")
                ],
            }
        )

    def may_price(self):
        return allowed(
            "can_write_facility_charge_item_definition",
            self.request.user,
            self.facility,
        )

    def save(self, category, data):
        had_price = category.charge_definition_id is not None
        definition = None
        if data.charge_definition:
            definition = get_object_or_404(
                ChargeItemDefinition,
                external_id=data.charge_definition,
                facility=self.facility,
                status="active",
            )
        for field in ("name", "description", "amenities", "sort_index"):
            setattr(category, field, getattr(data, field))
        category.color = data.color.value
        category.charge_definition = definition
        category.updated_by = self.request.user
        try:
            with transaction.atomic():
                if data.price is not None:
                    if not self.may_price():
                        raise PermissionDenied("You may not change prices")
                    setup.set_day_price(category, data.price, self.request.user)
                if category.pk and not had_price:
                    # Its first price. The days before it are not billed afterwards.
                    category.charge_from = care_now()
                category.save()
        except IntegrityError as exc:
            raise Conflict("There is already a category with this name") from exc
        return Response(specs.category_json(category))

    def create(self, request, *args, **kwargs):
        return self.save(
            BedCategory(facility=self.facility, created_by=request.user),
            specs.CategorySpec.model_validate(request.data),
        )

    def update(self, request, *args, **kwargs):
        category = get_object_or_404(
            BedCategory, external_id=kwargs["external_id"], facility=self.facility
        )
        return self.save(category, specs.CategorySpec.model_validate(request.data))

    @action(detail=False, methods=["POST"])
    def place(self, request, *args, **kwargs):
        """Set the category of a ward or one bed; none means use the ward's."""
        data = specs.LocationCategorySpec.model_validate(request.data)
        location = get_object_or_404(
            FacilityLocation, external_id=data.location, facility=self.facility
        )
        if not data.category:
            LocationCategory.objects.filter(location=location).delete()
            return Response({"category": None})
        category = get_object_or_404(
            BedCategory, external_id=data.category, facility=self.facility
        )
        LocationCategory.objects.update_or_create(
            location=location,
            defaults={"category": category, "updated_by": request.user},
        )
        return Response({"category": str(category.external_id)})

    def place_to_change(self, external_id):
        """A ward or a bed. Other rooms are changed in the settings for places."""
        location = get_object_or_404(
            FacilityLocation, external_id=external_id, facility=self.facility
        )
        if (
            location.form not in ("bd", setup.WARD)
            and not beds_of(self.facility).filter(parent=location).exists()
        ):
            raise ValidationError("Choose a ward or a bed")
        return location

    @action(detail=False, methods=["POST"], url_path="add-beds")
    def add_beds(self, request, *args, **kwargs):
        data = specs.AddBedsSpec.model_validate(request.data)
        category = None
        if data.category:
            category = get_object_or_404(
                BedCategory, external_id=data.category, facility=self.facility
            )
        with transaction.atomic():
            ward, names = setup.add_beds(request, self.facility, data, category)
        return Response({"ward": str(ward.external_id), "beds": names})

    @action(detail=False, methods=["POST"])
    def rename(self, request, *args, **kwargs):
        data = specs.RenameSpec.model_validate(request.data)
        with transaction.atomic():
            setup.rename(request, self.place_to_change(data.location), data.name)
        return Response({"name": data.name})

    @action(detail=False, methods=["POST"])
    def remove(self, request, *args, **kwargs):
        data = specs.RemoveSpec.model_validate(request.data)
        with transaction.atomic():
            setup.remove(request, self.place_to_change(data.location))
        return Response({})
