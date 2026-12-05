from decimal import Decimal
from unittest import mock

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core.errores import ArchivoInvalido
from precios.models import PracticaNBU, VersionNBU

LECTOR = "precios.management.commands.cargar_nbu.leer_nbu_pdf"


def cargar(tmp_path, practicas, nombre="V", *extra):
    ruta = tmp_path / "f.pdf"
    ruta.write_bytes(b"x")
    with mock.patch(LECTOR, return_value=practicas):
        call_command("cargar_nbu", nombre, str(ruta), *extra)


def historial_v():
    return PracticaNBU.history.filter(version__nombre="V")


def practicas_v():
    return PracticaNBU.objects.filter(version__nombre="V")


def historial(tipo):
    return PracticaNBU.history.filter(history_type=tipo, version__nombre="V")


def test_recarga_sin_base_conserva_la_base(db, tmp_path):
    VersionNBU.objects.create(nombre="X")
    p = {"660001": ("A", Decimal("1"))}
    cargar(tmp_path, p, "V", "--base", "X")
    cargar(tmp_path, p, "V")
    assert VersionNBU.objects.get(nombre="V").base.nombre == "X"


def test_base_igual_al_nombre(db, tmp_path):
    VersionNBU.objects.create(nombre="V")
    with pytest.raises(CommandError):
        cargar(tmp_path, {"660001": ("A", Decimal("1"))}, "V", "--base", "V")


def test_misma_carga_dos_veces_no_toca_historial(db, tmp_path):
    p = {"660001": ("A", Decimal("1")), "660002": ("B", Decimal("2"))}
    cargar(tmp_path, p)
    antes = historial_v().count()
    cargar(tmp_path, p)
    assert historial_v().count() == antes
    assert practicas_v().count() == 2


def test_cambio_de_ub_deja_una_fila_de_historial(db, tmp_path):
    cargar(tmp_path, {"660001": ("A", Decimal("1")), "660002": ("B", Decimal("2"))})
    cargar(tmp_path, {"660001": ("A", Decimal("5")), "660002": ("B", Decimal("2"))})
    assert historial("~").count() == 1
    h = historial("~").get()
    assert h.ub == Decimal("5") and h.prev_record.ub == Decimal("1")


def test_codigo_que_desaparece_deja_una_fila_de_baja(db, tmp_path):
    cargar(tmp_path, {"660001": ("A", Decimal("1")), "660002": ("B", Decimal("2"))})
    cargar(tmp_path, {"660001": ("A", Decimal("1"))})
    assert historial("-").count() == 1
    assert historial("-").get().codigo == "660002"
    assert list(practicas_v().values_list("codigo", flat=True)) == ["660001"]


def test_codigo_nuevo_se_crea(db, tmp_path):
    cargar(tmp_path, {"660001": ("A", Decimal("1"))})
    cargar(tmp_path, {"660001": ("A", Decimal("1")), "660003": ("C", Decimal("3"))})
    assert practicas_v().count() == 2


def test_archivo_invalido_no_toca_lo_existente(db, tmp_path):
    cargar(tmp_path, {"660001": ("A", Decimal("1"))})
    ruta = tmp_path / "f.pdf"
    ruta.write_bytes(b"x")  # existe: solo se ejercita el ArchivoInvalido del lector
    historial_antes = historial_v().count()
    with mock.patch(LECTOR, side_effect=ArchivoInvalido("roto")) as lector, pytest.raises(CommandError, match="roto"):
        call_command("cargar_nbu", "V", str(ruta))
    lector.assert_called_once()
    assert practicas_v().get().ub == Decimal("1")
    assert historial_v().count() == historial_antes
