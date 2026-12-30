from rest_framework.routers import SimpleRouter

from care_shifts import views

FACILITY = r"facility/(?P<facility_external_id>[^/.]+)"

router = SimpleRouter()
for name, viewset in (
    ("config", views.ConfigViewSet),
    ("today", views.TodayViewSet),
    ("mine", views.MineViewSet),
    ("week", views.WeekViewSet),
    ("duties", views.DutyViewSet),
    ("leave", views.LeaveViewSet),
    ("types", views.ShiftTypeViewSet),
    ("needs", views.NeedViewSet),
):
    router.register(rf"{FACILITY}/{name}", viewset, f"shifts-{name}")

urlpatterns = router.urls
