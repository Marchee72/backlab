from decimal import Decimal

from control.models import Diferencia
from control.registro import cerrar_obsoletas, registrar


def test_registrar_conserva_estado(db):
    d = registrar("X:1", "PRECIO", "a", Decimal("10")); d.estado = "DESCARTADA"; d.save()
    d2 = registrar("X:1", "PRECIO", "b", Decimal("12"))
    assert (d2.id, d2.estado, d2.descripcion) == (d.id, "DESCARTADA", "b")


def test_cerrar_obsoletas(db):
    registrar("X:1", "PRECIO", "a", None); registrar("X:2", "PRECIO", "b", None)
    assert cerrar_obsoletas("X:", {"X:1"}) == 1
    assert Diferencia.objects.get(clave="X:2").estado == "RESUELTA"


def test_resuelta_automaticamente_vuelve_a_pendiente(db):
    registrar("X:1", "PRECIO", "a", None)
    cerrar_obsoletas("X:", set())
    d = registrar("X:1", "PRECIO", "a", None)
    assert d.estado == "PENDIENTE"


def test_resuelta_a_mano_se_conserva(db):
    d = registrar("X:1", "PRECIO", "a", None); d.estado = "RESUELTA"; d.nota = "arreglado por teléfono"; d.save()
    d2 = registrar("X:1", "PRECIO", "a", None)
    assert (d2.estado, d2.nota) == ("RESUELTA", "arreglado por teléfono")


def test_prefijo_sin_dos_puntos_final_es_error(db):
    import pytest
    with pytest.raises(AssertionError):
        cerrar_obsoletas("X", set())
