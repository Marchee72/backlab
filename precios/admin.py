from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import ExcepcionUB, ObraSocial, PracticaNBU, ValorUB, VersionNBU


class PracticaInline(admin.TabularInline):
    model = PracticaNBU
    extra = 0
    show_change_link = True


@admin.register(VersionNBU)
class VersionNBUAdmin(SimpleHistoryAdmin):
    list_display = ('nombre', 'base')
    inlines = [PracticaInline]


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
