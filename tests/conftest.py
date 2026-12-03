from pathlib import Path

import pytest
from django.core.management import call_command

from precios.models import ObraSocial, VersionNBU


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    """Una vez por sesión: NBU y obras sociales reales (los tests unitarios usan códigos propios)."""
    with django_db_blocker.unblock():
        call_command("cargar_datos_iniciales")


@pytest.fixture
def os_prueba(db):
    version = VersionNBU.objects.create(nombre="TEST")
    return ObraSocial.objects.create(codigo="T1", nombre="Obra Social de Prueba", grupo="TEST", version_nbu=version)


def leer_asset(nombre: str) -> bytes:
    return (Path(__file__).resolve().parent.parent / 'assets' / nombre).read_bytes()
