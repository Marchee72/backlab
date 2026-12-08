import time
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from cobranza.cargas import (
    FacturaExistente, ObraSocialDesconocida, cargar_factura, recalcular_factura, vista_previa_factura)
from cobranza.models import Factura, Prestacion
from core.errores import ArchivoInvalido
from core.models import ArchivoSubido
from tests.conftest import leer_asset, subir_bytes

IAPOS = "facturas/112905800.TXT"
FEDERADA = "facturas/112952000.TXT"
PAMI = "facturas/112960000.TXT"


def test_carga_federada_sin_diferencias(subir):
    f = cargar_factura(subir(FEDERADA))
    assert f.prestaciones.count() == 25 and not f.diferencias.exclude(estado="RESUELTA").exists()


def test_carga_iapos_marca_vdrl(subir):
    f = cargar_factura(subir(IAPOS))
    d = f.diferencias.get(tipo="PRECIO")
    assert d.prestacion.codigo == "0933" and "U.B. implícita 4,00 (esperada 2,00)" in d.descripcion


def test_pami_duplicado_cd4(subir):
    t = time.monotonic()
    f = cargar_factura(subir(PAMI))
    assert time.monotonic() - t < 5
    d = f.diferencias.get(tipo="DUPLICADO")
    assert d.monto == Decimal("17250.00") and d.clave.startswith(f"DUP:{f.id}:") and d.clave.endswith(f":{d.prestacion.codigo}")
    assert f.diferencias.filter(tipo="PRECIO").count() == 264
    assert f.diferencias.filter(tipo="SIN_PRECIO").count() == 8


def test_no_duplica_al_subir_dos_veces(subir):
    cargar_factura(subir(FEDERADA))
    with pytest.raises(FacturaExistente):
        cargar_factura(subir(FEDERADA))
    assert Factura.objects.count() == 1


def test_reemplazo_conserva_movimientos_y_estados(subir):
    from cobranza.cargas import cargar_recibos
    f = cargar_factura(subir(IAPOS))
    cargar_recibos(subir("recibos/RECIBOS301126-160.pdf"))
    d = f.diferencias.get(tipo="PRECIO"); d.estado = "DESCARTADA"; d.save()
    f2 = cargar_factura(subir(IAPOS), reemplazar=True)
    assert f2.id == f.id and f2.movimientos.count() == 1
    assert f2.diferencias.get(tipo="PRECIO").estado == "DESCARTADA"


def test_reemplazo_conserva_id_y_estados(subir):
    f = cargar_factura(subir(IAPOS))
    d = f.diferencias.get(tipo="PRECIO"); d.estado = "DESCARTADA"; d.save()
    f2 = cargar_factura(subir(IAPOS), reemplazar=True)
    assert f2.id == f.id and f2.prestaciones.count() == 21
    assert f2.diferencias.get(tipo="PRECIO").estado == "DESCARTADA"


def test_archivo_invalido_no_guarda_nada(db):
    with pytest.raises(ArchivoInvalido):
        cargar_factura(subir_bytes(b"%PDF-1.4 ..."))
    assert Factura.objects.count() == 0 and Prestacion.objects.count() == 0


def _txt(reemplazos):
    t = leer_asset(IAPOS).decode("latin-1")
    for a, b in reemplazos:
        assert a in t
        t = t.replace(a, b)
    return t.encode("latin-1")


def test_obra_social_desconocida(db):
    a = subir_bytes(_txt([("5800  IAPOS  (Rosario)", "99999  DESCONOCIDA")]))
    vp = vista_previa_factura(bytes(a.contenido))
    assert vp.obra_social is None and vp.leida.os_codigo == "99999"
    with pytest.raises(ObraSocialDesconocida):
        cargar_factura(a)
    assert Factura.objects.count() == 0


def test_prestacion_sin_precio(db):
    f = cargar_factura(subir_bytes(_txt([("0933-VDRL CUALITATIVA", "9999-INEXISTENTE      ")])))
    p = f.prestaciones.get(codigo="9999")
    assert p.importe_esperado is None
    assert f.diferencias.get(tipo="SIN_PRECIO").prestacion == p


def test_total_que_no_cierra(db):
    f = cargar_factura(subir_bytes(_txt([("0711-ORINA COMPLETA    6630.00", "0711-ORINA COMPLETA    6640.00")])))
    assert f.diferencias.filter(tipo="TOTAL_FACTURA").exists()
    vp = vista_previa_factura(bytes(ArchivoSubido.objects.last().contenido))
    assert vp.controles and vp.renglones_que_no_cierran == 2


def test_recalcular_cierra_obsoletas(subir):
    f = cargar_factura(subir(IAPOS))
    f.prestaciones.filter(codigo="0933").update(importe=Decimal("2652.00"))
    recalcular_factura(f)
    assert f.diferencias.get(tipo="PRECIO").estado == "RESUELTA"


