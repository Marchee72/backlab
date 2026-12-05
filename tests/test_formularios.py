"""Los formularios sueltos viven en ventanas que se abren desde un botón, y los archivos usan la zona propia."""
import re
from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from cobranza.models import Factura
from pacientes.models import Presentacion


def ventana(html, id_):
    """El contenido de <dialog id=…>; falla si no está."""
    m = re.search(rf'<dialog[^>]*\bid="{id_}"[^>]*>(.*?)</dialog>', html, re.S)
    assert m, f"falta la ventana {id_}"
    return m.group(1)


def pagina(cliente, nombre, *args):
    return cliente.get(reverse(nombre, args=args)).content.decode()


@pytest.mark.parametrize("nombre", ["cobranza:subir", "cobranza:subir_recibo", "precios:subir_turner"])
def test_paginas_de_carga_usan_la_zona_de_archivos(admin_client, db, nombre):
    html = pagina(admin_client, nombre)
    assert re.search(r'<div class="archivos">.*?<input type="file"', html, re.S)
    assert html.count('type="file"') == 1 and "formularios.js" in html


@pytest.mark.parametrize("nombre", ["inicio", "cobranza:facturas"])
def test_subir_se_abre_en_ventana_desde_donde_se_esta(admin_client, db, nombre):
    html = pagina(admin_client, nombre)
    for id_, destino in (("subir-facturas", "cobranza:subir"), ("subir-recibos", "cobranza:subir_recibo")):
        v = ventana(html, id_)
        assert f'action="{reverse(destino)}"' in v and 'enctype="multipart/form-data"' in v
        assert "csrfmiddlewaretoken" in v and '<div class="archivos">' in v
        # sin JavaScript el disparador sigue llevando a la página de carga
        assert re.search(rf'<a [^>]*href="{reverse(destino)}"[^>]*data-abrir="{id_}"', html)


def test_factura_carga_movimiento_y_datos_en_ventanas(admin_client, os_prueba):
    f = Factura.objects.create(numero="1", profesional_codigo="P", profesional_nombre="X", obra_social=os_prueba,
                               periodo=date(2026, 10, 1), total=Decimal(100), a_cargo_afiliado=0,
                               a_cargo_mutual=Decimal(100), fecha_recepcion=date(2026, 10, 5))
    html = pagina(admin_client, "cobranza:factura", f.pk)
    assert f'action="{reverse("cobranza:movimiento", args=[f.pk])}"' in ventana(html, "nuevo-movimiento")
    assert f'action="{reverse("cobranza:factura_datos", args=[f.pk])}"' in ventana(html, "datos-factura")
    assert 'data-abrir="nuevo-movimiento"' in html and 'data-abrir="datos-factura"' in html


def test_pacientes_altas_en_ventanas(admin_client, db):
    html = pagina(admin_client, "pacientes:lista")
    assert 'name="fecha"' in ventana(html, "nueva-presentacion")
    p = Presentacion.objects.create(fecha=date(2026, 12, 1))
    html = pagina(admin_client, "pacientes:detalle", p.pk)
    assert f'action="{reverse("pacientes:agregar", args=[p.pk])}"' in ventana(html, "agregar-paciente")
    assert 'name="filas"' in ventana(html, "pegar-filas")


def test_las_filas_comparten_una_sola_ventana(admin_client, db, os_prueba):
    from control.models import Diferencia
    from pacientes.models import Derivacion, PacientePresentado
    difs = [Diferencia.objects.create(clave=c, tipo="TOTAL_FACTURA", descripcion="d", nota=f'nota "{c}"') for c in "ab"]
    html = pagina(admin_client, "control:diferencias")
    assert html.count('name="nota"') == 1
    for d in difs:
        assert f'data-accion="{reverse("control:cambiar", args=[d.pk])}' in html
    assert 'data-campo-nota="nota &quot;a&quot;"' in html and 'data-campo-estado="PENDIENTE"' in html
    assert 'name="estado"' in ventana(html, "cambiar-diferencia")

    pres = Presentacion.objects.create(fecha=date(2026, 12, 1))
    pacientes = [PacientePresentado.objects.create(presentacion=pres, obra_social=os_prueba, nombre=n) for n in ("Uno", "Dos")]
    html = pagina(admin_client, "pacientes:detalle", pres.pk)
    assert html.count('name="orden_manual"') == 1 and 'name="orden_manual"' in ventana(html, "orden-a-mano")
    assert all(f'data-accion="{reverse("pacientes:orden", args=[p.pk])}"' in html for p in pacientes)

    ds = [Derivacion.objects.create(laboratorio="TURNER", analisis="a", importe=1, documento="d", fecha=date(2026, 12, 1)) for _ in range(2)]
    html = pagina(admin_client, "pacientes:derivaciones")
    assert html.count('name="paciente_id"') == 1 and 'name="paciente_id"' in ventana(html, "asignar-paciente")
    assert all(f'data-accion="{reverse("pacientes:asignar_derivacion", args=[d.pk])}"' in html for d in ds)
