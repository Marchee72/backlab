from decimal import Decimal
from functools import lru_cache

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core.errores import ArchivoInvalido
from precios.lectores.nbu_pdf import leer_nbu_pdf
from precios.models import PracticaNBU, VersionNBU
from tests.conftest import leer_asset

pytestmark = pytest.mark.lento


@lru_cache(maxsize=None)
def leer(nombre):
    return leer_nbu_pdf(leer_asset(nombre))


@pytest.mark.parametrize("archivo,minimo", [
    ("N.B.U.-_Version_2.012.pdf", 390), ("NBU-Version-2012-Act.-2016.pdf", 1260), ("NBU2012 ACT. 2023.pdf", 1390)])
def test_cantidad_de_practicas(archivo, minimo):
    assert len(leer(archivo)) >= minimo


@pytest.mark.parametrize("archivo,codigo,ub", [
    ("NBU-Version-2012-Act.-2016.pdf", "660475", Decimal("3")),
    ("NBU-Version-2012-Act.-2016.pdf", "660837", Decimal("9")),
    ("NBU-Version-2012-Act.-2016.pdf", "660865", Decimal("9")),
    ("NBU-Version-2012-Act.-2016.pdf", "668298", Decimal("11")),
    ("NBU2012 ACT. 2023.pdf", "660001", Decimal("6")),
    ("NBU2012 ACT. 2023.pdf", "660475", Decimal("5")),
    ("NBU2012 ACT. 2023.pdf", "660837", Decimal("1")),   # verificado: el PDF dice 1
    ("NBU2012 ACT. 2023.pdf", "660002", Decimal("1")),   # código de 4 dígitos en el PDF
    ("N.B.U.-_Version_2.012.pdf", "660481", Decimal("5")),
])
def test_valores_conocidos(archivo, codigo, ub):
    assert leer(archivo)[codigo][1] == ub


def test_pdf_sin_practicas():
    with pytest.raises(ArchivoInvalido):
        leer_nbu_pdf(leer_asset("Nomenclador_LaboratorioTurner.pdf"))


def test_no_es_pdf():
    with pytest.raises(ArchivoInvalido):
        leer_nbu_pdf(b"esto no es un pdf")


def test_cargar_nbu_reemplaza_practicas(db, tmp_path):
    ruta = tmp_path / "nbu.pdf"
    ruta.write_bytes(leer_asset("NBU2012 ACT. 2023.pdf"))
    v = VersionNBU.objects.get(nombre="2023")  # ya cargada por la fixture de sesión
    PracticaNBU.objects.create(version=v, codigo="669999", ub=Decimal("1"))
    call_command("cargar_nbu", "2023", str(ruta))
    call_command("cargar_nbu", "2023", str(ruta))  # idempotente
    assert not v.practicas.filter(codigo="669999").exists()
    assert v.practicas.count() >= 1390
    assert v.practicas.get(codigo="660001").ub == Decimal("6")


def test_cargar_nbu_base_inexistente(db, tmp_path):
    ruta = tmp_path / "nbu.pdf"
    ruta.write_bytes(leer_asset("NBU2012 ACT. 2023.pdf"))
    with pytest.raises(CommandError):
        call_command("cargar_nbu", "X", str(ruta), "--base", "no-existe")
    assert not VersionNBU.objects.filter(nombre="X").exists()
