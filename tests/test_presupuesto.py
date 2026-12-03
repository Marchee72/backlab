from datetime import date
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse

from precios.models import ObraSocial, PracticaNBU, ValorUB, VersionNBU

URL = reverse("precios:presupuesto")


@pytest.fixture
def cliente(db):
    User.objects.create_user("u", password="p")
    c = Client()
    c.login(username="u", password="p")
    return c


@pytest.fixture
def particular(db):
    os = ObraSocial.objects.get(codigo="PARTICULAR")
    for codigo, desc, ub in [("669001", "Hemograma completo", "3"), ("669002", "TSH ultrasensible", "9"),
                             ("669003", "Glucemia", "1")]:
        PracticaNBU.objects.create(version=os.version_nbu, codigo=codigo, descripcion=desc, ub=D(ub))
    return os


@pytest.fixture
def con_valor(particular):
    ValorUB.objects.create(obra_social=particular, valor=D("1500"), desde=date(2020, 1, 1))
    return particular


def test_presupuesto_total(cliente, con_valor):
    r = cliente.get(URL, {"c": ["669001", "669002"]})
    assert r.context["total"] == D("18000.00")
    assert "$ 18.000,00" in r.content.decode()


def test_sin_valor_ub_avisa(cliente, particular):
    r = cliente.get(URL, {"c": "669001"})
    html = r.content.decode()
    assert "Falta cargar el valor de la U.B. para particulares" in html
    assert reverse("admin:precios_valorub_changelist") in html
    assert "$ 0,00" not in html and "Hemograma" in html


def test_busqueda_sin_tildes_ni_mayusculas(cliente, con_valor):
    PracticaNBU.objects.create(version=con_valor.version_nbu, codigo="669004", descripcion="Ácido quimérico", ub=D("2"))
    r = cliente.get(URL, {"q": "acido QUIMERICO"})
    assert [p["codigo"] for p in r.context["resultados"]] == ["669004"]
    assert [p["codigo"] for p in cliente.get(URL, {"q": "6690"}).context["resultados"]][:1] == ["669001"]


def test_codigo_desconocido_se_ignora(cliente, con_valor):
    r = cliente.get(URL, {"c": ["669001", "000000", "zzz"]})
    assert r.context["total"] == D("4500.00")
    assert len(r.context["filas"]) == 1
    assert "000000" in r.content.decode()  # la nota lo menciona


def test_codigo_sin_ub_no_suma(cliente, con_valor):
    otra = VersionNBU.objects.create(nombre="OTRA")
    PracticaNBU.objects.create(version=otra, codigo="669999", descripcion="Solo en otra versión", ub=D("5"))
    r = cliente.get(URL, {"c": ["669001", "669999"]})
    assert r.context["total"] == D("4500.00")
    assert len(r.context["filas"]) == 2
    assert "$ 0,00" not in r.content.decode()


def test_url_conserva_seleccion_al_agregar_y_quitar(cliente, con_valor):
    r = cliente.get(URL, {"c": "669001", "q": "tsh"})
    html = r.content.decode()
    assert "?c=669001&amp;c=669002" in html  # Agregar
    r = cliente.get(URL, {"c": ["669001", "669002"]})
    assert {f["codigo"]: f["quitar"] for f in r.context["filas"]}["669002"] == "?c=669001"


def test_requiere_login(db):
    assert Client().get(URL).status_code == 302


def test_analisis_solo_en_la_base_se_encuentra_y_se_cotiza(cliente, con_valor):
    base = VersionNBU.objects.create(nombre="BASE")
    PracticaNBU.objects.create(version=base, codigo="669500", descripcion="Heredado de la base", ub=D("2"))
    PracticaNBU.objects.create(version=base, codigo="669001", descripcion="Hemograma de la base", ub=D("99"))
    version = con_valor.version_nbu
    version.base = base
    version.save()
    r = cliente.get(URL, {"q": "heredado", "c": "669500"})
    assert [p["codigo"] for p in r.context["resultados"]] == ["669500"]
    assert r.context["total"] == D("3000.00")
    # en ambas: gana la versión más cercana
    r = cliente.get(URL, {"q": "hemograma", "c": "669001"})
    assert [p["descripcion"] for p in r.context["resultados"] if p["codigo"] == "669001"] == ["Hemograma completo"]
    assert r.context["total"] == D("4500.00")
