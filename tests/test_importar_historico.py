from datetime import date
from decimal import Decimal
from io import StringIO
from pathlib import Path

import openpyxl
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from cobranza.estados import estado_de
from cobranza.models import Factura, Movimiento
from pacientes.models import PacientePresentado, Presentacion
from precios.models import ObraSocial

ASSET = Path(__file__).resolve().parent.parent / "assets" / "LIQUIDACION YACO Y CANDE.xlsx"
PROF = "0475"
CABECERA = ["PERIODO", "OBRA SOCIAL", "CODIGO", "FACTURA", "IMPORTE", "CANCELADO", "SALDO", "OBSERVACIONES"]


def importar(facturas, pacientes=None, hoja="2026"):
    out = StringIO()
    args = ["--facturas", str(facturas), "--hoja", hoja, "--profesional", PROF]
    if pacientes:
        args += ["--pacientes", str(pacientes)]
    call_command("importar_excel_historico", *args, stdout=out)
    return out.getvalue()


@pytest.fixture
def asset():
    if not ASSET.exists():
        pytest.skip("assets/ no está en el repo (datos reales)")
    return ASSET


@pytest.fixture
def libro(tmp_path):
    """Libro chico con datos inventados: facturas en '2026' y presentaciones."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "2026"
    ws.append(CABECERA)
    ws.append([date(2026, 9, 1), "PAMI", "60000  NRO.35849 PAMI ROSARIO", 70543, 449250, 287520, 161730, "abono el 64%"])
    ws.append([date(2026, 4, 1), "IAPOS", "5800  IAPOS", 70156, "891.250,00", "846.687,50", None, "ABONO 95% 29-05"])
    ws.append([date(2026, 4, 1), "IAPOS", "5800  IAPOS", 70156, None, 160425, None, "REAJUSTO 18% 31-08"])
    ws.append([date(2026, 10, 1), "NUEVA", "99001  OBRA NUEVA SA", 70700, 1000, None, 1000, None])
    ws.append([date(2026, 10, 1), "IAPOS", "5800  IAPOS", None, None, None, None, None])  # sin factura
    ws.append([date(2026, 10, 1), "IAPOS", "5800  IAPOS", 70701, None, 50, None, "REAJUSTO 5%"])  # factura inexistente
    ws.append([date(2026, 10, 1), "X", "SIN NUMERO", 70702, 10, None, None, None])  # CODIGO sin número
    ps = wb.create_sheet("Listado de pac presentados")
    ps.append(["PRESENTADO EN CTB 30/09"])
    ps.append(["OBRA SOCIAL", "PACIENTE", "AUTORIZACION", "ESTADO / TOTAL", "CONDICION"])
    ps.append(["PAMI", "Paciente Uno", 111, 500.5, None])
    ps.append(["FEDERADA", "Paciente Dos", "A-2", None, "ok"])
    ps.append(["NOEXISTE", "Paciente Tres", 3, None, None])
    ps.append(["PRESENTADO EN CTB 15/10"])
    ps.append(["OBRA SOCIAL", "PACIENTE", "AUTORIZACION", "ESTADO / TOTAL", "CONDICION"])
    ps.append(["IAPOS", "Paciente Cuatro", 4, None, None])
    p = tmp_path / "chico.xlsx"
    wb.save(p)
    return p


def test_importa_hoja_2026_de_liquidacion(db, asset):
    wb = openpyxl.load_workbook(asset, data_only=True)
    esperados = {r[3] for r in wb["2026"].iter_rows(min_row=2, values_only=True) if r[3] is not None}
    importar(asset)
    assert Factura.objects.filter(historica=True).count() == len(esperados)
    f = Factura.objects.get(numero="70543", profesional_codigo=PROF)
    e = estado_de(f, date(2026, 12, 3))
    assert (f.total, e.cobrado, e.porcentaje_cobrado) == (Decimal("449250"), Decimal("287520"), Decimal("0.64"))


def test_importa_presentaciones(db, asset):
    importar(asset, pacientes=asset)
    assert set(Presentacion.objects.values_list("fecha", flat=True)) == {
        date(2026, 9, 30), date(2026, 10, 15), date(2026, 10, 30)}
    assert Presentacion.objects.get(fecha=date(2026, 9, 30)).pacientes.count() == 8
    assert not PacientePresentado.objects.exclude(atendio="").exists()


def test_libro_chico_facturas_movimientos_y_filas_ignoradas(db, libro):
    salida = importar(libro)
    assert Factura.objects.filter(historica=True).count() == 3
    pami = Factura.objects.get(numero="70543")
    assert pami.movimientos.get().tipo == "AJUSTE"
    assert pami.movimientos.get().nota == "abono el 64%"
    assert pami.movimientos.get().fecha == date(2026, 9, 1)
    iapos = Factura.objects.get(numero="70156")
    assert iapos.total == Decimal("891250.00")
    assert sorted(iapos.movimientos.values_list("tipo", "importe")) == [
        ("AJUSTE", Decimal("846687.50")), ("REAJUSTE", Decimal("160425.00"))]
    assert iapos.movimientos.get(tipo="AJUSTE").fecha == date(2026, 5, 29)
    nueva = ObraSocial.objects.get(codigo="99001")
    assert (nueva.nombre, nueva.grupo, nueva.version_nbu.nombre, nueva.regla_autorizacion) == (
        "OBRA NUEVA SA", "NUEVA", "2016", "IGUAL")
    assert "OBRA NUEVA SA" in salida
    assert "hoja 2026 fila 6" in salida and "hoja 2026 fila 7" in salida and "hoja 2026 fila 8" in salida


def test_presentaciones_libro_chico_informa_obra_social_desconocida(db, libro):
    salida = importar(libro, pacientes=libro)
    assert Presentacion.objects.get(fecha=date(2026, 9, 30)).pacientes.count() == 2
    assert Presentacion.objects.get(fecha=date(2026, 10, 15)).pacientes.count() == 1
    assert "Paciente" not in salida
    assert "Listado de pac presentados fila 5" in salida


def test_no_duplica_con_txt(db, libro):
    os_ = ObraSocial.objects.get(codigo="60000")
    ya = Factura.objects.create(
        numero="70543", profesional_codigo=PROF, profesional_nombre="X", obra_social=os_, periodo=date(2026, 9, 1),
        total=Decimal("449250"), a_cargo_afiliado=0, a_cargo_mutual=Decimal("449250"), fecha_recepcion=date(2026, 9, 5))
    importar(libro)
    assert Factura.objects.filter(numero="70543").count() == 1
    ya.refresh_from_db()
    assert not ya.historica and "abono el 64%" in ya.observaciones
    assert not ya.movimientos.exists()


def test_es_idempotente(db, libro):
    importar(libro, pacientes=libro)
    antes = (Factura.objects.count(), Movimiento.objects.count(), ObraSocial.objects.count(),
             Presentacion.objects.count(), PacientePresentado.objects.count())
    importar(libro, pacientes=libro)
    assert antes == (Factura.objects.count(), Movimiento.objects.count(), ObraSocial.objects.count(),
                     Presentacion.objects.count(), PacientePresentado.objects.count())


def test_hoja_inexistente_no_guarda_nada(db, libro):
    with pytest.raises(CommandError, match="hoja"):
        importar(libro, hoja="1999")
    assert not Factura.objects.exists()


def test_encabezados_faltantes_revierte_todo(db, tmp_path):
    wb = openpyxl.Workbook()
    wb.active.title = "2026"
    wb.active.append(["PERIODO", "FACTURA"])
    p = tmp_path / "malo.xlsx"
    wb.save(p)
    with pytest.raises(CommandError, match="encabezados"):
        importar(p)


def _libro_con(tmp_path, facturas=(), pacientes=()):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "2026"
    ws.append(CABECERA)
    for f in facturas:
        ws.append(f)
    ps = wb.create_sheet("Listado de pac presentados")
    for f in pacientes:
        ps.append(f)
    p = tmp_path / "x.xlsx"
    wb.save(p)
    return p


def test_reajuste_antes_de_su_factura_se_aplica_y_es_idempotente(db, tmp_path):
    p = _libro_con(tmp_path, [
        [date(2026, 4, 1), "IAPOS", "5800  IAPOS", 70156, None, 160425, None, "REAJUSTO 18% 31-08"],
        [date(2026, 4, 1), "IAPOS", "5800  IAPOS", 70156, 891250, 846687.5, None, "ABONO 95%"]])
    salida = importar(p)
    f = Factura.objects.get(numero="70156")
    assert sorted(f.movimientos.values_list("tipo", flat=True)) == ["AJUSTE", "REAJUSTE"]
    assert "Filas ignoradas: 0" in salida
    importar(p)
    assert Movimiento.objects.count() == 2


def test_pacientes_repetidos_no_se_pierden_ni_se_duplican(db, tmp_path):
    p = _libro_con(tmp_path, pacientes=[
        ["PRESENTADO EN CTB 30/09"], ["OBRA SOCIAL", "PACIENTE"],
        ["PAMI", "Fake Uno", 1], ["PAMI", "Fake Uno", 1]])
    importar(p, pacientes=p)
    assert PacientePresentado.objects.count() == 2
    importar(p, pacientes=p)
    assert PacientePresentado.objects.count() == 2


def test_reajustes_identicos_repetidos_se_conservan(db, tmp_path):
    fila = [date(2026, 4, 1), "IAPOS", "5800  IAPOS", 70156, None, 100, None, "REAJUSTO"]
    p = _libro_con(tmp_path, [[date(2026, 4, 1), "IAPOS", "5800  IAPOS", 70156, 1000, None, None, None], fila, fila])
    importar(p)
    importar(p)
    assert Movimiento.objects.filter(tipo="REAJUSTE").count() == 2


def test_filas_malas_se_informan_sin_explotar_ni_dejar_huerfanos(db, tmp_path):
    p = _libro_con(tmp_path, [
        ["no es fecha", "ZZ", "99555  ZETA", 70800, 100, None, None, None],
        [date(2026, 4, 1), "ZZ", "99556  ZETA", 70801, 100, "0,00", None, None],
        [date(2026, 4, 1), "ZZ", "99557  ZETA", 70802, None, None, None, None]],
        pacientes=[["PRESENTADO EN CTB 31/02"], ["PAMI", "Fake Dos", 1]])
    salida = importar(p, pacientes=p)
    assert not ObraSocial.objects.filter(codigo="99555").exists()
    assert Factura.objects.filter(numero="70801").exists() and not Movimiento.objects.exists()
    for esperado in ("hoja 2026 fila 2", "hoja 2026 fila 4", "Listado de pac presentados fila 1",
                     "Listado de pac presentados fila 2"):
        assert esperado in salida


def test_txt_con_cancelado_se_cuenta_y_observaciones_por_linea(db, tmp_path):
    os_ = ObraSocial.objects.get(codigo="60000")
    Factura.objects.create(
        numero="70543", profesional_codigo=PROF, profesional_nombre="X", obra_social=os_, periodo=date(2026, 9, 1),
        total=Decimal("100"), a_cargo_afiliado=0, a_cargo_mutual=Decimal("100"), fecha_recepcion=date(2026, 9, 5),
        observaciones="abono el 64% parcial")
    p = _libro_con(tmp_path, [[date(2026, 9, 1), "PAMI", "60000  PAMI", 70543, 100, 64, None, "abono el 64%"]])
    assert "1 facturas ya cargadas: no se cargó el cancelado" in importar(p)
    assert Factura.objects.get(numero="70543").observaciones.splitlines() == ["abono el 64% parcial", "abono el 64%"]


def test_hoja_sin_anio_exige_anio(db, tmp_path):
    p = _libro_con(tmp_path)
    p2 = openpyxl.load_workbook(p)
    p2["2026"].title = "Hoja1"
    p2.save(p)
    with pytest.raises(CommandError, match="--anio"):
        importar(p, hoja="Hoja1")


def test_observacion_multilinea_no_se_repite(db, tmp_path):
    os_ = ObraSocial.objects.get(codigo="60000")
    Factura.objects.create(
        numero="70543", profesional_codigo=PROF, profesional_nombre="X", obra_social=os_, periodo=date(2026, 9, 1),
        total=Decimal("100"), a_cargo_afiliado=0, a_cargo_mutual=Decimal("100"), fecha_recepcion=date(2026, 9, 5))
    p = _libro_con(tmp_path, [[date(2026, 9, 1), "PAMI", "60000  PAMI", 70543, 100, None, None, "linea uno\nlinea dos"]])
    importar(p)
    importar(p)
    assert Factura.objects.get(numero="70543").observaciones == "linea uno\nlinea dos"


def test_reajuste_con_importe_en_blanco_antes_de_su_factura(db, tmp_path):
    p = _libro_con(tmp_path, [
        [date(2026, 4, 1), "IAPOS", "5800  IAPOS", 70156, "  ", 100, None, "REAJUSTO"],
        [date(2026, 4, 1), "IAPOS", "5800  IAPOS", 70156, 1000, None, None, None]])
    assert "Filas ignoradas: 0" in importar(p)
    assert Factura.objects.get(numero="70156").movimientos.filter(tipo="REAJUSTE").count() == 1
    importar(p)
    assert Movimiento.objects.count() == 1
