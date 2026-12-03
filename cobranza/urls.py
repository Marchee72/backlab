from django.urls import path

from . import views

app_name = "cobranza"
urlpatterns = [
    path("subir/", views.subir, name="subir"),
    path("vista-previa/", views.vista_previa, name="vista_previa"),
    path("crear-obra-social/", views.crear_obra_social, name="crear_obra_social"),
    path("confirmar/", views.confirmar, name="confirmar"),
    path("factura/<int:pk>/", views.factura, name="factura"),
    path("factura/<int:pk>/excepcion/<str:codigo>/", views.crear_excepcion, name="crear_excepcion"),
    path("factura/<int:pk>/error-ctb/<str:codigo>/", views.error_ctb, name="error_ctb"),
]
