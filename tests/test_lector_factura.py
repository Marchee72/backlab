import re
from datetime import date
from decimal import Decimal

import pytest

from cobranza.lectores.factura_txt import leer_factura_txt
from core.errores import ArchivoInvalido
from tests.conftest import leer_asset


def test_avalian():
    f = leer_factura_txt(leer_asset("facturas/112901713.TXT"))
    assert (f.numero, f.os_codigo, f.os_nombre, f.periodo, f.hoja) == ("70621", "1713", "AVALIAN ON LINE GRAVADO", date(2026, 10, 1), 115)
    assert (f.profesional_codigo, f.profesional_nombre) == ("1129", "BERNAT YACO")
    assert (f.total, f.cant_ordenes, f.cant_prestaciones) == (Decimal("208625.45"), 2, 25)
    assert (f.a_cargo_afiliado, f.a_cargo_mutual) == (Decimal("0.00"), Decimal("208625.45"))
    r = f.renglones[0]  # orden y afiliado son datos de un paciente: se controla la forma, no el valor
    assert (r.fecha, r.codigo, r.descripcion, r.importe) == (date(2026, 10, 27), "0001", "ACTO BIOQUIMICO", Decimal("4243.23"))
    assert re.fullmatch(r"\d{12}", r.orden) and re.fullmatch(r"\d{9} \d{2}", r.afiliado)


def test_medife_prefijo_distinto():
    f = leer_factura_txt(leer_asset("facturas/112938400.TXT"))
    assert (f.numero, len(f.renglones), f.total) == ("70631", 11, Decimal("51130.30"))
    r = f.renglones[0]
    assert re.fullmatch(r"\d{8}", r.orden) and re.fullmatch(r"\d{12}", r.afiliado)


def test_pami_fechas_de_meses_anteriores():
    f = leer_factura_txt(leer_asset("facturas/112960000.TXT"))
    assert (len(f.renglones), f.cant_ordenes, f.total) == (774, 124, Decimal("3548350.00"))
    assert any(r.fecha.month == 6 and r.fecha.year == 2026 for r in f.renglones)


@pytest.mark.parametrize("archivo", ["112901713", "112905800", "112913000", "112920000", "112938400", "112952000", "112960000", "112988000"])
def test_suma_y_cantidades_cierran(archivo):
    f = leer_factura_txt(leer_asset(f"facturas/{archivo}.TXT"))
    assert sum(r.importe for r in f.renglones) == f.total
    assert len(f.renglones) == f.cant_prestaciones


def test_anio_anterior():
    base = leer_asset("facturas/112901713.TXT").decode("latin-1").splitlines()
    base[3] = "                                                 ENERO           2027"
    base[13] = "000*28/12*1*2*0001-ACTO BIOQUIMICO   4243.23"
    f = leer_factura_txt("\n".join(base).encode("latin-1"))
    assert f.periodo == date(2027, 1, 1)
    assert f.renglones[0].fecha == date(2026, 12, 28)
    assert f.renglones[1].fecha == date(2026, 10, 27)


def test_archivo_invalido():
    with pytest.raises(ArchivoInvalido):
        leer_factura_txt(b"cualquier cosa")


@pytest.mark.parametrize("codigo", ["09A3", "123", "12345", ""])
def test_codigo_que_no_es_de_4_digitos(codigo):
    base = leer_asset("facturas/112901713.TXT").decode("latin-1").splitlines()
    base[13] = f"000*28/10*1*2*{codigo}-ACTO BIOQUIMICO   4243.23"
    with pytest.raises(ArchivoInvalido, match="línea 14"):
        leer_factura_txt("\n".join(base).encode("latin-1"))
