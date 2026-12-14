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
from precios.models import CostoDerivacion, ItemTurner, NomencladorTurner, RelacionTurner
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
    assert any("HCVLIA" in r and "Consultar" in r for r in no_reconocidas)  # precio "Consultar": se muestra, no se carga
    assert any("PRP" in r and "Consultar" in r for r in no_reconocidas)
    assert not any(r.startswith(("Nota:", "Balcarce")) for r in no_reconocidas)  # el pie no es dato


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


class _Pagina:
    def __init__(self, palabras, height=595):
        self._p, self.height = palabras, height

    def extract_words(self):
        return self._p


class _Pdf:
    def __init__(self, paginas):
        self.pages = paginas

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _w(texto, x0, x1, top):
    return {"text": texto, "x0": x0, "x1": x1, "top": top, "bottom": top + 7}


ENCABEZADO = [_w("Fecha", 765, 788, 41), _w("3/12/2026", 790, 825, 41), _w("DEM", 477, 488, 51), _w("NBU", 804, 815, 51),
              _w("ANALISIS", 109, 136, 52), _w("CODIGO", 232, 256, 52), _w("PRECIO", 276, 299, 52),
              _w("PROCESO", 431, 460, 52), _w("CONDICION", 748, 783, 52)]


def fila(analisis, codigo, precio, nbu, top):
    w = [_w(analisis, 28, 90, top), _w(codigo, 218, 240, top), _w(precio, 282, 302, top)]
    return w + ([_w(nbu, 793, 817, top)] if nbu else [])


def _leer_sintetico(monkeypatch, *paginas):
    import precios.lectores.turner_pdf as m
    monkeypatch.setattr(m.pdfplumber, "open", lambda f: _Pdf([_Pagina(p) for p in paginas]))
    return leer_turner_pdf(b"x")


def test_pagina_con_texto_y_sin_encabezado_se_informa(monkeypatch):
    p2 = [_w("Algo", 28, 50, 75), _w("mas", 28, 50, 85), _w("texto", 28, 50, 90)]
    _, filas, sueltos = _leer_sintetico(monkeypatch, ENCABEZADO + fila("Uno", "UNO", "100", "660001", 75), p2)
    assert [f.codigo for f in filas] == ["UNO"]
    assert "Página 2: sin encabezado de tabla, 3 renglones no leídos" in sueltos


def test_pagina_vacia_sin_encabezado_no_molesta(monkeypatch):
    _, _, sueltos = _leer_sintetico(monkeypatch, ENCABEZADO + fila("Uno", "UNO", "100", "660001", 75), [])
    assert sueltos == []


@pytest.mark.parametrize("codigo,nbu", [("X" * 31, "660001"), ("UNO", "66001"), ("UNO", "6600011"), ("UNO", "66000A")])
def test_codigo_o_nbu_invalidos_no_se_cargan(monkeypatch, codigo, nbu):
    _, filas, sueltos = _leer_sintetico(
        monkeypatch, ENCABEZADO + fila("Uno", "DOS", "100", "660001", 75) + fila("Malo", codigo, "100", nbu, 85))
    assert [f.codigo for f in filas] == ["DOS"] and len(sueltos) == 1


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


def test_costo_manual_con_vigencia(db):
    sin_manual = costo_turner("0475", date(2025, 12, 31))
    r = RelacionTurner.objects.create(codigo_factura="0475")
    CostoDerivacion.objects.create(relacion=r, importe=Decimal("999"), desde=date(2026, 1, 1))
    CostoDerivacion.objects.create(relacion=r, importe=Decimal("1200"), desde=date(2027, 1, 1))
    assert costo_turner("0475", date(2026, 12, 31)) == Costo(Decimal("999"), "ESTIMADO", "", False)
    assert costo_turner("0475", date(2027, 1, 1)).importe == Decimal("1200")
    assert costo_turner("0475", date(2025, 12, 31)) == sin_manual != Costo(None, "SIN_COSTO", "", False)  # antes del primero: cadena normal


def test_costo_manual_sin_nomenclador(db):
    NomencladorTurner.objects.all().delete()
    r = RelacionTurner.objects.create(codigo_factura="0475")
    CostoDerivacion.objects.create(relacion=r, importe=Decimal("999"), desde=date(2026, 1, 1))
    assert costo_turner("0475", date(2026, 12, 31)).importe == Decimal("999")


def test_acto_bioquimico_sin_costo(db):
    assert costo_turner("0001", date(2026, 12, 10)) == Costo(None, "SIN_COSTO", "", False)


def test_sin_ningun_nomenclador_es_sin_costo(db):
    NomencladorTurner.objects.all().delete()
    assert costo_turner("0005", date(2026, 12, 10)) == Costo(None, "SIN_COSTO", "", False)


