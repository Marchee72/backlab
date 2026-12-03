import io
import json
import re
from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from cobranza.models import Factura, Movimiento
from metricas.calculos import (
    analisis_mas_pedidos, comportamiento_pago, evolucion_mensual, filas, por_analisis, ranking_obras_sociales, resumen)
from precios.models import ObraSocial
from precios.servicios import valor_ub
from tests.test_metricas import OCT, XLSX, _fac, db_octubre  # noqa: F401  (fixture reutilizada)

D = Decimal
pytestmark = pytest.mark.lento


def _mov(f, tipo, importe, fecha, remito="R"):
    return Movimiento.objects.create(factura=f, remito=remito, profesional_codigo="P", tipo=tipo, fecha=fecha, importe=D(importe))


def _json(html, id_):
    return json.loads(re.search(rf'<script id="{id_}" type="application/json">(.*?)</script>', html, re.S).group(1))


def _xlsx(client, nombre, **params):
    x = client.get(reverse(f"metricas:{nombre}"), {"mes": "2026-10", "formato": "xlsx", **params})
    assert x["Content-Type"] == XLSX
    return [[c.value for c in r] for r in load_workbook(io.BytesIO(x.content)).active.iter_rows()]


def test_primer_pago_iapos_95(db_octubre):
    [i] = [x for x in comportamiento_pago(*OCT) if x.grupo == "IAPOS"]
    assert i.pct_promedio == D("0.95") and i.pct_minimo == i.pct_maximo == D("0.95")


def test_dias_hasta_el_pago(db_octubre):
    pagadas = [x for x in comportamiento_pago(*OCT) if x.con_pago]
    assert pagadas and all(x.dias_promedio == 30 for x in pagadas)  # 31/10 -> 30/11


def test_evolucion_un_mes(db_octubre):
    [m] = evolucion_mensual(*OCT)
    r = resumen(filas(*OCT))
    assert m.mes == date(2026, 10, 1)
    assert (m.facturado, m.cobrado, m.costo, m.ganancia, m.margen, m.aproximado) == (
        r.facturado, r.cobrado, r.costo, r.ganancia, r.margen, r.aproximado)


def test_evolucion_rellena_meses_sin_facturas(db_octubre):
    ms = evolucion_mensual(date(2026, 8, 1), date(2026, 11, 30))
    assert [m.mes.month for m in ms] == [8, 9, 10, 11]
    for m in (ms[0], ms[1], ms[3]):
        assert (m.facturado, m.cobrado, m.costo, m.ganancia, m.margen, m.aproximado) == (0, 0, 0, 0, None, False)
    assert ms[2].facturado > 0


def test_evolucion_cobrado_por_periodo_de_la_factura_y_grupo(os_prueba):
    f = _fac(os_prueba, "1", "100", ["100"])
    _mov(f, "PAGO", "60", date(2026, 12, 20))  # se cobra dos meses después: cuenta en octubre
    _mov(f, "DEBITO", "10", date(2026, 12, 20))
    _mov(f, "AJUSTE", "5", date(2026, 11, 2))
    ms = evolucion_mensual(date(2026, 10, 1), date(2026, 12, 31))
    assert [m.cobrado for m in ms] == [D(65), 0, 0]
    assert evolucion_mensual(*OCT, grupo="OTRA")[0].facturado == 0


def test_comportamiento_factura_sin_pago_e_historicas(os_prueba):
    f1 = _fac(os_prueba, "1", "100", ["100"])
    f2 = _fac(os_prueba, "2", "200", ["200"])
    f3 = _fac(os_prueba, "3", "400", ["400"])
    Factura.objects.filter(pk=f3.pk).update(historica=True)
    _mov(f1, "PAGO", "80", date(2026, 11, 10))
    _mov(f3, "PAGO", "100", date(2026, 11, 20))
    _mov(f3, "PAGO", "300", date(2026, 11, 20))  # mismo día: gana el primero por id
    _mov(f3, "DEBITO", "7", date(2026, 11, 21))
    _mov(f3, "REAJUSTE", "3", date(2026, 11, 21))
    [x] = comportamiento_pago(*OCT)
    assert (x.facturas, x.con_pago) == (3, 2)  # f2 no tiene PAGO y no entra en % ni días
    assert x.pct_promedio == (D("0.8") + D("0.25")) / 2 and (x.pct_minimo, x.pct_maximo) == (D("0.25"), D("0.8"))
    assert x.dias_promedio == D("15")  # 10/11 -> 10 días, 20/11 -> 20 días
    assert (x.debitos, x.reajustes) == (7, 3)
    assert x.saldo_pendiente == 220  # 20 + 200; f3 sobrepagada no resta


