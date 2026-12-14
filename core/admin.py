import functools

from django import forms
from django.contrib import admin
from django.contrib.admin.options import FORMFIELD_FOR_DBFIELD_DEFAULTS
from django.core.exceptions import FieldDoesNotExist
from django.db import models

from .models import ConfiguracionLaboratorio
from .templatetags.formatos import pesos


def _fecha(d):
    return f"{d:%d/%m/%Y}" if d else "—"


class FormatoListaMixin:
    """Listas de Configuración con el formato de la app: fechas `dd/mm/aaaa` y la plata de `columnas_pesos`
    como `$ 1.234,56`; lo que falta, «—». El admin usaría el del locale."""
    columnas_pesos = ()

    def get_list_display(self, request):
        return [self._columna(c) if isinstance(c, str) else c for c in super().get_list_display(request)]

    @functools.cache  # la misma columna en cada llamada: get_sortable_by compara contra get_list_display
    def _columna(self, nombre):
        try:
            campo = self.model._meta.get_field(nombre)
        except FieldDoesNotExist:
            return nombre
        if nombre in self.columnas_pesos:
            formato = pesos
        elif isinstance(campo, models.DateField) and not isinstance(campo, models.DateTimeField):
            formato = _fecha
        else:
            return nombre

        @admin.display(description=campo.verbose_name, ordering=nombre)
        def columna(obj):
            return formato(getattr(obj, nombre))
        columna.__name__ = nombre  # clases field-/column- como las del campo
        return columna

TIPOS = {"svg": "image/svg+xml", "png": "image/png"}


class ConfiguracionForm(forms.ModelForm):
    archivo_logo = forms.FileField(required=False, label="Logo (SVG o PNG)")
    quitar_logo = forms.BooleanField(required=False, label="Quitar el logo actual")

    class Meta:
        model = ConfiguracionLaboratorio
        fields = ["nombre"]

    def clean_archivo_logo(self):
        f = self.cleaned_data["archivo_logo"]
        if f and f.name.rsplit(".", 1)[-1].lower() not in TIPOS:
            raise forms.ValidationError("El logo tiene que ser un archivo SVG o PNG.")
        if f and f.size > 1_000_000:
            raise forms.ValidationError("El logo no puede pesar más de 1 MB.")
        return f

    def save(self, commit=True):
        c = super().save(commit=False)
        f = self.cleaned_data["archivo_logo"]
        if f:
            c.logo = f.read()
            c.logo_tipo = TIPOS[f.name.rsplit(".", 1)[-1].lower()]
        elif self.cleaned_data["quitar_logo"]:
            c.logo, c.logo_tipo = None, ""
        if commit:
            c.save()
        return c


@admin.register(ConfiguracionLaboratorio)
class ConfiguracionLaboratorioAdmin(admin.ModelAdmin):
    form = ConfiguracionForm
    fields = ["nombre", "gama", "archivo_logo", "quitar_logo"]
    radio_fields = {"gama": admin.VERTICAL}

    def has_add_permission(self, request):
        return not ConfiguracionLaboratorio.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


# fechas con el selector del navegador, como en el resto de la app (core se registra antes que las demás)
FORMFIELD_FOR_DBFIELD_DEFAULTS[models.DateField] = {"widget": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

# el menú de la app ya está arriba: sin la segunda barra lateral ni acciones masivas del admin
admin.site.enable_nav_sidebar = False
admin.site.disable_action("delete_selected")
admin.site.index_title = "Configuración"
