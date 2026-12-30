from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from care.facility.models.facility import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404

CAPABILITIES = {
    "read": "can_read_insurance_in_facility",
    "write": "can_write_insurance_in_facility",
    "decide": "can_decide_insurance_in_facility",
    "settle": "can_settle_insurance_in_facility",
    "manage_payers": "can_manage_insurance_payer_in_facility",
    "read_invoices": "can_read_invoice_in_facility",
}


class InsuranceConfigViewSet(GenericViewSet):
    """What the signed-in user may do, so the screens can hide the rest."""

    def list(self, request, *args, **kwargs):
        facility = get_object_or_404(
            Facility, external_id=self.kwargs["facility_external_id"]
        )
        return Response(
            {
                "permissions": {
                    name: AuthorizationController.call(check, request.user, facility)
                    for name, check in CAPABILITIES.items()
                }
            }
        )
