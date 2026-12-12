from datetime import date
from decimal import Decimal

from django.forms import inlineformset_factory, modelform_factory

from precios.models import (
    CostoDerivacion,
    ExcepcionUB,
    ObraSocial,
    PracticaNBU,
    RelacionTurner,
    ValorUB,
    VersionNBU,
)
from precios.retroactivo import aviso_borrar, cambio_de_form, guardar_desde_hoy
from precios.servicios import precio_esperado

HOY = date(2026, 12, 12)


def formulario(obj, **cambios):
    """ModelForm ya validado sobre `obj` (o alta, si no tiene pk) con sus valores y `cambios` encima."""
    modelo = type(obj)
    campos = [f.name for f in modelo._meta.fields if f.editable and not f.primary_key]
    datos = {}
    for nombre in campos:
        valor = cambios.get(nombre, modelo._meta.get_field(nombre).value_from_object(obj))
        datos[nombre] = "" if valor is None else valor
    form = modelform_factory(modelo, fields=campos)(data=datos, instance=obj)
    assert form.is_valid(), form.errors
    return form


def valor_de(os, valor="1250", desde=date(2026, 11, 1)):
    return ValorUB.objects.create(obra_social=os, valor=Decimal(valor), desde=desde)


def test_editar_el_vigente_permite_desde_hoy(os_prueba):
    c = cambio_de_form(formulario(valor_de(os_prueba), valor="1400"), HOY)
    assert c.permite_desde_hoy
    assert c.texto == f"Valor U.B. de {os_prueba}: $ 1.250,00 → $ 1.400,00 (vigente desde 01/11/2026)"


def test_editar_uno_reemplazado_solo_corrige(os_prueba):
    viejo = valor_de(os_prueba)
    valor_de(os_prueba, "1300", date(2026, 12, 1))
    c = cambio_de_form(formulario(viejo, valor="1400"), HOY)
    assert not c.permite_desde_hoy
    assert "$ 1.250,00 → $ 1.400,00" in c.texto


def test_cambiar_la_fecha_es_correccion(os_prueba):
    c = cambio_de_form(formulario(valor_de(os_prueba), desde=date(2026, 11, 5)), HOY)
    assert not c.permite_desde_hoy
    assert "11/2026" in c.texto


def test_pasar_la_fecha_al_pasado_o_sacarla_de_ahi_es_correccion(os_prueba):
    futuro = valor_de(os_prueba, desde=date(2027, 1, 1))
    c = cambio_de_form(formulario(futuro, desde=date(2026, 10, 1)), HOY)
    assert not c.permite_desde_hoy and "10/2026" in c.texto
    pasado = valor_de(os_prueba, desde=date(2026, 9, 1))
    c = cambio_de_form(formulario(pasado, desde=date(2027, 2, 1)), HOY)
    assert not c.permite_desde_hoy and "09/2026" in c.texto


def test_alta_con_fecha_pasada_avisa(os_prueba):
    alta = ValorUB(obra_social=os_prueba, valor=Decimal("1400"), desde=date(2026, 11, 1))
    c = cambio_de_form(formulario(alta), HOY)
    assert not c.permite_desde_hoy
    assert c.texto == "Cambia los números desde 11/2026"


def test_renglon_extra_en_blanco_no_pregunta(os_prueba):
    formset = inlineformset_factory(ObraSocial, ValorUB, fields=("valor", "desde"), extra=1)
    prefijo = formset.get_default_prefix()
    datos = {f"{prefijo}-TOTAL_FORMS": "1", f"{prefijo}-INITIAL_FORMS": "0"}
    (blanco,) = formset(data=datos, instance=os_prueba).forms
    assert blanco.is_valid() and blanco.cleaned_data == {}
    assert cambio_de_form(blanco, HOY) is None


def test_fecha_hoy_o_futura_no_pregunta(os_prueba):
    for desde in (HOY, date(2027, 1, 1)):
        assert cambio_de_form(formulario(ValorUB(obra_social=os_prueba, valor=1, desde=desde)), HOY) is None
        v = valor_de(os_prueba, desde=desde)
        assert cambio_de_form(formulario(v, valor="1400"), HOY) is None
        assert aviso_borrar(v, HOY) is None


