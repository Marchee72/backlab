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
    (Decimal("1234.56"), "$ 1.234,56"), (Decimal("-1234.5"), "-$ 1.234,50"),
    (Decimal("0"), "$ 0,00"), (None, "—"), (Decimal("3548350"), "$ 3.548.350,00"),
])
def test_pesos(valor, esperado):
    assert pesos(valor) == esperado


def test_pesos_enteros_y_signo():
    assert pesos(Decimal("2653527.74"), 0) == "$ 2.653.528" and pesos(Decimal("-0.4"), 0) == "$ 0"
    assert pesos(Decimal("-14114")) == "-$ 14.114,00"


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


@pytest.mark.parametrize("texto,esperado", [("12", 12), ("0", 0), ("²", None), ("abc", None), ("", None), (None, None),
                                            ("-1", None), (" 1", None), ("1" * 19, None)])
def test_entero(texto, esperado):
    from core.utiles import entero
    assert entero(texto) == esperado


@pytest.mark.parametrize("raro", ["²", "abc", "9999-12", "0-1", "0000-01", "0001-01", "9998-12", "99999999999999999999-1"])
def test_ids_y_meses_raros_no_dan_500(admin_client, os_prueba, raro):
    from django.urls import reverse
    from pacientes.models import Derivacion, Presentacion
    pres = Presentacion.objects.create(fecha="2026-11-30")
    d = Derivacion.objects.create(laboratorio="OTRO", analisis="a", importe=1, documento="D", fecha="2026-11-30")
    gets = [(reverse("cobranza:facturas"), {"desde": raro, "hasta": raro}), (reverse("cobranza:vista_previa"), {"archivo": raro}),
            (reverse("metricas:resumen"), {"mes": raro}), (reverse("metricas:resumen"), {"desde": raro}),
            (reverse("inicio"), {"mes": raro}), (reverse("pacientes:derivaciones"), {"mes": raro})]
    posts = [(reverse("cobranza:crear_obra_social"), {"crear": raro, "archivo": raro}),
             (reverse("cobranza:confirmar"), {"archivo": raro}), (reverse("cobranza:confirmar_recibo"), {"archivo": raro}),
             (reverse("pacientes:agregar", args=[pres.pk]), {"obra_social": raro, "nombre": "N"}),
             (reverse("pacientes:asignar_derivacion", args=[d.pk]), {"paciente_id": raro}),
             (reverse("precios:confirmar_turner"), {"archivo": raro})]
    for url, datos in gets:
        assert admin_client.get(url, datos).status_code in (200, 302), url
    for url, datos in posts:
        assert admin_client.post(url, datos).status_code in (200, 302), url


def test_base_carga_el_guardia_de_doble_envio(admin_client):
    from pathlib import Path
    html = admin_client.get("/").content.decode()
    assert "core/un-envio.js" in html
    js = (Path(__file__).resolve().parent.parent / "core/static/core/un-envio.js").read_text(encoding="utf-8")
    assert "dataset.enviado" in js and "pageshow" in js and "preventDefault" in js
