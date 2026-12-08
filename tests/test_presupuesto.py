from datetime import date
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse

from precios.models import ObraSocial, PracticaNBU, ValorUB, VersionNBU, VersionNBUObraSocial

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
    assert reverse("admin:precios_obrasocial_change", args=[particular.pk]) in html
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
    html = r.content.decode()
    assert "$ 0,00" not in html
    assert "—" in html and 'class="nota no-papel">sin valor' in html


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
    otra = VersionNBU.objects.create(nombre="AJENA")  # fuera de la cadena, mismo código
    PracticaNBU.objects.create(version=otra, codigo="669500", descripcion="Ajena a la cadena", ub=D("7"))
    html = cliente.get(URL, {"c": "669500"}).content.decode()
    assert "Heredado de la base" in html and "Ajena a la cadena" not in html
    # en ambas: gana la versión más cercana
    r = cliente.get(URL, {"q": "hemograma", "c": "669001"})
    assert [p["descripcion"] for p in r.context["resultados"] if p["codigo"] == "669001"] == ["Hemograma completo"]
    assert r.context["total"] == D("4500.00")


def test_sin_obra_social_particular_no_explota(cliente, db):
    ObraSocial.objects.filter(codigo="PARTICULAR").delete()
    r = cliente.get(URL, {"c": "669001"})
    assert r.status_code == 200
    html = r.content.decode()
    assert "Falta la obra social PARTICULAR" in html and reverse("admin:precios_obrasocial_changelist") in html


def test_tope_de_seleccion(cliente, con_valor):
    r = cliente.get(URL, {"c": [f"{i:06d}" for i in range(150)]})
    assert len(r.context["desconocidos"]) == 100


def test_busqueda_por_codigo_de_factura(cliente, con_valor):
    assert "660475" in [p["codigo"] for p in cliente.get(URL, {"q": "0475"}).context["resultados"]]


def test_agregar_y_quitar_conservan_q(cliente, con_valor):
    r = cliente.get(URL, {"c": ["669001", "669002"], "q": "gluce"})
    glucemia = next(x for x in r.context["resultados"] if x["codigo"] == "669003")
    assert glucemia["agregar"] == "?c=669001&c=669002&c=669003&q=gluce"
    assert r.context["filas"][0]["quitar"] == "?c=669002&q=gluce"


def test_resultados_truncados(cliente, con_valor):
    for i in range(31):
        PracticaNBU.objects.create(version=con_valor.version_nbu, codigo=f"67{i:04d}", descripcion="Muchos iguales", ub=D("1"))
    r = cliente.get(URL, {"q": "muchos iguales"})
    assert len(r.context["resultados"]) == 30 and r.context["truncado"]


def test_vigencia_futura_no_cambia_el_presupuesto_de_hoy(cliente, con_valor):
    from django.utils import timezone
    from datetime import timedelta
    futura = VersionNBU.objects.create(nombre="FUTURA")
    PracticaNBU.objects.create(version=futura, codigo="669001", descripcion="Hemograma completo", ub=D("100"))
    VersionNBUObraSocial.objects.create(obra_social=con_valor, version=futura, desde=timezone.localdate() + timedelta(days=1))
    assert cliente.get(URL, {"c": "669001"}).context["total"] == D("4500.00")


def test_admin_obra_social_con_vigencias(admin_client, con_valor):
    html = admin_client.get(reverse("admin:precios_obrasocial_change", args=[con_valor.pk])).content.decode()
    assert "versión NBU inicial" in html.lower() or "Versión NBU inicial" in html
    assert "versiones" in html and "valores_ub" in html  # prefijos de los inlines
