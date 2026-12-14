from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from cobranza.cargas import cargar_factura, cargar_recibos
from cobranza.estados import estado_de, parsear_importe
from cobranza.models import Factura, Movimiento
from control.models import Diferencia
from tests.conftest import leer_asset, marcar_propio

D = Decimal


def _factura(os_prueba, total, numero="1", periodo=date(2026, 10, 1), **kw):
    return Factura.objects.create(
        numero=numero, profesional_codigo="P", profesional_nombre="X", obra_social=os_prueba, periodo=periodo,
        total=D(total), a_cargo_afiliado=0, a_cargo_mutual=D(total), fecha_recepcion=periodo, **kw)


def _mov(f, tipo, importe, nota=""):
    return Movimiento.objects.create(
        factura=f, remito=f.numero, profesional_codigo="P", tipo=tipo, fecha=date(2026, 11, 30), importe=D(importe), nota=nota)


@pytest.mark.lento
def test_estado_parcial_iapos(subir):
    cargar_factura(subir("facturas/112905800.TXT"))
    cargar_recibos(subir("recibos/RECIBOS301126-160.pdf"))
    e = estado_de(Factura.objects.get(numero="70615"), date(2026, 12, 3))
    assert (e.cobrado, e.saldo, e.porcentaje_cobrado, e.estado) == (D("170689.35"), D("8983.65"), D("0.95"), "PARCIAL")


def test_reajuste_puede_superar_total(os_prueba):
    f = _factura(os_prueba, "1000")
    _mov(f, "PAGO", "920"); _mov(f, "REAJUSTE", "220")
    e = estado_de(f, date(2026, 12, 3))
    assert e.saldo == D("-140.00") and e.estado == "COBRADA"


def test_debito_no_queda_como_saldo(os_prueba):
    f = _factura(os_prueba, "244696")
    _mov(f, "PAGO", "230096"); _mov(f, "DEBITO", "14600")
    e = estado_de(f, date(2026, 12, 3))
    assert e.saldo == 0 and e.debitado == D("14600") and e.estado == "COBRADA"


def test_sin_cobro_es_no_cobrada(os_prueba):
    assert estado_de(_factura(os_prueba, "100"), date(2026, 12, 3)).estado == "NO_COBRADA"


def test_factura_vieja(os_prueba):
    f = _factura(os_prueba, "100")
    assert estado_de(f, date(2027, 3, 1)).vieja is True
    e = estado_de(f, date(2026, 12, 3))
    assert e.vieja is False and e.dias == 33
    _mov(f, "PAGO", "100")
    assert estado_de(f, date(2027, 3, 1)).vieja is False  # cobrada no es vieja


@pytest.mark.parametrize("texto,esperado", [
    ("1.234,56", D("1234.56")), ("1234,5", D("1234.50")), ("1234", D("1234")), ("1.234.567,00", D("1234567.00")),
    ("-50,25", D("-50.25"))])
def test_parsear_importe_ok(texto, esperado):
    assert parsear_importe(texto) == esperado


@pytest.mark.parametrize("texto", ["", "abc", "1.234", "1,234.56", "12,345,6", "1234,567", "1..2", "0", "0,00"])
def test_parsear_importe_rechaza(texto):
    with pytest.raises(ValueError):
        parsear_importe(texto)


def _post_mov(client, f, **datos):
    base = {"tipo": "AJUSTE", "fecha": "2026-12-01", "importe": "100,00", "nota": "motivo"}
    return client.post(reverse("cobranza:movimiento", args=[f.pk]), {**base, **datos}, follow=True)


def test_movimiento_manual_requiere_nota(admin_client, os_prueba):
    f = _factura(os_prueba, "1000")
    r = _post_mov(admin_client, f, nota="  ")
    assert "nota" in r.content.decode().lower() and f.movimientos.count() == 0


def test_movimiento_manual_guarda_y_registra_usuario(admin_client, os_prueba):
    f = _factura(os_prueba, "1000")
    _post_mov(admin_client, f, tipo="REAJUSTE", importe="1.000,50")
    m = f.movimientos.get()
    assert (m.tipo, m.importe, m.nota, m.creado_por.username) == ("REAJUSTE", D("1000.50"), "motivo", "admin")


