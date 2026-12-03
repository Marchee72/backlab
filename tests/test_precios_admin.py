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
