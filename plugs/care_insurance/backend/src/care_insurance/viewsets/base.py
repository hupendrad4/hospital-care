from pydantic import BaseModel
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from care.emr.api.viewsets.base import (
    EMRBaseViewSet,
    EMRCreateMixin,
    EMRListMixin,
    EMRRetrieveMixin,
    EMRUpdateMixin,
)
from care.facility.models.facility import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404


class Empty(BaseModel):
    pass


class InsuranceViewSet(
    EMRCreateMixin, EMRRetrieveMixin, EMRUpdateMixin, EMRListMixin, EMRBaseViewSet
):
    write_permission = "can_write_insurance_in_facility"
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_facility_obj(self):
        if not hasattr(self, "_facility"):
            self._facility = get_object_or_404(
                Facility, external_id=self.kwargs["facility_external_id"]
            )
        return self._facility

    def require(self, permission):
        if not AuthorizationController.call(
            permission, self.request.user, self.get_facility_obj()
        ):
            raise PermissionDenied(
                "You do not have permission for this insurance action"
            )

    def get_queryset(self):
        self.require("can_read_insurance_in_facility")
        return super().get_queryset().filter(facility=self.get_facility_obj())

    def authorize_create(self, instance):
        self.require(self.write_permission)

    def authorize_update(self, request_obj, model_instance):
        self.require(self.write_permission)

    def perform_action(self, service, spec, permission=None):
        """Check permission, find the record in this facility, run one service."""
        self.require(permission or self.write_permission)
        instance = self.get_object()
        data = spec.model_validate(self.request.data)
        return self.respond_with(service(instance, data, self.request.user))

    def respond_with(self, instance):
        # Read back what was saved, with the relations the spec needs.
        return Response(
            self.serialize_retrieve(self.get_queryset().get(pk=instance.pk))
        )
