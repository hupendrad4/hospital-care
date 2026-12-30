from care.emr.api.viewsets.base import EMRBaseViewSet
from care.emr.models import ChargeItemDefinition, Encounter
from care.facility.models import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils.timezone import localdate
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from care_kitchen import specs
from care_kitchen.billing import cancel_charge, charge
from care_kitchen.kitchen import (
    LEFT,
    NOWHERE,
    REFUSALS,
    Conflict,
    allergy_name,
    beds_now,
    food_allergies,
    is_admitted,
    lock_visits,
    mark,
    meal_to_show,
    meals_of,
    past_cutoff,
    rows_for,
    sitting,
)
from care_kitchen.models import (
    DietOrder,
    DietType,
    ExtraMeal,
    MealTime,
    NothingByMouth,
    Tray,
    TrayStep,
)

LONG_AGO = 20


class KitchenViewSet(EMRBaseViewSet):
    """Every request is scoped to, and authorized for, the facility in its URL."""

    lookup_field = "external_id"
    PERMISSIONS = {
        "view": "can_view_kitchen_in_facility",
        "update": "can_update_kitchen_meal_in_facility",
        "order": "can_order_kitchen_diet_in_facility",
        "manage": "can_manage_kitchen_in_facility",
    }

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.facility = get_object_or_404(
            Facility, external_id=kwargs["facility_external_id"]
        )

    def allowed(self, name, obj=None):
        return bool(
            AuthorizationController.call(name, self.request.user, obj or self.facility)
        )

    def may(self, key):
        return self.allowed(self.PERMISSIONS[key])

    def require(self, *keys):
        if not any(self.may(key) for key in keys):
            raise PermissionDenied("You do not have permission to do this")

    def find(self, queryset, external_id):
        return get_object_or_404(queryset, external_id=external_id)

    def diets(self):
        return DietType.objects.filter(facility=self.facility).order_by("name")

    def visits(self):
        """Visits this person may open in CARE, in this hospital."""
        return AuthorizationController.call(
            "get_filtered_encounters",
            Encounter.objects.all(),
            self.request.user,
            self.facility,
        )

    def locked_visit(self, external_id):
        """The visit as it is now, if the patient is still here. Needs a transaction."""
        found = lock_visits(self.visits().filter(external_id=external_id))
        if not found:
            raise NotFound("Visit not found")
        if not is_admitted(found[0]):
            raise Conflict("This patient is not admitted now")
        return found[0]


class ConfigViewSet(KitchenViewSet):
    def list(self, request, *args, **kwargs):
        # Clinical staff who only read a visit still need this for its Diet tab.
        if not self.visits().exists():
            self.require(*self.PERMISSIONS)
        return Response(
            {
                "permissions": {key: self.may(key) for key in self.PERMISSIONS},
                "today": localdate(),
            }
        )


class ListViewSet(KitchenViewSet):
    def list(self, request, *args, **kwargs):
        """The kitchen's list for one meal, worked out from who is here now."""
        self.require("view")
        data = specs.ListSpec.model_validate(request.query_params.dict())
        now = care_now()
        meals = list(meals_of(self.facility))
        shown = meals
        if data.day < localdate(now):
            # Meals the hospital has since removed, but served that day.
            used = Tray.objects.filter(facility=self.facility, day=data.day)
            shown = list(
                MealTime._base_manager.filter(  # noqa: SLF001
                    Q(deleted=False) | Q(pk__in=used.values("meal")),
                    facility=self.facility,
                ).order_by("serve_time", "name")
            )
        if not shown:
            return Response(
                {
                    "day": data.day,
                    "today": localdate(now),
                    "now": now,
                    "meals": [],
                    "meal": None,
                }
            )
        if data.meal:
            meal = next((m for m in shown if m.external_id == data.meal), None)
            if not meal:
                raise NotFound("Meal not found")
        else:
            meal = meal_to_show(shown, data.day, now)
        sit = sitting(meal, data.day, shown)
        rows = rows_for(self.facility, sit, now)
        return Response(
            {
                "day": data.day,
                "today": localdate(now),
                "now": now,
                "can_mark": data.day == localdate(now),
                "meals": [specs.meal_json(m) for m in shown],
                "meal": {
                    **specs.meal_json(meal),
                    "serve": sit.serve,
                    "cutoff": sit.cutoff,
                },
                "rows": [specs.row_json(row) for row in rows],
                "extras": self.extras(sit),
            }
        )

    def extras(self, sit):
        extras = list(
            ExtraMeal.objects.filter(facility=self.facility, meal=sit.meal, day=sit.day)
            .exclude(status=ExtraMeal.CANCELLED)
            .select_related("encounter__patient", "meal")
            .order_by("pk")
        )
        beds = beds_now({extra.encounter_id for extra in extras})
        return [
            {
                **specs.extra_json(extra),
                "name": extra.encounter.patient.name,
                "ward": beds.get(extra.encounter_id, NOWHERE)["ward"],
                "bed": beds.get(extra.encounter_id, NOWHERE)["bed"],
                "left": not is_admitted(extra.encounter),
            }
            for extra in extras
        ]


