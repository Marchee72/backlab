from decimal import Decimal

import pytest

from core.models import ConfiguracionLaboratorio
from core.templatetags.formatos import pesos


def test_login_requerido(client):
    r = client.get("/")
    assert r.status_code == 302 and "/accounts/login/" in r["Location"]


def test_inicio_logueado(admin_client):
    assert admin_client.get("/").status_code == 200


def test_logo_configurable(admin_client, db):
    assert admin_client.get("/logo").status_code == 404
    c = ConfiguracionLaboratorio.actual()
    c.nombre = "Laboratorio MB"
    c.logo = b"<svg xmlns='http://www.w3.org/2000/svg'/>"
    c.logo_tipo = "image/svg+xml"
    c.save()
    r = admin_client.get("/logo")
    assert r.status_code == 200 and r["Content-Type"] == "image/svg+xml"
    assert r["Content-Security-Policy"] == "default-src 'none'; style-src 'unsafe-inline'"
    assert r["X-Content-Type-Options"] == "nosniff"
    html = admin_client.get("/").content.decode()
    assert "Laboratorio MB" in html and 'src="/logo"' in html


def test_logo_publico_para_el_login(client, db):
    assert client.get("/logo").status_code == 404
    assert ConfiguracionLaboratorio.objects.count() == 0
    c = ConfiguracionLaboratorio.actual()
    c.logo, c.logo_tipo = b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml"
    c.save()
    r = client.get("/logo")
    assert r.status_code == 200 and r["X-Content-Type-Options"] == "nosniff"
    assert 'src="/logo"' in client.get("/accounts/login/").content.decode()


def test_login_publico(client, db):
    assert client.get("/accounts/login/").status_code == 200


@pytest.mark.parametrize("valor,esperado", [
    (Decimal("1234.56"), "$ 1.234,56"), (Decimal("-1234.5"), "− $ 1.234,50"),
    (Decimal("0"), "$ 0,00"), (None, "—"), (Decimal("3548350"), "$ 3.548.350,00"),
])
def test_pesos(valor, esperado):
    assert pesos(valor) == esperado


def test_pesos_enteros_y_signo():
    assert pesos(Decimal("2653527.74"), 0) == "$ 2.653.528" and pesos(Decimal("-0.4"), 0) == "$ 0"
    assert pesos(Decimal("-14114")) == "\u2212 $ 14.114,00"


@pytest.mark.parametrize("nombre,iniciales", [
    ("Laboratorio MB", "MB"), ("Laboratorio de Análisis Rosario", "AR"), ("Laboratorio", "LA"), ("Bioquímica Sur", "BS"),
])
def test_iniciales_del_laboratorio(nombre, iniciales):
    assert ConfiguracionLaboratorio(nombre=nombre).iniciales == iniciales


def test_iniciales_en_el_membrete(admin_client, db):
    c = ConfiguracionLaboratorio.actual()
    c.nombre = "Laboratorio MB"
    c.save()
    assert 'aria-hidden="true">MB</span>' in admin_client.get("/").content.decode()