def test_solo_la_nota_no_pregunta(os_prueba):
    r = RelacionTurner.objects.create(codigo_factura="9999")
    costo = CostoDerivacion.objects.create(relacion=r, importe=Decimal("500"), desde=date(2026, 11, 1))
    assert cambio_de_form(formulario(costo, nota="factura A-1"), HOY) is None


def test_sin_fecha_avisa(db):
    version = VersionNBU.objects.create(nombre="TEST")
    p = PracticaNBU.objects.create(version=version, codigo="999999", ub=Decimal("2"))
    c = cambio_de_form(formulario(p, ub="3"), HOY)
    assert not c.permite_desde_hoy and "meses anteriores" in c.texto
    assert cambio_de_form(formulario(PracticaNBU.objects.get(pk=p.pk), descripcion="otra"), HOY) is None


def test_alta_sin_fecha_no_pregunta(db):
    version = VersionNBU.objects.create(nombre="TEST")
    alta = ObraSocial(codigo="T2", nombre="Nueva", version_nbu=version)
    assert cambio_de_form(formulario(alta), HOY) is None


def test_borrar_avisa(os_prueba):
    v = valor_de(os_prueba)
    c = cambio_de_form(formulario(v), HOY, borrar=True)
    assert not c.permite_desde_hoy and c.texto == "Cambia los números desde 11/2026"
    assert aviso_borrar(v, HOY) == c
    assert "meses anteriores" in aviso_borrar(os_prueba, HOY).texto


def test_excepcion_de_igual_fecha_manda_la_ultima_cargada(os_prueba):
    clave = dict(obra_social=os_prueba, codigo_nbu="999999", desde=date(2026, 11, 1))
    primera = ExcepcionUB.objects.create(ub=Decimal("2.5"), **clave)
    segunda = ExcepcionUB.objects.create(ub=Decimal("3"), **clave)
    assert not cambio_de_form(formulario(primera, ub="4"), HOY).permite_desde_hoy
    c = cambio_de_form(formulario(segunda, ub="", precio_fijo="1000"), HOY)
    assert c.permite_desde_hoy
    assert "3 U.B. → $ 1.000,00" in c.texto


def test_guardar_desde_hoy_deja_el_viejo_y_crea_uno(os_prueba):
    ub = Decimal("2")
    PracticaNBU.objects.create(version=os_prueba.version_nbu, codigo="999999", ub=ub)
    v = valor_de(os_prueba)
    v.valor = Decimal("1400")
    nuevo = guardar_desde_hoy(v, HOY)
    assert nuevo.pk != v.pk
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1250")
    assert (nuevo.valor, nuevo.desde) == (Decimal("1400"), HOY)
    # el pasado no cambia
    assert precio_esperado(os_prueba, "999999", date(2026, 11, 20)) == (ub * Decimal("1250")).quantize(Decimal("0.01"))
    assert precio_esperado(os_prueba, "999999", HOY) == (ub * Decimal("1400")).quantize(Decimal("0.01"))


def test_guardar_desde_hoy_con_uno_de_hoy_lo_actualiza(os_prueba):  # Review Focus 2
    v = valor_de(os_prueba)
    de_hoy = valor_de(os_prueba, "1300", HOY)
    v.valor = Decimal("1400")
    nuevo = guardar_desde_hoy(v, HOY)
    assert nuevo.pk == de_hoy.pk
    assert list(ValorUB.objects.filter(obra_social=os_prueba, desde=HOY).values_list("valor", flat=True)) == [
        Decimal("1400")
    ]
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1250")


def test_guardar_desde_hoy_copia_la_nota(os_prueba):
    exc = ExcepcionUB.objects.create(
        obra_social=os_prueba, codigo_nbu="999999", ub=Decimal("2"), desde=date(2026, 11, 1)
    )
    exc.ub, exc.precio_fijo, exc.nota = None, Decimal("1000"), "acuerdo"
    nuevo = guardar_desde_hoy(exc, HOY)
    nuevo.refresh_from_db()
    assert (nuevo.ub, nuevo.precio_fijo, nuevo.nota, nuevo.desde) == (None, Decimal("1000"), "acuerdo", HOY)
