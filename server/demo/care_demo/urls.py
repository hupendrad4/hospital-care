from django.urls import path

from care_demo.views import SignInView

urlpatterns = [path("sign-in/", SignInView.as_view(), name="demo-sign-in")]
