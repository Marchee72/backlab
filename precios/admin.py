from django.contrib import admin
from django.db.models import F, OuterRef, Subquery, Value
from django.db.models.functions import Coalesce
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html
from simple_history.admin import SimpleHistoryAdmin

from core.admin import FormatoListaMixin
from core.templatetags.formatos import pesos

from .admin_retroactivo import ConfirmaRetroactivoMixin, InlineRetroactivo

from .models import (
    CostoDerivacion, ExcepcionUB, ItemTurner, NomencladorTurner, ObraSocial, PracticaNBU, RelacionTurner, TipoAnalisis,
    ValorUB, VersionNBU, VersionNBUObraSocial)


def _vigente(modelo, fk, campo, hoy):
    """`campo` de la fila de `modelo` vigente en `hoy` (mayor `desde <= hoy`) para la fila externa."""
    return Subquery(modelo.objects.filter(**{fk: OuterRef('pk')}, desde__lte=hoy).order_by('-desde').values(campo)[:1])


@admin.register(VersionNBU)
class VersionNBUAdmin(ConfirmaRetroactivoMixin, SimpleHistoryAdmin):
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
class PracticaNBUAdmin(ConfirmaRetroactivoMixin, SimpleHistoryAdmin):
    fields = ('version', 'codigo', 'descripcion', 'ub')
    list_display = ('codigo', 'descripcion', 'ub', 'version')
    list_filter = ('version',)
    search_fields = ('codigo', 'descripcion')


class VersionNBUObraSocialInline(InlineRetroactivo):
    model = VersionNBUObraSocial
    extra = 1
    ordering = ('-desde',)


class ValorUBInline(InlineRetroactivo):
    model = ValorUB
    extra = 1
    ordering = ('-desde',)


@admin.register(ObraSocial)
class ObraSocialAdmin(ConfirmaRetroactivoMixin, SimpleHistoryAdmin):
    inlines = [VersionNBUObraSocialInline, ValorUBInline]
    fields = ('nombre', 'codigo', 'grupo', 'version_nbu', 'regla_autorizacion', 'activa')
    list_display = ('codigo', 'nombre', 'grupo', 'nbu_hoy', 'ub_hoy', 'ub_desde', 'activa')
    list_filter = ('grupo', 'activa')
    search_fields = ('codigo', 'nombre')

    def get_queryset(self, request):
        hoy = timezone.localdate()
        return super().get_queryset(request).annotate(
            nbu_hoy=Coalesce(_vigente(VersionNBUObraSocial, 'obra_social', 'version__nombre', hoy), F('version_nbu__nombre')),
            ub_hoy=_vigente(ValorUB, 'obra_social', 'valor', hoy),
            ub_desde=_vigente(ValorUB, 'obra_social', 'desde', hoy))

    @admin.display(description='Versión NBU hoy', ordering='nbu_hoy')
    def nbu_hoy(self, obj):
        return obj.nbu_hoy

    @admin.display(description='Valor U.B. hoy', ordering='ub_hoy')
    def ub_hoy(self, obj):
        return pesos(obj.ub_hoy)

    @admin.display(description='Desde', ordering='ub_desde')
    def ub_desde(self, obj):
        return f'{obj.ub_desde:%d/%m/%Y}' if obj.ub_desde else '—'

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        campo = super().formfield_for_foreignkey(db_field, request, **kwargs)
        if db_field.name == 'version_nbu':
            campo.label = 'Versión NBU inicial'
            campo.help_text = 'Vale antes de la primera versión vigente cargada abajo.'
        return campo


@admin.register(ValorUB)
class ValorUBAdmin(FormatoListaMixin, ConfirmaRetroactivoMixin, SimpleHistoryAdmin):
    columnas_pesos = ('valor',)
    fields = ('obra_social', 'valor', 'desde')
    list_display = ('obra_social', 'valor', 'desde')
    list_filter = ('obra_social',)


@admin.register(ExcepcionUB)
class ExcepcionUBAdmin(FormatoListaMixin, ConfirmaRetroactivoMixin, SimpleHistoryAdmin):
    columnas_pesos = ('precio_fijo',)
    fieldsets = [(None, {'fields': ('obra_social', 'codigo_nbu', 'desde', 'ub', 'precio_fijo', 'nota'),
                         'description': 'Completá U.B. o precio fijo, uno de los dos.'})]
    list_display = ('obra_social', 'codigo_nbu', 'ub', 'precio_fijo', 'desde')
    list_filter = ('obra_social',)
    search_fields = ('codigo_nbu',)


class TipoAnalisisInline(InlineRetroactivo):
    model = TipoAnalisis
    extra = 1
    ordering = ('-desde',)


class CostoDerivacionInline(InlineRetroactivo):
    model = CostoDerivacion
    extra = 1
    ordering = ('-desde',)


class PropioHoyFilter(admin.SimpleListFilter):
    title = 'propio hoy'
    parameter_name = 'propio_hoy'

    def lookups(self, request, model_admin):
        return ('1', 'Sí'), ('0', 'No')

    def queryset(self, request, queryset):
        if self.value() in ('0', '1'):
            return queryset.filter(propio_hoy_a=self.value() == '1')
        return queryset


@admin.register(RelacionTurner)
class RelacionTurnerAdmin(ConfirmaRetroactivoMixin, SimpleHistoryAdmin):
    fields = ('codigo_factura', 'codigo_turner', 'componentes', 'nota')
    list_display = ('codigo_factura', 'propio_hoy', 'codigo_turner', 'componentes', 'costo_manual_hoy', 'nota')
    list_filter = (PropioHoyFilter,)
    inlines = [TipoAnalisisInline, CostoDerivacionInline]

    def get_queryset(self, request):
        hoy = timezone.localdate()
        return super().get_queryset(request).annotate(
            propio_hoy_a=Coalesce(_vigente(TipoAnalisis, 'relacion', 'propio', hoy), Value(False)),
            costo_hoy=_vigente(CostoDerivacion, 'relacion', 'importe', hoy))

    @admin.display(description='Propio hoy', boolean=True, ordering='propio_hoy_a')
    def propio_hoy(self, obj):
        return obj.propio_hoy_a

    @admin.display(description='Costo manual hoy', ordering='costo_hoy')
    def costo_manual_hoy(self, obj):
        return pesos(obj.costo_hoy)
    search_fields = ('codigo_factura', 'codigo_turner')


@admin.register(NomencladorTurner)
class NomencladorTurnerAdmin(FormatoListaMixin, ConfirmaRetroactivoMixin, admin.ModelAdmin):
    list_display = ('fecha', 'archivo')


@admin.register(ItemTurner)
class ItemTurnerAdmin(FormatoListaMixin, ConfirmaRetroactivoMixin, admin.ModelAdmin):
    columnas_pesos = ('precio',)
    fieldsets = [(None, {'fields': ('nomenclador', 'codigo', 'analisis', 'precio', 'nbu')}),
                 ('Detalle técnico', {'fields': ('metodo', 'proceso', 'material', 'condicion', 'demora', 'orden')})]
    list_display = ('codigo', 'analisis', 'precio', 'nbu', 'nomenclador')
    list_filter = ('nomenclador',)
    search_fields = ('codigo', 'analisis', 'nbu')
