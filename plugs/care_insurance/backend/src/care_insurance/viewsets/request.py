from rest_framework.decorators import action
from rest_framework.response import Response

from care.emr.api.otp_viewsets.base import OTPBaseViewset
from care.emr.models.patient import Patient
from care.utils.shortcuts import get_object_or_404
from care_insurance import requests
from care_insurance.constants import OPEN_CLAIM
from care_insurance.models import (
    Claim,
    InsuranceRequest,
    PatientPolicy,
    PreAuthorization,
)
from care_insurance.specs import (
    AcceptRequest,
    PatientQuery,
    PatientRequestWrite,
    PolicyWriteSpec,
    RefuseRequest,
    money,
    patient_summary,
    payer_summary,
)

from .base import InsuranceViewSet
from .policy import PolicyViewSet

MOST = 200
CARD_SECONDS = 10 * 60


def request_data(row):
    return {
        "id": str(row.external_id),
        "status": row.status,
        "sent_at": row.created_date,
        "hospital": row.facility.name,
        "payer": payer_summary(row.payer),
        "payer_name": row.payer.name if row.payer else row.payer_name,
        "member_number": row.member_number,
        "policyholder_name": row.policyholder_name,
        "relationship": row.relationship,
        "valid_to": row.valid_to,
        "planned_on": row.planned_on,
        "reason": row.reason,
        "reply": row.reply,
        "has_card": row.card_id is not None,
        "decided_at": row.decided_at,
    }


class RequestViewSet(InsuranceViewSet):
    """For staff: read, then accept or refuse."""

    database_model = InsuranceRequest

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("patient", "payer", "facility", "card")
        )

    def list(self, request, *args, **kwargs):
        rows = self.get_queryset()
        waiting = rows.filter(status=InsuranceRequest.NEW)
        shown = (
            waiting.order_by("pk")
            if request.query_params.get("status") == InsuranceRequest.NEW
            else rows.order_by("-pk")
        )
        return Response(
            {
                "waiting": waiting.count(),
                "requests": [
                    {**request_data(row), "patient": patient_summary(row.patient)}
                    for row in shown[:MOST]
                ],
            }
        )

    def retrieve(self, request, *args, **kwargs):
        row = self.get_object()
        encounter = requests.open_encounter(row)
        policies = PatientPolicy.objects.filter(
            facility=row.facility, patient=row.patient, status="active"
        ).select_related("payer")
        return Response(
            {
                **request_data(row),
                "patient": patient_summary(row.patient),
                "agreed_at": row.agreed_at,
                "encounter": encounter and str(encounter.external_id),
                "card_url": row.card
                and row.card.files_manager.read_signed_url(row.card, CARD_SECONDS),
                "policies": [
                    {
                        "id": str(policy.external_id),
                        "payer": payer_summary(policy.payer),
                        "member_number": policy.member_number,
                    }
                    for policy in policies
                ],
            }
        )

    def create(self, request, *args, **kwargs):
        # Staff enter a policy directly.
        self.http_method_not_allowed(request)

    update = partial_update = create

    @action(detail=True, methods=["POST"])
    def accept(self, request, *args, **kwargs):
        self.require(self.write_permission)
        row = self.get_object()
        data = AcceptRequest.model_validate(request.data)
        policies = PolicyViewSet(request=request, kwargs=kwargs, action="create")

        def make_policy(patient, new):
            spec = PolicyWriteSpec(patient=patient.external_id, **new.model_dump())
            return policies.make(spec, patient)

        row = requests.accept(row, data, request.user, make_policy)
        return Response(request_data(row))

    @action(detail=True, methods=["POST"])
    def refuse(self, request, *args, **kwargs):
        self.require(self.write_permission)
        row = self.get_object()
        data = RefuseRequest.model_validate(request.data)
        return Response(request_data(requests.refuse(row, data.reply, request.user)))


class MyInsuranceViewSet(OTPBaseViewset):
    """For the patient: everything belongs to the phone number that signed in."""

    lookup_field = "external_id"

    def patient(self, external_id):
        return get_object_or_404(
            Patient,
            external_id=external_id,
            phone_number=self.request.user.phone_number,
        )

    def list(self, request, *args, **kwargs):
        asked = PatientQuery.model_validate(request.query_params.dict())
        patient = self.patient(asked.patient)
        mine = {"patient": patient}
        related = ("policy__payer", "facility")
        return Response(
            {
                "requests": [
                    request_data(row)
                    for row in InsuranceRequest.objects.filter(**mine)
                    .select_related("payer", "facility")
                    .order_by("-pk")[:MOST]
                ],
                # How far it is with the insurer. Never the diagnosis or staff notes.
                "approvals": [
                    self.progress(row, row.requested_amount, row.approved_amount)
                    for row in PreAuthorization.objects.filter(**mine)
                    .exclude(status__in=("draft", "cancelled"))
                    .select_related(*related)
                    .order_by("-pk")[:MOST]
                ],
                "claims": [
                    self.progress(row, row.claimed_amount, row.approved_amount)
                    for row in Claim.objects.filter(
                        **mine, status__in={*OPEN_CLAIM, "settled", "rejected"}
                    )
                    .select_related(*related)
                    .order_by("-pk")[:MOST]
                ],
                "hospitals": [
                    {
                        "id": str(facility.external_id),
                        "name": facility.name,
                        "payers": [
                            {"id": str(payer.external_id), "name": payer.name}
                            for payer in requests.payers(facility)
                        ],
                    }
                    for facility in requests.hospitals(patient)
                ],
            }
        )

    def progress(self, row, asked, approved):
        return {
            "id": str(row.external_id),
            "hospital": row.facility.name,
            "payer_name": row.policy.payer.name,
            "status": row.status,
            "sent_on": row.submitted_on,
            "asked": money(asked),
            "approved": money(approved),
        }

    def create(self, request, *args, **kwargs):
        data = PatientRequestWrite.model_validate(request.data)
        row = requests.send_request(self.patient(data.patient), data)
        return Response(request_data(row))

    @action(detail=True, methods=["POST"])
    def withdraw(self, request, *args, **kwargs):
        row = get_object_or_404(
            InsuranceRequest,
            external_id=kwargs["external_id"],
            patient__phone_number=request.user.phone_number,
        )
        return Response(request_data(requests.withdraw(row)))