class TrayViewSet(KitchenViewSet):
    def create(self, request, *args, **kwargs):
        """Mark one tray, or a ward's trays, with one status."""
        self.require("update")
        data = specs.MarkSpec.model_validate(request.data)
        meals = list(meals_of(self.facility))
        meal = next((m for m in meals if m.external_id == data.meal), None)
        if not meal:
            raise NotFound("Meal not found")
        stamps = {tray.encounter: tray.seen for tray in data.trays}
        with transaction.atomic():
            visits = lock_visits(
                Encounter.objects.filter(facility=self.facility, external_id__in=stamps)
            )
            if len(visits) != len(stamps):
                raise NotFound("Patient not found")
            # After the lock: it may have waited past midnight or a meal time.
            now = care_now()
            if data.day != localdate(now):
                raise Conflict("Meals can only be marked on their own day")
            done, skipped = mark(
                self.facility,
                sitting(meal, data.day, meals),
                now,
                data.status,
                {visit: stamps[visit.external_id] for visit in visits},
                request.user,
                data.reason,
            )
        if not done:
            raise Conflict(REFUSALS[skipped[0]["why"]])
        return Response({"done": done, "skipped": skipped})


class VisitViewSet(KitchenViewSet):
    """The diet of one patient, for doctors and nurses."""

    def may_see_clinical(self, visit):
        return self.allowed("can_view_encounter_clinical_data", visit) or self.allowed(
            "can_view_clinical_data", visit.patient
        )

    def retrieve(self, request, *args, **kwargs):
        visit = self.find(
            self.visits().select_related("patient", "current_location"),
            kwargs["external_id"],
        )
        clinical = self.may_see_clinical(visit)
        if not clinical:
            self.require("order")
        now = care_now()
        orders = list(
            DietOrder.objects.filter(encounter=visit)
            .select_related("diet", "created_by")
            .order_by("-pk")[: LONG_AGO * 2]
        )
        live = orders_ahead(orders, now)
        current = live[0] if live and live[0].start <= now else None
        planned = live[1:] if current else live
        holds = list(
            NothingByMouth.objects.filter(encounter=visit)
            .select_related("created_by")
            .order_by("-start")[:LONG_AGO]
        )
        open_holds = [
            h for h in holds if not h.withdrawn and (h.end is None or h.end > now)
        ]
        money = self.allowed("can_read_charge_item_in_facility")
        meals = list(meals_of(self.facility))
        allergies = None
        if clinical:
            allergies = [
                {"name": allergy_name(a), "criticality": a.criticality}
                for a in food_allergies([visit.patient_id])[visit.patient_id]
            ]
        return Response(
            {
                "now": now,
                "admitted": is_admitted(visit),
                "last_order": orders[0].external_id if orders else None,
                "current": current and specs.order_json(current),
                "planned": [specs.order_json(order) for order in planned],
                "holds": [specs.hold_json(h) for h in reversed(open_holds)],
                "allergies": allergies,
                "past_orders": [
                    specs.order_json(order) for order in orders if order not in live
                ][:LONG_AGO],
                "past_holds": [
                    specs.hold_json(h) for h in holds if h not in open_holds
                ],
                "trays": [
                    {
                        "meal": step.tray.meal.name,
                        "day": step.tray.day,
                        "diet": step.tray.plate.get("diet", ""),
                        **specs.step_json(step),
                    }
                    for step in self.last_steps(visit)
                ],
                "extras": [
                    {
                        **specs.extra_json(extra),
                        "cancel_reason": extra.cancel_reason,
                        "amount": str(extra.charge_item.total_price)
                        if money and extra.charge_item
                        else None,
                    }
                    for extra in ExtraMeal.objects.filter(encounter=visit)
                    .select_related("meal", "charge_item")
                    .order_by("-day", "-pk")[:LONG_AGO]
                ],
                "diets": [
                    {"id": str(d.external_id), "name": d.name} for d in self.diets()
                ],
                "meals": [
                    {**specs.meal_json(m), "price": specs.price_of(m.visitor_price)}
                    for m in meals
                ],
            }
        )

    def last_steps(self, visit):
        """The latest step of each of the patient's last meals."""
        return (
            TrayStep.objects.filter(
                pk__in=TrayStep.objects.filter(tray__encounter=visit)
                .order_by("tray", "-pk")
                .distinct("tray")
                .values("pk")
            )
            .exclude(status=Tray.TO_PREPARE)
            .select_related("tray__meal", "created_by")
            .order_by("-pk")[:LONG_AGO]
        )

    def late(self, visit, start, end=None):
        """Meals the kitchen has already begun, so the nurse knows to phone."""
        return Response({"past_cutoff": past_cutoff(visit, care_now(), start, end)})

    @action(detail=True, methods=["POST"])
    def order(self, request, *args, **kwargs):
        self.require("order")
        data = specs.OrderSpec.model_validate(request.data)
        diet = self.find(self.diets(), data.diet)
        with transaction.atomic():
            visit = self.locked_visit(kwargs["external_id"])
            newest = DietOrder.objects.filter(encounter=visit).order_by("pk").last()
            if (newest and newest.external_id) != data.seen:
                # Or a food to avoid that someone just added would be lost.
                raise Conflict(
                    "Someone else just changed this diet. Close this and look again"
                )
            DietOrder.objects.create(
                encounter=visit,
                diet=diet,
                diet_name=diet.name,
                choice=data.choice,
                avoid=data.avoid,
                instructions=data.instructions,
                start=data.start,
                created_by=request.user,
                updated_by=request.user,
            )
        return self.late(visit, data.start)

    @action(detail=True, methods=["POST"])
    def hold(self, request, *args, **kwargs):
        """Nothing by mouth. Never shortens one that someone else has set."""
        self.require("order")
        data = specs.HoldSpec.model_validate(request.data)
        with transaction.atomic():
            visit = self.locked_visit(kwargs["external_id"])
            if data.replaces:
                self.end_open_hold(visit, data.replaces)
            clash = NothingByMouth.objects.filter(
                Q(end__isnull=True) | Q(end__gt=data.start),
                encounter=visit,
                withdrawn=False,
            )
            if data.end:
                clash = clash.filter(start__lt=data.end)
            if clash.exists():
                raise Conflict(
                    "Nothing by mouth is already set for this time. Look at it again"
                )
            NothingByMouth.objects.create(
                encounter=visit,
                start=data.start,
                end=data.end,
                reason=data.reason,
                created_by=request.user,
                updated_by=request.user,
            )
        return self.late(visit, data.start, data.end)

    @action(detail=True, methods=["POST"], url_path="hold/(?P<hold>[^/.]+)/stop")
    def stop(self, request, *args, **kwargs):
        self.require("order")
        with transaction.atomic():
            visit = self.locked_visit(kwargs["external_id"])
            start, end = self.end_open_hold(visit, kwargs["hold"])
        return self.late(visit, start, end)

    def end_open_hold(self, visit, external_id):
        """End it now. Returns the time in which the patient may eat after all."""
        now = care_now()
        hold = self.find(NothingByMouth.objects.filter(encounter=visit), external_id)
        if hold.withdrawn or (hold.end and hold.end <= now):
            raise Conflict("This has already ended")
        start, end = max(hold.start, now), hold.end
        end_hold(hold, now, self.request.user)
        return start, end

    @action(detail=True, methods=["POST"])
    def extra(self, request, *args, **kwargs):
        self.require("order")
        data = specs.ExtraSpec.model_validate(request.data)
        meals = list(meals_of(self.facility))
        meal = next((m for m in meals if m.external_id == data.meal), None)
        if not meal:
            raise NotFound("Meal not found")
        now = care_now()
        if not localdate(now) <= data.day <= localdate(now) + specs.A_WEEK:
            raise ValidationError("Choose a day within the next week")
        if sitting(meal, data.day, meals).end <= now:
            raise ValidationError("This meal is already over")
        with transaction.atomic():
            visit = self.locked_visit(kwargs["external_id"])
            extra = ExtraMeal.objects.create(
                facility=self.facility,
                encounter=visit,
                meal=meal,
                day=data.day,
                quantity=data.quantity,
                choice=data.choice,
                note=data.note,
                created_by=request.user,
                updated_by=request.user,
            )
        return Response(specs.extra_json(extra))


