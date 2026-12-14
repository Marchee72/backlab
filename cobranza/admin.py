from django.contrib import admin

from core.admin import FormatoListaMixin

from .models import Movimiento


# Válvula de escape para corregir un movimiento cargado a mano por error.
@admin.register(Movimiento)
class MovimientoAdmin(FormatoListaMixin, admin.ModelAdmin):
    columnas_pesos = ["importe"]
    fieldsets = [(None, {"fields": ["tipo", "fecha", "importe", "porcentaje", "concepto"]}),
                 ("Referencias", {"fields": ["remito", "factura", "recibo", "creado_por", "profesional_codigo", "os_codigo", "nota"]})]
    list_display = ["fecha", "tipo", "remito", "os_codigo", "importe", "porcentaje", "concepto", "creado_por"]
    list_filter = ["fecha", "tipo"]
    search_fields = ["remito", "os_codigo", "concepto", "nota"]
    raw_id_fields = ["factura", "recibo", "creado_por"]
