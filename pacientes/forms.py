from django import forms
from django.forms import formset_factory

from cobranza.estados import parsear_importe

from .models import Derivacion, PacientePresentado


class DocumentoForm(forms.Form):
    laboratorio = forms.ChoiceField(choices=Derivacion.LABORATORIOS)
    documento = forms.CharField(max_length=60)
    fecha = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))


class FilaForm(forms.Form):
    paciente = forms.ModelChoiceField(queryset=PacientePresentado.objects.none(), required=False)
    analisis = forms.CharField(max_length=255)
    codigo_turner = forms.CharField(max_length=30, required=False)
    importe = forms.CharField(max_length=30)
    incluye_iva = forms.BooleanField(required=False)

    def __init__(self, *args, pacientes=None, **kw):
        super().__init__(*args, **kw)
        self.fields["paciente"].queryset = pacientes
        self.fields["paciente"].label_from_instance = lambda p: f"{p.nombre} ({p.presentacion.fecha:%d/%m/%Y})"

    def clean_importe(self):
        try:
            return parsear_importe(self.cleaned_data["importe"])
        except ValueError as e:
            raise forms.ValidationError(str(e))


FilasFormSet = formset_factory(FilaForm, extra=5)  # filas vacías se ignoran (empty_permitted)
