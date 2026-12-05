from datetime import date
from decimal import Decimal

import pytest

from cobranza.lectores.recibo_pdf import Deduccion, RenglonRecibo, _parsear, leer_recibos_pdf
from core.errores import ArchivoInvalido
from tests.conftest import leer_asset

TEXTO = """Recibos{n} CENTRO
PAGO DE HONORARIOS 30/11/26
1129 BERNAT YACO 2000
MES/P*O.SOC*REMITO* CONCEPTO
10/26 05800 070615 ABONA 95% 1,000.00
{extra}SUBTOTALES 1,000.00 0.00
4.5% CUOTA SOCIETARIA 45.00
TOTALES 1,000.00 45.00
NETO A COBRAR 955.00
"""


def test_recibo_30_11():
    [r] = leer_recibos_pdf(leer_asset("recibos/RECIBOS301126-160.pdf"))
    assert r.numero == "159"
    assert (r.fecha, r.profesional_codigo, r.profesional_nombre) == (date(2026, 11, 30), "1129", "BERNAT YACO")
    assert r.renglones == [
        RenglonRecibo(date(2026, 10, 1), "5800", "70615", "ABONA 95%", Decimal("95"), Decimal("170689.35"), Decimal("0")),
        RenglonRecibo(date(2026, 10, 1), "60000", "70614", "ANT 97%", Decimal("97"), Decimal("3441899.50"), Decimal("0"))]
    assert (r.subtotal, r.total_retenciones, r.neto) == (Decimal("3612588.85"), Decimal("227755.31"), Decimal("3384833.54"))
    assert len(r.deducciones) == 8
    assert r.deducciones[0] == Deduccion("CUOTA SOCIETARIA", Decimal("4.5"), Decimal("162566.49"))
    assert r.deducciones[2] == Deduccion("FONDO PRESTAMOS", None, Decimal("0.00"))
    assert sum(d.importe for d in r.deducciones) == r.total_retenciones


def test_varios_recibos_en_un_texto():
    rs = _parsear(TEXTO.format(n=1, extra="") + TEXTO.format(n=2, extra=""))
    assert [r.numero for r in rs] == ["1", "2"]


def test_renglon_que_no_encaja_se_rechaza_sin_datos():
    with pytest.raises(ArchivoInvalido, match=r"Línea 6") as e:
        _parsear(TEXTO.format(n=1, extra="RENGLON RARO 9,999.00\n"))
    assert "9,999" not in str(e.value) and "RARO" not in str(e.value)


@pytest.mark.lento
def test_pdf_que_no_es_recibo():
    with pytest.raises(ArchivoInvalido):
        leer_recibos_pdf(leer_asset("Nomenclador_LaboratorioTurner.pdf"))
