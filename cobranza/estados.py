import calendar
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.conf import settings

COBRO = ("PAGO", "REAJUSTE", "AJUSTE")
ETIQUETAS = {"NO_COBRADA": "No cobrada", "PARCIAL": "Parcial", "COBRADA": "Cobrada"}


@dataclass(frozen=True)
class EstadoFactura:
    cobrado: Decimal
    debitado: Decimal
    saldo: Decimal
    porcentaje_cobrado: Decimal
    estado: str
    vieja: bool
    dias: int

    @property
    def etiqueta(self):
        return ETIQUETAS[self.estado]


def estado_de(factura, hoy: date) -> EstadoFactura:
    """Función pura de los movimientos y `hoy`. Con `prefetch_related("movimientos")` no consulta la base."""
    movs = list(factura.movimientos.all())
    cobrado = sum((m.importe for m in movs if m.tipo in COBRO), Decimal(0))
    debitado = sum((m.importe for m in movs if m.tipo == "DEBITO"), Decimal(0))
    saldo = factura.total - cobrado - debitado
    dias = (hoy - factura.periodo.replace(day=calendar.monthrange(factura.periodo.year, factura.periodo.month)[1])).days
    if not any(m.tipo in COBRO for m in movs):
        estado = "NO_COBRADA"
    elif saldo <= settings.BACKLAB_TOLERANCIA:
        estado = "COBRADA"
    else:
        estado = "PARCIAL"
    pendiente = saldo > settings.BACKLAB_TOLERANCIA
    return EstadoFactura(
        cobrado, debitado, saldo, cobrado / factura.total if factura.total else Decimal(0), estado,
        pendiente and dias > settings.BACKLAB_DIAS_FACTURA_VIEJA, dias)


_ARG = re.compile(r"^-?([0-9]{1,3}(\.[0-9]{3})+|[0-9]+)(,[0-9]{1,2})?$")
_PUNTO_DECIMAL = re.compile(r"^-?[0-9]+\.[0-9]{1,2}$")
MAXIMO = Decimal(10) ** 12  # DecimalField(max_digits=14, decimal_places=2)


def parsear_importe(texto: str) -> Decimal:
    """'1.234,56' -> Decimal. Rechaza lo ambiguo ('1.234', '1,234.56') y el cero."""
    t = (texto or "").strip()
    if _PUNTO_DECIMAL.match(t):
        raise ValueError(f"Importe inválido «{t}»: usá coma para los decimales (por ejemplo {t.replace('.', ',')}).")
    if not _ARG.match(t):
        raise ValueError("Importe inválido: escribilo como 1.234,56 (punto para miles, coma para decimales).")
    if "." in t and "," not in t and t.count(".") == 1:
        raise ValueError(f"Importe ambiguo «{t}»: agregá los decimales (por ejemplo {t},00) o quitá el punto.")
    v = Decimal(t.replace(".", "").replace(",", "."))
    if v == 0:
        raise ValueError("El importe no puede ser cero.")
    if abs(v) >= MAXIMO:
        raise ValueError("El importe es demasiado grande (el máximo es $ 999.999.999.999,99).")
    return v
