import io
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from cobranza.cargas import cargar_factura, cargar_recibos
from cobranza.models import Factura
from core.exportar import respuesta_xlsx
from metricas.calculos import (
    filas, matriz, perdidas, por_analisis, por_obra_social, por_quien_atendio, resumen)
from pacientes.models import PacientePresentado, Presentacion
from precios.models import ObraSocial
from precios.turner import costo_turner, costos_turner
from tests.conftest import leer_asset, subir_bytes

D = Decimal
OCT = (date(2026, 10, 1), date(2026, 10, 31))
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def db_octubre(db):
    """Las 8 facturas de octubre y el recibo (≈3 s)."""
    for p in sorted((Path(__file__).resolve().parent.parent / "assets" / "facturas").glob("*.TXT")):
        cargar_factura(subir_bytes(leer_asset("facturas/" + p.name), p.name))
    cargar_recibos(subir_bytes(leer_asset("recibos/RECIBOS301126-160.pdf"), "r.pdf"))


pytestmark = pytest.mark.lento


def test_facturado_por_os_igual_a_facturas(db_octubre):
    fs = por_obra_social(filas(*OCT))
    assert {f.grupo: f.total_facturado for f in fs}["PAMI"] == D("3548350.00")
    assert len(fs) == 8 and all(f.control == 0 for f in fs)
    assert sum(f.total_facturado for f in fs) == sum(f.total for f in Factura.objects.all())


def test_acido_base_pami_pierde(db_octubre):
    [p] = [p for p in perdidas(filas(*OCT))[1] if p.codigo == "0005"]
    assert (p.facturado, p.costo, p.ganancia) == (D("7500.00"), D("21614"), D("-14114.00"))
    assert p.aproximado and p.margen == D("-14114") / D("7500")


def test_acto_bioquimico_sin_costo_no_entra_en_ganancia(db_octubre):
    fs = filas(*OCT)
    sin = [f for f in fs if f.costo is None]
    assert sin and all(f.ganancia is None and f.margen is None for f in sin)
    r = resumen(fs)
    assert r.sin_costo == len(sin) and r.con_costo == len(fs) - len(sin)
    assert r.facturado_sin_costo == sum(f.facturado for f in sin)
    assert r.facturado == r.facturado_con_costo + r.facturado_sin_costo
    assert r.ganancia == sum(f.ganancia for f in fs if f.ganancia is not None)
    [a] = [a for a in por_analisis(fs) if a.codigo == "0001"]
    assert a.resultado == "SIN COSTO" and a.ganancia_total is None and a.margen is None


def test_margen_global(db_octubre):
    r = resumen(filas(*OCT))
    assert r.margen == r.ganancia / r.facturado_con_costo
    assert r.aproximado is True and r.analisis_que_pierden > 0
    assert r.cobrado > 0 and r.saldo_pendiente > 0


def test_costos_turner_igual_a_costo_turner(db_octubre):
    pares = {(f.codigo, f.fecha) for f in filas(*OCT)}
    lote = costos_turner(pares)
    assert set(lote) == pares
    assert all(lote[p] == costo_turner(*p) for p in pares)


def test_filas_pocas_consultas(db_octubre, django_assert_max_num_queries):
    with django_assert_max_num_queries(49):
        fs = filas(*OCT)
    assert len(fs) > 900
    with django_assert_max_num_queries(10):
        por_analisis(fs), por_obra_social(fs), matriz(fs), perdidas(fs)


def test_matriz_y_perdidas(db_octubre):
    fs = filas(*OCT)
    grupos, rows = matriz(fs)
    assert "PAMI" in grupos and all(len(r[2]) == len(grupos) for r in rows)
    [fila] = [r for r in rows if r[0] == "0005"]
    assert fila[2][grupos.index("PAMI")] == D("-14114.00")
    analisis, _ = perdidas(fs)
    assert analisis and all(a.ganancia_total < 0 for a in analisis)
    assert [a.ganancia_total for a in analisis] == sorted(a.ganancia_total for a in analisis)


def test_margen_none_con_facturado_cero_y_costo_none(db_octubre):
    from metricas.calculos import _margen
    assert _margen(D("5"), D("0")) is None and _margen(None, D("5")) is None


