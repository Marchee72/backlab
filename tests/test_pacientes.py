from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from cobranza.cargas import cargar_factura, cargar_recibos
from cobranza.estados import estado_de
from cobranza.models import Factura, Prestacion
from control.models import Diferencia
from pacientes.cruce import cerrar_presentacion, cruzar
from pacientes.models import PacientePresentado, Presentacion
from precios.models import ObraSocial

IAPOS = "facturas/112905800.TXT"
OSPAC = "facturas/112913000.TXT"
RECIBO = "recibos/RECIBOS301126-160.pdf"


def _pres():
    return Presentacion.objects.create(fecha=date(2026, 11, 30))


def _pac(pres, os_, aut, nombre="PACIENTE DE PRUEBA", **kw):
    return PacientePresentado.objects.create(presentacion=pres, obra_social=os_, nombre=nombre, autorizacion=aut, **kw)


def _fac(os_, numero, *ordenes, importe="100.00"):
    f = Factura.objects.create(
        numero=numero, profesional_codigo="1", profesional_nombre="X", obra_social=os_, periodo=date(2026, 10, 1),
        total=Decimal(importe) * len(ordenes), a_cargo_afiliado=0, a_cargo_mutual=0, fecha_recepcion=date(2026, 11, 1))
    for i, o in enumerate(ordenes, 1):
        Prestacion.objects.create(factura=f, renglon=i, fecha=date(2026, 10, 2), orden=o, afiliado="1", codigo="0001",
                                  descripcion="d", importe=Decimal(importe))
    return f


@pytest.mark.lento
def test_cruce_igual(subir):
    cargar_factura(subir(IAPOS))
    p = _pac(_pres(), ObraSocial.objects.get(codigo="5800"), "6971246")
    c = cruzar(p)
    assert c.estado == "ENCONTRADO" and c.factura.numero == "70615"
    assert c.liquidado == sum(x.importe for x in Prestacion.objects.filter(orden="000006971246"))
    assert len(c.prestaciones) >= 1


@pytest.mark.lento
def test_cruce_ospac_ultimos6(subir):
    cargar_factura(subir(OSPAC))
    p = _pac(_pres(), ObraSocial.objects.get(codigo="13000"), "C2026228567")
    c = cruzar(p)
    assert c.estado == "ENCONTRADO" and c.factura.numero == "70599"


def test_no_encontrado_y_cierre(os_prueba):
    pres = _pres()
    p = _pac(pres, os_prueba, "6947694", total_presentado=Decimal("500"))
    assert cruzar(p).estado == "NO_ENCONTRADO"
    assert cerrar_presentacion(pres) == 1
    d = Diferencia.objects.get(clave=f"PACIENTE:{p.id}:")
    assert d.tipo == "PACIENTE_NO_ENCONTRADO" and d.paciente == p and d.fecha_limite_reclamo and "PACIENTE DE PRUEBA" not in d.descripcion
    pres.refresh_from_db()
    assert pres.cerrada


def test_cierre_repetido_resuelve_al_aparecer_la_factura(os_prueba):
    pres = _pres()
    p = _pac(pres, os_prueba, "6947694")
    cerrar_presentacion(pres)
    _fac(os_prueba, "9001", "000006947694")
    assert cerrar_presentacion(pres) == 0
    d = Diferencia.objects.get(clave=f"PACIENTE:{p.id}:")
    assert d.estado == "RESUELTA"


@pytest.mark.lento
def test_cobrado_por_paciente(subir):
    cargar_factura(subir(IAPOS))
    p = _pac(_pres(), ObraSocial.objects.get(codigo="5800"), "6971246")
    assert cruzar(p).cobrado == 0 and cruzar(p).pendiente == cruzar(p).liquidado
    cargar_recibos(subir(RECIBO))
    c = cruzar(p)
    f = Factura.objects.get(numero="70615")
    assert abs(estado_de(f, date(2026, 12, 1)).porcentaje_cobrado - Decimal("0.95")) < Decimal("0.001")
    assert (c.liquidado, c.cobrado) == (Decimal("34476.00"), Decimal("32752.20"))
    assert c.pendiente == c.liquidado - c.cobrado


def test_varias_facturas_es_probable(os_prueba):
    _fac(os_prueba, "1", "123456789"); _fac(os_prueba, "2", "000123456789")
    c = cruzar(_pac(_pres(), os_prueba, "123456789"))
    assert c.estado == "PROBABLE" and c.factura is None and len(c.prestaciones) == 2 and c.liquidado == 0 == c.cobrado == c.pendiente


def test_ultimos6_solo_con_mas_de_6_digitos_y_misma_obra_social(os_prueba):
    os_prueba.regla_autorizacion = "ULTIMOS6"; os_prueba.save()
    otra = ObraSocial.objects.create(codigo="T2", nombre="Otra", grupo="OTRA", version_nbu=os_prueba.version_nbu)
    _fac(otra, "1", "228567"); _fac(os_prueba, "2", "228567")
    assert cruzar(_pac(_pres(), os_prueba, "C2026228567")).factura.numero == "2"  # ultimos6 y solo su obra social
    assert cruzar(_pac(_pres(), os_prueba, "28567")).estado == "NO_ENCONTRADO"  # 5 digitos: no hay ultimos6


def test_sin_autorizacion_y_manual(os_prueba):
    _fac(os_prueba, "1", "777")
    p = _pac(_pres(), os_prueba, "")
    assert cruzar(p).estado == "SIN_AUTORIZACION"
    p.orden_manual = "0777"; p.save()
    c = cruzar(p)
    assert c.estado == "MANUAL" and c.factura.numero == "1"


