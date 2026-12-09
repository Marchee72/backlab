from decimal import Decimal

from django.urls import reverse

from precios.models import PracticaNBU, VersionNBU


def test_version_con_muchas_practicas_se_edita(admin_client):
    v = VersionNBU.objects.create(nombre="GRANDE")
    PracticaNBU.objects.bulk_create(
        [PracticaNBU(version=v, codigo=f"{i:06d}", ub=Decimal("1")) for i in range(1100)])
    url = reverse("admin:precios_versionnbu_change", args=[v.pk])
    r = admin_client.get(url)
    assert r.status_code == 200
    assert f"?version__id__exact={v.pk}" in r.content.decode()
    r = admin_client.post(url, {"nombre": "GRANDE2", "base": ""})
    assert r.status_code == 302
    v.refresh_from_db()
    assert v.nombre == "GRANDE2"


def test_admin_analisis_con_propio_por_fecha(admin_client):
    from django.urls import reverse
    from tests.conftest import marcar_propio
    r = marcar_propio("0475")
    assert "Propio hoy" in admin_client.get(reverse("admin:precios_relacionturner_changelist")).content.decode()
    html = admin_client.get(reverse("admin:precios_relacionturner_change", args=[r.pk])).content.decode()
    assert "tipos-TOTAL_FORMS" in html and "costos-TOTAL_FORMS" in html
