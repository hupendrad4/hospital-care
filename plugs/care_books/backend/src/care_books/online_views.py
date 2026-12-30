"""Online payments: for staff, for the patient's own account, and from the company."""

import logging

from care.emr.api.otp_viewsets.base import OTPBaseViewset
from care.emr.models import ChargeItem, Invoice
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from django.db import DatabaseError, transaction
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from pydantic import UUID4, BaseModel
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.response import Response

from care_books import gateway, insured
from care_books.books import Conflict
from care_books.cashfree import ProviderError
from care_books.models import OnlinePayment
from care_books.views import BooksViewSet, name_of

logger = logging.getLogger(__name__)
MOST = 200


class BillSpec(BaseModel):
    invoice: UUID4


class PatientSpec(BaseModel):
    patient: UUID4


def link_data(row):
    working = row.status == OnlinePayment.OPEN
    return {
        "id": str(row.external_id),
        "status": row.status,
        "amount": row.amount,
        "url": row.url if working else "",
        "is_test": row.is_test,
        "is_extra": row.is_extra,
        "expires_at": row.expires_at,
        "paid_at": row.paid_at,
    }


def checked(row):
    try:
        row = gateway.settle(row)
    except ProviderError as error:
        raise gateway.Unavailable(
            "The payment company did not answer. Try again in a minute"
        ) from error
    return Response(link_data(row))


# Each step saves by itself: a link must be known here before the company makes it.
@method_decorator(transaction.non_atomic_requests, name="dispatch")
class OnlineViewSet(BooksViewSet):
    def may_bill(self, kind):
        return AuthorizationController.call(
            f"can_{kind}_payment_reconciliation_in_facility",
            self.request.user,
            self.facility,
        )

    def require_billing(self, kind="write"):
        if not self.may_bill(kind):
            raise PermissionDenied("You do not have permission to do this")

    def list(self, request, *args, **kwargs):
        if not (self.may("view") or self.may_bill("read")):
            raise PermissionDenied("You do not have permission to do this")
        company = gateway.provider()
        rows = (
            self.mine(OnlinePayment)
            .select_related("invoice", "created_by")
            .order_by("-pk")
        )
        if "invoice" in request.query_params:
            found = BillSpec.model_validate(request.query_params.dict())
            rows = rows.filter(invoice__external_id=found.invoice)
        return Response(
            {
                "ready": company.ready(),
                "is_test": company.is_test,
                "payments": [
                    {
                        **link_data(row),
                        "bill": row.invoice.number,
                        "invoice": str(row.invoice.external_id),
                        "made_at": row.created_date,
                        "by": "" if row.by_patient else name_of(row.created_by),
                    }
                    for row in rows[:MOST]
                ],
            }
        )

    def create(self, request, *args, **kwargs):
        self.require_billing()
        data = BillSpec.model_validate(request.data)
        invoice = self.find(
            Invoice.objects.filter(facility=self.facility).select_related("patient"),
            data.invoice,
        )
        return Response(link_data(gateway.start(invoice, user=request.user)))

    @action(detail=True, methods=["POST"])
    def check(self, request, *args, **kwargs):
        self.require_billing()
        return checked(self.find(self.mine(OnlinePayment), kwargs["external_id"]))

    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        self.require_billing()
        row = self.find(self.mine(OnlinePayment), kwargs["external_id"])
        return Response(link_data(gateway.close(row)))


@method_decorator(transaction.non_atomic_requests, name="dispatch")
class MyBillsViewSet(OTPBaseViewset):
    """Bills of the people registered with the phone number that signed in."""

    lookup_field = "external_id"

    def bills(self):
        return Invoice.objects.filter(
            patient__phone_number=self.request.user.phone_number,
            patient__deleted=False,
            status__in=("issued", "balanced"),
            is_refund=False,
        ).select_related("patient", "facility")

    def list(self, request, *args, **kwargs):
        rows = self.bills()
        if "patient" in request.query_params:
            who = PatientSpec.model_validate(request.query_params.dict())
            rows = rows.filter(patient__external_id=who.patient)
        return Response(
            {
                "online": gateway.provider().ready(),
                "bills": [self.data(row) for row in rows.order_by("-pk")[:MOST]],
            }
        )

    def data(self, row):
        return {
            "id": str(row.external_id),
            "number": row.number,
            "date": row.issue_date or row.created_date,
            "hospital": row.facility.name,
            "total": row.total_gross,
            "due": (due := gateway.due(row)),
            "insurance": insured.state(row) if due else "",
        }

    def retrieve(self, request, *args, **kwargs):
        row = get_object_or_404(self.bills(), external_id=kwargs["external_id"])
        items = ChargeItem.objects.filter(paid_invoice=row).order_by("pk")
        link = (
            OnlinePayment.objects.filter(invoice=row, by_patient=True)
            .order_by("-pk")
            .first()
        )
        company = gateway.provider()
        return Response(
            {
                **self.data(row),
                "online": company.ready(),
                "is_test": company.is_test,
                "items": [
                    {
                        "title": item.title,
                        "quantity": item.quantity,
                        "total": item.total_price,
                    }
                    for item in items
                ],
                "payment": link and link_data(link),
            }
        )

    @action(detail=True, methods=["POST"])
    def pay(self, request, *args, **kwargs):
        row = get_object_or_404(self.bills(), external_id=kwargs["external_id"])
        if insured.state(row) == insured.CLAIMED:
            raise Conflict(
                "This bill is with the insurance company. Do not pay it now. "
                "The hospital tells you if a part is left for you"
            )
        back = f"/patient/bills/{row.external_id}"
        return Response(link_data(gateway.start(row, back=back)))

    @action(detail=True, methods=["POST"])
    def check(self, request, *args, **kwargs):
        """The newest link of this bill."""
        row = get_object_or_404(self.bills(), external_id=kwargs["external_id"])
        link = OnlinePayment.objects.filter(invoice=row).order_by("-pk").first()
        return checked(link) if link else Response(None)


@csrf_exempt
@require_POST
@transaction.non_atomic_requests
def message(request):
    """Sent by the payment company when something happened to a link.

    An error answer makes the company send it again.
    """
    link_id = gateway.provider().link_of(request)
    if link_id is None:
        return HttpResponse(status=403)
    row = OnlinePayment.objects.filter(link_id=link_id).first()
    if row:
        try:
            gateway.settle(row)
        except (ProviderError, APIException, DatabaseError) as error:
            logger.warning("Online payment %s not checked: %s", link_id, error)
            return HttpResponse(status=503)
    return HttpResponse(status=200)
