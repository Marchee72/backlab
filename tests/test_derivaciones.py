from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from control.models import Diferencia
from pacientes.derivaciones import buscar_pacientes, controlar_derivacion
from pacientes.models import Derivacion, PacientePresentado, Presentacion
from precios.models import ItemTurner

FECHA = date(2026, 12, 3)  # fecha del nomenclador Turner cargado por la fixture de sesión


def _precio_urocultivo():
    item = ItemTurner.objects.get(nomenclador__fecha=FECHA, codigo="UROA")
    assert item.analisis == "Urocultivo"
    return item.precio


def _paciente(os_, nombre="ÑANDÚ, JOSÉ PRUEBA"):
    pres = Presentacion.objects.create(fecha=FECHA)
    return PacientePresentado.objects.create(presentacion=pres, obra_social=os_, nombre=nombre)


def _deriv(importe, paciente=None, codigo="UROA", **kw):
    d = Derivacion.objects.create(
        paciente=paciente, laboratorio=kw.pop("laboratorio", "TURNER"), analisis="Urocultivo", codigo_turner=codigo,
        importe=Decimal(importe), documento="D-1", fecha=FECHA, **kw)
    controlar_derivacion(d)
    return d


def _claves():
    return set(Diferencia.objects.filter(estado="PENDIENTE").values_list("clave", flat=True))


def test_precio_turner_correcto_sin_diferencia(os_prueba):
    d = _deriv(_precio_urocultivo(), _paciente(os_prueba))
    assert not Diferencia.objects.exists() and d.pk


def test_precio_distinto_genera_diferencia(os_prueba):
    d = _deriv(_precio_urocultivo() + 100, _paciente(os_prueba))
    dif = Diferencia.objects.get(clave=f"DERIV:{d.id}:")
    assert (dif.tipo, dif.monto, dif.derivacion_id) == ("DERIVACION_PRECIO", Decimal("100.00"), d.id)
    assert dif.fecha_limite_reclamo == date(2027, 2, 1)


def test_iva_se_descuenta(db):
    d = Derivacion(importe=Decimal("121"), incluye_iva=True)
    assert d.importe_sin_iva == Decimal("100.00")
    assert Derivacion(importe=Decimal("121")).importe_sin_iva == Decimal("121")


def test_iva_incluido_compara_sin_iva(os_prueba):
    precio = _precio_urocultivo()
    _deriv((precio * Decimal("1.21")).quantize(Decimal("0.01")), _paciente(os_prueba), incluye_iva=True)
    assert not Diferencia.objects.exists()


def test_sin_paciente_genera_diferencia(db):
    d = _deriv(_precio_urocultivo())
    assert _claves() == {f"DERIVSINPAC:{d.id}:"}


def test_corregir_importe_resuelve_deriv(os_prueba):
    d = _deriv(_precio_urocultivo() + 100, _paciente(os_prueba))
    d.importe = _precio_urocultivo()
    d.save(); controlar_derivacion(d)
    assert Diferencia.objects.get(clave=f"DERIV:{d.id}:").estado == "RESUELTA"


def test_asignar_paciente_resuelve_sinpac(os_prueba):
    d = _deriv(_precio_urocultivo())
    p = _paciente(os_prueba)
    User.objects.create_user("u", password="p")
    from django.test import Client
    c = Client(); c.login(username="u", password="p")
    r = c.post(reverse("pacientes:asignar_derivacion", args=[d.pk]), {"paciente_id": p.pk})
    assert r.status_code == 302
    d.refresh_from_db()
    assert d.paciente_id == p.pk
    assert Diferencia.objects.get(clave=f"DERIVSINPAC:{d.id}:").estado == "RESUELTA"


def test_codigo_fuera_del_nomenclador_registra_diferencia(os_prueba):
    d = _deriv(100, _paciente(os_prueba), codigo="NOEXISTE")
    dif = Diferencia.objects.get(clave=f"DERIV:{d.id}:")
    assert "no está en el nomenclador vigente" in dif.descripcion and dif.monto is None


def test_fecha_anterior_usa_nomenclador_mas_antiguo_aproximado(os_prueba):
    d = _deriv(_precio_urocultivo() + 5, _paciente(os_prueba))
    d.fecha = date(2000, 1, 1); d.save(); controlar_derivacion(d)
    assert "aproximado" in Diferencia.objects.get(clave=f"DERIV:{d.id}:").descripcion


def test_busqueda_sin_tildes_ni_puntuacion(os_prueba):
    p = _paciente(os_prueba)
    _paciente(os_prueba, "OTRO PACIENTE")
    for q in ("nandu jose", "ÑANDÚ, JOSÉ", "jose p", "Ñandú"):
        assert [x.pk for x in buscar_pacientes(q)] == [p.pk]


