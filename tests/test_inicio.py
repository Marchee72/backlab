import re
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db.models import Count
from django.urls import reverse
from django.utils import timezone

from cobranza.models import Factura
from control.models import Diferencia
from core.inicio import cambios_recientes, indicaciones, meses_de_edad
from pacientes.models import PacientePresentado, Presentacion
from precios.models import ExcepcionUB, ObraSocial, RelacionTurner, ValorUB, VersionNBU
from tests.test_metricas import db_octubre  # noqa: F401  (fixture: 8 facturas de octubre + recibo 30/11)

HOY = date(2026, 12, 3)
ABIERTAS = ("PENDIENTE", "RECLAMADA")


@pytest.fixture
def db_octubre_sin_diferencias(db_octubre):
    Diferencia.objects.update(estado="RESUELTA")


@pytest.mark.lento
def test_indicaciones_agrupan_por_codigo(db_octubre):
    ind = indicaciones(HOY)
    assert ind[0].titulo.startswith("Reclamar CD4")  # DUPLICADO primero a igual fecha límite
    assert "afiliado" in ind[0].detalle and ind[0].url == reverse("cobranza:factura", args=[Diferencia.objects.get(tipo="DUPLICADO").factura_id])
    # una indicación por grupo (tipo, factura, código): ningún par de indicaciones comparte grupo
    grupos = set(Diferencia.objects.filter(estado__in=ABIERTAS).values_list("tipo", "factura_id", "prestacion__codigo"))
    assert sum(1 for i in ind if i.de_diferencias) == len(grupos)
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
    assert "-$" not in html.split("Nada para reclamar")[0].split("Para hacer hoy")[1]  # sin montos de diferencias


@pytest.mark.lento
def test_inicio_muestra_cifras_y_links(admin_client, db_octubre, django_assert_max_num_queries):
    pres = Presentacion.objects.create(fecha=date(2026, 10, 20))
    PacientePresentado.objects.create(presentacion=pres, obra_social=ObraSocial.objects.get(grupo="PAMI"), nombre="SECRETO")
    # medido: ~45 consultas con los datos de octubre (filas, evolución, pagos, recibo, historial); el tope atrapa un N+1
    with django_assert_max_num_queries(59):
        html = admin_client.get("/").content.decode()
    assert "$ 4.782.323,16" in html and "$ 3.384.833,54" in html and reverse("cobranza:facturas") in html
    assert reverse("cobranza:factura", args=[Factura.objects.get(numero="70614").pk]) in html
    assert re.search(r"\d+ para hacer hoy · reclamo hasta \d\d/\d\d", html)
    ind = indicaciones(HOY)  # más de 5: el resto se lista adentro; la bandeja cuenta los grupos de diferencias
    assert f"ver las {len(ind) - 5} restantes" in html
    assert f'Bandeja de diferencias ({sum(i.de_diferencias for i in ind)} grupos)' in html  # el menú cuenta renglones pendientes
    assert '<th>Cambio</th>' in html and '<th class="derecha">Antes</th>' not in html  # antes → después en una celda
    assert "SECRETO" not in html
    # negativos con guion ASCII (se pegan en la planilla como número); las retenciones restan con el mismo filtro
    assert "-$ 227.755,31" in html and "−" not in html


def test_sin_recibo_del_mes(admin_client, os_prueba):
    Factura.objects.create(numero="1", profesional_codigo="P", profesional_nombre="X", obra_social=os_prueba,
                           periodo=date(2026, 10, 1), total=Decimal("100"), a_cargo_afiliado=0, a_cargo_mutual=100,
                           fecha_recepcion=date(2026, 11, 5))
    r = admin_client.get("/")
    html = r.content.decode()
    assert "Todavía no se cobró nada de este mes" in html and "$ 100,00" in html
    # la ventana de 12 meses empieza en el primer período con facturas
    assert [m.mes for m in r.context["meses"]] == [date(2026, 10, 1)] and "Hay datos desde 10/2026" in html


def test_inicio_vacio(admin_client, db):
    html = admin_client.get("/").content.decode()
    assert "Subí las facturas de" in html and "<canvas" not in html
    assert "— →" not in html  # un alta no muestra un «antes» vacío con flecha