@pytest.mark.parametrize("datos", [{"tipo": "PAGO"}, {"fecha": "31/02/2026"}, {"importe": "1.234"}, {"tipo": "DEBITO", "importe": "-5,00"}])
def test_movimiento_manual_valida(admin_client, os_prueba, datos):
    f = _factura(os_prueba, "1000")
    _post_mov(admin_client, f, **datos)
    assert f.movimientos.count() == 0


def test_fecha_recepcion_y_observaciones(admin_client, os_prueba):
    f = _factura(os_prueba, "1000")
    r = admin_client.post(reverse("cobranza:factura_datos", args=[f.pk]), {"fecha_recepcion": "2026-11-10", "observaciones": "ok"}, follow=True)
    f.refresh_from_db()
    assert f.observaciones == "ok" and f.fecha_recepcion == date(2026, 11, 10)
    assert "admin" in r.content.decode()


def test_fecha_recepcion_invalida_no_cambia(admin_client, os_prueba):
    f = _factura(os_prueba, "1000")
    admin_client.post(reverse("cobranza:factura_datos", args=[f.pk]), {"fecha_recepcion": "mañana", "observaciones": "x"})
    f.refresh_from_db()
    assert f.fecha_recepcion == date(2026, 10, 1) and f.observaciones == ""


def test_lista_requiere_login(client):
    assert client.get(reverse("cobranza:facturas")).status_code == 302


def test_lista_filtra_por_estado(admin_client, os_prueba):
    a = _factura(os_prueba, "100", numero="111"); b = _factura(os_prueba, "100", numero="222")
    _mov(b, "PAGO", "100")
    html = admin_client.get(reverse("cobranza:facturas"), {"estado": "COBRADA"}).content.decode()
    assert "222" in html and "111" not in html


def test_lista_filtra_periodo_y_grupo(admin_client, os_prueba):
    _factura(os_prueba, "100", numero="111", periodo=date(2026, 8, 1)); _factura(os_prueba, "100", numero="222", periodo=date(2026, 10, 1))
    url = reverse("cobranza:facturas")
    html = admin_client.get(url, {"desde": "2026-09", "hasta": "2026-10"}).content.decode()
    assert "222" in html and "111" not in html
    assert "222" in admin_client.get(url, {"grupo": "TEST"}).content.decode()
    assert "222" not in admin_client.get(url, {"grupo": "OTRO"}).content.decode()


def test_lista_vieja_con_etiqueta_y_totales(admin_client, os_prueba):
    _factura(os_prueba, "100", numero="111", periodo=date(2025, 1, 1)); _factura(os_prueba, "50", numero="222", periodo=date(2025, 2, 1))
    html = admin_client.get(reverse("cobranza:facturas")).content.decode()
    assert html.count("Vieja") >= 2 and "$ 150,00" in html and "Totales" in html


def test_lista_sin_n_mas_uno(admin_client, os_prueba, django_assert_max_num_queries):
    for i in range(10):
        f = _factura(os_prueba, "100", numero=str(i)); _mov(f, "PAGO", "10")
    with django_assert_max_num_queries(10):
        admin_client.get(reverse("cobranza:facturas"))


def test_lote_redirige_a_lista_del_periodo(admin_client):
    from django.core.files.uploadedfile import SimpleUploadedFile
    r = admin_client.post("/facturas/subir/", {"archivos": [
        SimpleUploadedFile("a.TXT", leer_asset("facturas/112905800.TXT")), SimpleUploadedFile("b.TXT", leer_asset("facturas/112960000.TXT"))]})
    ids = [i for i in __import__("re").findall(r'name="archivo" value="(\d+)"', r.content.decode())]
    r = admin_client.post("/facturas/confirmar/", {"archivo": ids})
    assert r.status_code == 302 and r.url.startswith(reverse("cobranza:facturas")) and "desde=2026-10" in r.url


def test_detalle_muestra_estado_movimientos_y_prestaciones(admin_client, os_prueba):
    f = _factura(os_prueba, "1000"); _mov(f, "PAGO", "400", nota="n1")
    html = admin_client.get(reverse("cobranza:factura", args=[f.pk])).content.decode()
    assert "Parcial" in html and "$ 600,00" in html and "n1" in html and "Renglones que no cierran" in html