def orders_ahead(orders, now):
    """The order in force and those still to come, given all of them newest first.

    A newer order replaces every older one from the moment it starts.
    """
    live = []
    for order in orders:
        if not live or order.start < live[-1].start:
            live.append(order)
        if live[-1].start <= now:
            break
    return live[::-1]


def end_hold(hold, when, by):
    if hold.start >= when:
        hold.withdrawn = True
    else:
        hold.end = when
    hold.updated_by = by
    hold.save(update_fields=["end", "withdrawn", "updated_by", "modified_date"])


class ExtraViewSet(KitchenViewSet):
    def locked(self, visits):
        """The extra meal and its visit, locked in the same order as everywhere."""
        extra = self.find(
            ExtraMeal.objects.filter(facility=self.facility, encounter__in=visits),
            self.kwargs["external_id"],
        )
        visit = lock_visits(Encounter.objects.filter(pk=extra.encounter_id))[0]
        extra = ExtraMeal.objects.select_related(
            "meal__visitor_price", "facility", "charge_item"
        ).get(pk=extra.pk)
        extra.encounter = visit
        return extra

    @action(detail=True, methods=["POST"])
    def deliver(self, request, *args, **kwargs):
        self.require("update")
        with transaction.atomic():
            extra = self.locked(Encounter.objects.filter(facility=self.facility))
            if extra.status != ExtraMeal.ORDERED:
                raise Conflict("This meal was already delivered or cancelled")
            if not is_admitted(extra.encounter):
                raise Conflict(REFUSALS[LEFT])
            if extra.day != localdate():
                raise Conflict("Meals can only be marked on their own day")
            extra.status = ExtraMeal.DELIVERED
            extra.delivered_at = care_now()
            extra.delivered_by = extra.updated_by = request.user
            extra.charge_item = charge(extra, request.user)
            extra.save()
        return Response(specs.extra_json(extra))

    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        """Also after delivery and discharge, so that a wrong charge can be undone."""
        self.require("order")
        data = specs.ReasonSpec.model_validate(request.data)
        with transaction.atomic():
            extra = self.locked(self.visits())
            if extra.status == ExtraMeal.CANCELLED:
                raise Conflict("This meal is already cancelled")
            cancel_charge(extra.charge_item, request.user)
            extra.status = ExtraMeal.CANCELLED
            extra.cancel_reason = data.reason
            extra.updated_by = request.user
            extra.save()
        return Response(specs.extra_json(extra))


