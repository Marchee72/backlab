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


@pytest.fixture
def subir(db):
    """subir(nombre_asset) -> ArchivoSubido guardado en la base."""
    return lambda nombre: subir_bytes(leer_asset(nombre), nombre.rsplit("/", 1)[-1])


def subir_bytes(contenido: bytes, nombre: str = "x.TXT"):
    from core.models import ArchivoSubido
    return ArchivoSubido.objects.create(tipo="FACTURA", nombre=nombre, contenido=contenido)


def marcar_propio(codigo, desde=None, propio=True):
    """El análisis `codigo` lo hace el laboratorio (o deja de hacerlo, con propio=False) desde `desde`."""
    from datetime import date

    from precios.models import RelacionTurner, TipoAnalisis
    r, _ = RelacionTurner.objects.get_or_create(codigo_factura=codigo)
    TipoAnalisis.objects.create(relacion=r, propio=propio, desde=desde or date(2000, 1, 1))
    return r