def test_comportamiento_sin_n_mas_1(os_prueba, django_assert_max_num_queries):
    for i in range(40):
        f = _fac(os_prueba, str(i), "100", ["100"])
        _mov(f, "PAGO", "50", date(2026, 11, 5))
        _mov(f, "DEBITO", "5", date(2026, 11, 6))
    with django_assert_max_num_queries(3):
        [x] = comportamiento_pago(*OCT)
    assert x.facturas == 40


def test_ranking_ordena_por_margen(db_octubre):
    esperado = valor_ub(ObraSocial.objects.get(grupo="PAMI"), timezone.localdate())
    assert esperado is not None
    por_ganancia, por_margen = ranking_obras_sociales(filas(*OCT), OCT)
    assert [o.ganancia for o in por_ganancia] == sorted((o.ganancia for o in por_ganancia), reverse=True)
    con = [o.margen for o in por_margen if o.margen is not None]
    assert con == sorted(con, reverse=True)
    assert all(o.margen is None for o in por_margen[len(con):])
    assert {o.grupo: o.valor_ub for o in por_ganancia}["PAMI"] == esperado


def test_mas_pedidos_empates_por_codigo(db_octubre):
    fs = filas(*OCT)
    r = analisis_mas_pedidos(fs, "cantidad")
    assert [(-a.cantidad, a.codigo) for a in r] == sorted((-a.cantidad, a.codigo) for a in r)
    assert len(r) == len(por_analisis(fs))
    g = analisis_mas_pedidos(fs, "ganancia")
    con = [a.ganancia_total for a in g if a.ganancia_total is not None]
    assert con == sorted(con, reverse=True) and all(a.ganancia_total is None for a in g[len(con):])
    with pytest.raises(ValueError):
        analisis_mas_pedidos(fs, "otro")


def test_evolucion_pantalla_json_y_tabla(admin_client, db_octubre):
    html = admin_client.get(reverse("metricas:evolucion"), {"desde": "2026-09", "hasta": "2026-10"}).content.decode()
    d = _json(html, "datos-evolucion")
    r = resumen(filas(*OCT))
    assert d["etiquetas"] == ["09/2026", "10/2026"]
    s = {x["nombre"]: x["valores"] for x in d["series"]}
    assert s["Facturado"] == [0, float(r.facturado)] and s["Cobrado"] == [0, float(r.cobrado)]
    assert s["Ganancia"][1] == float(r.ganancia)
    assert d["urls"][1] == reverse("metricas:resumen") + "?mes=2026-10"
    assert "<details" in html and "ver datos" in html and "vendor/chart.umd.min.js" in html and "≈" in html
    assert "https://cdn" not in html and "<canvas" in html


def test_pantallas_nuevas_y_xlsx(admin_client, db_octubre):
    fs = filas(*OCT)
    for nombre in ("evolucion", "pagos", "rankings"):
        r = admin_client.get(reverse(f"metricas:{nombre}"), {"mes": "2026-10"})
        assert r.status_code == 200 and f'href="{reverse("metricas:rankings")}?' in r.content.decode()
    ev = _xlsx(admin_client, "evolucion")
    assert ev[0][:3] == ["Mes", "Facturado", "Cobrado"] and len(ev) == 2 and ev[1][0] == "10/2026"
    pg = _xlsx(admin_client, "pagos")
    assert len(pg) == 1 + len(comportamiento_pago(*OCT)) and "Saldo pendiente" in pg[0]
    n = len(ranking_obras_sociales(fs, OCT)[0])
    for tabla in ("ganancia", "margen"):
        rk = _xlsx(admin_client, "rankings", tabla=tabla)
        assert len(rk) == 1 + n and rk[0][-1] == "Valor U.B. vigente hoy"
    assert [r[0] for r in _xlsx(admin_client, "rankings", tabla="ganancia")[1:]] == [o.grupo for o in ranking_obras_sociales(fs, OCT)[0]]
    assert [r[0] for r in _xlsx(admin_client, "rankings", tabla="margen")[1:]] == [o.grupo for o in ranking_obras_sociales(fs, OCT)[1]]
    pe = _xlsx(admin_client, "rankings", tabla="pedidos", criterio="ganancia")
    assert len(pe) == 1 + len(por_analisis(fs)) and pe[1][0] == analisis_mas_pedidos(fs, "ganancia")[0].codigo
