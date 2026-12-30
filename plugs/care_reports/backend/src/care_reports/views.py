import datetime
from decimal import Decimal

from care.emr.api.viewsets.base import EMRBaseViewSet
from care.emr.models import FacilityLocation
from care.emr.models.inventory_item import InventoryItem
from care.emr.models.product_knowledge import ProductKnowledge
from care.facility.models import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from django.apps import apps
from django.utils.timezone import localdate
from pydantic import UUID4, BaseModel, Field, model_validator
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from care_reports.activity import activity, beds_now
from care_reports.models import StockLevel
from care_reports.money import money
from care_reports.stock import stock

LONGEST = datetime.timedelta(days=366)


def has(part):
    """Whether the hospital's plan has this part of the app."""
    if not apps.is_installed("care_features"):
        return True
    from care_features.features import is_off

    return not is_off(part)


class DatesSpec(BaseModel):
    first: datetime.date = Field(default_factory=localdate)
    last: datetime.date = Field(default_factory=localdate)

    @model_validator(mode="after")
    def check_order(self):
        if self.first > self.last:
            raise ValueError("The first day must not be after the last day")
        if self.last - self.first >= LONGEST:
            raise ValueError("Choose at most one year")
        return self


class LevelSpec(BaseModel):
    product: UUID4
    location: UUID4
    minimum: Decimal | None = Field(ge=0, max_digits=12, decimal_places=3)


class ReportsViewSet(EMRBaseViewSet):
    """Every request is scoped to, and authorized for, the facility in its URL."""

    PERMISSIONS = {
        "hospital": "can_view_hospital_report_in_facility",
        "money": "can_view_money_report_in_facility",
        "stock": "can_view_stock_report_in_facility",
        "set_level": "can_set_stock_level_in_facility",
    }

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.facility = get_object_or_404(
            Facility, external_id=kwargs["facility_external_id"]
        )

    def may(self, key):
        if key in ("stock", "set_level") and not has("pharmacy"):
            return False
        return bool(
            AuthorizationController.call(
                self.PERMISSIONS[key], self.request.user, self.facility
            )
        )

    def require(self, *keys):
        if not any(self.may(key) for key in keys):
            raise PermissionDenied("You do not have permission to see this report")


class ConfigViewSet(ReportsViewSet):
    def list(self, request, *args, **kwargs):
        self.require("hospital", "money", "stock")
        return Response(
            {"permissions": {key: self.may(key) for key in self.PERMISSIONS}}
        )


class SummaryViewSet(ReportsViewSet):
    def list(self, request, *args, **kwargs):
        """The hospital and money reports; each part only for those allowed it."""
        self.require("hospital", "money")
        params = request.query_params
        dates = DatesSpec.model_validate(
            {key: params[key] for key in ("first", "last") if key in params}
        )
        result = {"first": dates.first, "last": dates.last, "today": localdate()}
        if self.may("hospital"):
            result["activity"] = activity(self.facility, dates.first, dates.last)
            if has("beds"):
                result["beds"] = beds_now(self.facility)
            result["surgeries"] = has("theatre")
        if self.may("money"):
            result["money"] = money(self.facility, dates.first, dates.last)
        return Response(result)


class StockViewSet(ReportsViewSet):
    def list(self, request, *args, **kwargs):
        self.require("stock")
        return Response(stock(self.facility))

    @action(detail=False, methods=["POST"])
    def level(self, request, *args, **kwargs):
        """Set the quantity at which an item counts as low; none removes it."""
        self.require("set_level")
        data = LevelSpec.model_validate(request.data)
        location = get_object_or_404(
            FacilityLocation, external_id=data.location, facility=self.facility
        )
        product = get_object_or_404(
            ProductKnowledge.objects.filter(
                pk__in=InventoryItem.objects.filter(location=location).values(
                    "product__product_knowledge"
                )
            ),
            external_id=data.product,
        )
        if data.minimum is None:
            StockLevel.objects.filter(
                product_knowledge=product, location=location
            ).delete()
        else:
            StockLevel.objects.update_or_create(
                product_knowledge=product,
                location=location,
                defaults={"minimum": data.minimum, "updated_by": request.user},
                create_defaults={
                    "minimum": data.minimum,
                    "created_by": request.user,
                    "updated_by": request.user,
                },
            )
        return Response({"minimum": data.minimum})
