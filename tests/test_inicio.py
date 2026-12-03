import re
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db.models import Count
from django.urls import reverse

from cobranza.models import Factura
from control.models import Diferencia
from core.inicio import cambios_recientes, indicaciones
from pacientes.models import PacientePresentado, Presentacion
from precios.models import ObraSocial, ValorUB
from tests.test_metricas import db_octubre  # noqa: F401  (fixture: 8 facturas de octubre + recibo 30/11)

HOY = date(2026, 12, 3)
ABIERTAS = ("PENDIENTE", "RECLAMADA")


@pytest.fixture
def db_octubre_sin_diferencias(db_octubre):
    Diferencia.objects.update(estado="RESUELTA")


def _es_de_diferencia(i):
    return not i.titulo.startswith(("Seguir factura", "Subí las facturas"))


@pytest.mark.lento
def test_indicaciones_agrupan_por_codigo(db_octubre):
    ind = indicaciones(HOY)
    assert ind[0].titulo.startswith("Reclamar CD4")  # DUPLICADO primero a igual fecha límite
    assert "afiliado" in ind[0].detalle and ind[0].url == reverse("cobranza:factura", args=[Diferencia.objects.get(tipo="DUPLICADO").factura_id])
    # una indicación por grupo (tipo, factura, código): ningún par de indicaciones comparte grupo
    grupos = set(Diferencia.objects.filter(estado__in=ABIERTAS).values_list("tipo", "factura_id", "prestacion__codigo"))
    assert sum(1 for i in ind if _es_de_diferencia(i)) == len(grupos)
    # el código PAMI PRECIO con más renglones, sacado de los datos reales
    top = (Diferencia.objects.filter(estado__in=ABIERTAS, tipo="PRECIO", factura__obra_social__grupo="PAMI")
           .values("prestacion__codigo", "prestacion__descripcion").annotate(n=Count("id")).order_by("-n").first())
    assert top["n"] > 1
    [i] = [i for i in ind if f"código {top['prestacion__codigo']}" in i.detalle and i.titulo.startswith("Revisar")]
    analisis = top["prestacion__descripcion"].lower()
    assert re.fullmatch(rf"Revisar {re.escape(analisis)} de PAMI a [\d,–]+ U\.B\. \(NBU dice [\d,]+\)", i.titulo), i.titulo
    assert f"{top['n']} renglones" in i.detalle and "PAMI" in i.detalle
    assert ind[-1].titulo == "Subí las facturas de noviembre"  # no hay facturas de noviembre
    # con plazo cerca, el grupo pasa adelante y es urgente
    Diferencia.objects.filter(tipo="PRECIO", factura__obra_social__grupo="IAPOS").update(fecha_limite_reclamo=HOY + timedelta(days=10))
    ind = indicaciones(HOY)
    assert "IAPOS" in ind[0].titulo and ind[0].urgente and not ind[1].urgente


def test_sin_facturas_pide_subir(db):
    ind = indicaciones(date(2026, 12, 3))
    assert [i.titulo for i in ind] == ["Subí las facturas de noviembre"]
    assert ind[0].url == reverse("cobranza:subir") and ind[0].monto is None


def test_factura_vieja_pide_seguimiento(os_prueba):
    Factura.objects.create(numero="9", profesional_codigo="P", profesional_nombre="X", obra_social=os_prueba,
                           periodo=date(2026, 6, 1), total=Decimal("100"), a_cargo_afiliado=0, a_cargo_mutual=100,
                           fecha_recepcion=date(2026, 7, 5))
    titulos = [i.titulo for i in indicaciones(HOY)]
    assert titulos == ["Seguir factura 9 de TEST: 156 días sin cobrar", "Subí las facturas de noviembre"]


@pytest.mark.lento
def test_sin_diferencias_muestra_sello_verde(admin_client, db_octubre_sin_diferencias):
    html = admin_client.get("/").content.decode()
    assert "Nada para reclamar" in html and "Reclamo hasta" not in html


@pytest.mark.lento
def test_inicio_muestra_cifras_y_links(admin_client, db_octubre, django_assert_max_num_queries):
    pres = Presentacion.objects.create(fecha=date(2026, 10, 20))
    PacientePresentado.objects.create(presentacion=pres, obra_social=ObraSocial.objects.get(grupo="PAMI"), nombre="SECRETO")
    with django_assert_max_num_queries(59):
        html = admin_client.get("/").content.decode()
    assert "$ 4.782.323,16" in html and "$ 3.384.833,54" in html and reverse("cobranza:facturas") in html
    assert reverse("cobranza:factura", args=[Factura.objects.get(numero="70614").pk]) in html
    assert re.search(r"\d+ para hacer hoy · reclamo hasta \d\d/\d\d", html)
    assert f'href="{reverse("control:diferencias")}">ver las {len(indicaciones(HOY))}' in html  # más de 5
    assert "SECRETO" not in html


def test_sin_recibo_del_mes(admin_client, os_prueba):
    Factura.objects.create(numero="1", profesional_codigo="P", profesional_nombre="X", obra_social=os_prueba,
                           periodo=date(2026, 10, 1), total=Decimal("100"), a_cargo_afiliado=0, a_cargo_mutual=100,
                           fecha_recepcion=date(2026, 11, 5))
    html = admin_client.get("/").content.decode()
    assert "Todavía no se cobró nada de este mes" in html and "$ 100,00" in html


def test_inicio_vacio(admin_client, db):
    html = admin_client.get("/").content.decode()
    assert "Subí las facturas de" in html and "<canvas" not in html


def test_cambio_reciente(db, admin_user):
    os_ = ObraSocial.objects.get(grupo="PAMI")
    v = ValorUB.objects.create(obra_social=os_, valor=Decimal("1000"), desde=date(2030, 1, 1))
    v.valor = Decimal("1100.50")
    v._history_user = admin_user
    v.save()
    c = cambios_recientes()[0]
    assert (c.antes, c.despues, c.quien) == ("$ 1.000,00", "$ 1.100,50", admin_user.get_username())
    assert "U.B. PAMI" in c.que and c.url_historial == reverse("admin:precios_valorub_history", args=[v.pk])
    assert len(cambios_recientes(3)) == 3


@pytest.mark.lento
def test_graficos_tienen_tabla_equivalente(admin_client, db_octubre):
    html = admin_client.get("/").content.decode()
    tablas = re.findall(r'<canvas[^>]*\bdata-tabla="([^"]+)"', html)
    assert len(tablas) == html.count("<canvas") == 4
    for t in tablas:
        assert re.search(rf'<table[^>]*\bid="{t}"', html), t


def test_diferencia_sin_factura_ni_renglon_no_rompe(db):
    # la prestación es SET_NULL: un reemplazo de factura puede dejar una PRECIO sin renglón
    Diferencia.objects.create(clave="X:1:", tipo="PRECIO", descripcion="Juan Pérez 123", monto=Decimal("5"))
    [i, _] = indicaciones(HOY)
    assert i.titulo == "Revisar 1 diferencia de tipo precio" and i.url == reverse("control:diferencias") + "?tipo=PRECIO"
    assert "Juan" not in i.titulo + i.detalle