def test_por_quien_atendio_sin_n_mas_1(db_octubre, django_assert_max_num_queries):
    pres = Presentacion.objects.create(fecha=date(2026, 10, 20))
    os_ = ObraSocial.objects.get(grupo="PAMI")
    f = Factura.objects.get(obra_social=os_)
    orden = f.prestaciones.first().orden
    for i in range(30):
        PacientePresentado.objects.create(
            presentacion=pres, obra_social=os_, nombre=f"SECRETO{i}", autorizacion=orden if i == 0 else f"9{i}",
            atendio="YACO" if i % 2 else "CANDE")
    with django_assert_max_num_queries(10):
        r = {x.atendio: x for x in por_quien_atendio(*OCT)}
    assert r["CANDE"].pacientes == 15 and r["YACO"].pacientes == 15
    assert r["CANDE"].liquidado > 0 and r["YACO"].liquidado == 0
    assert not hasattr(r["YACO"], "nombre")


def test_pantallas_y_xlsx(admin_client, db_octubre):
    pres = Presentacion.objects.create(fecha=date(2026, 10, 20))
    PacientePresentado.objects.create(presentacion=pres, obra_social=ObraSocial.objects.get(grupo="PAMI"), nombre="SECRETO", atendio="YACO")
    for nombre in ("resumen", "analisis", "obra_social", "matriz", "perdidas", "prestaciones", "atendio"):
        r = admin_client.get(reverse(f"metricas:{nombre}"), {"mes": "2026-10"})
        assert r.status_code == 200, nombre
        x = admin_client.get(reverse(f"metricas:{nombre}"), {"mes": "2026-10", "formato": "xlsx"})
        assert x["Content-Type"] == XLSX, nombre
        ws = load_workbook(io.BytesIO(x.content)).active
        assert ws.max_row >= 2 and ws.max_column >= 2, nombre
        assert b"SECRETO" not in x.content
    r = admin_client.get(reverse("metricas:analisis"), {"mes": "2026-10"})
    assert "≈" in r.content.decode()


def test_xlsx_numeros_y_fechas(admin_client, db_octubre):
    x = admin_client.get(reverse("metricas:prestaciones"), {"mes": "2026-10", "formato": "xlsx", "grupo": "PAMI", "codigo": "0005"})
    ws = load_workbook(io.BytesIO(x.content)).active
    cab = [c.value for c in ws[1]]
    assert cab[:6] == ["Factura", "Obra social", "Fecha", "Código", "Descripción", "Facturado"]
    assert ws.max_row == 1 + 1 or ws.max_row > 1
    fila = [c for c in ws[2]]
    assert all(r[3].value == "0005" and r[1].value == "PAMI" for r in ws.iter_rows(min_row=2))
    assert isinstance(fila[5].value, (int, float)) and fila[5].number_format == "#,##0.00"
    assert isinstance(fila[2].value, date)


def test_respuesta_xlsx_sanea_nombre():
    r = respuesta_xlsx('../mal"nombre\r\nX', ["a"], [[1]])
    cd = r["Content-Disposition"]
    assert ".." not in cd and "\n" not in cd and "/" not in cd and cd.endswith('.xlsx"')


def test_periodo_por_defecto_y_estado_vacio(admin_client, db):
    r = admin_client.get(reverse("metricas:resumen"))
    assert r.status_code == 200 and reverse("cobranza:subir") in r.content.decode()


def test_periodo_por_defecto_es_ultimo_mes_no_historico(admin_client, os_prueba):
    for n, per, hist in (("1", date(2026, 9, 1), False), ("2", date(2026, 10, 1), False), ("3", date(2026, 11, 1), True)):
        Factura.objects.create(
            numero=n, profesional_codigo="P", profesional_nombre="X", obra_social=os_prueba, periodo=per, total=D("10"),
            a_cargo_afiliado=0, a_cargo_mutual=10, fecha_recepcion=per, historica=hist)
    html = admin_client.get(reverse("metricas:resumen")).content.decode()
    assert 'value="2026-10"' in html
    r = admin_client.get(reverse("metricas:resumen"), {"desde": "2026-09", "hasta": "2026-10"})
    assert 'value="2026-09"' in r.content.decode()


def test_nav_apunta_a_metricas(admin_client, db):
    assert f'href="{reverse("metricas:resumen")}"' in admin_client.get(reverse("inicio")).content.decode()
