from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from simple_history.admin import SimpleHistoryAdmin

from .models import ExcepcionUB, ItemTurner, NomencladorTurner, ObraSocial, PracticaNBU, RelacionTurner, ValorUB, VersionNBU


@admin.register(VersionNBU)
class VersionNBUAdmin(SimpleHistoryAdmin):
    list_display = ('nombre', 'base')
    readonly_fields = ('ver_practicas',)

    @admin.display(description='Prácticas')
    def ver_practicas(self, obj):
        if not obj.pk:
            return '-'
        url = reverse('admin:precios_practicanbu_changelist') + f'?version__id__exact={obj.pk}'
        return format_html('<a href="{}">Ver prácticas ({})</a>', url, obj.practicas.count())


@admin.register(PracticaNBU)
class PracticaNBUAdmin(SimpleHistoryAdmin):
    list_display = ('codigo', 'descripcion', 'ub', 'version')
    list_filter = ('version',)
    search_fields = ('codigo', 'descripcion')


@admin.register(ObraSocial)
class ObraSocialAdmin(SimpleHistoryAdmin):
    list_display = ('codigo', 'nombre', 'grupo', 'version_nbu', 'regla_autorizacion', 'activa')
    list_filter = ('grupo', 'activa', 'version_nbu')
    search_fields = ('codigo', 'nombre')


@admin.register(ValorUB)
class ValorUBAdmin(SimpleHistoryAdmin):
    list_display = ('obra_social', 'valor', 'desde')
    list_filter = ('obra_social',)


@admin.register(ExcepcionUB)
class ExcepcionUBAdmin(SimpleHistoryAdmin):
    list_display = ('obra_social', 'codigo_nbu', 'ub', 'precio_fijo', 'desde')
    search_fields = ('codigo_nbu',)


@admin.register(RelacionTurner)
class RelacionTurnerAdmin(SimpleHistoryAdmin):
    list_display = ('codigo_factura', 'codigo_turner', 'componentes', 'costo_estimado', 'nota')
    search_fields = ('codigo_factura', 'codigo_turner')


@admin.register(NomencladorTurner)
class NomencladorTurnerAdmin(admin.ModelAdmin):
    list_display = ('fecha', 'archivo')


@admin.register(ItemTurner)
class ItemTurnerAdmin(admin.ModelAdmin):
    list_display = ('codigo', 'analisis', 'precio', 'nbu', 'nomenclador')
    list_filter = ('nomenclador',)
    search_fields = ('codigo', 'analisis', 'nbu')
