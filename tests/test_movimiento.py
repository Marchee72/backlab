"""El movimiento acompaña: transiciones entre pantallas y gráficos que se dibujan, siempre apagables."""
import re
from pathlib import Path

ESTATICOS = Path(__file__).resolve().parent.parent / "core" / "static" / "core"
CSS = (ESTATICOS / "backlab.css").read_text(encoding="utf-8")


def sin_bloques_de_movimiento(css):
    """El CSS que queda al quitar los @media (prefers-reduced-motion: no-preference)."""
    marca = "@media (prefers-reduced-motion: no-preference)"
    while (i := css.find(marca)) >= 0:
        nivel, j = 0, css.index("{", i)
        while True:
            nivel += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
            if not nivel:
                break
        css = css[:i] + css[j:]
    return css


def test_las_pantallas_transicionan_y_el_menu_se_desliza():
    assert "@view-transition" in CSS
    for nombre in ("membrete", "menu-actual", "submenu-actual"):
        assert re.search(rf"view-transition-name:\s*{nombre}\b", CSS), nombre


def test_todo_el_movimiento_respeta_a_quien_pide_menos():
    quieto = sin_bloques_de_movimiento(CSS)
    assert not re.findall(r"@view-transition|view-transition-name|@keyframes|@starting-style|\banimation[\w-]*:|\btransition[\w-]*:", quieto)
    assert "prefers-reduced-motion" in (ESTATICOS / "graficos.js").read_text(encoding="utf-8")
