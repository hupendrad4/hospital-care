from rest_framework.routers import SimpleRouter

from care_theatre import views

FACILITY = r"facility/(?P<facility_external_id>[^/.]+)"
CASE = rf"{FACILITY}/cases/(?P<case_external_id>[^/.]+)"

router = SimpleRouter()
router.register(rf"{FACILITY}/config", views.ConfigViewSet, "theatre-config")
router.register(rf"{FACILITY}/clinicians", views.ClinicianViewSet, "theatre-clinician")
router.register(rf"{FACILITY}/rooms", views.RoomViewSet, "theatre-room")
router.register(rf"{FACILITY}/stock", views.StockViewSet, "theatre-stock")
router.register(rf"{FACILITY}/cases", views.CaseViewSet, "theatre-case")
router.register(rf"{CASE}/notes", views.NoteViewSet, "theatre-note")
router.register(rf"{CASE}/items", views.ItemViewSet, "theatre-item")

urlpatterns = router.urls
