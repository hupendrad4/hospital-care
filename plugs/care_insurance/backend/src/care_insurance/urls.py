from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .viewsets.claim import ClaimViewSet
from .viewsets.config import InsuranceConfigViewSet
from .viewsets.payer import PayerViewSet
from .viewsets.policy import PolicyViewSet
from .viewsets.preauthorization import PreAuthorizationViewSet
from .viewsets.request import MyInsuranceViewSet, RequestViewSet

router = DefaultRouter()
router.include_root_view = False
router.include_format_suffixes = False
router.register("config", InsuranceConfigViewSet, basename="insurance-config")
router.register("payer", PayerViewSet, basename="insurance-payer")
router.register("policy", PolicyViewSet, basename="insurance-policy")
router.register(
    "preauthorization", PreAuthorizationViewSet, basename="insurance-preauthorization"
)
router.register("claim", ClaimViewSet, basename="insurance-claim")

router.register("request", RequestViewSet, basename="insurance-request")

mine = DefaultRouter()
mine.include_root_view = False
mine.include_format_suffixes = False
mine.register("", MyInsuranceViewSet, basename="my-insurance")

# CARE mounts this at /api/care_insurance/
urlpatterns = [
    path("facility/<uuid:facility_external_id>/", include(router.urls)),
    path("my/", include(mine.urls)),
]
