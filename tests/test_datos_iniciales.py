from decimal import Decimal

import pytest
from django.core.management import call_command

from cobranza.lectores.factura_txt import leer_factura_txt
from precios.models import ExcepcionUB, ObraSocial, PracticaNBU, ValorUB, VersionNBU
from precios.servicios import precio_esperado

from tests.conftest import leer_asset


@pytest.mark.parametrize("archivo,cierran,total", [
    ("112901713", 25, 25), ("112905800", 20, 21), ("112913000", 34, 34), ("112920000", 12, 12),
    ("112938400", 11, 11), ("112952000", 25, 25), ("112988000", 17, 17),
    # spec §8 decía 500/262/12 (script manual que no leía renglones "<código> <ub>" sin descripción); el lector da 502 cierran, 264 no cierran, 8 sin U.B.
    ("112960000", 502, 774)])
def test_verificacion_contra_facturas_de_octubre(db, archivo, cierran, total):
    f = leer_factura_txt(leer_asset(f"facturas/{archivo}.TXT"))
    os_ = ObraSocial.objects.get(codigo=f.os_codigo)
    ok = sum(1 for r in f.renglones
             if (p := precio_esperado(os_, "66" + r.codigo, r.fecha)) is not None and abs(p - r.importe) <= Decimal("1"))
    assert (ok, len(f.renglones)) == (cierran, total)


def test_es_idempotente(db):
    call_command("cargar_datos_iniciales")
    assert ObraSocial.objects.count() == 9 and ExcepcionUB.objects.count() == 4
    assert ValorUB.objects.count() == 9
    assert VersionNBU.objects.get(nombre="2024").base.nombre == "2023"


def test_segunda_corrida_no_pisa_ediciones_del_laboratorio(db):
    p = PracticaNBU.objects.filter(version__nombre="2016").order_by("codigo").first()
    p.ub = Decimal("99.9999")
    p.save()
    call_command("cargar_datos_iniciales")
    assert PracticaNBU.objects.get(pk=p.pk).ub == Decimal("99.9999")


def test_assets_por_defecto_no_depende_del_directorio_actual(db, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # con "assets" relativo esto fallaría al buscar los PDF
    call_command("cargar_datos_iniciales")
