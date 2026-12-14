import re
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.urls import reverse
from django.utils import timezone

from cobranza.models import Factura, Movimiento, Prestacion, Recibo
from control.models import Diferencia
from core.templatetags.formatos import pesos, porcentaje
from core.inicio import estados_facturas, plata_por_periodo, rankings_inicio
from metricas.calculos import analisis_mas_pedidos, filas
from tests.test_metricas import db_octubre  # noqa: F401  (fixture: 8 facturas de octubre + recibo 30/11)

HOY = date(2026, 12, 4)


@pytest.fixture
def factura(os_prueba):
    def crear(periodo, total, pago=None, tipo="PAGO", **kw):
        f = Factura.objects.create(numero=f"{periodo:%Y%m}-{total}", profesional_codigo="P", profesional_nombre="X",
                                   obra_social=os_prueba, periodo=periodo, total=Decimal(total), a_cargo_afiliado=0,
                                   a_cargo_mutual=Decimal(total), fecha_recepcion=periodo, **kw)
        if pago:
            Movimiento.objects.create(factura=f, remito="1", profesional_codigo="P", tipo=tipo, fecha=periodo,
                                      importe=Decimal(pago))
        return f
    return crear


def plata():
    return plata_por_periodo(estados_facturas(HOY), HOY)


def test_totales_y_anios_calendario(factura):
    factura(date(2024, 5, 1), "100", "100")
    factura(date(2025, 12, 1), "200", "200", tipo="AJUSTE", historica=True)  # las históricas del Excel suman
    factura(date(2026, 3, 1), "300", "250")
    oct_ = factura(date(2026, 10, 1), "400", "100")
    Movimiento.objects.create(factura=oct_, remito="1", profesional_codigo="P", tipo="DEBITO", fecha=HOY, importe=40)
    factura(date(2026, 11, 1), "500")
    p = plata()
    t = p["total"]
    assert (t.facturado, t.cobrado, t.falta, t.debitado) == (1500, 650, 810, 40)
    assert t.cobrado + t.falta + t.debitado == t.facturado
    # el año en curso va mes por mes (lo del año anterior no entra); los anteriores, una línea cada uno
    assert [m.nombre for m in p["meses"]] == ["Noviembre 2026", "Octubre 2026", "Marzo 2026"]
    assert (p["anio"].facturado, p["anio"].cobrado, p["anio"].falta) == (1200, 350, 810)
    assert [(a.nombre, a.facturado, a.falta) for a in p["anios"]] == [("2025", 200, 0), ("2024", 100, 0)]
    nov, octu, mar = p["meses"]
    assert (nov.porcentaje, nov.tono) == (0, "parcial")
    assert (mar.porcentaje, mar.tono) == (83, "vencida-p")  # más de 120 días sin completar: atrasado
    assert (t.tono, p["anio"].tono) == ("parcial", "parcial")  # las sumas no se marcan atrasadas por una parte vieja
    assert (p["anios"][0].porcentaje, p["anios"][0].tono) == (100, "completo")
    assert octu.debitado == 40
    assert mar.url == reverse("cobranza:facturas") + "?desde=2026-03&hasta=2026-03"
    assert p["anios"][0].url == reverse("cobranza:facturas") + "?desde=2025-01&hasta=2025-12"
    assert p["ultimo_cobro"] == date(2026, 10, 1)  # el débito no es un cobro


def test_con_saldo_nunca_dice_100(factura):
    factura(date(2026, 11, 1), "1000", "999.50")
    assert plata()["total"].porcentaje == 99


def test_barras_en_una_misma_escala(factura):
    factura(date(2025, 1, 1), "100", "100")
    factura(date(2025, 2, 1), "300", "300")  # 2025: promedio 200 por mes cargado
    factura(date(2026, 11, 1), "400", "100")
    p = plata()
    assert (p["meses"][0].largo, p["anios"][0].largo) == (100, 50)
    assert p["meses"][0].relleno == 25


