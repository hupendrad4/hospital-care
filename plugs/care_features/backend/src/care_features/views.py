from care.emr.api.viewsets.base import emr_exception_handler
from care.facility.models.facility import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from django.db import transaction
from pydantic import BaseModel
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from care_features import features
from care_features.catalogue import PARTS, package_of
from care_features.models import Plan


class StateViewSet(GenericViewSet):
    """Which menus to hide. Asked before anyone signs in, so it says nothing else."""

    authentication_classes = ()
    permission_classes = (AllowAny,)

    def list(self, request, *args, **kwargs):
        return Response({"off": sorted(features.off())})


class AskSpec(BaseModel):
    part: str


class PlanViewSet(GenericViewSet):
    """What the hospital's own administrators see. They can ask, not switch."""

    def get_exception_handler(self):
        return emr_exception_handler

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        facility = get_object_or_404(
            Facility, external_id=kwargs["facility_external_id"]
        )
        if not AuthorizationController.call(
            "can_update_facility_obj", request.user, facility
        ):
            msg = "Only an administrator can see this"
            raise PermissionDenied(msg)

    def list(self, request, *args, **kwargs):
        off = features.off()
        on = set(PARTS) - off
        row = Plan.objects.filter(pk=1).first()
        return Response(
            {
                "managed": features.managed(),
                "package": package_of(on) if features.managed() else "",
                "checked_at": row.checked_at if row else None,
                "problem": row.problem if row else "",
                "parts": [
                    {
                        "key": key,
                        "name": part.name,
                        "about": part.about,
                        "on": key in on,
                        "asked": bool(row and key in row.asked),
                    }
                    for key, part in PARTS.items()
                ],
            }
        )

    def create(self, request, *args, **kwargs):
        part = AskSpec.model_validate(request.data).part
        if not features.is_off(part):
            msg = "This part is already switched on"
            raise ValidationError(msg)
        with transaction.atomic():
            row, _ = Plan.objects.select_for_update().get_or_create(pk=1)
            if part not in row.asked:
                row.asked = [*row.asked, part]
                row.save(update_fields=["asked"])
        return self.list(request)
