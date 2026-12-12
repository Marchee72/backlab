from datetime import timedelta
from decimal import Decimal
from html.parser import HTMLParser

import pytest
from django.urls import reverse
from django.utils import timezone

from precios.models import PracticaNBU, ValorUB, VersionNBU

HOY = timezone.localdate()
PASADO = HOY - timedelta(days=40)


class _Campos(HTMLParser):
    """Lo que el navegador mandaría del formulario principal tal como vino en el GET."""

    def __init__(self):
        super().__init__()
        self.datos, self._select, self._area = {}, None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        nombre = a.get("name")
        if tag == "input" and nombre and a.get("type") not in ("submit", "button", "radio"):
            if a.get("type") != "checkbox" or "checked" in a:
                self.datos[nombre] = a.get("value", "on" if a.get("type") == "checkbox" else "")
        elif tag == "select" and nombre:
            self._select = nombre
            self.datos.setdefault(nombre, "")
        elif tag == "option" and self._select and "selected" in a:
            self.datos[self._select] = a.get("value", "")
        elif tag == "textarea" and nombre:
            self._area = nombre
            self.datos[nombre] = ""

    def handle_endtag(self, tag):
        if tag == "select":
            self._select = None
        elif tag == "textarea":
            self._area = None

    def handle_data(self, data):
        if self._area:
            self.datos[self._area] += data


def pie_guardado(html):
    """El pie normal que «Volver» devuelve, guardado dentro del panel."""
    return html.split("<template>")[1].split("</template>")[0]


def campos(client, url):
    p = _Campos()
    p.feed(client.get(url).content.decode())
    p.datos.pop("csrfmiddlewaretoken", None)
    return p.datos


def post(client, url, **cambios):
    datos = campos(client, url)
    for nombre, valor in cambios.items():
        clave = nombre.replace("__", "-")  # valores_ub__0__valor -> valores_ub-0-valor
        assert clave in datos or clave == "_retro" or clave.endswith("-DELETE"), clave  # sin typos en los nombres
        datos[clave] = valor
    return client.post(url, datos)


@pytest.fixture
def v(os_prueba):
    return ValorUB.objects.create(obra_social=os_prueba, valor=Decimal("1250"), desde=PASADO)


def url_valor(v):
    return reverse("admin:precios_valorub_change", args=[v.pk])


def url_os(os):
    return reverse("admin:precios_obrasocial_change", args=[os.pk])


def test_sin_confirmar_no_guarda_y_muestra_el_panel(admin_client, v):
    r = post(admin_client, url_valor(v), valor="1400")
    html = r.content.decode()
    assert r.status_code == 200
    assert "Antes de guardar" in html and 'value="desde_hoy"' in html
    assert "$ 1.250,00 → $ 1.400,00" in html
    assert f"Vale desde hoy, {HOY:%d/%m/%Y}" in html
    assert "errornote" not in html  # es una pregunta, no un error
    assert 'class="submit-row"' in pie_guardado(html)
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1250")


def test_desde_hoy_crea_uno_nuevo(admin_client, v):
    r = post(admin_client, url_valor(v), valor="1400", _retro="desde_hoy")
    assert r.status_code == 302
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1250")
    nuevo = ValorUB.objects.get(obra_social=v.obra_social, desde=HOY)
    assert nuevo.valor == Decimal("1400")
    assert nuevo.history.first().history_change_reason == "desde hoy"


def test_corregir_pisa_el_valor(admin_client, v):
    r = post(admin_client, url_valor(v), valor="1400", _retro="corregir")
    assert r.status_code == 302
    assert ValorUB.objects.filter(obra_social=v.obra_social).count() == 1
    v.refresh_from_db()
    assert v.valor == Decimal("1400")
    assert v.history.first().history_change_reason == "corrección"


def test_lo_mismo_desde_la_fila_de_obra_social(admin_client, v):
    os = v.obra_social
    r = post(admin_client, url_os(os), valores_ub__0__valor="1400")
    assert r.status_code == 200 and "Antes de guardar" in r.content.decode()
    assert "errornote" not in r.content.decode()
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1250")

    r = post(admin_client, url_os(os), valores_ub__0__valor="1400", _retro="desde_hoy")
    assert r.status_code == 302
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1250")
    assert ValorUB.objects.get(obra_social=os, desde=HOY).valor == Decimal("1400")


def test_corregir_desde_la_fila_de_obra_social(admin_client, v):
    r = post(admin_client, url_os(v.obra_social), valores_ub__0__valor="1400", _retro="corregir")
    assert r.status_code == 302
    v.refresh_from_db()
    assert v.valor == Decimal("1400")
    assert v.history.first().history_change_reason == "corrección"