def test_vista_previa_y_confirmar(admin_client):
    r = admin_client.post("/facturas/subir/", {"archivos": SimpleUploadedFile("a.TXT", leer_asset(IAPOS))})
    assert r.status_code == 200 and "70615" in r.content.decode()
    ids = [str(a.id) for a in ArchivoSubido.objects.all()]
    r = admin_client.post("/facturas/confirmar/", {"archivo": ids})
    assert r.status_code == 302 and Factura.objects.filter(numero="70615").exists()


def test_subir_rechaza_pdf(admin_client):
    r = admin_client.post("/facturas/subir/", {"archivos": SimpleUploadedFile("a.TXT", b"%PDF-1.4")})
    assert r.status_code == 200 and "No es una factura" in r.content.decode()
    assert not ArchivoSubido.objects.exists()


def test_vista_previa_crear_obra_social(admin_client):
    from precios.models import ObraSocial
    a = subir_bytes(_txt([("5800  IAPOS  (Rosario)", "99999  DESCONOCIDA")]))
    r = admin_client.post("/facturas/subir/", {"archivos": SimpleUploadedFile("a.TXT", bytes(a.contenido))})
    html = r.content.decode()
    assert "99999 desconocida" in html and "Crear obra social" in html
    admin_client.post("/facturas/crear-obra-social/", {"crear": a.id, "archivo": a.id})
    os_ = ObraSocial.objects.get(codigo="99999")
    assert (os_.nombre, os_.grupo, os_.version_nbu.nombre) == ("DESCONOCIDA", "DESCONOCIDA", "2016")


def test_confirmar_existente_exige_reemplazar(admin_client, subir):
    cargar_factura(subir(IAPOS))
    a = subir(IAPOS)
    r = admin_client.post("/facturas/confirmar/", {"archivo": [a.id]})
    assert r.status_code == 200 and "ya existe" in r.content.decode().lower()
    r = admin_client.post("/facturas/confirmar/", {"archivo": [a.id], f"reemplazar_{a.id}": "1"})
    assert r.status_code == 302


def test_recalcular_no_cierra_totales_de_otra_factura(db):
    from control.registro import registrar
    f = cargar_factura(subir_bytes(_txt([("0711-ORINA COMPLETA    6630.00", "0711-ORINA COMPLETA    6640.00")])))
    otra = registrar(f"TOTAL:{f.id}0:", "TOTAL_FACTURA", "de otra factura", None)  # id con el mismo prefijo de dígitos
    recalcular_factura(f)
    otra.refresh_from_db()
    assert otra.estado == "PENDIENTE"


def test_confirmar_factura_dos_veces_es_idempotente(admin_client, subir):
    a = subir(IAPOS)
    admin_client.post("/facturas/confirmar/", {"archivo": [a.id]})
    r = admin_client.post("/facturas/confirmar/", {"archivo": [a.id]}, follow=True)
    assert r.status_code == 200 and "Ya estaba cargado" in r.content.decode()
    assert Factura.objects.count() == 1


def test_confirmar_factura_valueerror_real_no_se_traga(admin_client, subir, monkeypatch):
    a = subir(IAPOS)

    def falla(*_a, **_k):
        raise ValueError("bug")
    monkeypatch.setattr("cobranza.views.cargar_factura", falla)
    with pytest.raises(ValueError, match="bug"):
        admin_client.post("/facturas/confirmar/", {"archivo": [a.id]})


def test_txt_reemplaza_factura_historica(subir):
    from datetime import date
    from django.utils import timezone
    f = cargar_factura(subir(FEDERADA))
    Factura.objects.filter(pk=f.pk).update(historica=True, fecha_recepcion=date(2026, 1, 1))
    f = cargar_factura(subir(FEDERADA), reemplazar=True)
    f.refresh_from_db()
    assert not f.historica and f.fecha_recepcion == timezone.localdate()


def test_txt_reemplaza_no_historica_conserva_recepcion(subir):
    from datetime import date
    f = cargar_factura(subir(FEDERADA))
    Factura.objects.filter(pk=f.pk).update(fecha_recepcion=date(2026, 11, 2))
    f = cargar_factura(subir(FEDERADA), reemplazar=True)
    f.refresh_from_db()
    assert f.fecha_recepcion == date(2026, 11, 2)


def test_reemplazar_factura_conserva_derivada(subir):
    f = cargar_factura(subir(IAPOS))
    f.prestaciones.filter(renglon=1).update(derivada=True)
    f2 = cargar_factura(subir(IAPOS), reemplazar=True)
    assert list(f2.prestaciones.filter(derivada=True).values_list("renglon", flat=True)) == [1]


def test_reemplazar_no_conserva_derivada_si_cambio_el_codigo(subir):
    f = cargar_factura(subir(IAPOS))
    f.prestaciones.filter(renglon=1).update(derivada=True, codigo="9999")  # la factura nueva trae otro código en ese renglón
    f2 = cargar_factura(subir(IAPOS), reemplazar=True)
    assert not f2.prestaciones.filter(derivada=True).exists()
