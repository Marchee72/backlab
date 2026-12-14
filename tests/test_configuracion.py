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
        if modelo._meta.model_name == "configuracionlaboratorio":
            continue  # su fila no lleva «Ver»: se edita en el cajón
        ruta = f"admin:{modelo._meta.app_label}_{modelo._meta.model_name}_changelist"
        assert f'href="{reverse(ruta)}"' in html, ruta
        assert f'<a class="accion ver" href="{reverse(ruta)}"' in html, ruta  # «Ver» visible junto a «Agregar»


def test_portada_agrupa_correcciones(admin_client, db):
    html = ver(admin_client, reverse("admin:index"))
    assert html.count(">Correcciones</h2>") == 1
    for ruta in ("cobranza_movimiento", "pacientes_presentacion", "pacientes_pacientepresentado", "pacientes_derivacion"):
        assert reverse(f"admin:{ruta}_changelist") in html.split(">Correcciones</h2>")[1]


def test_configuracion_del_laboratorio_abre_su_cajon(admin_client, db):
    from core.models import ConfiguracionLaboratorio
    ConfiguracionLaboratorio.objects.get_or_create(pk=1)
    html = ver(admin_client, reverse("admin:index"))
    assert f'class="accion" href="{reverse("admin:core_configuracionlaboratorio_change", args=[1])}"' in html


def test_pantallas_internas_no_marcan_otra_seccion(admin_client, db):
    for ruta in ("admin:pacientes_derivacion_changelist", "admin:precios_itemturner_changelist", "admin:auth_user_add"):
        html = ver(admin_client, reverse(ruta))
        assert marcadas(html) == ["Configuración"] and 'class="membrete"' in html, ruta


def test_el_resto_de_la_app_conserva_su_menu(admin_client, db):
    assert marcadas(ver(admin_client, reverse("pacientes:lista"))) == ["Pacientes"]


def test_los_popups_van_al_cajon_y_solo_ellos_admiten_marco(admin_client, db):
    url = reverse("admin:precios_obrasocial_add")
    popup = admin_client.get(url + "?_popup=1")
    assert popup["X-Frame-Options"] == "SAMEORIGIN" and "core/admin-hija.js" in popup.content.decode()
    assert admin_client.get(url)["X-Frame-Options"] == "DENY"
    assert admin_client.get(reverse("pacientes:derivaciones") + "?_popup=1")["X-Frame-Options"] == "DENY"
    r = admin_client.post(reverse("admin:precios_versionnbu_add") + "?_popup=1", {"nombre": "2030", "_popup": "1"})
    assert r.status_code == 200 and "core/admin-hija.js" in r.content.decode()


def test_fechas_con_el_selector_del_navegador(admin_client, db):
    assert 'type="date"' in ver(admin_client, reverse("admin:precios_valorub_add"))


def test_todos_los_formularios_del_cajon_abren(admin_client, db):
    """Cada «Agregar» del cajón arma su formulario (un campo mal escrito en `fields` rompe acá)."""
    for modelo, ma in admin.site._registry.items():
        if modelo._meta.model_name == "configuracionlaboratorio":
            continue
        ver(admin_client, reverse(f"admin:{modelo._meta.app_label}_{modelo._meta.model_name}_add") + "?_popup=1")


def test_los_cajones_cierran_con_clic_afuera_en_la_app_y_en_configuracion(admin_client, db):
    for url in (reverse("admin:index"), reverse("pacientes:derivaciones")):
        assert "core/ventanas.js" in ver(admin_client, url), url


def test_el_cajon_de_edicion_permite_borrar(admin_client, os_prueba):
    html = ver(admin_client, reverse("admin:precios_obrasocial_change", args=[os_prueba.pk]) + "?_popup=1")
    assert reverse("admin:precios_obrasocial_delete", args=[os_prueba.pk]) + "?_popup=1" in html


def test_el_popup_de_una_lista_filtrada_tambien_admite_marco(admin_client, db):
    # con búsqueda o filtro, Django guarda en «?_changelist_filters=…» y _popup viaja solo en el formulario
    url = reverse("admin:precios_versionnbu_add") + "?_changelist_filters=q%3D20"
    r = admin_client.post(url, {"_popup": "1"})  # con errores: vuelve a mostrar el formulario
    assert r.status_code == 200 and r["X-Frame-Options"] == "SAMEORIGIN"


def test_la_gama_elegida_llega_a_la_app_y_al_admin(admin_client, db):
    from core.models import ConfiguracionLaboratorio
    c = ConfiguracionLaboratorio.actual()
    c.gama = "celeste"
    c.save()
    for url in (reverse("admin:index"), reverse("pacientes:lista")):
        assert '<meta name="gama" content="celeste">' in ver(admin_client, url), url
