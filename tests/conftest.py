from pathlib import Path

import pytest

from precios.models import ObraSocial, VersionNBU


@pytest.fixture
def os_prueba(db):
    version = VersionNBU.objects.create(nombre="TEST")
    return ObraSocial.objects.create(codigo="T1", nombre="Obra Social de Prueba", grupo="TEST", version_nbu=version)


def leer_asset(nombre: str) -> bytes:
    return (Path(__file__).resolve().parent.parent / 'assets' / nombre).read_bytes()
