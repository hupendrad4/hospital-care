from django.urls import path
from rest_framework.routers import SimpleRouter

from care_opd import tv, views

FACILITY = r"facility/(?P<facility_external_id>[^/.]+)"

router = SimpleRouter()
for name, viewset in (
    ("config", views.ConfigViewSet),
    ("today", views.TodayViewSet),
    ("bookings", views.BookingViewSet),
    ("online_fees", views.OnlineFeeViewSet),
    ("tokens", views.TokenViewSet),
    ("walk_in", views.WalkInViewSet),
    ("screens", views.ScreenViewSet),
    ("doctors", views.DoctorViewSet),
):
    router.register(rf"{FACILITY}/{name}", viewset, f"opd-{name}")

urlpatterns = [
    path("tv/<str:key>/", tv.page, name="opd-tv"),
    path("tv/<str:key>/data/", tv.data, name="opd-tv-data"),
    *router.urls,
]
