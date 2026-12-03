from datetime import date
from decimal import Decimal
from pathlib import Path

import openpyxl
import pytest
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from core.errores import ArchivoInvalido
from core.models import ArchivoSubido
from precios.lectores.turner_pdf import leer_turner_pdf
from precios.models import ItemTurner, NomencladorTurner, RelacionTurner
from precios.turner import Costo, costo_turner

from tests.conftest import leer_asset

PDF = "Nomenclador_LaboratorioTurner.pdf"
FECHA = date(2026, 12, 3)


@pytest.fixture(scope="module")
def leido():
    return leer_turner_pdf(leer_asset(PDF))


def filas_hoja_nomenclador_del_excel():
    ruta = next((Path(__file__).resolve().parent.parent / "assets").glob("CTB MB LABORATORIO*.xlsx"))
    hoja = openpyxl.load_workbook(ruta, read_only=True, data_only=True)["Nomenclador"]
    return [(r[1], r[3]) for r in hoja.iter_rows(min_row=2, values_only=True) if r[1]]


def test_lee_nomenclador_contra_excel(leido):
    fecha, filas, no_reconocidas = leido
    assert fecha == FECHA
    por_codigo = {f.codigo: f for f in filas}
    excel = filas_hoja_nomenclador_del_excel()  # 1126 renglones, 1062 códigos únicos
    # fallas conocidas: códigos basura del Excel ("4", "1", "-", "30", ...), AML (Excel 669637, PDF 660042) y FOH (Excel sin NBU)
    por_renglon = sum(1 for c, nbu in excel if c in por_codigo and (por_codigo[c].nbu or "") == (nbu or ""))
    assert por_renglon >= 1100
    unicos = {c: nbu for c, nbu in excel}
    por_unico = sum(1 for c, nbu in unicos.items() if c in por_codigo and (por_codigo[c].nbu or "") == (nbu or ""))
    assert por_unico >= 1050
    assert isinstance(no_reconocidas, list)


def test_precio_conocido(leido):
    por_codigo = {f.codigo: f for f in leido[1]}
    assert (por_codigo["ABASEAR"].precio, por_codigo["ABASEAR"].nbu) == (Decimal("21614"), "660005")
    assert (por_codigo["SAT"].precio, por_codigo["SAT"].nbu) == (Decimal("1550"), "660837")
    assert por_codigo["SAT"].analisis == "% Saturacion Transferrina" and por_codigo["SAT"].condicion == "Refrigerar"
    assert [f.orden for f in leido[1]] == sorted(f.orden for f in leido[1])


def test_pdf_ilegible_se_rechaza():
    with pytest.raises(ArchivoInvalido, match="PDF"):
        leer_turner_pdf(b"no es un pdf")


def test_pdf_de_otro_tipo_se_rechaza():
    with pytest.raises(ArchivoInvalido):
        leer_turner_pdf(leer_asset("recibos/RECIBOS301126-160.pdf"))


def test_costo_por_nbu(db):
    assert costo_turner("0005", date(2026, 12, 10)) == Costo(Decimal("21614"), "NBU", "ABASEAR", False)


def test_costo_anterior_al_primer_nomenclador_es_aproximado(db):
    c = costo_turner("0005", date(2026, 10, 27))
    assert c.aproximado is True and c.importe == Decimal("21614") and c.tipo == "NBU"


def test_costo_usa_el_nomenclador_vigente_a_la_fecha(db):
    n = NomencladorTurner.objects.create(fecha=date(2027, 1, 10))
    ItemTurner.objects.create(nomenclador=n, codigo="ABASE", analisis="x", precio=Decimal("30000"), nbu="660005", orden=1)
    assert costo_turner("0005", date(2027, 1, 9)).importe == Decimal("21614")
    assert costo_turner("0005", date(2027, 1, 10)) == Costo(Decimal("30000"), "NBU", "ABASE", False)


def test_relacion_manual_pisa_nbu(db):
    RelacionTurner.objects.create(codigo_factura="0005", codigo_turner="ABASE")
    assert costo_turner("0005", date(2026, 12, 10)) == Costo(Decimal("21614"), "MANUAL", "ABASE", False)


def test_relacion_estimada(db):
    RelacionTurner.objects.create(codigo_factura="0475", costo_estimado=Decimal("999"))
    assert costo_turner("0475", date(2026, 12, 10)) == Costo(Decimal("999"), "ESTIMADO", "", False)


def test_acto_bioquimico_sin_costo(db):
    assert costo_turner("0001", date(2026, 12, 10)) == Costo(None, "SIN_COSTO", "", False)


def test_sin_ningun_nomenclador_es_sin_costo(db):
    NomencladorTurner.objects.all().delete()
    assert costo_turner("0005", date(2026, 12, 10)) == Costo(None, "SIN_COSTO", "", False)


