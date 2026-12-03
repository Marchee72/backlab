from django.urls import path

from . import views

app_name = "metricas"
urlpatterns = [
    path("", views.resumen, name="resumen"),
    path("analisis/", views.analisis, name="analisis"),
    path("obra-social/", views.obra_social, name="obra_social"),
    path("matriz/", views.matriz, name="matriz"),
    path("perdidas/", views.perdidas, name="perdidas"),
    path("prestaciones/", views.prestaciones, name="prestaciones"),
    path("atendio/", views.atendio, name="atendio"),
]
