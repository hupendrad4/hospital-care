from rest_framework.routers import SimpleRouter

from care_beds import views

FACILITY = r"facility/(?P<facility_external_id>[^/.]+)"

router = SimpleRouter()
router.register(rf"{FACILITY}/config", views.ConfigViewSet, "beds-config")
router.register(rf"{FACILITY}/board", views.BoardViewSet, "beds-board")
router.register(rf"{FACILITY}/patients", views.PatientViewSet, "beds-patient")
router.register(rf"{FACILITY}/stays", views.StayViewSet, "beds-stay")
router.register(rf"{FACILITY}/beds", views.BedViewSet, "beds-bed")
router.register(rf"{FACILITY}/bookings", views.BookingViewSet, "beds-booking")
router.register(rf"{FACILITY}/categories", views.CategoryViewSet, "beds-category")

urlpatterns = router.urls