def test_cambio_reciente(os_prueba, admin_user):
    # historial propio: alta y edición de un valor U.B., después una excepción (lo más nuevo primero)
    # fechas explícitas: tres guardados seguidos pueden compartir la marca de tiempo del reloj
    base = timezone.now() + timedelta(days=1)
    v = ValorUB(obra_social=os_prueba, valor=Decimal("1000"), desde=date(2030, 1, 1))
    v._history_date = base
    v.save()
    v.valor, v._history_user, v._history_date = Decimal("1100.50"), admin_user, base + timedelta(seconds=1)
    v.save()
    e = ExcepcionUB(obra_social=os_prueba, codigo_nbu="660475", ub=Decimal("5"), desde=date(2030, 1, 1))
    e._history_date = base + timedelta(seconds=2)
    e.save()
    c_exc, c_edit, c_alta = cambios_recientes(3)
    assert (c_exc.que, c_exc.antes, c_exc.despues) == ("Excepción 660475 de TEST", "—", "5")
    assert c_exc.url_historial == reverse("admin:precios_excepcionub_history", args=[e.pk])
    assert (c_edit.antes, c_edit.despues, c_edit.quien) == ("$ 1.000,00", "$ 1.100,50", admin_user.get_username())
    assert "U.B. TEST" in c_edit.que and c_edit.url_historial == reverse("admin:precios_valorub_history", args=[v.pk])
    assert (c_alta.antes, c_alta.despues, c_alta.quien) == ("—", "$ 1.000,00", "sistema")


def test_componentes_con_espacio_tras_la_coma(db):
    # la celda corta entre códigos, nunca adentro de uno
    r = RelacionTurner(codigo_factura="9998", componentes="C,HDL,LDL,TGL")
    r._history_date = timezone.now() + timedelta(days=1)
    r.save()
    assert cambios_recientes(1)[0].despues == "C, HDL, LDL, TGL"


def test_cambios_con_obra_social_borrada(db):
    os_ = ObraSocial.objects.create(codigo="ZZ", nombre="Borrable", grupo="ZZ", version_nbu=VersionNBU.objects.first())
    ValorUB.objects.create(obra_social=os_, valor=Decimal("10"), desde=date(2030, 1, 1))
    os_.delete()  # el historial de ValorUB queda apuntando a una obra social que ya no existe
    ques = [c.que for c in cambios_recientes(4)]
    assert any(q.startswith("U.B. obra social ") for q in ques), ques


def test_meses_de_edad():
    # días desde el fin del período, como estado_de; meses enteros que caen en cada tramo
    assert meses_de_edad(HOY, 0, 30) == (date(2026, 11, 1), None)  # incluye el mes en curso
    assert meses_de_edad(HOY, 31, 60) == (date(2026, 10, 1), date(2026, 10, 1))
    assert meses_de_edad(HOY, 61, 120) == (date(2026, 8, 1), date(2026, 9, 1))
    assert meses_de_edad(HOY, 121, None) == (None, date(2026, 7, 1))


def test_ver_restantes_y_bandeja(admin_client, os_prueba):
    for m in range(1, 7):  # seis facturas viejas sin cobrar
        Factura.objects.create(numero=f"V{m}", profesional_codigo="P", profesional_nombre="X", obra_social=os_prueba,
                               periodo=date(2026, m, 1), total=Decimal("100"), a_cargo_afiliado=0, a_cargo_mutual=100,
                               fecha_recepcion=date(2026, m, 5))
    Diferencia.objects.create(clave="T:1:", tipo="TOTAL_FACTURA", descripcion="x", monto=Decimal("3"),
                              factura=Factura.objects.get(numero="V1"))
    ind = indicaciones(timezone.localdate())
    assert len(ind) > 5
    html = admin_client.get("/").content.decode()
    for i in ind:  # ninguna queda sin camino: las que pasan de 5 se listan en «ver las N restantes»
        assert f'href="{i.url}"' in html, i.titulo
    assert f"ver las {len(ind) - 5} restantes" in html
    assert f'href="{reverse("control:diferencias")}">Bandeja de diferencias (1 grupo)' in html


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


def test_factura_historica_impaga_es_deuda_pero_no_metrica(admin_client, os_prueba):
    def fac(numero, periodo, **kw):
        return Factura.objects.create(numero=numero, profesional_codigo="P", profesional_nombre="X", obra_social=os_prueba,
                                      periodo=periodo, total=Decimal("500"), a_cargo_afiliado=0, a_cargo_mutual=500,
                                      fecha_recepcion=periodo, **kw)
    vieja = fac("H1", date(2026, 3, 1), historica=True)
    fac("N1", date(2026, 10, 1))
    assert any(i.titulo.startswith("Seguir factura H1 ") for i in indicaciones(HOY))
    r = admin_client.get("/")
    assert vieja in [f for f, _ in r.context["deuda"]] and r.context["total_deuda"] == Decimal("1000")
    assert r.context["mes"] == date(2026, 10, 1)  # el mes por defecto sigue saliendo de las no históricas
    r = admin_client.get("/", {"mes": "2026-03"})
    assert r.context["facturas_mes"] == 0  # las cifras del mes siguen sin contar las históricas
