from dataclasses import replace
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from cobranza.cargas import ReciboExistente, _problemas_recibo, cargar_factura, cargar_recibos
from cobranza.lectores.recibo_pdf import leer_recibos_pdf
from cobranza.models import Factura, Movimiento, Recibo
from control.models import Diferencia
from core.errores import ArchivoInvalido
from core.models import ArchivoSubido
from tests.conftest import leer_asset, subir_bytes

IAPOS = "facturas/112905800.TXT"
PAMI = "facturas/112960000.TXT"
RECIBO = "recibos/RECIBOS301126-160.pdf"

pytestmark = pytest.mark.lento


def test_recibo_paga_facturas_de_octubre(subir):
    cargar_factura(subir(IAPOS)); cargar_factura(subir(PAMI))
    [r] = cargar_recibos(subir(RECIBO))
    iapos = Factura.objects.get(numero="70615")
    assert iapos.movimientos.get().importe == Decimal("170689.35")
    assert r.movimientos.count() == 2 and not r.movimientos.filter(factura=None).exists()
    assert not Diferencia.objects.filter(tipo__in=["PORCENTAJE_RECIBO", "DEDUCCION", "REMITO_SIN_FACTURA"]).exists()


def test_recibo_antes_que_factura(subir):
    cargar_recibos(subir(RECIBO))
    assert Diferencia.objects.filter(tipo="REMITO_SIN_FACTURA", estado="PENDIENTE").count() == 2
    cargar_factura(subir(IAPOS))
    assert Movimiento.objects.get(remito="70615").factura.numero == "70615"
    assert Diferencia.objects.filter(tipo="REMITO_SIN_FACTURA", estado="PENDIENTE").count() == 1
    assert Diferencia.objects.filter(tipo="REMITO_SIN_FACTURA", estado="RESUELTA", nota__startswith="Resuelta").count() == 1


def test_porcentaje_mal_liquidado(subir):
    cargar_factura(subir(IAPOS))
    Factura.objects.filter(numero="70615").update(total=Decimal("180000.00"))
    cargar_recibos(subir(RECIBO))
    d = Diferencia.objects.get(tipo="PORCENTAJE_RECIBO")
    assert d.monto == Decimal("170689.35") - Decimal("171000.00") and d.clave.endswith(":") and d.factura.numero == "70615"


def test_recibo_no_se_duplica(subir):
    cargar_recibos(subir(RECIBO))
    with pytest.raises(ReciboExistente):
        cargar_recibos(subir(RECIBO))
    assert Movimiento.objects.count() == 2 and Recibo.objects.count() == 1


def test_reemplazar_recibo_recrea_movimientos_y_conserva_estados(subir):
    cargar_recibos(subir(RECIBO))
    d = Diferencia.objects.get(tipo="REMITO_SIN_FACTURA", clave__contains=":0:")
    d.estado, d.nota = "RECLAMADA", "x"; d.save()
    ids = set(Movimiento.objects.values_list("id", flat=True))
    cargar_recibos(subir(RECIBO), reemplazar=True)
    assert Movimiento.objects.count() == 2 and not ids & set(Movimiento.objects.values_list("id", flat=True))
    d.refresh_from_db()
    assert (d.estado, d.nota) == ("RECLAMADA", "x")
    assert Diferencia.objects.filter(tipo="REMITO_SIN_FACTURA").count() == 2


def test_recibo_invalido_no_guarda_nada(db):
    with pytest.raises(ArchivoInvalido):
        cargar_recibos(subir_bytes(leer_asset(IAPOS), "x.TXT"))
    assert Recibo.objects.count() == 0 and Movimiento.objects.count() == 0


def test_deducciones_y_neto_se_controlan():
    [r] = leer_recibos_pdf(leer_asset(RECIBO))
    assert _problemas_recibo(r.subtotal, r.total_retenciones, r.neto, r.deducciones) == []
    d0 = replace(r.deducciones[0], importe=r.deducciones[0].importe + 10)
    mal = _problemas_recibo(r.subtotal, r.total_retenciones, r.neto + 5, [d0, *r.deducciones[1:]])
    assert [(p[0], p[1]) for p in mal] == [("DED", 0), ("NETO", None)]


def test_subir_confirmar_recibo(admin_client, subir):
    cargar_factura(subir(IAPOS))
    r = admin_client.post("/facturas/recibos/subir/", {"archivos": SimpleUploadedFile("r.pdf", leer_asset(RECIBO))})
    assert r.status_code == 200 and "70615" in r.content.decode() and "tabla-scroll" in r.content.decode()
    ids = [str(a.id) for a in ArchivoSubido.objects.filter(tipo="RECIBO")]
    assert len(ids) == 1
    r = admin_client.post("/facturas/recibos/confirmar/", {"archivo": ids}, follow=True)
    assert r.redirect_chain[-1][0] == "/" and Recibo.objects.count() == 1
    assert "30/11/2026" in r.content.decode()


def test_subir_recibo_rechaza_todo_si_uno_es_invalido(admin_client):
    r = admin_client.post("/facturas/recibos/subir/", {"archivos": [
        SimpleUploadedFile("r.pdf", leer_asset(RECIBO)), SimpleUploadedFile("a.pdf", b"%PDF-1.4")]})
    assert r.status_code == 200 and "a.pdf" in r.content.decode() and not ArchivoSubido.objects.exists()


def test_confirmar_recibo_existente_exige_reemplazar(admin_client, subir):
    cargar_recibos(subir(RECIBO))
    a = subir(RECIBO)
    ArchivoSubido.objects.filter(pk=a.pk).update(tipo="RECIBO")
    r = admin_client.post("/facturas/recibos/confirmar/", {"archivo": [a.id]})
    assert r.status_code == 200 and "ya existe" in r.content.decode().lower()
    r = admin_client.post("/facturas/recibos/confirmar/", {"archivo": [a.id], f"reemplazar_{a.id}": "1"})
    assert r.status_code == 302
