from datetime import date
from decimal import Decimal

from precios.models import ExcepcionUB, PracticaNBU, ValorUB, VersionNBU, VersionNBUObraSocial
from precios.servicios import precio_esperado, ub_de, valor_ub

D = Decimal


def _datos(os, codigo="660475", ub="3", valor="1446", desde=date(2026, 1, 1)):
    PracticaNBU.objects.create(version=os.version_nbu, codigo=codigo, ub=D(ub))
    ValorUB.objects.create(obra_social=os, valor=D(valor), desde=desde)


def test_precio_ub_por_valor(db, os_prueba):
    _datos(os_prueba)
    assert precio_esperado(os_prueba, "660475", date(2026, 3, 1)) == D("4338.00")


def test_valor_segun_fecha_de_prestacion(db, os_prueba):
    _datos(os_prueba, "660192", "2", "700")
    ValorUB.objects.create(obra_social=os_prueba, valor=D("750"), desde=date(2026, 8, 1))
    assert precio_esperado(os_prueba, "660192", date(2026, 7, 31)) == D("1400.00")
    assert precio_esperado(os_prueba, "660192", date(2026, 8, 1)) == D("1500.00")


def test_excepcion_ub_pisa_version(db, os_prueba):
    _datos(os_prueba)
    ExcepcionUB.objects.create(obra_social=os_prueba, codigo_nbu="660475", ub=D("5"), desde=date(2026, 1, 1))
    assert precio_esperado(os_prueba, "660475", date(2026, 3, 1)) == D("7230.00")


def test_excepcion_rige_desde_su_fecha(db, os_prueba):
    _datos(os_prueba)
    ExcepcionUB.objects.create(obra_social=os_prueba, codigo_nbu="660475", ub=D("5"), desde=date(2026, 6, 1))
    assert precio_esperado(os_prueba, "660475", date(2026, 5, 31)) == D("4338.00")
    assert precio_esperado(os_prueba, "660475", date(2026, 6, 1)) == D("7230.00")


def test_precio_fijo(db, os_prueba):
    _datos(os_prueba)
    ExcepcionUB.objects.create(
        obra_social=os_prueba, codigo_nbu="660475", precio_fijo=D("48978.75"), desde=date(2026, 1, 1)
    )
    assert precio_esperado(os_prueba, "660475", date(2026, 3, 1)) == D("48978.75")


def test_excepcion_vigente_es_la_mas_reciente_sea_ub_o_fijo(db, os_prueba):
    _datos(os_prueba)
    ExcepcionUB.objects.create(
        obra_social=os_prueba, codigo_nbu="660475", precio_fijo=D("100"), desde=date(2026, 1, 1)
    )
    ExcepcionUB.objects.create(obra_social=os_prueba, codigo_nbu="660475", ub=D("5"), desde=date(2026, 2, 1))
    assert precio_esperado(os_prueba, "660475", date(2026, 3, 1)) == D("7230.00")


def test_empate_de_desde_gana_la_ultima_creada(db, os_prueba):
    _datos(os_prueba)
    ExcepcionUB.objects.create(obra_social=os_prueba, codigo_nbu="660475", ub=D("5"), desde=date(2026, 2, 1))
    ExcepcionUB.objects.create(obra_social=os_prueba, codigo_nbu="660475", ub=D("6"), desde=date(2026, 2, 1))
    assert ub_de(os_prueba, "660475", date(2026, 3, 1)) == D("6")


def test_busca_en_version_base(db, os_prueba):
    base = VersionNBU.objects.create(nombre="TESTBASE")
    os_prueba.version_nbu.base = base
    os_prueba.version_nbu.save()
    PracticaNBU.objects.create(version=base, codigo="660001", ub=D("2"))
    ValorUB.objects.create(obra_social=os_prueba, valor=D("100"), desde=date(2026, 1, 1))
    assert ub_de(os_prueba, "660001", date(2026, 3, 1)) == D("2")
    assert precio_esperado(os_prueba, "660001", date(2026, 3, 1)) == D("200.00")


def test_ciclo_de_bases_devuelve_none(db, os_prueba):
    v = os_prueba.version_nbu
    v.base = v
    v.save()
    assert ub_de(os_prueba, "999999", date(2026, 3, 1)) is None


def test_sin_datos_devuelve_none(db, os_prueba):
    _datos(os_prueba)
    assert precio_esperado(os_prueba, "000000", date(2026, 3, 1)) is None
    assert precio_esperado(os_prueba, "660475", date(2025, 12, 31)) is None
    assert valor_ub(os_prueba, date(2025, 12, 31)) is None


def test_redondeo(db, os_prueba):
    _datos(os_prueba, "660001", "1.5", "1414.41")
    assert precio_esperado(os_prueba, "660001", date(2026, 3, 1)) == D("2121.62")


def test_version_vigente_por_fecha(db, os_prueba):
    nueva = VersionNBU.objects.create(nombre="NUEVA")
    PracticaNBU.objects.create(version=os_prueba.version_nbu, codigo="660001", ub=D("2"))
    PracticaNBU.objects.create(version=nueva, codigo="660001", ub=D("5"))
    VersionNBUObraSocial.objects.create(obra_social=os_prueba, version=nueva, desde=date(2027, 1, 1))
    assert ub_de(os_prueba, "660001", date(2026, 12, 31)) == D("2")  # antes de la vigencia: versión inicial
    assert ub_de(os_prueba, "660001", date(2027, 1, 1)) == D("5")


def test_version_vigente_sigue_su_base(db, os_prueba):
    base = VersionNBU.objects.create(nombre="BASE")
    hija = VersionNBU.objects.create(nombre="HIJA", base=base)
    PracticaNBU.objects.create(version=base, codigo="660002", ub=D("3"))
    VersionNBUObraSocial.objects.create(obra_social=os_prueba, version=hija, desde=date(2027, 1, 1))
    assert ub_de(os_prueba, "660002", date(2027, 2, 1)) == D("3")


def test_vigencias_se_leen_una_vez_por_obra_social(db, os_prueba):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    PracticaNBU.objects.create(version=os_prueba.version_nbu, codigo="660001", ub=D("2"))
    with CaptureQueriesContext(connection) as q:
        for dia in range(1, 20):
            ub_de(os_prueba, "660001", date(2026, 3, dia))
    assert sum("versionnbuobrasocial" in x["sql"] for x in q.captured_queries) == 1
