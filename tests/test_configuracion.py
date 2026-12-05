"""Configuración sigue siendo el admin de Django, pero vestido como la app."""
import re

from django.contrib import admin
from django.urls import reverse


def ver(cliente, url):
    r = cliente.get(url)
    assert r.status_code == 200, (url, r.status_code)
    return r.content.decode()


def marcadas(html):
    """Opciones del menú principal señaladas como la pantalla actual."""
    menu = re.search(r'<nav class="menu".*?</nav>', html, re.S).group()
    return re.findall(r'aria-current="page">([^<]+)', menu)


def test_indice_con_el_encabezado_y_los_estilos_de_la_app(admin_client, db):
    html = ver(admin_client, reverse("admin:index"))
    assert 'class="membrete"' in html and "core/backlab.css" in html and "core/admin.css" in html
    assert "dark_mode.css" not in html and 'id="nav-sidebar"' not in html
    assert marcadas(html) == ["Configuración"]
    assert '<h1 class="titulo-grande">Configuración</h1>' in html
    assert reverse("admin:password_change") in html
    for modelo in admin.site._registry:
        ruta = f"admin:{modelo._meta.app_label}_{modelo._meta.model_name}_changelist"
        assert f'href="{reverse(ruta)}"' in html, ruta


def test_pantallas_internas_no_marcan_otra_seccion(admin_client, db):
    for ruta in ("admin:pacientes_derivacion_changelist", "admin:precios_itemturner_changelist", "admin:auth_user_add"):
        html = ver(admin_client, reverse(ruta))
        assert marcadas(html) == ["Configuración"] and 'class="membrete"' in html, ruta


def test_el_resto_de_la_app_conserva_su_menu(admin_client, db):
    assert marcadas(ver(admin_client, reverse("pacientes:derivaciones"))) == ["Derivaciones"]
