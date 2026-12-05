from django.urls import path

from . import views

app_name = "control"
urlpatterns = [
    path("", views.diferencias, name="diferencias"),
    path("<int:pk>/estado/", views.cambiar, name="cambiar"),
]
