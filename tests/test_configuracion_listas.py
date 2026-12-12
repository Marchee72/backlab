from datetime import date, timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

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
