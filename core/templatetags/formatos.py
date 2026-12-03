from decimal import ROUND_HALF_UP, Decimal

from django import template

register = template.Library()


@register.filter
def pesos(valor):
    """Decimal -> '$ 1.234,56' (negativos '-$ 1.234,56'); None -> '—'. No usa el locale."""
    if valor is None:
        return "—"
    v = Decimal(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    texto = f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if v < 0 else ''}$ {texto}"


@register.filter
def porcentaje(valor):
    """Razón Decimal -> '35,2 %' con un decimal; None -> '—'."""
    if valor is None:
        return "—"
    return f"{(Decimal(valor) * 100).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP):.1f}".replace(".", ",") + " %"
