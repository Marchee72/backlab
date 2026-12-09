import io
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from cobranza.cargas import cargar_factura, cargar_recibos
from cobranza.models import Factura, Prestacion
from core.exportar import respuesta_xlsx
from metricas.calculos import (
    filas, matriz, perdidas, por_analisis, por_obra_social, resumen)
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
    fs = por_obra_social(filas(*OCT), OCT)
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
        por_analisis(fs), por_obra_social(fs, OCT), matriz(fs), perdidas(fs)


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


def _filas_xlsx(client, nombre, **params):
    x = client.get(reverse(f"metricas:{nombre}"), {"mes": "2026-10", "formato": "xlsx", **params})
    assert x["Content-Type"] == XLSX, nombre
    ws = load_workbook(io.BytesIO(x.content)).active
    return x, [[c.value for c in r] for r in ws.iter_rows()]


def test_pantallas_y_xlsx(admin_client, db_octubre):
    pres = Presentacion.objects.create(fecha=date(2026, 10, 20))
    PacientePresentado.objects.create(presentacion=pres, obra_social=ObraSocial.objects.get(grupo="PAMI"), nombre="SECRETO", atendio="YACO")
    fs = filas(*OCT)
    esperado = {
        "resumen": 15, "analisis": len(por_analisis(fs)), "obra_social": len(por_obra_social(fs, OCT)),
        "matriz": len(matriz(fs)[1]), "perdidas": len(perdidas(fs)[0]), "prestaciones": len(fs)}
    for nombre, n in esperado.items():
        assert admin_client.get(reverse(f"metricas:{nombre}"), {"mes": "2026-10"}).status_code == 200, nombre
        x, filas_x = _filas_xlsx(admin_client, nombre)
        assert len(filas_x) == 1 + n, nombre
        assert b"SECRETO" not in x.content
    html = admin_client.get(reverse("metricas:analisis"), {"mes": "2026-10"}).content.decode()
    assert "≈" in html


def test_perdidas_exporta_las_dos_tablas(admin_client, db_octubre):
    analisis, prestaciones = perdidas(filas(*OCT))
    _, a = _filas_xlsx(admin_client, "perdidas")
    _, p = _filas_xlsx(admin_client, "perdidas", tabla="prestaciones")
    assert len(a) == 1 + len(analisis) and a[0][0] == "Código" and "Cantidad" in a[0]
    assert len(p) == 1 + len(prestaciones) and "Factura" in p[0] and "Ganancia" in p[0]
    assert all(r[p[0].index("Ganancia")] < 0 for r in p[1:])
    html = admin_client.get(reverse("metricas:perdidas"), {"mes": "2026-10"}).content.decode()
    assert "tabla=analisis" in html and "tabla=prestaciones" in html


def test_matriz_marca_aproximados(admin_client, db_octubre):
    html = admin_client.get(reverse("metricas:matriz"), {"mes": "2026-10"}).content.decode()
    assert "≈ -$ 14.114,00" in html  # 0005 PAMI: costo del nomenclador más antiguo
    assert "solo las celdas con costo" in html


def _fac(os_, numero, total, renglones, periodo=date(2026, 10, 1)):
    f = Factura.objects.create(
        numero=numero, profesional_codigo="P", profesional_nombre="X", obra_social=os_, periodo=periodo, total=D(total),
        a_cargo_afiliado=0, a_cargo_mutual=D(total), fecha_recepcion=periodo)
    for i, imp in enumerate(renglones, 1):
        Prestacion.objects.create(factura=f, renglon=i, fecha=periodo, orden=str(i), afiliado="1", codigo="0005",
                                  descripcion="X", importe=D(imp))
    return f


def test_control_no_compensa_errores_entre_facturas(os_prueba):
    _fac(os_prueba, "1", "100", ["110"])  # +10
    _fac(os_prueba, "2", "100", ["90"])  # -10
    [o] = por_obra_social(filas(*OCT), OCT)
    assert o.control == D("20") and o.facturas_con_diferencia == "1, 2"