def test_cargar_documento_con_filas_y_control(os_prueba):
    p = _paciente(os_prueba)
    User.objects.create_user("u", password="p")
    from django.test import Client
    c = Client(); c.login(username="u", password="p")
    precio = _precio_urocultivo()
    datos = {"laboratorio": "TURNER", "documento": "F-9", "fecha": "2026-12-03",
             "form-TOTAL_FORMS": "3", "form-INITIAL_FORMS": "0", "form-MIN_NUM_FORMS": "0", "form-MAX_NUM_FORMS": "1000",
             "form-0-paciente": p.pk, "form-0-analisis": "Urocultivo", "form-0-codigo_turner": "UROA",
             "form-0-importe": f"{precio + 7:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
             "form-1-analisis": "Otro", "form-1-importe": "100,00",
             "form-2-analisis": "", "form-2-importe": ""}
    r = c.post(reverse("pacientes:cargar_derivaciones") + "?q=nandu", datos)
    assert r.status_code == 302
    assert Derivacion.objects.count() == 2
    assert _claves() == {f"DERIV:{Derivacion.objects.get(codigo_turner='UROA').id}:",
                         f"DERIVSINPAC:{Derivacion.objects.get(codigo_turner='').id}:"}


def test_listado_costos_por_paciente_y_mes(os_prueba, django_assert_max_num_queries):
    p = _paciente(os_prueba)
    _deriv(121, p, incluye_iva=True, codigo="")
    _deriv(50, p, codigo="")
    User.objects.create_user("u", password="p")
    from django.test import Client
    c = Client(); c.login(username="u", password="p")
    with django_assert_max_num_queries(8):
        r = c.get(reverse("pacientes:derivaciones"), {"mes": "2026-12"})
    assert r.context["por_paciente"][0][1] == Decimal("150.00")
    assert r.context["por_mes"][0][1] == Decimal("150.00")
    assert c.get(reverse("pacientes:derivaciones"), {"mes": "2026-11"}).context["por_mes"] == []


def test_importe_invalido_no_guarda_nada(db):
    User.objects.create_user("u", password="p")
    from django.test import Client
    c = Client(); c.login(username="u", password="p")
    datos = {"laboratorio": "TURNER", "documento": "F-9", "fecha": "2026-12-03", "form-TOTAL_FORMS": "1",
             "form-INITIAL_FORMS": "0", "form-0-analisis": "X", "form-0-importe": "1.234"}
    r = c.post(reverse("pacientes:cargar_derivaciones"), datos)
    assert r.status_code == 200 and not Derivacion.objects.exists() and b"Importe" in r.content


def _login():
    from django.test import Client
    User.objects.get_or_create(username="u")[0].set_password("p")
    u = User.objects.get(username="u"); u.set_password("p"); u.save()
    c = Client(); c.login(username="u", password="p")
    return c


def test_asignar_por_id_con_nombres_repetidos(os_prueba):
    d = _deriv(_precio_urocultivo())
    p1, p2 = _paciente(os_prueba), _paciente(os_prueba)  # mismo nombre, dos presentaciones
    c = _login()
    c.post(reverse("pacientes:asignar_derivacion", args=[d.pk]), {"paciente_id": p2.pk})
    d.refresh_from_db()
    assert d.paciente_id == p2.pk != p1.pk


def test_asignar_id_inexistente_no_cambia_nada(db):
    d = _deriv(_precio_urocultivo())
    r = _login().post(reverse("pacientes:asignar_derivacion", args=[d.pk]), {"paciente_id": 999999}, follow=True)
    d.refresh_from_db()
    assert d.paciente_id is None and Diferencia.objects.get(clave=f"DERIVSINPAC:{d.id}:").estado == "PENDIENTE"
    assert "Elegí un paciente de la lista." in [str(m) for m in r.context["messages"]]


def test_asignar_anonimo_redirige(db):
    from django.test import Client
    d = _deriv(_precio_urocultivo())
    r = Client().post(reverse("pacientes:asignar_derivacion", args=[d.pk]), {"paciente_id": 1})
    assert r.status_code == 302 and "login" in r["Location"]
    d.refresh_from_db(); assert d.paciente_id is None


def test_listado_ofrece_select_de_pacientes_con_fecha(os_prueba):
    _deriv(100, codigo="")  # fecha de la derivación: 03/12/2026
    pres = Presentacion.objects.create(fecha=date(2026, 5, 7))
    p = PacientePresentado.objects.create(presentacion=pres, obra_social=os_prueba, nombre="ÑANDÚ, JOSÉ")
    html = _login().get(reverse("pacientes:derivaciones"), {"q": "nandu"}).content.decode()
    assert f'<option value="{p.pk}">ÑANDÚ, JOSÉ (07/05/2026)</option>' in html


