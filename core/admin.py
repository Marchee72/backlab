from django import forms
from django.contrib import admin
from django.contrib.admin.options import FORMFIELD_FOR_DBFIELD_DEFAULTS
from django.db import models

from .models import ConfiguracionLaboratorio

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
    fields = ["nombre", "archivo_logo", "quitar_logo"]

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
