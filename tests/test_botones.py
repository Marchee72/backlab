"""Lo que hace algo se ve como botón; el texto subrayado queda para los datos (un número de factura, un nombre)."""
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PLANTILLAS = [p for p in RAIZ.glob("*/templates/**/*.html") if "admin" not in p.parts]
ACCION = re.compile(r"\s*(Volver|Cancelar|Exportar|Subir|Ver las|Ver mes|Cargarlo|Cargar documento)")


def test_las_acciones_no_se_ven_como_enlaces():
    sueltas = []
    for p in PLANTILLAS:
        for atributos, texto in re.findall(r"<a\b((?:\{%.*?%\}|\{\{.*?\}\}|[^>])*)>(.*?)</a>", p.read_text(encoding="utf-8"), re.S):
            if ACCION.match(texto) and not re.search(r'class="[^"]*\b(boton|accion)\b', atributos):
                sueltas.append(f"{p.name}: {texto.strip()}")
    assert not sueltas, sueltas


def test_ningun_boton_disfrazado_de_enlace():
    assert not [p.name for p in PLANTILLAS if re.search(r'class="[^"]*\benlace\b', p.read_text(encoding="utf-8"))]
