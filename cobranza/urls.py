from django.urls import path

from . import views

app_name = "cobranza"
urlpatterns = [
    path("subir/", views.subir, name="subir"),
    path("vista-previa/", views.vista_previa, name="vista_previa"),
    path("crear-obra-social/", views.crear_obra_social, name="crear_obra_social"),
    path("confirmar/", views.confirmar, name="confirmar"),
]
