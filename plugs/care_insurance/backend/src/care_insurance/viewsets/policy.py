from django.db import transaction
from django_filters import rest_framework as filters
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter

from care.emr.models.encounter import Encounter
from care.emr.models.patient import Patient
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from care_insurance.constants import PayerType
from care_insurance.models import PatientPolicy, Payer
from care_insurance.services import log
from care_insurance.specs import (
    PolicyReadSpec,
    PolicyUpdateSpec,
    PolicyWriteSpec,
    money,
)

from .base import InsuranceViewSet
from .payer import changes

POLICY_FIELDS = (
    "administrator_id",
    "policy_number",
    "member_number",
    "policyholder_name",
    "relationship",
    "valid_from",
    "valid_to",
    "sum_insured",
    "status",
    "note",
)


def display(name, value):
    if name == "sum_insured":
        return money(value)
    return value if value is None else str(value)


class PolicyFilters(filters.FilterSet):
    patient = filters.UUIDFilter(field_name="patient__external_id")
    payer = filters.UUIDFilter(field_name="payer__external_id")
    status = filters.CharFilter()


class PolicyViewSet(InsuranceViewSet):
    database_model = PatientPolicy
    pydantic_model = PolicyWriteSpec
    pydantic_update_model = PolicyUpdateSpec
    pydantic_read_model = PolicyReadSpec
    filterset_class = PolicyFilters
    filter_backends = [filters.DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["member_number", "policy_number", "patient__name"]
    ordering_fields = ["created_date", "valid_to"]

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("patient", "payer", "administrator", "facility")
        )

    def find_payer(self, external_id):
        return get_object_or_404(
            Payer, external_id=external_id, facility=self.get_facility_obj()
        )

    def find_patient(self, external_id):
        """CARE patients are shared, so require a link to the user or facility."""
        patient = get_object_or_404(Patient, external_id=external_id)
        if not Encounter.objects.filter(
            patient=patient, facility=self.get_facility_obj()
        ).exists() and not AuthorizationController.call(
            "can_view_patient_obj", self.request.user, patient
        ):
            raise PermissionDenied("You do not have access to this patient")
        return patient

    def apply_administrator(self, instance, external_id):
        administrator = self.find_payer(external_id) if external_id else None
        if administrator and administrator.payer_type != PayerType.tpa.value:
            raise ValidationError("The administrator must be a TPA")
        instance.administrator = administrator

    def handle_create(self, request_data):
        self.require(self.write_permission)
        data = self.pydantic_model.model_validate(request_data)
        return self.serialize_retrieve(self.make(data, self.find_patient(data.patient)))

    def make(self, data, patient):
        payer = self.find_payer(data.payer)
        if payer.payer_type == PayerType.tpa.value:
            raise ValidationError("Choose the insurer as payer and the TPA separately")
        if not payer.is_active:
            raise ValidationError("The payer is not active")
        policy = data.de_serialize()
        policy.facility = self.get_facility_obj()
        policy.patient = patient
        policy.payer = payer
        self.apply_administrator(policy, data.administrator)
        self.check_dates(policy)
        self.perform_create(policy)
        return policy

    def check_dates(self, policy):
        if policy.valid_to < policy.valid_from:
            raise ValidationError("The policy ends before it starts")

    def perform_create(self, instance):
        with transaction.atomic():
            super().perform_create(instance)
            log(instance, "policy_created", self.request.user)

    def handle_update(self, instance, request_data):
        self.require(self.write_permission)
        data = self.pydantic_update_model.model_validate(request_data)
        with transaction.atomic():
            old = PatientPolicy.objects.select_for_update().get(pk=instance.pk)
            policy = data.de_serialize(obj=self.get_queryset().get(pk=instance.pk))
            if "administrator" in data.model_fields_set:
                self.apply_administrator(policy, data.administrator)
            self.check_dates(policy)
            self.perform_update(policy)
            log(
                policy,
                "policy_updated",
                self.request.user,
                data=changes(old, policy, POLICY_FIELDS, display),
            )
        return self.serialize_retrieve(policy)
