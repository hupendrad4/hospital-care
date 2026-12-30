from rest_framework.routers import SimpleRouter

from care_features import views

router = SimpleRouter()
router.register("state", views.StateViewSet, "features-state")
router.register(
    r"facility/(?P<facility_external_id>[^/.]+)/plan",
    views.PlanViewSet,
    "features-plan",
)

urlpatterns = router.urls