def test_guardar_obra_social_sin_tocar_filas_no_pregunta(admin_client, v):
    r = post(admin_client, url_os(v.obra_social), nombre="Otro nombre")
    assert r.status_code == 302
    v.obra_social.refresh_from_db()
    assert v.obra_social.nombre == "Otro nombre"


def test_borrar_una_fila_pasada_pregunta(admin_client, v):
    r = post(admin_client, url_os(v.obra_social), valores_ub__0__DELETE="on")
    assert r.status_code == 200 and f"Cambia los números desde {PASADO:%m/%Y}" in r.content.decode()
    assert ValorUB.objects.filter(pk=v.pk).exists()
    r = post(admin_client, url_os(v.obra_social), valores_ub__0__DELETE="on", _retro="corregir")
    assert r.status_code == 302
    assert not ValorUB.objects.filter(pk=v.pk).exists()


def test_reemplazado_no_ofrece_desde_hoy(admin_client, v):
    ValorUB.objects.create(obra_social=v.obra_social, valor=Decimal("1300"), desde=HOY - timedelta(days=5))
    html = post(admin_client, url_valor(v), valor="1400").content.decode()
    assert "Antes de guardar" in html
    assert 'value="desde_hoy"' not in html
    assert '<input type="hidden" name="_retro" value="corregir">' in html
    assert "cambia también los meses anteriores" in html  # sin radios, el aviso va escrito


def test_error_comun_y_retroactivo_juntos(admin_client, v):
    r = post(admin_client, url_os(v.obra_social), nombre="", valores_ub__0__valor="1400")
    html = r.content.decode()
    assert r.status_code == 200
    assert "Antes de guardar" in html and "errornote" in html
    v.obra_social.refresh_from_db()
    assert v.obra_social.nombre == "Obra Social de Prueba"
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1250")


def test_practica_nbu_pide_confirmacion(admin_client):
    p = PracticaNBU.objects.create(version=VersionNBU.objects.create(nombre="X"), codigo="000001", ub=Decimal("2"))
    url = reverse("admin:precios_practicanbu_change", args=[p.pk])
    r = post(admin_client, url, ub="3")
    assert r.status_code == 200 and "meses anteriores" in r.content.decode()
    p.refresh_from_db()
    assert p.ub == Decimal("2")
    assert post(admin_client, url, ub="3", _retro="corregir").status_code == 302
    p.refresh_from_db()
    assert p.ub == Decimal("3")


def test_borrar_con_fecha_pasada_avisa(admin_client, v):
    url = reverse("admin:precios_valorub_delete", args=[v.pk]) + "?_popup=1"
    html = admin_client.get(url).content.decode()
    assert f'<p class="aviso">Cambia los números desde {PASADO:%m/%Y}</p>' in html


def test_borrar_con_fecha_futura_no_avisa(admin_client, os_prueba):
    v = ValorUB.objects.create(obra_social=os_prueba, valor=Decimal("1"), desde=HOY + timedelta(days=3))
    html = admin_client.get(reverse("admin:precios_valorub_delete", args=[v.pk])).content.decode()
    assert 'class="aviso"' not in html


def test_revertir_desde_historial_pide_confirmacion(admin_client, v):
    post(admin_client, url_valor(v), valor="1400", _retro="corregir")
    viejo = v.history.order_by("history_date").first()  # la versión con 1250
    url = reverse("admin:precios_valorub_simple_history", args=[v.pk, viejo.history_id])
    r = post(admin_client, url)
    assert r.status_code == 200
    html = r.content.decode()
    assert "Antes de guardar" in html and "$ 1.400,00 → $ 1.250,00" in html
    assert "errornote" not in html
    assert 'class="closelink"' in pie_guardado(html)  # el pie de simple_history, no el del formulario común
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1400")

    assert post(admin_client, url, _retro="corregir").status_code == 302
    assert ValorUB.objects.get(pk=v.pk).valor == Decimal("1250")


def test_desde_hoy_con_una_fila_de_hoy_en_el_mismo_guardado(admin_client, v):
    """Editar el vigente «desde hoy» y a la vez agregar una fila de hoy: no se pisa en silencio ni revienta."""
    datos = dict(valores_ub__0__valor="1400", valores_ub__1__valor="1500",
                 valores_ub__1__desde=f"{HOY:%d/%m/%Y}", _retro="desde_hoy")
    r = post(admin_client, url_os(v.obra_social), **datos)
    assert r.status_code == 200
    assert "Ya hay una fila desde hoy" in r.content.decode()
    assert list(ValorUB.objects.filter(obra_social=v.obra_social).values_list("valor", flat=True)) == [Decimal("1250")]
