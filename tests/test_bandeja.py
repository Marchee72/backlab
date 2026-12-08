import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse
from django.utils import timezone

from control.models import Diferencia
from control.registro import cambiar_estado, registrar

URL = "control:diferencias"


def _d(clave, estado="PENDIENTE", tipo="PRECIO", **kw):
    return Diferencia.objects.create(
        clave=clave, tipo=tipo, descripcion=f"desc {clave}", monto=Decimal("5"), estado=estado, **kw)


def test_orden_por_deteccion_y_sin_reclamos(admin_client):
    _d("B:", detectada=date(2026, 2, 1)); _d("A:", detectada=date(2026, 1, 1))
    r = admin_client.get(reverse(URL))
    assert [d.clave for d in r.context["diferencias"]] == ["A:", "B:"]  # la más vieja primero
    assert "reclam" not in r.content.decode().lower()


def test_tope_de_barra_es_la_mayor_diferencia_mostrada(admin_client):
    for clave, monto, estado in (("A:", "-1400", "PENDIENTE"), ("B:", "350", "PENDIENTE"), ("C:", None, "PENDIENTE"), ("D:", "9000", "RESUELTA")):
        Diferencia.objects.create(clave=clave, tipo="PRECIO", descripcion=clave, estado=estado, monto=monto and Decimal(monto))
    r = admin_client.get(reverse(URL))
    assert r.context["tope"] == 1400 and 'style="--tope:1400"' in r.content.decode()


def test_norma_de_filtros_una_pastilla_que_filtra_sola():
    raiz = Path(__file__).resolve().parent.parent
    formularios = [(p.name, f) for p in raiz.glob("*/templates/**/*.html")
                   for f in re.findall(r'<form class="filtros.*?</form>', p.read_text(encoding="utf-8"), re.S) if 'name="q"' not in f]
    assert len(formularios) >= 4
    for nombre, f in formularios:
        assert "data-auto" in f and "pastilla-filtros" in f and 'type="submit"' not in f, nombre


def test_filtros_por_defecto_y_estado(admin_client):
    _d("P:"); _d("X:", estado="RESUELTA")
    r = admin_client.get(reverse(URL))
    assert {d.clave for d in r.context["diferencias"]} == {"P:"}
    r = admin_client.get(reverse(URL), {"estado": ["RESUELTA", "PENDIENTE"]})
    assert {d.clave for d in r.context["diferencias"]} == {"P:", "X:"}
    r = admin_client.get(reverse(URL), {"tipo": "TOTAL_FACTURA"})
    assert list(r.context["diferencias"]) == []


def test_descartar_exige_nota(admin_client):
    d = _d("A:")
    r = admin_client.post(reverse("control:cambiar", args=[d.pk]), {"estado": "DESCARTADA", "nota": "  "}, follow=True)
    d.refresh_from_db()
    assert d.estado == "PENDIENTE" and "nota" in r.content.decode().lower()
    with pytest.raises(ValueError):
        cambiar_estado(d, "DESCARTADA", "")
    admin_client.post(reverse("control:cambiar", args=[d.pk]), {"estado": "DESCARTADA", "nota": "error del CTB"})
    d.refresh_from_db()
    assert (d.estado, d.nota) == ("DESCARTADA", "error del CTB")


def test_cambio_conserva_filtros_y_exige_post(admin_client, client):
    d = _d("A:")
    q = "?estado=PENDIENTE&tipo=PRECIO"
    r = admin_client.post(reverse("control:cambiar", args=[d.pk]) + q, {"estado": "RESUELTA", "nota": ""})
    assert r.status_code == 302 and r["Location"] == reverse(URL) + q
    assert admin_client.get(reverse("control:cambiar", args=[d.pk])).status_code == 405
    assert client.post(reverse("control:cambiar", args=[d.pk]), {"estado": "DESCARTADA"}).status_code == 302  # al login
    d.refresh_from_db()
    assert d.estado == "RESUELTA"


def test_estado_invalido(admin_client):
    d = _d("A:")
    admin_client.post(reverse("control:cambiar", args=[d.pk]), {"estado": "XX"})
    d.refresh_from_db()
    assert d.estado == "PENDIENTE"


def test_resuelta_a_mano_no_se_reabre(admin_client):
    d = _d("A:")
    admin_client.post(reverse("control:cambiar", args=[d.pk]), {"estado": "RESUELTA", "nota": "ya cobrado"})
    registrar("A:", "PRECIO", "desc", Decimal("5"))
    d.refresh_from_db()
    assert (d.estado, d.nota) == ("RESUELTA", "ya cobrado")


def test_contador_en_menu(admin_client, client, django_assert_num_queries):
    _d("A:"); _d("B:"); _d("C:", estado="RESUELTA")
    assert admin_client.get(reverse("inicio")).context["pendientes"] == 2
    html = admin_client.get(reverse("inicio")).content.decode()
    assert 'Diferencias <small class="cuenta" title="2 diferencias pendientes">2<span class="oculto"> diferencias pendientes</span></small>' in html
    assert "pendientes" not in client.get(reverse("login")).context  # anónimo: sin consulta


def test_sin_n_mas_uno(admin_client, os_prueba, django_assert_max_num_queries):
    from cobranza.models import Factura
    f = Factura.objects.create(numero="1", profesional_codigo="P", profesional_nombre="X", obra_social=os_prueba, periodo=date(2026, 10, 1),
                               total=1, a_cargo_afiliado=0, a_cargo_mutual=1, fecha_recepcion=date(2026, 10, 1))
    for i in range(5):
        _d(f"K{i}:", factura=f)
    with django_assert_max_num_queries(9):
        r = admin_client.get(reverse(URL))
    assert str(f.numero) in r.content.decode()
