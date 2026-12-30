from django.urls import path
from rest_framework.routers import SimpleRouter

from care_books import ledger_views, online_views, views

FACILITY = r"facility/(?P<facility_external_id>[^/.]+)"

router = SimpleRouter()
for name, viewset in (
    ("config", views.ConfigViewSet),
    ("upi", views.UpiViewSet),
    ("summary", views.SummaryViewSet),
    ("expenses", views.ExpenseViewSet),
    ("payments", views.PaymentViewSet),
    ("cash", views.CashViewSet),
    ("bank", views.BankMoveViewSet),
    ("categories", views.CategoryViewSet),
    ("suppliers", views.SupplierViewSet),
    ("gst", ledger_views.GstViewSet),
    ("online", online_views.OnlineViewSet),
    ("ledger", ledger_views.LedgerViewSet),
    ("ledger-entries", ledger_views.EntryViewSet),
    ("ledger-accounts", ledger_views.AccountViewSet),
):
    router.register(rf"{FACILITY}/{name}", viewset, f"books-{name}")

router.register("my/bills", online_views.MyBillsViewSet, "books-my-bills")

urlpatterns = [path("online/message/", online_views.message), *router.urls]