def test_parsear_importe_solo_digitos_ascii():
    with pytest.raises(ValueError):
        parsear_importe("١٢٣,٠٠")  # dígitos arábigo-índicos


def test_parsear_importe_rechaza_fuera_de_rango():
    with pytest.raises(ValueError, match="demasiado grande"):
        parsear_importe("1.000.000.000.000,00")
    assert parsear_importe("999.999.999.999,99") == D("999999999999.99")


def test_parsear_importe_punto_decimal_sugiere_coma():
    with pytest.raises(ValueError, match="usá coma para los decimales"):
        parsear_importe("1234.56")


def test_detalle_de_factura_consultas_acotadas(admin_client, os_prueba):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from cobranza.models import Prestacion
    f = _factura(os_prueba, "1000")

    def agregar(desde, hasta):
        for i in range(desde, hasta):
            p = Prestacion.objects.create(factura=f, renglon=i, fecha=date(2026, 10, 2 + i % 2), orden="1", afiliado="1",
                                          codigo="0001", descripcion="d", importe=D("10"))
            Diferencia.objects.create(clave=f"PRECIO:{f.id}:{i}:", tipo="PRECIO", descripcion="d", factura=f, prestacion=p)
    agregar(0, 2)
    with CaptureQueriesContext(connection) as pocas:
        admin_client.get(reverse("cobranza:factura", args=[f.pk]))
    agregar(2, 12)
    with CaptureQueriesContext(connection) as muchas:
        admin_client.get(reverse("cobranza:factura", args=[f.pk]))
    assert len(muchas) == len(pocas)  # una consulta de valor U.B. por fecha, no por renglón


def _con_renglones(os_prueba):
    from cobranza.models import Prestacion
    f = _factura(os_prueba, "300")
    for i, codigo in enumerate(("0101", "0202"), 1):
        Prestacion.objects.create(factura=f, renglon=i, fecha=date(2026, 10, 5), orden="O1", afiliado="A1",
                                  codigo=codigo, descripcion=f"ANALISIS {codigo}", importe=D("150"))
    return f


def test_alternar_derivada(admin_client, os_prueba):
    f = _con_renglones(os_prueba)
    marcar_propio("0101")
    url = reverse("cobranza:alternar_derivada", args=[f.pk, 1])
    assert admin_client.get(url).status_code == 405
    assert admin_client.post(url, {"derivada": "1"}).status_code == 302
    assert f.prestaciones.get(renglon=1).derivada is True
    admin_client.post(url, {"derivada": "0"})
    assert f.prestaciones.get(renglon=1).derivada is False


def test_detalle_muestra_se_derivo_solo_en_propios(admin_client, os_prueba):
    f = _con_renglones(os_prueba)
    marcar_propio("0101")
    html = admin_client.get(reverse("cobranza:factura", args=[f.pk])).content.decode()
    assert reverse("cobranza:alternar_derivada", args=[f.pk, 1]) in html
    assert reverse("cobranza:alternar_derivada", args=[f.pk, 2]) not in html


def test_reenviar_se_derivo_no_lo_deshace(admin_client, os_prueba):
    f = _con_renglones(os_prueba)
    marcar_propio("0101")
    url = reverse("cobranza:alternar_derivada", args=[f.pk, 1])
    admin_client.post(url, {"derivada": "1"})
    admin_client.post(url, {"derivada": "1"})  # atrás + reenviar, u otra pestaña
    assert f.prestaciones.get(renglon=1).derivada is True
    admin_client.post(url, {"derivada": "0"})
    assert f.prestaciones.get(renglon=1).derivada is False


def test_se_derivo_solo_si_era_propio_en_la_fecha_del_renglon(admin_client, os_prueba):
    f = _con_renglones(os_prueba)  # renglones del 05/10/2026
    marcar_propio("0101", date(2026, 11, 1))
    html = admin_client.get(reverse("cobranza:factura", args=[f.pk])).content.decode()
    assert reverse("cobranza:alternar_derivada", args=[f.pk, 1]) not in html
