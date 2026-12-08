from django.urls import path

from . import views

app_name = "cobranza"
urlpatterns = [
    path("subir/", views.subir, name="subir"),
    path("vista-previa/", views.vista_previa, name="vista_previa"),
    path("crear-obra-social/", views.crear_obra_social, name="crear_obra_social"),
    path("confirmar/", views.confirmar, name="confirmar"),
    path("recibos/subir/", views.subir_recibo, name="subir_recibo"),
    path("recibos/vista-previa/", views.vista_previa_recibo, name="vista_previa_recibo"),
    path("recibos/confirmar/", views.confirmar_recibo, name="confirmar_recibo"),
    path("", views.facturas, name="facturas"),
    path("factura/<int:pk>/", views.factura, name="factura"),
    path("factura/<int:pk>/movimiento/", views.movimiento, name="movimiento"),
    path("factura/<int:pk>/renglon/<int:renglon>/derivada/", views.alternar_derivada, name="alternar_derivada"),
    path("factura/<int:pk>/datos/", views.factura_datos, name="factura_datos"),
    path("factura/<int:pk>/excepcion/<str:codigo>/", views.crear_excepcion, name="crear_excepcion"),
    path("factura/<int:pk>/error-ctb/<str:codigo>/", views.error_ctb, name="error_ctb"),
]
