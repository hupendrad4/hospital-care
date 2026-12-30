from rest_framework.routers import SimpleRouter

from care_ambulance import views

FACILITY = r"facility/(?P<facility_external_id>[^/.]+)"

router = SimpleRouter()
for name, viewset in (
    ("config", views.ConfigViewSet),
    ("board", views.BoardViewSet),
    ("mine", views.MineViewSet),
    ("trips", views.TripViewSet),
    ("visits", views.VisitViewSet),
    ("vehicles", views.VehicleViewSet),
    ("crew", views.CrewViewSet),
    ("prices", views.PriceViewSet),
    ("history", views.HistoryViewSet),
):
    router.register(rf"{FACILITY}/{name}", viewset, f"ambulance-{name}")

urlpatterns = router.urls
