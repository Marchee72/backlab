from django.urls import path

from . import views

app_name = "pacientes"
urlpatterns = [
    path("", views.lista, name="lista"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/agregar/", views.agregar, name="agregar"),
    path("<int:pk>/pegar/", views.pegar, name="pegar"),
    path("<int:pk>/cerrar/", views.cerrar, name="cerrar"),
    path("paciente/<int:pk>/orden/", views.orden, name="orden"),
]
