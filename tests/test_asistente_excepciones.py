from datetime import date
from decimal import Decimal

from django.urls import reverse

from cobranza.cargas import (
    cargar_factura, crear_excepcion_desde_diferencia, marcar_error_ctb, recalcular_factura)
from cobranza.models import Factura, Prestacion
from precios.models import ExcepcionUB, PracticaNBU, ValorUB

PAMI = "facturas/112960000.TXT"


def test_crear_excepcion_resuelve_grupo(subir):
    f = cargar_factura(subir(PAMI))
    d = f.diferencias.filter(tipo="PRECIO", prestacion__codigo="0481").first()
    exc = crear_excepcion_desde_diferencia(d, usuario=None)
    assert exc.ub == Decimal("5.0000")
    assert exc.nota == f"Creada desde factura {f.numero}"
    assert not f.diferencias.filter(tipo="PRECIO", prestacion__codigo="0481").exclude(estado="RESUELTA").exists()
    assert f.diferencias.filter(tipo="PRECIO").exclude(estado="RESUELTA").exists()  # otros códigos siguen


def _factura_simple(os_prueba, periodo, importe, numero="1"):
    ValorUB.objects.get_or_create(obra_social=os_prueba, desde=date(2020, 1, 1), defaults={"valor": Decimal("750")})
    PracticaNBU.objects.get_or_create(version=os_prueba.version_nbu, codigo="660001", defaults={"ub": Decimal("6")})
    f = Factura.objects.create(
        numero=numero, profesional_codigo="P", profesional_nombre="X", obra_social=os_prueba, periodo=periodo,
        total=importe, a_cargo_afiliado=0, a_cargo_mutual=importe, fecha_recepcion=periodo)
    Prestacion.objects.create(
        factura=f, renglon=1, fecha=periodo, orden="1", afiliado="A", codigo="0001", descripcion="D", importe=importe)
    recalcular_factura(f)
    return f


def test_ub_con_decimales_raros_usa_precio_fijo(os_prueba):
    f = _factura_simple(os_prueba, date(2025, 3, 10), Decimal("1000.00"))  # 1000/750 = 1,3333...
    d = f.diferencias.get(tipo="PRECIO")
    exc = crear_excepcion_desde_diferencia(d, usuario=None)
    assert exc.ub is None and exc.precio_fijo == Decimal("1000.00")
    assert exc.desde == date(2025, 3, 1)
    d.refresh_from_db()
    assert d.estado == "RESUELTA"


def test_recalcula_todas_las_facturas_posteriores(os_prueba):
    f1 = _factura_simple(os_prueba, date(2025, 3, 10), Decimal("3750.00"), "1")
    f2 = _factura_simple(os_prueba, date(2025, 5, 10), Decimal("3750.00"), "2")
    f0 = _factura_simple(os_prueba, date(2025, 1, 10), Decimal("3750.00"), "0")
    crear_excepcion_desde_diferencia(f1.diferencias.get(tipo="PRECIO"), usuario=None)
    assert not f2.diferencias.exclude(estado="RESUELTA").exists()
    assert f0.diferencias.filter(estado="PENDIENTE").exists()  # anterior a `desde`
    assert ExcepcionUB.objects.get(obra_social=os_prueba).ub == Decimal("5.0000")


def test_marcar_error_ctb(subir):
    f = cargar_factura(subir(PAMI))
    d = f.diferencias.filter(tipo="PRECIO").first()
    marcar_error_ctb(d, "lo confirmó Yaco")
    d.refresh_from_db()
    assert d.estado == "PENDIENTE" and d.nota.startswith("Error del CTB") and "Yaco" in d.nota


def test_detalle_agrupa_y_requiere_login(subir, client, admin_client):
    f = cargar_factura(subir(PAMI))
    url = reverse("cobranza:factura", args=[f.id])
    assert client.get(url).status_code == 302
    html = admin_client.get(url).content.decode()
    assert "Renglones que no cierran" in html and "0481" in html and "Crear excepción" in html


def test_accion_crear_excepcion_y_error_ctb(subir, admin_client, client):
    f = cargar_factura(subir(PAMI))
    url = reverse("cobranza:crear_excepcion", args=[f.id, "0481"])
    antes = ExcepcionUB.objects.count()
    assert client.post(url).status_code == 302 and ExcepcionUB.objects.count() == antes
    r = admin_client.post(url)
    assert r.status_code == 302 and r.url == reverse("cobranza:factura", args=[f.id])
    assert ExcepcionUB.objects.get(obra_social=f.obra_social, codigo_nbu="660481", nota__startswith="Creada").ub == Decimal("5.0000")
    otro = f.diferencias.filter(tipo="PRECIO").exclude(estado="RESUELTA").first().prestacion.codigo
    r = admin_client.post(reverse("cobranza:error_ctb", args=[f.id, otro]), {"nota": "confirmado"})
    assert r.status_code == 302
    d = f.diferencias.filter(tipo="PRECIO", prestacion__codigo=otro)
    assert d.exists() and all(x.nota.startswith("Error del CTB") for x in d)


def test_acciones_son_post(subir, admin_client):
    f = cargar_factura(subir(PAMI))
    assert admin_client.get(reverse("cobranza:crear_excepcion", args=[f.id, "0481"])).status_code == 405


def test_confirmar_redirige_al_detalle(subir, admin_client):
    a = subir("facturas/112952000.TXT")
    r = admin_client.post(reverse("cobranza:confirmar"), {"archivo": a.id})
    f = Factura.objects.get()
    assert r.status_code == 302 and r.url == reverse("cobranza:factura", args=[f.id])
