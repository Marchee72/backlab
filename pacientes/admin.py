from django.contrib import admin

from .models import Derivacion, PacientePresentado, Presentacion


# Válvula de escape para corregir cargas a mano; la búsqueda no usa nombres de pacientes.
@admin.register(Presentacion)
class PresentacionAdmin(admin.ModelAdmin):
    fields = ["fecha", "cerrada", "nota"]
    list_display = ["fecha", "nota", "cerrada"]
    list_filter = ["cerrada"]
    search_fields = ["nota"]
    date_hierarchy = "fecha"


@admin.register(PacientePresentado)
class PacientePresentadoAdmin(admin.ModelAdmin):
    fields = ["presentacion", "obra_social", "nombre", "autorizacion", "orden_manual", "atendio", "total_presentado", "notas"]
    list_display = ["presentacion", "obra_social", "nombre", "autorizacion", "atendio", "total_presentado"]
    list_select_related = ["presentacion", "obra_social"]
    list_filter = ["presentacion"]
    search_fields = ["obra_social__grupo", "obra_social__codigo"]
    raw_id_fields = ["presentacion"]


@admin.register(Derivacion)
class DerivacionAdmin(admin.ModelAdmin):
    fields = ["paciente", "laboratorio", "fecha", "analisis", "codigo_turner", "documento", "importe", "incluye_iva"]
    list_display = ["fecha", "laboratorio", "documento", "analisis", "codigo_turner", "importe", "incluye_iva"]
    list_filter = ["laboratorio"]
    search_fields = ["documento", "analisis", "codigo_turner"]
    raw_id_fields = ["paciente"]
    date_hierarchy = "fecha"
