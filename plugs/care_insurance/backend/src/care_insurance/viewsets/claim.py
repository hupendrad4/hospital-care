from datetime import timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from pydantic import UUID4, BaseModel
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response

from care.emr.models.invoice import Invoice
from care_insurance import services
from care_insurance.constants import AGEING_BUCKETS, OPEN_CLAIM, Status
from care_insurance.models import Claim, ClaimInvoice
from care_insurance.specs import (
    ApproveRequest,
    ClaimReadSpec,
    ClaimRetrieveSpec,
    ClaimUpdateSpec,
    ClaimWriteSpec,
    DocumentAddRequest,
    DocumentUpdateRequest,
    NoteRequest,
    ReasonRequest,
    RespondRequest,
    ReverseSettlementRequest,
    ReviseDecisionRequest,
    SettleRequest,
    SubmitRequest,
    ageing_bucket,
    money,
    outstanding,
    today,
)

from .base import InsuranceViewSet
from .preauthorization import DECIDE, CommaFilter

SETTLE = "can_settle_insurance_in_facility"
READ_INVOICE = "can_read_invoice_in_facility"


class ClaimFilters(filters.FilterSet):
    status = CommaFilter(lookup_expr="in")
    patient = filters.UUIDFilter(field_name="patient__external_id")
    policy = filters.UUIDFilter(field_name="policy__external_id")
    payer = filters.UUIDFilter(field_name="policy__payer__external_id")
    administrator = filters.UUIDFilter(field_name="policy__administrator__external_id")
    ageing = filters.ChoiceFilter(
        choices=[(label, label) for label, _, _ in AGEING_BUCKETS],
        method="filter_ageing",
    )

    def filter_ageing(self, queryset, name, value):
        low, high = next(b[1:] for b in AGEING_BUCKETS if b[0] == value)
        queryset = queryset.filter(
            status__in=OPEN_CLAIM, submitted_on__lte=today() - timedelta(days=low)
        )
        if high is not None:
            queryset = queryset.filter(submitted_on__gte=today() - timedelta(days=high))
        return queryset


class EligibleInvoicesQuery(BaseModel):
    patient: UUID4