def test_sin_facturas(db):
    assert plata() is None


def test_inicio_vacio(admin_client, db):
    html = admin_client.get("/").content.decode()
    assert "Todavía no hay facturas cargadas" in html and 'id="detalle"' not in html and "data-rankings" not in html
    assert f'href="{reverse("cobranza:subir")}"' in html and "todavía ninguna" in html


def test_inicio_accesos_y_diferencias(admin_client, factura):
    f = factura(date(2026, 10, 1), "100")
    Recibo.objects.create(numero="1", fecha=date(2026, 11, 30), profesional_codigo="P", profesional_nombre="X",
                          subtotal=1, total_retenciones=0, neto=1)
    for clave in ("a", "b"):  # dos renglones del mismo grupo (tipo, factura, código)
        Diferencia.objects.create(clave=clave, tipo="TOTAL_FACTURA", descripcion="SECRETO", monto=Decimal("3"), factura=f)
    html = admin_client.get("/").content.decode()
    for nombre in ("cobranza:subir", "cobranza:subir_recibo", "precios:presupuesto",
                   "control:diferencias"):
        assert f'href="{reverse(nombre)}"' in html, nombre
    assert "octubre 2026" in html and "30/11/2026" in html
    assert "Ir a" in html and re.search(r'class="cuenta-grupos"[^>]*>1 grupo<', html)
    assert f'href="{reverse("metricas:analisis")}"' in html
    assert "Último mes facturado" in html
    assert "Ver mes por mes" in html and "<dialog" in html and "<canvas" not in html
    assert f'data-rankings="{reverse("core:inicio_rankings")}"' in html and "Calculando…" in html and "inicio.js" in html
    assert f'data-metricas="{reverse("metricas:rankings")}"' in html
    assert "SECRETO" not in html


def test_ultimo_mes_facturado(factura):
    factura(date(2026, 9, 1), "100")
    factura(date(2026, 10, 1), "400")
    factura(date(2026, 10, 1), "50", historica=True)  # del mismo mes, suma
    factura(date(2026, 11, 1), "999", historica=True)  # el mes lo marcan las no históricas
    u = plata()["ultimo_mes"]
    assert (u.nombre, u.facturado) == ("Octubre 2026", 450)


def test_sin_ultimo_mes_si_todo_es_historico(admin_client, factura):
    factura(date(2025, 3, 1), "100", historica=True)
    assert plata()["ultimo_mes"] is None
    assert "Último mes facturado" not in admin_client.get("/").content.decode()


def test_ir_a_sin_diferencias_no_muestra_cuenta(admin_client, db):
    html = admin_client.get("/").content.decode()
    assert f'href="{reverse("control:diferencias")}"' in html and 'class="cuenta-grupos"' not in html


def test_rankings_vacio(admin_client, factura):
    factura(date(2025, 3, 1), "100", historica=True)
    html = admin_client.get(reverse("core:inicio_rankings")).content.decode()
    assert "Todavía no hay análisis cargados" in html and "<html" not in html


def test_rankings_piden_login(client, db):
    assert client.get(reverse("core:inicio_rankings")).status_code == 302


def test_rankings_sin_ningun_costo(admin_client, factura, monkeypatch):
    f = factura(date(2026, 10, 1), "100")
    for renglon in (1, 2):
        Prestacion.objects.create(factura=f, renglon=renglon, fecha=f.periodo, orden="1", afiliado="1", codigo="9999",
                                  descripcion="SIN COSTO", importe=Decimal("50"))
    monkeypatch.setattr("metricas.calculos.costos_turner",
                        lambda claves: {k: SimpleNamespace(importe=None, tipo="", aproximado=False, codigo_turner="")
                                        for k in claves})
    r = rankings_inicio()
    assert [(p.codigo, p.valor) for p in r["pedidos"]] == [("9999", 2)]
    assert r["rentables"] == r["menos"] == []
    assert admin_client.get(reverse("core:inicio_rankings")).content.decode().count("Ningún análisis con costo cargado") == 2