class SetupViewSet(KitchenViewSet):
    """Diets and meal times. Orders and trays already made keep what they had."""

    def list(self, request, *args, **kwargs):
        self.require("manage")
        return Response(
            {
                "diets": [
                    {"id": str(d.external_id), "name": d.name} for d in self.diets()
                ],
                "meals": [
                    {
                        **specs.meal_json(m),
                        "visitor_price": m.visitor_price
                        and str(m.visitor_price.external_id),
                        "price": specs.price_of(m.visitor_price),
                    }
                    for m in meals_of(self.facility)
                ],
                "prices": [
                    {
                        "id": str(d.external_id),
                        "title": d.title,
                        "price": specs.price_of(d),
                    }
                    for d in self.prices().order_by("title")
                ],
            }
        )

    def prices(self):
        return ChargeItemDefinition.objects.filter(
            facility=self.facility, status="active"
        )

    def save(self, thing, **values):
        self.require("manage")
        for name, value in values.items():
            setattr(thing, name, value)
        thing.updated_by = self.request.user
        try:
            with transaction.atomic():
                thing.save()
        except IntegrityError as error:
            raise Conflict("There is already one with this name") from error
        return Response({"id": str(thing.external_id), "name": thing.name})

    def new(self, model):
        return model(facility=self.facility, created_by=self.request.user)

    def remove(self, queryset):
        self.require("manage")
        return self.save(self.find(queryset, self.kwargs["external_id"]), deleted=True)


class DietViewSet(SetupViewSet):
    list = None

    def values(self):
        return specs.DietTypeSpec.model_validate(self.request.data).model_dump()

    def create(self, request, *args, **kwargs):
        self.require("manage")
        return self.save(self.new(DietType), **self.values())

    def update(self, request, *args, **kwargs):
        self.require("manage")
        return self.save(
            self.find(self.diets(), kwargs["external_id"]), **self.values()
        )

    def destroy(self, request, *args, **kwargs):
        return self.remove(self.diets())


class MealViewSet(SetupViewSet):
    list = None

    def values(self, meal=None):
        data = specs.MealSpec.model_validate(self.request.data)
        price = meal and meal.visitor_price
        # A price that was retired since may stay, but not be chosen.
        if not data.visitor_price:
            price = None
        elif not price or price.external_id != data.visitor_price:
            price = self.find(self.prices(), data.visitor_price)
        return {**data.model_dump(), "visitor_price": price}

    def create(self, request, *args, **kwargs):
        self.require("manage")
        return self.save(self.new(MealTime), **self.values())

    def update(self, request, *args, **kwargs):
        self.require("manage")
        meal = self.find(meals_of(self.facility), kwargs["external_id"])
        return self.save(meal, **self.values(meal))

    def destroy(self, request, *args, **kwargs):
        return self.remove(meals_of(self.facility))