class ClaimViewSet(InsuranceViewSet):
    database_model = Claim
    pydantic_model = ClaimWriteSpec
    pydantic_update_model = ClaimUpdateSpec
    pydantic_read_model = ClaimReadSpec
    pydantic_retrieve_model = ClaimRetrieveSpec
    filterset_class = ClaimFilters
    filter_backends = [filters.DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["payer_reference", "patient__name", "policy__member_number"]
    ordering_fields = ["created_date", "submitted_on", "claimed_amount"]

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related(
                "patient",
                "account",
                "encounter",
                "facility",
                "preauthorization",
                "policy__payer",
                "policy__administrator",
            )
        )

    def create(self, request, *args, **kwargs):
        self.require(self.write_permission)
        self.require(READ_INVOICE)
        data = ClaimWriteSpec.model_validate(request.data)
        claim = services.create_claim(self.get_facility_obj(), data, request.user)
        return Response(self.serialize_retrieve(claim))

    def update(self, request, *args, **kwargs):
        self.require(READ_INVOICE)
        return self.perform_action(services.update_claim, ClaimUpdateSpec)

    def move(self, name, status, spec, permission=None):
        def service(claim, data, user):
            note = getattr(data, "reason", None) or getattr(data, "note", None)
            return services.move_claim(claim, name, status.value, user, note)

        return self.perform_action(service, spec, permission)

    def resend(self, name):
        return self.perform_action(
            lambda claim, data, user: services.resend_claim(claim, name, data, user),
            RespondRequest,
        )

    def decide(self, name, spec):
        return self.perform_action(
            lambda claim, data, user: services.decide_claim(claim, name, data, user),
            spec,
            DECIDE,
        )

    @extend_schema(request=SubmitRequest)
    @action(detail=True, methods=["POST"])
    def submit(self, request, *args, **kwargs):
        return self.perform_action(services.submit_claim, SubmitRequest)

    @extend_schema(request=NoteRequest)
    @action(detail=True, methods=["POST"])
    def query(self, request, *args, **kwargs):
        return self.move("query", Status.queried, NoteRequest, DECIDE)

    @extend_schema(request=RespondRequest)
    @action(detail=True, methods=["POST"])
    def respond(self, request, *args, **kwargs):
        return self.resend("respond")

    @extend_schema(request=RespondRequest)
    @action(detail=True, methods=["POST"])
    def resubmit(self, request, *args, **kwargs):
        return self.resend("resubmit")

    @extend_schema(request=ApproveRequest)
    @action(detail=True, methods=["POST"])
    def approve(self, request, *args, **kwargs):
        return self.decide("approve", ApproveRequest)

    @extend_schema(request=ReviseDecisionRequest)
    @action(detail=True, methods=["POST"])
    def revise_decision(self, request, *args, **kwargs):
        return self.decide("revise_decision", ReviseDecisionRequest)

    @extend_schema(request=ReasonRequest)
    @action(detail=True, methods=["POST"])
    def reject(self, request, *args, **kwargs):
        return self.move("reject", Status.rejected, ReasonRequest, DECIDE)

    @extend_schema(request=ReasonRequest)
    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        return self.perform_action(
            lambda claim, data, user: services.cancel_claim(claim, data.reason, user),
            ReasonRequest,
        )

    @extend_schema(request=SettleRequest)
    @action(detail=True, methods=["POST"])
    def settle(self, request, *args, **kwargs):
        return self.perform_action(services.settle_claim, SettleRequest, SETTLE)

    @extend_schema(request=ReverseSettlementRequest)
    @action(detail=True, methods=["POST"])
    def reverse_settlement(self, request, *args, **kwargs):
        return self.perform_action(
            services.reverse_settlement, ReverseSettlementRequest, SETTLE
        )

    @extend_schema(request=DocumentAddRequest)
    @action(detail=True, methods=["POST"])
    def add_document(self, request, *args, **kwargs):
        return self.perform_action(services.add_document, DocumentAddRequest)

    @extend_schema(request=DocumentUpdateRequest)
    @action(detail=True, methods=["POST"])
    def update_document(self, request, *args, **kwargs):
        return self.perform_action(services.update_document, DocumentUpdateRequest)

    @action(detail=False, methods=["GET"])
    def eligible_invoices(self, request, *args, **kwargs):
        """Issued invoices of a patient that no active claim holds."""
        self.require("can_read_insurance_in_facility")
        self.require(READ_INVOICE)
        query = EligibleInvoicesQuery.model_validate(request.query_params.dict())
        invoices = (
            Invoice.objects.filter(
                facility=self.get_facility_obj(),
                patient__external_id=query.patient,
                status="issued",
                is_refund=False,
                locked=False,
            )
            .exclude(
                pk__in=ClaimInvoice.objects.filter(active=True).values("invoice_id")
            )
            .select_related("account")
            .order_by("-id")[:200]
        )
        rows = [
            (invoice, invoice.total_gross - services.paid_on_invoice(invoice))
            for invoice in invoices
        ]
        return Response(
            {
                "results": [
                    {
                        "id": str(invoice.external_id),
                        "number": invoice.number,
                        "title": invoice.title,
                        "issue_date": invoice.issue_date,
                        "account": {
                            "id": str(invoice.account.external_id),
                            "name": invoice.account.name,
                        },
                        "total_gross": money(invoice.total_gross),
                        "outstanding_amount": money(due),
                    }
                    for invoice, due in rows
                    if due > 0
                ]
            }
        )

    @action(detail=False, methods=["GET"])
    def summary(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        statuses = {
            row["status"]: row
            for row in queryset.order_by()
            .values("status")
            .annotate(count=Count("id"), claimed=Sum("claimed_amount"))
        }
        buckets = {label: [0, Decimal(0)] for label, _, _ in AGEING_BUCKETS}
        for claim in (
            queryset.filter(status__in=OPEN_CLAIM)
            .only(
                "status",
                "submitted_on",
                "claimed_amount",
                "approved_amount",
                "settled_amount",
            )
            .select_related(None)
        ):
            bucket = buckets[ageing_bucket((today() - claim.submitted_on).days)]
            bucket[0] += 1
            bucket[1] += outstanding(claim)
        return Response(
            {
                "statuses": [
                    {
                        "status": status.value,
                        "count": statuses.get(status.value, {}).get("count", 0),
                        "claimed_amount": money(
                            statuses.get(status.value, {}).get("claimed") or 0
                        ),
                    }
                    for status in Status
                ],
                "ageing": [
                    {
                        "bucket": label,
                        "count": count,
                        "outstanding_amount": money(amount),
                    }
                    for label, (count, amount) in buckets.items()
                ],
            }
        )