def test_pegar_desde_planilla(admin_client, os_prueba):
    pres = _pres()
    texto = "TEST\tPACIENTE DE PRUEBA\t6950151\tCande\turo positivo\nXX\tOTRO\t1\t\t\nTEST\tTERCERO\t2\tPepe\t"
    url = reverse("pacientes:pegar", args=[pres.pk])
    r = admin_client.post(url, {"filas": texto, "accion": "previa"})
    assert r.status_code == 200 and PacientePresentado.objects.count() == 0 and "6950151" in r.content.decode()
    r = admin_client.post(url, {"filas": texto, "accion": "confirmar"}, follow=True)
    [p] = PacientePresentado.objects.all()
    assert (p.atendio, p.autorizacion, p.notas, p.obra_social) == ("CANDE", "6950151", "uro positivo", os_prueba)
    msgs = [str(m) for m in r.context["messages"]]
    assert any("2 filas omitidas" in m for m in msgs) and not any("PACIENTE DE PRUEBA" in m for m in msgs)


def test_pegar_requiere_login_y_csrf(client, os_prueba):
    pres = _pres()
    assert client.post(reverse("pacientes:pegar", args=[pres.pk]), {"filas": "x"}).status_code == 302
    c = Client(enforce_csrf_checks=True)
    User.objects.create_user("u", password="p"); c.login(username="u", password="p")
    assert c.post(reverse("pacientes:pegar", args=[pres.pk]), {"filas": "x"}).status_code == 403


def test_orden_manual_post(admin_client, os_prueba):
    p = _pac(_pres(), os_prueba, "1")
    url = reverse("pacientes:orden", args=[p.pk])
    admin_client.post(url, {"orden_manual": " 555 "})
    p.refresh_from_db(); assert p.orden_manual == "555"
    admin_client.post(url, {"orden_manual": ""})
    p.refresh_from_db(); assert p.orden_manual == ""


def test_detalle_sin_n_mas_1(admin_client, os_prueba):
    pres = _pres()
    for i in range(3):
        _fac(os_prueba, f"F{i}", f"10000{i}0", f"10000{i}0")
        _pac(pres, os_prueba, f"10000{i}0")
    url = reverse("pacientes:detalle", args=[pres.pk])
    with CaptureQueriesContext(connection) as pocas:
        r = admin_client.get(url)
    assert r.status_code == 200 and sum(1 for row in r.context["filas"] if row[1].estado == "ENCONTRADO") == 3
    for i in range(3, 8):
        _fac(os_prueba, f"F{i}", f"10000{i}0"); _pac(pres, os_prueba, f"10000{i}0")
    with CaptureQueriesContext(connection) as muchas:
        admin_client.get(url)
    assert len(muchas) == len(pocas)


def test_cerrar_y_volver_a_cruzar_por_vista(admin_client, os_prueba):
    pres = _pres(); p = _pac(pres, os_prueba, "42")
    r = admin_client.post(reverse("pacientes:cerrar", args=[pres.pk]), follow=True)
    assert Diferencia.objects.filter(clave=f"PACIENTE:{p.id}:").exists() and "Volver a cruzar" in r.content.decode()


def test_termina_en_los_ultimos6_es_probable(os_prueba):
    _fac(os_prueba, "1", "9999228567")
    c = cruzar(_pac(_pres(), os_prueba, "C2026228567"))
    assert c.estado == "PROBABLE" and c.factura is None and len(c.prestaciones) == 1 and c.liquidado == 0


def test_igual_con_ultimos6_coincidentes_es_probable_no_encontrado(os_prueba):
    _fac(os_prueba, "1", "228567")  # os_prueba usa IGUAL
    assert cruzar(_pac(_pres(), os_prueba, "1228567")).estado == "PROBABLE"


def test_claves_vacias_no_coinciden(os_prueba):
    _fac(os_prueba, "1", "", "000000", "0")
    assert cruzar(_pac(_pres(), os_prueba, "1000000")).estado == "NO_ENCONTRADO"  # ultimos6 = ceros
    assert cruzar(_pac(_pres(), os_prueba, "0")).estado == "SIN_AUTORIZACION"
    assert cruzar(_pac(_pres(), os_prueba, "5", orden_manual="000")).estado == "NO_ENCONTRADO"


def test_probable_no_toca_la_diferencia(os_prueba):
    pres = _pres(); p = _pac(pres, os_prueba, "1228567")
    cerrar_presentacion(pres)
    _fac(os_prueba, "1", "228567")
    assert cruzar(p).estado == "PROBABLE" and cerrar_presentacion(pres) == 0
    assert Diferencia.objects.get(clave=f"PACIENTE:{p.id}:").estado == "PENDIENTE"


def test_borrar_paciente_conserva_la_diferencia(os_prueba):
    pres = _pres(); p = _pac(pres, os_prueba, "1228567")
    cerrar_presentacion(pres)
    p.delete()
    assert Diferencia.objects.filter(tipo="PACIENTE_NO_ENCONTRADO", paciente=None).count() == 1


def test_ultimos6_con_ceros_no_da_falso_probable(os_prueba):
    _fac(os_prueba, "1", "15", "25", "999995")
    assert cruzar(_pac(_pres(), os_prueba, "1000005")).estado == "NO_ENCONTRADO"


def test_orden_con_ceros_a_la_izquierda_sigue_siendo_probable(os_prueba):
    _fac(os_prueba, "1", "000123456")
    assert cruzar(_pac(_pres(), os_prueba, "9123456")).estado == "PROBABLE"
