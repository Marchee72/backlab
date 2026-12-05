from decimal import ROUND_HALF_UP, Decimal

from django import template
from django.utils.html import format_html

register = template.Library()


@register.filter
def pesos(valor, decimales=2):
    """Decimal -> '$ 1.234,56' (negativos '-$ 1.234,56', guion ASCII: se pega como número en la planilla); None -> '—'.
    `pesos:0` redondea a pesos enteros (cifras aproximadas). No usa el locale."""
    if valor is None:
        return "—"
    d = int(decimales)
    v = Decimal(valor).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)
    texto = f"{abs(v):,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if v < 0 else ''}$ {texto}"


@register.filter
def negativo(valor):
    """Importe que resta (retenciones, deducciones) -> su opuesto, para mostrarlo con `|negativo|pesos`."""
    return None if valor is None else -Decimal(valor)


@register.filter
def porcentaje(valor):
    """Razón Decimal -> '35,2 %' con un decimal; None -> '—'."""
    if valor is None:
        return "—"
    return f"{(Decimal(valor) * 100).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP):.1f}".replace(".", ",") + " %"


def _pill(tono, texto):
    return format_html('<span class="chip cifra {}">{}</span>', tono, texto)


@register.filter
def pill_margen(valor, aproximado=False):
    """Margen en pastilla: carmesí si se pierde (el signo ya lo dice), verde si no. Sin dato, «—» suelto."""
    if valor is None:
        return "—"
    return _pill("vencida-p" if valor < 0 else "completo", ("≈ " if aproximado else "") + porcentaje(valor))


@register.filter
def pill_cobrado(valor):
    """Porcentaje cobrado en pastilla: verde solo si llegó al total."""
    return "—" if valor is None else _pill("completo" if valor >= 1 else "parcial", porcentaje(valor))

