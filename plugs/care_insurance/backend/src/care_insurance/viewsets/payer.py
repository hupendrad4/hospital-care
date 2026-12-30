from django.db import IntegrityError, transaction
from django_filters import rest_framework as filters
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter

from care_insurance.models import Payer
from care_insurance.services import log
from care_insurance.specs import PayerReadSpec, PayerUpdateSpec, PayerWriteSpec

from .base import InsuranceViewSet

PAYER_FIELDS = (
    "name",
    "code",
    "contact_name",
    "phone_number",
    "email",
    "address",
    "note",
    "is_active",
)


def changes(old, new, fields, display=lambda _name, value: value):
    return {
        name: [display(name, getattr(old, name)), display(name, getattr(new, name))]
        for name in fields
        if getattr(old, name) != getattr(new, name)
    }


class PayerFilters(filters.FilterSet):
    payer_type = filters.CharFilter()
    is_active = filters.BooleanFilter()


class PayerViewSet(InsuranceViewSet):
    database_model = Payer
    pydantic_model = PayerWriteSpec
    pydantic_update_model = PayerUpdateSpec
    pydantic_read_model = PayerReadSpec
    write_permission = "can_manage_insurance_payer_in_facility"
    filterset_class = PayerFilters
    filter_backends = [filters.DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["name", "code"]
    ordering_fields = ["name", "created_date"]

    def save_unique(self, save, instance, action, data=None):
        try:
            with transaction.atomic():
                save(instance)
                log(instance, action, self.request.user, data=data)
        except IntegrityError as e:
            raise ValidationError("A payer with this name already exists") from e

    def perform_create(self, instance):
        instance.facility = self.get_facility_obj()
        self.save_unique(super().perform_create, instance, "payer_created")

    def perform_update(self, instance):
        old = Payer.objects.get(pk=instance.pk)
        data = changes(old, instance, PAYER_FIELDS)
        self.save_unique(super().perform_update, instance, "payer_updated", data)
