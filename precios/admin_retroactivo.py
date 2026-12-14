"""Configuración: un cambio que toca meses pasados no se guarda hasta que se elige «desde hoy» o «corregir»."""
from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.forms.models import BaseInlineFormSet, model_to_dict
from django.forms.utils import ErrorList
from django.utils import timezone
from simple_history.utils import update_change_reason

from .retroactivo import aviso_borrar, cambio_de_form, guardar_desde_hoy

ELECCIONES = {"desde_hoy", "corregir"}


def _pedir_confirmacion(request, cambios):
    """La elección vale solo para los cambios que mostró el panel: con otro (doble envío, algo editado después,
    un cambio que tapaba un error común) o sin elección, deja los cambios para el panel y frena el guardado."""
    if not cambios:
        return
    # todos al panel, aunque estos ya estén vistos: si otra parte del formulario frena, se muestran juntos
    request.cambios_retro = [*getattr(request, "cambios_retro", []), *cambios]
    vistos = set(request.POST.getlist("_retro_visto"))
    if request.POST.get("_retro") not in ELECCIONES or not {c.firma for c in cambios} <= vistos:
        raise ValidationError("Pide confirmación abajo.", code="retroactivo")


def _es_retro(error):
    datos = error.data if isinstance(error, ErrorList) else [error]
    return all(getattr(e, "code", None) == "retroactivo" for e in datos)


def _contexto_retro(request, context):
    """El panel «Antes de guardar» y, sin la pregunta pendiente, los errores de verdad."""
    cambios = getattr(request, "cambios_retro", [])
    if cambios:
        context["cambios_retro"] = cambios
        context["permite_desde_hoy"] = any(c.permite_desde_hoy for c in cambios)
        context["todos_desde_hoy"] = all(c.permite_desde_hoy for c in cambios)
        context["hoy"] = timezone.localdate()
        # una confirmación pendiente no es «corrija los errores»
        errores = context.get("errors")
        context["errors"] = [e for e in (errores.data if errores else []) if not _es_retro(e)]


class FormRetroactivo(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.is_bound and getattr(getattr(self, "_request", None), "revirtiendo", False):
            # revertir desde Historial: la versión vieja se compara con lo que hay hoy, no consigo misma
            actual = type(self.instance)._default_manager.get(pk=self.instance.pk)
            self.initial = model_to_dict(actual, self._meta.fields, self._meta.exclude)

    def _post_clean(self):
        super()._post_clean()  # ya copió lo nuevo sobre la instancia
        request = getattr(self, "_request", None)
        if request is None or self._errors or not self.has_changed():
            return
        self._cambio = cambio_de_form(self, timezone.localdate())
        try:
            _pedir_confirmacion(request, [self._cambio] if self._cambio else [])
        except ValidationError as e:
            self.add_error(None, e)


class FormsetRetroactivo(BaseInlineFormSet):
    def clean(self):
        super().clean()
        request = getattr(self, "_request", None)
        if request is None:
            return
        hoy, cambios, fila_de_hoy = timezone.localdate(), [], False
        for form in self.forms:
            # full_clean ignora los errores de las filas a borrar, así que se revisan acá
            borrar = self.can_delete and self._should_delete_form(form)
            if not borrar and not (form.has_changed() and form.is_valid()):
                continue
            fila_de_hoy |= not borrar and form.cleaned_data.get("desde") == hoy
            form._cambio = cambio_de_form(form, hoy, borrar=borrar)
            if form._cambio:
                cambios.append(form._cambio)
        _pedir_confirmacion(request, cambios)
        # «desde hoy» crearía otra fila de hoy al lado de la que se está cargando
        if fila_de_hoy and request.POST.get("_retro") == "desde_hoy" and any(c.permite_desde_hoy for c in cambios):
            raise ValidationError(
                "Ya hay una fila desde hoy en este guardado: poné el valor nuevo ahí o elegí «Corregir un error de carga».")


class InlineRetroactivo(admin.TabularInline):
    formset = FormsetRetroactivo


class ConfirmaRetroactivoMixin:
    form = FormRetroactivo

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        form._request = request  # la clase es nueva en cada pedido
        return form

    def get_formsets_with_inlines(self, request, obj=None):
        for formset, inline in super().get_formsets_with_inlines(request, obj):
            formset._request = request
            yield formset, inline

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        _contexto_retro(request, context)
        return super().render_change_form(request, context, add, change, form_url, obj)

    # revertir desde Historial (simple_history) también es un cambio: misma pregunta
    def history_form_view(self, request, *args, **kwargs):
        request.revirtiendo = True
        return super().history_form_view(request, *args, **kwargs)

    def render_history_view(self, request, template, context, **kwargs):
        _contexto_retro(request, context)
        return super().render_history_view(request, template, context, **kwargs)

    def render_delete_form(self, request, context):
        context["aviso_retro"] = aviso_borrar(context["object"], timezone.localdate())
        return super().render_delete_form(request, context)

    def delete_model(self, request, obj):
        if aviso_borrar(obj, timezone.localdate()):
            obj._change_reason = "corrección"
        super().delete_model(request, obj)

    def _desde_hoy(self, request, obj, cambio):
        """Guarda «desde hoy» si corresponde y devuelve la fila de hoy; si no, marca la corrección (None: guardado común)."""
        if cambio and cambio.permite_desde_hoy and request.POST.get("_retro") == "desde_hoy":
            nuevo = guardar_desde_hoy(obj, timezone.localdate())
            update_change_reason(nuevo, "desde hoy")
            return nuevo
        if cambio:
            obj._change_reason = "corrección"
        return None

    def save_model(self, request, obj, form, change):
        request.guardado_desde_hoy = self._desde_hoy(request, obj, getattr(form, "_cambio", None))
        if not request.guardado_desde_hoy:
            super().save_model(request, obj, form, change)  # SimpleHistoryAdmin anota el usuario

    # «desde hoy» no tocó la fila abierta: el registro y el aviso nombran la de hoy
    def log_change(self, request, obj, message):
        return super().log_change(request, getattr(request, "guardado_desde_hoy", None) or obj, message)

    def response_change(self, request, obj):
        return super().response_change(request, getattr(request, "guardado_desde_hoy", None) or obj)

    def save_formset(self, request, form, formset, change):
        cambios = {id(f.instance): getattr(f, "_cambio", None) for f in formset.forms}
        instancias = formset.save(commit=False)
        for obj in formset.deleted_objects:
            if cambios.get(id(obj)):
                obj._change_reason = "corrección"
            obj.delete()
        for obj in instancias:
            if not self._desde_hoy(request, obj, cambios.get(id(obj))):
                obj.save()
        formset.save_m2m()
