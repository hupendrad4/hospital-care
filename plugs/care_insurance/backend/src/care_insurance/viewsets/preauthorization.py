from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from care_insurance import sending, services
from care_insurance.constants import Status
from care_insurance.models import PreAuthorization
from care_insurance.specs import (
    EnhanceRequest,
    NoteRequest,
    PreAuthApproveRequest,
    PreAuthReadSpec,
    PreAuthRetrieveSpec,
    PreAuthUpdateSpec,
    PreAuthWriteSpec,
    ReasonRequest,
    SubmitRequest,
)

from .base import InsuranceViewSet

DECIDE = "can_decide_insurance_in_facility"


class CommaFilter(filters.BaseInFilter, filters.CharFilter):
    pass


class PreAuthFilters(filters.FilterSet):
    status = CommaFilter(lookup_expr="in")
    patient = filters.UUIDFilter(field_name="patient__external_id")
    encounter = filters.UUIDFilter(field_name="encounter__external_id")
    policy = filters.UUIDFilter(field_name="policy__external_id")
    payer = filters.UUIDFilter(field_name="policy__payer__external_id")


class PreAuthorizationViewSet(InsuranceViewSet):
    database_model = PreAuthorization
    pydantic_model = PreAuthWriteSpec
    pydantic_update_model = PreAuthUpdateSpec
    pydantic_read_model = PreAuthReadSpec
    pydantic_retrieve_model = PreAuthRetrieveSpec
    filterset_class = PreAuthFilters
    filter_backends = [filters.DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["payer_reference", "patient__name", "policy__member_number"]
    ordering_fields = ["created_date", "submitted_on", "requested_amount"]

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related(
                "patient",
                "encounter",
                "facility",
                "parent",
                "policy__patient",
                "policy__payer",
                "policy__administrator",
            )
            .prefetch_related("enhancements")
        )

    def create(self, request, *args, **kwargs):
        self.require(self.write_permission)
        data = PreAuthWriteSpec.model_validate(request.data)
        preauth = services.create_preauth(self.get_facility_obj(), data, request.user)
        return Response(self.serialize_retrieve(preauth))

    def update(self, request, *args, **kwargs):
        return self.perform_action(services.update_preauth, PreAuthUpdateSpec)

    def move(self, name, status, spec, permission=None):
        def service(preauth, data, user):
            note = getattr(data, "reason", None) or getattr(data, "note", None)
            return services.move_preauth(preauth, name, status.value, user, note)

        return self.perform_action(service, spec, permission)

    @action(detail=True, methods=["GET"])
    def message(self, request, *args, **kwargs):
        """What to send to the insurer, ready to copy or to open in an email."""
        self.require(self.write_permission)
        return Response(sending.message(self.get_object()))

    @extend_schema(request=SubmitRequest)
    @action(detail=True, methods=["POST"])
    def submit(self, request, *args, **kwargs):
        return self.perform_action(services.submit_preauth, SubmitRequest)

    @extend_schema(request=NoteRequest)
    @action(detail=True, methods=["POST"])
    def query(self, request, *args, **kwargs):
        return self.move("query", Status.queried, NoteRequest, DECIDE)

    @extend_schema(request=NoteRequest)
    @action(detail=True, methods=["POST"])
    def respond(self, request, *args, **kwargs):
        return self.move("respond", Status.submitted, NoteRequest)

    @extend_schema(request=PreAuthApproveRequest)
    @action(detail=True, methods=["POST"])
    def approve(self, request, *args, **kwargs):
        return self.perform_action(
            services.approve_preauth, PreAuthApproveRequest, DECIDE
        )

    @extend_schema(request=ReasonRequest)
    @action(detail=True, methods=["POST"])
    def reject(self, request, *args, **kwargs):
        return self.move("reject", Status.rejected, ReasonRequest, DECIDE)

    @extend_schema(request=ReasonRequest)
    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        return self.perform_action(
            lambda preauth, data, user: services.cancel_preauth(
                preauth, data.reason, user
            ),
            ReasonRequest,
        )

    @extend_schema(request=EnhanceRequest)
    @action(detail=True, methods=["POST"])
    def enhance(self, request, *args, **kwargs):
        return self.perform_action(services.enhance_preauth, EnhanceRequest)