def test_control_atrapa_factura_sin_renglones(os_prueba):
    _fac(os_prueba, "1", "100", ["100"])
    _fac(os_prueba, "2", "50", [])
    fs = filas(*OCT)
    [o] = por_obra_social(fs, OCT)
    assert o.control == D("50") and o.facturas_con_diferencia == "2"


def test_por_obra_social_exige_periodo(os_prueba):
    with pytest.raises(TypeError):
        por_obra_social(filas(*OCT))


def test_xlsx_numeros_y_fechas(admin_client, db_octubre):
    esperadas = [f for f in filas(*OCT) if f.grupo_os == "PAMI" and f.codigo == "0005"]
    assert esperadas
    _, datos = _filas_xlsx(admin_client, "prestaciones", grupo="PAMI", codigo="0005")
    assert datos[0][:6] == ["Factura", "Obra social", "Fecha", "Código", "Descripción", "Facturado"]
    assert len(datos) == 1 + len(esperadas)
    assert all(r[1] == "PAMI" and r[3] == "0005" for r in datos[1:])
    x = admin_client.get(reverse("metricas:prestaciones"), {"mes": "2026-10", "formato": "xlsx", "grupo": "PAMI", "codigo": "0005"})
    fila = load_workbook(io.BytesIO(x.content)).active[2]
    assert isinstance(fila[5].value, (int, float)) and fila[5].number_format == "#,##0.00"
    assert isinstance(fila[2].value, date)  # datetime es subclase de date: openpyxl devuelve datetime


def test_control_cero_cuando_cierra(os_prueba):
    _fac(os_prueba, "1", "100", ["60", "40"])
    [o] = por_obra_social(filas(*OCT), OCT)
    assert o.control == 0 and o.facturas_con_diferencia == ""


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


def test_propio_no_cuenta_como_sin_costo(os_prueba):
    from precios.models import RelacionTurner
    _fac(os_prueba, "P1", "300", ["100", "200"])
    RelacionTurner.objects.create(codigo_factura="0005", propio=True)
    fs = filas(*OCT)
    assert all(f.tipo_costo == "PROPIO" and f.costo is None and f.ganancia is None for f in fs)
    r = resumen(fs)
    assert (r.propios, r.facturado_propios, r.sin_costo, r.facturado_sin_costo) == (2, D("300"), 0, 0)
    assert por_analisis(fs)[0].resultado == "PROPIO"
    [o] = por_obra_social(fs, OCT)
    assert (o.facturado_propios, o.facturado_sin_costo) == (D("300"), 0)


def test_propio_derivado_usa_costo_de_derivacion(os_prueba):
    from precios.models import CostoDerivacion, RelacionTurner
    f = _fac(os_prueba, "P1", "100", ["100"])
    r = RelacionTurner.objects.create(codigo_factura="0005", propio=True)
    CostoDerivacion.objects.create(relacion=r, importe=D("30"), desde=date(2026, 1, 1))
    f.prestaciones.update(derivada=True)
    [fila] = filas(*OCT)
    assert (fila.tipo_costo, fila.costo, fila.ganancia) == ("ESTIMADO", D("30"), D("70"))


def test_propio_derivado_sin_costo_es_sin_costo(os_prueba):
    from precios.models import NomencladorTurner, RelacionTurner
    NomencladorTurner.objects.all().delete()
    f = _fac(os_prueba, "P1", "100", ["100"])
    RelacionTurner.objects.create(codigo_factura="0005", propio=True)
    f.prestaciones.update(derivada=True)
    r = resumen(filas(*OCT))
    assert (r.sin_costo, r.propios) == (1, 0)