def test_perfil_lipidico_inicial(db):
    r = RelacionTurner.objects.get(codigo_factura="8298")
    suma = sum(ItemTurner.objects.get(nomenclador__fecha=FECHA, codigo=c).precio for c in ("C", "HDL", "LDL", "TGL"))
    assert r.costo_estimado == suma == Decimal("739") + 1017 + 1167 + 1029
    assert r.nota == "estimado: suma de componentes"
    assert costo_turner("8298", date(2026, 12, 10)).tipo == "ESTIMADO"


def test_datos_iniciales_no_pisa_lo_editado(db):
    p = ItemTurner.objects.filter(nomenclador__fecha=FECHA).first()
    RelacionTurner.objects.filter(codigo_factura="8298").update(costo_estimado=Decimal("1"), nota="editada")
    p.precio = Decimal("1")
    p.save()
    call_command("cargar_datos_iniciales")
    r = RelacionTurner.objects.get(codigo_factura="8298")
    assert (r.costo_estimado, r.nota) == (Decimal("1"), "editada")
    assert ItemTurner.objects.get(pk=p.pk).precio == Decimal("1")
    assert NomencladorTurner.objects.filter(fecha=FECHA).count() == 1


def test_relacion_perfil_lipidico_se_recrea_si_falta(db):
    RelacionTurner.objects.filter(codigo_factura="8298").delete()
    call_command("cargar_datos_iniciales")
    assert RelacionTurner.objects.filter(codigo_factura="8298").count() == 1


# --- vista ---------------------------------------------------------------

@pytest.fixture
def cliente(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("yaco", password="x"))
    return client


def subir_pdf(cliente, contenido=None, nombre="turner.pdf"):
    contenido = contenido if contenido is not None else leer_asset(PDF)
    return cliente.post(reverse("precios:subir_turner"), {"archivo": SimpleUploadedFile(nombre, contenido)})


def test_requiere_login(client):
    assert client.get(reverse("precios:subir_turner")).status_code == 302


def test_subir_muestra_formulario(cliente):
    assert b"Nomenclador" in cliente.get(reverse("precios:subir_turner")).content


def test_archivo_invalido_no_guarda_nada(cliente):
    r = subir_pdf(cliente, b"basura")
    assert r.status_code == 200 and "PDF" in r.content.decode()
    assert not ArchivoSubido.objects.filter(tipo="TURNER").exists()


def test_archivo_demasiado_grande(cliente):
    r = subir_pdf(cliente, b"x" * 5_000_001)
    assert "demasiado grande" in r.content.decode() and not ArchivoSubido.objects.filter(tipo="TURNER").exists()


def test_3_mb_no_se_rechaza_por_tamano(cliente):
    r = subir_pdf(cliente, b"x" * 3_000_000)
    assert "demasiado grande" not in r.content.decode() and "PDF" in r.content.decode()


@pytest.fixture
def anterior(db):
    """Nomenclador del 27/10 con un precio distinto, un código que ya no está; el vigente (3/12) se borra para subirlo."""
    NomencladorTurner.objects.filter(fecha=FECHA).delete()
    n = NomencladorTurner.objects.create(fecha=date(2026, 10, 27))
    ItemTurner.objects.create(nomenclador=n, codigo="ABASE", analisis="x", precio=Decimal("20000"), nbu="660005", orden=1)
    ItemTurner.objects.create(nomenclador=n, codigo="SAT", analisis="x", precio=Decimal("1550"), nbu="660837", orden=2)
    ItemTurner.objects.create(nomenclador=n, codigo="VIEJO", analisis="viejo", precio=Decimal("5"), orden=3)
    return n


def test_vista_previa_compara_con_el_anterior(cliente, anterior):
    r = subir_pdf(cliente)
    html = r.content.decode()
    assert r.status_code == 200 and "03/12/2026" in html
    c = r.context
    assert len(c["cambiaron"]) == 1 and c["cambiaron"][0]["codigo"] == "ABASE"
    assert [a.codigo for a in c["ausentes_lista"]] == ["VIEJO"] and c["n_ausentes"] == 1
    assert c["n_nuevos"] > 1000 and len(c["nuevos_lista"]) == 50
    assert "tabla-scroll" in html and not NomencladorTurner.objects.filter(fecha=FECHA).exists()
    assert ArchivoSubido.objects.filter(tipo="TURNER").count() == 1


def test_confirmar_crea_la_version_y_es_idempotente(cliente, anterior):
    subir_pdf(cliente)
    a = ArchivoSubido.objects.get(tipo="TURNER")
    r = cliente.post(reverse("precios:confirmar_turner"), {"archivo": a.pk}, follow=True)
    n = NomencladorTurner.objects.get(fecha=FECHA)
    assert n.archivo == a and n.items.count() > 1000
    assert "cargado" in r.content.decode()
    r = cliente.post(reverse("precios:confirmar_turner"), {"archivo": a.pk}, follow=True)
    assert "Ya estaba cargado." in r.content.decode()
    assert NomencladorTurner.objects.filter(fecha=FECHA).count() == 1


def test_confirmar_archivo_inexistente(cliente):
    r = cliente.post(reverse("precios:confirmar_turner"), {"archivo": 999999}, follow=True)
    assert r.status_code == 200 and NomencladorTurner.objects.count() == 1
