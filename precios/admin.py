from django.contrib import admin
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from simple_history.admin import SimpleHistoryAdmin

from .models import (
    CostoDerivacion, ExcepcionUB, ItemTurner, NomencladorTurner, ObraSocial, PracticaNBU, RelacionTurner, TipoAnalisis,
    ValorUB, VersionNBU, VersionNBUObraSocial)
from .turner import es_propio


@admin.register(VersionNBU)
class VersionNBUAdmin(SimpleHistoryAdmin):
    list_display = ('nombre', 'base')
    fields = ('nombre', 'base', 'ver_practicas')
    readonly_fields = ('ver_practicas',)

    def get_fields(self, request, obj=None):
        return self.fields if obj else self.fields[:2]  # sin guardar no hay prácticas que ver

    @admin.display(description='Prácticas')
    def ver_practicas(self, obj):
        if not obj.pk:
            return '-'
        url = reverse('admin:precios_practicanbu_changelist') + f'?version__id__exact={obj.pk}'
        return format_html('<a href="{}" target="_top">Ver prácticas ({})</a>', url, obj.practicas.count())


@admin.register(PracticaNBU)
class PracticaNBUAdmin(SimpleHistoryAdmin):
    fields = ('version', 'codigo', 'descripcion', 'ub')
    list_display = ('codigo', 'descripcion', 'ub', 'version')
    list_filter = ('version',)
    search_fields = ('codigo', 'descripcion')


class VersionNBUObraSocialInline(admin.TabularInline):
    model = VersionNBUObraSocial
    extra = 1
    ordering = ('-desde',)


class ValorUBInline(admin.TabularInline):
    model = ValorUB
    extra = 1
    ordering = ('-desde',)


@admin.register(ObraSocial)
class ObraSocialAdmin(SimpleHistoryAdmin):
    inlines = [VersionNBUObraSocialInline, ValorUBInline]
    fields = ('nombre', 'codigo', 'grupo', 'version_nbu', 'regla_autorizacion', 'activa')
    list_display = ('codigo', 'nombre', 'grupo', 'version_nbu', 'regla_autorizacion', 'activa')
    list_filter = ('grupo', 'activa', 'version_nbu')
    search_fields = ('codigo', 'nombre')

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        campo = super().formfield_for_foreignkey(db_field, request, **kwargs)
        if db_field.name == 'version_nbu':
            campo.label = 'Versión NBU inicial'
            campo.help_text = 'Vale antes de la primera versión vigente cargada abajo.'
        return campo


@admin.register(ValorUB)
class ValorUBAdmin(SimpleHistoryAdmin):
    fields = ('obra_social', 'valor', 'desde')
    list_display = ('obra_social', 'valor', 'desde')
    list_filter = ('obra_social',)


@admin.register(ExcepcionUB)
class ExcepcionUBAdmin(SimpleHistoryAdmin):
    fieldsets = [(None, {'fields': ('obra_social', 'codigo_nbu', 'desde', 'ub', 'precio_fijo', 'nota'),
                         'description': 'Completá U.B. o precio fijo, uno de los dos.'})]
    list_display = ('obra_social', 'codigo_nbu', 'ub', 'precio_fijo', 'desde')
    search_fields = ('codigo_nbu',)


class TipoAnalisisInline(admin.TabularInline):
    model = TipoAnalisis
    extra = 1
    ordering = ('-desde',)


class CostoDerivacionInline(admin.TabularInline):
    model = CostoDerivacion
    extra = 1
    ordering = ('-desde',)


@admin.register(RelacionTurner)
class RelacionTurnerAdmin(SimpleHistoryAdmin):
    fields = ('codigo_factura', 'codigo_turner', 'componentes', 'nota')
    list_display = ('codigo_factura', 'propio_hoy', 'codigo_turner', 'componentes', 'nota')
    inlines = [TipoAnalisisInline, CostoDerivacionInline]

    @admin.display(description='Propio hoy', boolean=True)
    def propio_hoy(self, obj):
        return es_propio({obj.codigo_factura: [(t.desde, t.propio) for t in obj.tipos.order_by('-desde')]},
                         obj.codigo_factura, timezone.localdate())
    search_fields = ('codigo_factura', 'codigo_turner')


@admin.register(NomencladorTurner)
class NomencladorTurnerAdmin(admin.ModelAdmin):
    list_display = ('fecha', 'archivo')


@admin.register(ItemTurner)
class ItemTurnerAdmin(admin.ModelAdmin):
    fieldsets = [(None, {'fields': ('nomenclador', 'codigo', 'analisis', 'precio', 'nbu')}),
                 ('Detalle técnico', {'fields': ('metodo', 'proceso', 'material', 'condicion', 'demora', 'orden')})]
    list_display = ('codigo', 'analisis', 'precio', 'nbu', 'nomenclador')
    list_filter = ('nomenclador',)
    search_fields = ('codigo', 'analisis', 'nbu')