def test_pantallas_muestran_propios(admin_client, os_prueba):
    from precios.models import RelacionTurner
    _fac(os_prueba, "P1", "300", ["100", "200"])
    RelacionTurner.objects.create(codigo_factura="0005", propio=True)
    html = admin_client.get(reverse("metricas:resumen"), {"mes": "2026-10"}).content.decode()
    assert "2 propios" in html and "Facturado propios" in html
    assert "Fact. propios" in admin_client.get(reverse("metricas:obra_social"), {"mes": "2026-10"}).content.decode()
    _, filas_x = _filas_xlsx(admin_client, "resumen")
    assert ["Facturado propios", 300] in filas_x


def test_ordenes_y_pacientes_por_obra_social(os_prueba):
    f = _fac(os_prueba, "P1", "300", [])
    for i, (orden, afiliado, imp) in enumerate((("A", "1", "100"), ("A", "1", "50"), ("B", "2", "150")), 1):
        Prestacion.objects.create(factura=f, renglon=i, fecha=f.periodo, orden=orden, afiliado=afiliado, codigo="0005",
                                  descripcion="X", importe=D(imp))
    [o] = por_obra_social(filas(*OCT), OCT)
    assert (o.ordenes, o.pacientes, o.por_orden) == (2, 2, D("150"))


def test_obra_social_sin_renglones_no_divide(os_prueba):
    _fac(os_prueba, "P1", "300", [])
    [o] = por_obra_social(filas(*OCT), OCT)
    assert (o.ordenes, o.pacientes, o.por_orden) == (0, 0, None)


def test_pantalla_obra_social_con_ordenes(admin_client, os_prueba):
    _fac(os_prueba, "P1", "300", ["100", "200"])
    html = admin_client.get(reverse("metricas:obra_social"), {"mes": "2026-10"}).content.decode()
    assert "Órdenes" in html and "Pacientes" in html and "$ por orden" in html
    _, filas_x = _filas_xlsx(admin_client, "obra_social")
    assert filas_x[0][2:5] == ["Órdenes", "Pacientes", "$ por orden"]


def _cobro(f, tipo, importe, fecha, recibo=True):
    from cobranza.models import Movimiento, Recibo
    r = Recibo.objects.get_or_create(fecha=fecha, profesional_codigo="P", defaults=dict(
        numero=f"R{fecha:%m%d}", profesional_nombre="X", subtotal=0, total_retenciones=0, neto=0))[0] if recibo else None
    return Movimiento.objects.create(factura=f, remito=f.numero, profesional_codigo="P", tipo=tipo, fecha=fecha,
                                     importe=D(importe), recibo=r)


def test_cobrado_posterior(os_prueba):
    from metricas.calculos import cobrado_posterior
    f = _fac(os_prueba, "P1", "101", ["101"])
    _cobro(f, "PAGO", "95", date(2026, 11, 15)); _cobro(f, "REAJUSTE", "5", date(2027, 2, 10))
    _cobro(f, "PAGO", "1", date(2026, 10, 20)); _cobro(f, "DEBITO", "3", date(2026, 12, 1))
    assert cobrado_posterior({f.pk}, date(2026, 10, 31)) == [(date(2026, 11, 15), D("95")), (date(2027, 2, 10), D("5"))]


def test_cobrado_posterior_ajuste_manual(os_prueba):
    from metricas.calculos import cobrado_posterior
    f = _fac(os_prueba, "P1", "100", ["100"])
    _cobro(f, "AJUSTE", "7", date(2026, 12, 1), recibo=False)
    _cobro(f, "PAGO", "93", date(2026, 11, 15))
    assert cobrado_posterior({f.pk}, date(2026, 10, 31)) == [(date(2026, 11, 15), D("93")), (None, D("7"))]


def test_resumen_muestra_cobrado_posterior(admin_client, os_prueba):
    f = _fac(os_prueba, "P1", "100", ["100"])
    _cobro(f, "PAGO", "95", date(2026, 11, 15)); _cobro(f, "AJUSTE", "5", date(2026, 12, 1), recibo=False)
    html = admin_client.get(reverse("metricas:resumen"), {"mes": "2026-10"}).content.decode()
    assert "Incluye $ 100,00 cobrados en meses posteriores" in html and "15/11/2026" in html and "ajuste manual" in html
