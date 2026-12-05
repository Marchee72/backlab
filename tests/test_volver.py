"""Un «Volver» en el mismo lugar de cada pantalla. El recorrido lo arma volver.js en el navegador."""
import re
from datetime import date

from django.urls import reverse

from pacientes.models import Presentacion


def ver(cliente, nombre, *args):
    return cliente.get(reverse(nombre, args=args)).content.decode()


def volver(html):
    """La etiqueta <p class="atras"> y su enlace, o None."""
    m = re.search(r'<p class="atras"([^>]*)><a [^>]*href="([^"]*)"', html)
    return m and (("hidden" in m.group(1)), m.group(2))


def test_pantallas_comunes_lo_traen_oculto_hasta_que_haya_de_donde_volver(admin_client, db):
    for nombre in ("cobranza:facturas", "pacientes:derivaciones", "precios:presupuesto", "admin:index", "admin:auth_user_add"):
        html = ver(admin_client, nombre)
        assert volver(html) == (True, ""), nombre
        assert "volver.js" in html and 'data-metodo="GET"' in html


def test_los_detalles_saben_a_donde_subir_aunque_se_entre_directo(admin_client, db):
    p = Presentacion.objects.create(fecha=date(2026, 12, 1))
    html = ver(admin_client, "pacientes:detalle", p.pk)
    assert volver(html) == (False, reverse("pacientes:lista")) and "Volver a presentaciones" not in html
    html = ver(admin_client, "pacientes:cargar_derivaciones")
    assert volver(html) == (False, reverse("pacientes:derivaciones")) and "Volver a derivaciones" not in html


def test_inicio_es_la_raiz(admin_client, db):
    html = ver(admin_client, "inicio")
    assert volver(html) is None and "volver.js" in html


def test_sin_sesion_no_hay_volver(client, db):
    assert volver(ver(client, "login")) is None
