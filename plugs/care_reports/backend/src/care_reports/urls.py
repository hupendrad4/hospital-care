from rest_framework.routers import SimpleRouter

from care_reports import views

FACILITY = r"facility/(?P<facility_external_id>[^/.]+)"

router = SimpleRouter()
router.register(rf"{FACILITY}/config", views.ConfigViewSet, "reports-config")
router.register(rf"{FACILITY}/summary", views.SummaryViewSet, "reports-summary")
router.register(rf"{FACILITY}/stock", views.StockViewSet, "reports-stock")

urlpatterns = router.urls