def test_asignar_id_no_numerico_no_explota(db):
    d = _deriv(_precio_urocultivo())
    r = _login().post(reverse("pacientes:asignar_derivacion", args=[d.pk]), {"paciente_id": "abc"}, follow=True)
    d.refresh_from_db()
    assert r.status_code == 200 and d.paciente_id is None
    assert "Elegí un paciente de la lista." in [str(m) for m in r.context["messages"]]


def test_fecha_exacta_del_nomenclador_usa_esa_version(os_prueba):
    _dos_nomencladores()
    dif = _dif_zz1(date(2030, 6, 1), "200", os_prueba)  # exactamente el nuevo (200): sin diferencia
    assert dif is None
    assert _dif_zz1(date(2030, 1, 1), "100", os_prueba) is None  # exactamente el viejo (100)


def _dos_nomencladores():
    from precios.models import NomencladorTurner
    viejo = NomencladorTurner.objects.create(fecha=date(2030, 1, 1))
    nuevo = NomencladorTurner.objects.create(fecha=date(2030, 6, 1))
    ItemTurner.objects.create(nomenclador=viejo, codigo="ZZ1", analisis="x", precio=Decimal("100"), orden=1)
    ItemTurner.objects.create(nomenclador=nuevo, codigo="ZZ1", analisis="x", precio=Decimal("200"), orden=1)
    return viejo, nuevo


def _dif_zz1(fecha, importe, os_):
    d = Derivacion.objects.create(paciente=_paciente(os_), laboratorio="TURNER", analisis="x", codigo_turner="ZZ1",
                                  importe=Decimal(importe), documento="D", fecha=fecha)
    controlar_derivacion(d)
    return Diferencia.objects.filter(clave=f"DERIV:{d.id}:").first()


def test_elige_nomenclador_por_fecha(os_prueba):
    # los nomencladores de prueba (2030) son posteriores al real (2026-12-03): fechas relativas a ellos
    _dos_nomencladores()
    entre = _dif_zz1(date(2030, 3, 1), "100", os_prueba)  # vigente: viejo (100) -> sin diferencia
    assert entre is None
    entre = _dif_zz1(date(2030, 3, 1), "200", os_prueba)  # contra 100: diferencia 100, no aproximada
    assert entre.monto == Decimal("100.00") and "aproximado" not in entre.descripcion
    despues = _dif_zz1(date(2031, 1, 1), "100", os_prueba)  # vigente: nuevo (200)
    assert despues.monto == Decimal("-100.00") and "aproximado" not in despues.descripcion
    assert _dif_zz1(date(2031, 1, 1), "200", os_prueba) is None


def test_antes_del_primero_usa_el_mas_antiguo_aproximado(os_prueba):
    from precios.models import NomencladorTurner
    NomencladorTurner.objects.all().delete()
    _dos_nomencladores()
    dif = _dif_zz1(date(2020, 1, 1), "150", os_prueba)  # el más antiguo (100)
    assert dif.monto == Decimal("50.00") and "aproximado" in dif.descripcion


def test_sin_codigo_o_otro_laboratorio_cierra_deriv(os_prueba):
    for cambio in ({"codigo_turner": ""}, {"laboratorio": "CIBIC"}):
        d = _deriv(_precio_urocultivo() + 100, _paciente(os_prueba))
        assert Diferencia.objects.get(clave=f"DERIV:{d.id}:").estado == "PENDIENTE"
        for k, v in cambio.items():
            setattr(d, k, v)
        d.save(); controlar_derivacion(d)
        assert Diferencia.objects.get(clave=f"DERIV:{d.id}:").estado == "RESUELTA"


def test_sin_nomenclador_no_es_aproximado(db):
    from precios.models import NomencladorTurner
    from precios.turner import nomenclador_vigente
    NomencladorTurner.objects.all().delete()
    assert nomenclador_vigente(FECHA) == (None, False)


def test_costo_por_paciente_agrupa_por_nombre_normalizado(os_prueba):
    _deriv(100, _paciente(os_prueba, "ÑANDÚ, JOSÉ"), codigo="")
    _deriv(50, _paciente(os_prueba, "nandu jose"), codigo="")
    r = _login().get(reverse("pacientes:derivaciones"))
    primera = r.context["derivaciones"][0].paciente.nombre  # la lista va de la más nueva a la más vieja
    assert r.context["por_paciente"] == [(primera, Decimal("150.00"))] and primera == "nandu jose"


def test_diferencia_de_derivacion_con_montos_en_pesos(os_prueba):
    from core.templatetags.formatos import pesos
    precio = _precio_urocultivo()
    d = _deriv(precio + 5, _paciente(os_prueba))
    desc = Diferencia.objects.get(clave=f"DERIV:{d.id}:").descripcion
    assert f"se pagó {pesos(precio + 5)} sin IVA y el nomenclador dice {pesos(precio)}" in desc
