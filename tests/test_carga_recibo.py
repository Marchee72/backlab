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


def _con_lectura(monkeypatch, **cambios):
    """Hace que cargar_recibos lea el recibo real con campos alterados (no hay muestras de reajuste)."""
    [real] = leer_recibos_pdf(leer_asset(RECIBO))
    monkeypatch.setattr("cobranza.cargas.leer_recibos_pdf", lambda _b: [cambios_fn(real, cambios)])


def cambios_fn(real, cambios):
    reng = cambios.pop("renglon0", None)
    if reng:
        cambios["renglones"] = [replace(real.renglones[0], **reng), *real.renglones[1:]]
    return replace(real, **cambios)


def test_reajuste_no_controla_porcentaje(subir, monkeypatch):
    cargar_factura(subir(IAPOS))
    _con_lectura(monkeypatch, renglon0={"concepto": "REAJ 95%", "liquidado": Decimal("1000.00")})
    cargar_recibos(subir(RECIBO))
    assert Movimiento.objects.get(remito="70615").tipo == "REAJUSTE"
    assert Movimiento.objects.get(remito="70615").porcentaje == Decimal("95")
    assert not Diferencia.objects.filter(tipo="PORCENTAJE_RECIBO").exists()


def test_reemplazar_conserva_estado_de_pct(subir):
    cargar_factura(subir(IAPOS))
    Factura.objects.filter(numero="70615").update(total=Decimal("180000.00"))
    cargar_recibos(subir(RECIBO))
    Diferencia.objects.filter(tipo="PORCENTAJE_RECIBO").update(estado="RECLAMADA", nota="n")
    cargar_recibos(subir(RECIBO), reemplazar=True)
    d = Diferencia.objects.get(tipo="PORCENTAJE_RECIBO")
    assert (d.estado, d.nota) == ("RECLAMADA", "n")


def test_reemplazar_conserva_estado_de_neto(subir, monkeypatch):
    [real] = leer_recibos_pdf(leer_asset(RECIBO))
    _con_lectura(monkeypatch, neto=real.neto + 5)
    cargar_recibos(subir(RECIBO))
    Diferencia.objects.filter(clave__startswith="NETO:").update(estado="RECLAMADA", nota="n")
    _con_lectura(monkeypatch, neto=real.neto + 5)
    cargar_recibos(subir(RECIBO), reemplazar=True)
    d = Diferencia.objects.get(clave__startswith="NETO:")
    assert (d.estado, d.nota) == ("RECLAMADA", "n")


def test_confirmar_dos_veces_es_idempotente(admin_client, subir):
    a = subir(RECIBO)
    ArchivoSubido.objects.filter(pk=a.pk).update(tipo="RECIBO")
    admin_client.post("/facturas/recibos/confirmar/", {"archivo": [a.id]})
    r = admin_client.post("/facturas/recibos/confirmar/", {"archivo": [a.id]}, follow=True)
    assert r.redirect_chain[-1][0] == "/" and "Ya estaba cargado" in r.content.decode()
    assert Recibo.objects.count() == 1


def test_confirmar_recibo_carrera_de_unicidad_no_da_500(admin_client, subir, monkeypatch):
    from django.db import IntegrityError
    a = subir(RECIBO)
    ArchivoSubido.objects.filter(pk=a.pk).update(tipo="RECIBO")
    cargar_recibos(a)

    def pierde_la_carrera(*_a, **_k):
        raise IntegrityError("recibo_unico")
    monkeypatch.setattr("cobranza.views.cargar_recibos", pierde_la_carrera)
    r = admin_client.post("/facturas/recibos/confirmar/", {"archivo": [a.id]}, follow=True)
    assert r.status_code == 200 and "Ya estaba cargado" in r.content.decode()


def test_valueerror_real_no_se_traga(admin_client, subir, monkeypatch):
    a = subir(RECIBO)
    ArchivoSubido.objects.filter(pk=a.pk).update(tipo="RECIBO")

    def falla(*_a, **_k):
        raise ValueError("bug")
    monkeypatch.setattr("cobranza.views.cargar_recibos", falla)
    with pytest.raises(ValueError, match="bug"):
        admin_client.post("/facturas/recibos/confirmar/", {"archivo": [a.id]})


def test_diferencias_del_recibo_vencen_desde_la_fecha_del_recibo(subir):
    from datetime import timedelta
    from django.conf import settings
    [r] = cargar_recibos(subir(RECIBO))  # sin facturas: REMITO_SIN_FACTURA
    limite = r.fecha + timedelta(days=settings.BACKLAB_DIAS_RECLAMO)
    assert set(Diferencia.objects.filter(recibo=r).values_list("fecha_limite_reclamo", flat=True)) == {limite}
    cargar_factura(subir(IAPOS))
    Factura.objects.filter(numero="70615").update(total=Decimal("180000.00"))
    cargar_recibos(subir(RECIBO), reemplazar=True)
    assert Diferencia.objects.get(tipo="PORCENTAJE_RECIBO").fecha_limite_reclamo == limite