def test_rentabilidad_por_margen_y_negativos_por_su_valor(factura, monkeypatch):
    f = factura(date(2026, 10, 1), "300")
    for renglon, (codigo, importe) in enumerate((("0001", 10), ("0002", 90), ("0003", 200)), 1):
        Prestacion.objects.create(factura=f, renglon=renglon, fecha=f.periodo, orden="1", afiliado="1", codigo=codigo,
                                  descripcion=codigo, importe=Decimal(importe))
    monkeypatch.setattr("metricas.calculos.costos_turner",
                        lambda claves: {k: SimpleNamespace(importe=Decimal(100), tipo="", aproximado=k[0] == "0001",
                                                           codigo_turner="") for k in claves})
    r = rankings_inicio()  # ganancias -90, -10 y +100 → márgenes -900 %, -11,1 % y +50 %
    assert [(p.codigo, p.largo, p.negativo, p.aproximado, p.ganancia) for p in r["menos"]] == [
        ("0001", 100, True, True, -90), ("0002", 1, True, False, -10), ("0003", 5, False, False, 100)]
    assert r["menos"][0].valor == -9 and [p.codigo for p in r["rentables"]] == ["0003", "0002", "0001"]


@pytest.mark.lento
def test_rankings_iguales_a_metricas(admin_client, db_octubre):
    fs = filas(date(2026, 10, 1), date(2026, 10, 31))
    r = rankings_inicio()
    assert r["desde"] == date(2026, 10, 1)
    assert [p.codigo for p in r["pedidos"]] == [a.codigo for a in analisis_mas_pedidos(fs)[:5]]
    con = sorted((a for a in analisis_mas_pedidos(fs) if a.margen is not None), key=lambda a: a.codigo)
    assert [(p.codigo, p.valor) for p in r["rentables"]] == [
        (a.codigo, a.margen) for a in sorted(con, key=lambda a: a.margen, reverse=True)[:5]]
    assert [p.codigo for p in r["menos"]] == [a.codigo for a in sorted(con, key=lambda a: a.margen)[:5]]
    assert r["menos"][0].negativo and r["menos"][0].largo == 100  # el que más pierde define la escala
    assert all(0 <= p.largo <= 100 for k in ("pedidos", "rentables", "menos") for p in r[k])
    html = admin_client.get(reverse("core:inicio_rankings")).content.decode()
    assert "desde octubre 2026" in html and porcentaje(r["rentables"][0].valor) in html
    assert pesos(r["rentables"][0].ganancia, 0) in html
    assert ("≈" in html) == any(p.aproximado for k in ("rentables", "menos") for p in r[k])
    assert f'{reverse("metricas:rankings")}?desde=2026-10&amp;hasta=2026-10' in html


@pytest.mark.lento
def test_inicio_con_datos_reales(admin_client, db_octubre, django_assert_max_num_queries):
    with django_assert_max_num_queries(14):  # facturas + movimientos de una vez: el tope atrapa un N+1
        r = admin_client.get("/")
    t = r.context["plata"]["total"]
    assert t.facturado == sum(f.total for f in Factura.objects.all())
    assert t.falta == sum(e.saldo for _, e in estados_facturas(timezone.localdate()) if e.saldo > 1) > 0


def test_menu_e_inicio_sin_derivaciones(admin_client):
    html = admin_client.get(reverse("inicio")).content.decode()
    assert reverse("pacientes:derivaciones") not in html
    assert reverse("pacientes:cargar_derivaciones") not in html
    assert admin_client.get(reverse("pacientes:derivaciones")).status_code == 200  # la lógica sigue


def test_metricas_sin_por_quien_atendio(admin_client):
    assert "Por quién atendió" not in admin_client.get(reverse("metricas:resumen"), {"mes": "2026-10"}).content.decode()