def test_perfil_lipidico_inicial(db):
    r = RelacionTurner.objects.get(codigo_factura="8298")
    assert r.componentes == "C,HDL,LDL,TGL" and not r.costos.exists()
    assert r.nota == "estimado: suma de componentes"
    assert costo_turner("8298", date(2026, 12, 10)) == Costo(Decimal("739") + 1017 + 1167 + 1029, "ESTIMADO", "", False)


def nomenclador_con(fecha, precios):
    n = NomencladorTurner.objects.create(fecha=fecha)
    for i, (codigo, precio) in enumerate(precios.items(), 1):
        ItemTurner.objects.create(nomenclador=n, codigo=codigo, analisis=codigo, precio=Decimal(precio), orden=i)
    return n


def test_estimado_sigue_al_nomenclador_vigente(db):
    nomenclador_con(date(2027, 1, 10), {"C": 1, "HDL": 2, "LDL": 3, "TGL": 4})
    assert costo_turner("8298", date(2027, 1, 9)).importe == Decimal("3952")
    assert costo_turner("8298", date(2027, 1, 10)).importe == Decimal("10")


def test_estimado_con_componente_ausente_es_none(db):
    nomenclador_con(date(2027, 1, 10), {"C": 1, "HDL": 2, "LDL": 3})
    assert costo_turner("8298", date(2027, 1, 10)) == Costo(None, "ESTIMADO", "", False)


def test_costo_estimado_manual_pisa_los_componentes(db):
    CostoDerivacion.objects.create(relacion=RelacionTurner.objects.get(codigo_factura="8298"), importe=Decimal("5"), desde=date(2026, 1, 1))
    assert costo_turner("8298", date(2026, 12, 10)) == Costo(Decimal("5"), "ESTIMADO", "", False)


def test_manual_con_codigo_ausente_del_nomenclador(db):
    RelacionTurner.objects.create(codigo_factura="0005", codigo_turner="NOEXISTE")
    assert costo_turner("0005", date(2026, 12, 10)) == Costo(None, "MANUAL", "NOEXISTE", False)


@pytest.mark.parametrize("codigo", ["5", "00005", "abcd", "", "0 05"])
def test_codigo_factura_invalido(db, codigo):
    with pytest.raises(ValueError):
        costo_turner(codigo, date(2026, 12, 10))


def test_datos_iniciales_no_pisa_lo_editado(db, lectura_cacheada):
    p = ItemTurner.objects.filter(nomenclador__fecha=FECHA).first()
    RelacionTurner.objects.filter(codigo_factura="8298").update(componentes="C", nota="editada")
    p.precio = Decimal("1")
    p.save()
    call_command("cargar_datos_iniciales")
    r = RelacionTurner.objects.get(codigo_factura="8298")
    assert (r.componentes, r.nota) == ("C", "editada")
    assert ItemTurner.objects.get(pk=p.pk).precio == Decimal("1")
    assert NomencladorTurner.objects.filter(fecha=FECHA).count() == 1


def test_relacion_perfil_lipidico_se_recrea_si_falta(db, lectura_cacheada):
    RelacionTurner.objects.filter(codigo_factura="8298").delete()
    call_command("cargar_datos_iniciales")
    assert RelacionTurner.objects.filter(codigo_factura="8298").count() == 1


# --- vista ---------------------------------------------------------------

@pytest.fixture
def lectura_cacheada(monkeypatch, leido):
    """Las vistas leen el PDF real una sola vez por módulo; un contenido distinto va al lector de verdad."""
    import precios.management.commands.cargar_datos_iniciales as cmd
    import precios.turner as t
    real, bytes_reales = t.leer_turner_pdf, leer_asset(PDF)
    falso = lambda contenido: leido if contenido == bytes_reales else real(contenido)
    monkeypatch.setattr(t, "leer_turner_pdf", falso)
    monkeypatch.setattr(cmd, "leer_turner_pdf", falso)


@pytest.fixture
def cliente(client, django_user_model, lectura_cacheada):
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


def test_propio_con_vigencia(db):
    from precios.turner import es_propio, tipos_propio
    from tests.conftest import marcar_propio
    marcar_propio("0475", date(2026, 11, 1))
    marcar_propio("0475", date(2027, 1, 1), propio=False)  # vuelve a derivarse
    t = tipos_propio()
    assert [es_propio(t, "0475", d) for d in (date(2026, 10, 31), date(2026, 11, 1), date(2027, 1, 1))] == [False, True, False]
    assert es_propio(t, "0005", date(2026, 11, 1)) is False  # sin configurar: derivado
