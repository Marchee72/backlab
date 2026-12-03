from django.urls import path

from . import views

app_name = "precios"
urlpatterns = [
    path("presupuesto/", views.presupuesto, name="presupuesto"),
    path("turner/", views.subir_turner, name="subir_turner"),
    path("turner/confirmar/", views.confirmar_turner, name="confirmar_turner"),
]
