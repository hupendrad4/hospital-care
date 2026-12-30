from rest_framework.routers import SimpleRouter

from care_kitchen import views

FACILITY = r"facility/(?P<facility_external_id>[^/.]+)"

router = SimpleRouter()
for name, viewset in (
    ("config", views.ConfigViewSet),
    ("list", views.ListViewSet),
    ("trays", views.TrayViewSet),
    ("visits", views.VisitViewSet),
    ("extras", views.ExtraViewSet),
    ("setup", views.SetupViewSet),
    ("diets", views.DietViewSet),
    ("meals", views.MealViewSet),
):
    router.register(rf"{FACILITY}/{name}", viewset, f"kitchen-{name}")

urlpatterns = router.urls
