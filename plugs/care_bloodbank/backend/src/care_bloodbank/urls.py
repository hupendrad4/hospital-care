from rest_framework.routers import SimpleRouter

from care_bloodbank import views

FACILITY = r"facility/(?P<facility_external_id>[^/.]+)"

router = SimpleRouter()
for name, viewset in (
    ("config", views.ConfigViewSet),
    ("people", views.PeopleViewSet),
    ("settings", views.SettingsViewSet),
    ("stock", views.StockViewSet),
    ("units", views.UnitViewSet),
    ("requests", views.RequestViewSet),
    ("visits", views.VisitViewSet),
    ("samples", views.SampleViewSet),
    ("groups", views.GroupTestViewSet),
    ("matches", views.CrossMatchViewSet),
    ("issues", views.IssueViewSet),
    ("donors", views.DonorViewSet),
    ("report", views.ReportViewSet),
):
    router.register(rf"{FACILITY}/{name}", viewset, f"bloodbank-{name}")

urlpatterns = router.urls
