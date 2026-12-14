import re
from datetime import date, timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from cobranza.models import Movimiento
from precios.models import CostoDerivacion, ValorUB, VersionNBU, VersionNBUObraSocial
from tests.conftest import marcar_propio


def lista(cliente, ruta, **params):
    r = cliente.get(reverse(ruta), params)
    assert r.status_code == 200
    return r.content.decode()


def test_obras_sociales_muestran_lo_vigente_hoy(admin_client, os_prueba):
    hoy = timezone.localdate()
    ValorUB.objects.create(obra_social=os_prueba, valor=Decimal("1250"), desde=date(2026, 11, 1))
    ValorUB.objects.create(obra_social=os_prueba, valor=Decimal("9999"), desde=hoy + timedelta(days=30))
    VersionNBUObraSocial.objects.create(obra_social=os_prueba, version=VersionNBU.objects.create(nombre="NUEVA"), desde=date(2026, 1, 1))
    html = lista(admin_client, "admin:precios_obrasocial_changelist", q="T1")
    assert "$ 1.250,00" in html and "01/11/2026" in html and "NUEVA" in html
    assert "9.999" not in html


def test_obra_social_sin_vigencias_cae_a_la_inicial_y_sin_valor(admin_client, os_prueba):
    html = lista(admin_client, "admin:precios_obrasocial_changelist", q="T1")
    assert "TEST" in html and "—" in html


def test_obras_sociales_no_filtran_por_version_inicial(admin_client, db):
    assert "version_nbu__id__exact" not in lista(admin_client, "admin:precios_obrasocial_changelist")


def test_analisis_propio_hoy_y_costo_manual(admin_client, db):
    r = marcar_propio("0475")
    CostoDerivacion.objects.create(relacion=r, importe=Decimal("830"), desde=date(2026, 1, 1))
    assert "$ 830,00" in lista(admin_client, "admin:precios_relacionturner_changelist", q="0475")
    assert "0475" in lista(admin_client, "admin:precios_relacionturner_changelist", propio_hoy="1")
    assert "0475" not in lista(admin_client, "admin:precios_relacionturner_changelist", propio_hoy="0")


def test_correcciones_filtran_por_fecha_sin_navegacion_por_fecha(admin_client, db):
    html = lista(admin_client, "admin:cobranza_movimiento_changelist")
    assert "fecha__gte" in html and 'class="xfull"' not in html  # sin date_hierarchy


def test_filtros_en_pastilla_sin_columna_lateral(admin_client, db):
    html = lista(admin_client, "admin:precios_obrasocial_changelist")
    assert 'class="pastilla-filtros"' in html and 'id="changelist-filter"' not in html
    assert "seg-limpiar" not in html and "data-ir" in html


def test_limpiar_solo_con_un_filtro_activo_y_conserva_la_busqueda(admin_client, db):
    html = lista(admin_client, "admin:precios_obrasocial_changelist", activa__exact="1", q="PART")
    assert "seg-limpiar" in html and "seg seg-campo activo" in html
    assert "q=PART" in html  # las opciones de los demás filtros llevan la búsqueda
    assert 'class="seg seg-limpiar" href="?q=PART"' in html


def test_barra_solo_cuando_hay_busqueda_o_filtros(admin_client, db):
    sin_barra = lista(admin_client, "admin:precios_versionnbu_changelist")
    assert 'id="toolbar"' not in sin_barra
    solo_filtros = lista(admin_client, "admin:precios_valorub_changelist")
    assert 'id="toolbar"' in solo_filtros and 'class="pastilla-filtros"' in solo_filtros
    assert 'id="changelist-search"' not in solo_filtros
    solo_busqueda = lista(admin_client, "admin:auth_group_changelist")
    assert 'id="toolbar"' in solo_busqueda and 'id="changelist-search"' in solo_busqueda
    assert 'class="pastilla-filtros"' not in solo_busqueda


def test_sin_acciones_masivas(admin_client, db):
    html = lista(admin_client, "admin:precios_valorub_changelist")
    assert 'name="action"' not in html and "action-checkbox" not in html


def test_vacios(admin_client, db):
    vacio = lista(admin_client, "admin:pacientes_derivacion_changelist")
    assert "Todavía no hay nada cargado." in vacio
    html = lista(admin_client, "admin:precios_obrasocial_changelist", q="zzzz-no-existe")
    assert "No hay resultados con estos filtros." in html
    assert 'href="?"' in html



def test_titulo_de_la_lista_es_el_plural(admin_client, db):
    html = lista(admin_client, "admin:precios_obrasocial_changelist")
    assert ">Obras sociales</h1>" in html
    assert "a modificar</h1>" not in html


def test_valores_ub_con_formato_de_la_app(admin_client, os_prueba):
    ValorUB.objects.create(obra_social=os_prueba, valor=Decimal("1234.5"), desde=date(2026, 11, 1))
    html = lista(admin_client, "admin:precios_valorub_changelist")
    assert "$ 1.234,50" in html and "01/11/2026" in html
    assert "sortable column-valor" in html and "sortable column-desde" in html  # se siguen ordenando
    assert re.search(r'column-valor">\s*<div class="text"><a [^>]*>Valor</a>', html)  # el título es el del campo


def test_correcciones_con_formato_de_la_app(admin_client, db):
    Movimiento.objects.create(remito="1", profesional_codigo="P", fecha=date(2026, 3, 5), importe=Decimal("98765.4"))
    html = lista(admin_client, "admin:cobranza_movimiento_changelist")
    assert "$ 98.765,40" in html and "05/03/2026" in html
