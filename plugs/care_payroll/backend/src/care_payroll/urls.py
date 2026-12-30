from rest_framework.routers import SimpleRouter

from care_payroll import legal_views, views

FACILITY = r"facility/(?P<facility_external_id>[^/.]+)"

router = SimpleRouter()
for name, viewset in (
    ("config", views.ConfigViewSet),
    ("mine", views.MineViewSet),
    ("attendance", views.AttendanceViewSet),
    ("balances", views.BalanceViewSet),
    ("people", views.PeopleViewSet),
    ("salaries", views.SalaryViewSet),
    ("lines", views.LineViewSet),
    ("adjustments", views.AdjustmentViewSet),
    ("months", views.MonthViewSet),
    ("payslips", views.PayslipViewSet),
    ("legal", legal_views.LegalViewSet),
    ("rates", legal_views.RateViewSet),
    ("details", legal_views.DetailsViewSet),
):
    router.register(rf"{FACILITY}/{name}", viewset, f"payroll-{name}")

urlpatterns = router.urls
