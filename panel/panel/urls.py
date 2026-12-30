from django.contrib.auth.views import LogoutView
from django.urls import path
from hospitals import views

urlpatterns = [
    path("", views.hospitals, name="hospitals"),
    path("login/", views.Login.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("hospitals/new/", views.new, name="new"),
    path("hospitals/<uuid:pk>/", views.hospital, name="hospital"),
    path("hospitals/<uuid:pk>/part/", views.set_part, name="set-part"),
    path("hospitals/<uuid:pk>/package/", views.set_package, name="set-package"),
    path("hospitals/<uuid:pk>/code/", views.new_code, name="new-code"),
    path("api/plan/", views.plan, name="plan"),
]
