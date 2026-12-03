from django.urls import path

from . import views

app_name = "core"
urlpatterns = [path("logo", views.logo, name="logo")]
