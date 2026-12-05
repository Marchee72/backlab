"""Datos de la pantalla de Inicio: la plata (total, año en curso mes por mes, años anteriores), los accesos de carga
y los rankings de análisis (que se piden aparte)."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from urllib.parse import urlencode

from django.conf import settings
from django.db.models import Max, Min
from django.urls import reverse
from django.utils.dates import MONTHS

from cobranza.estados import COBRO, estado_de
from cobranza.models import Factura, Recibo
from control.models import Diferencia
from metricas.calculos import analisis_mas_pedidos, filas, periodo_de
from pacientes.models import Derivacion

ABIERTAS = ("PENDIENTE", "RECLAMADA")
CERO = Decimal(0)


@dataclass
class Fila:
    nombre: str
    facturado: Decimal
    cobrado: Decimal
    falta: Decimal  # saldos pendientes: la misma cuenta que la lista de facturas
    debitado: Decimal
    atrasado: bool  # en un mes o año anterior: alguna factura impaga pasó BACKLAB_DIAS_FACTURA_VIEJA
    url: str = ""
    largo: int = 0  # barra, en % de la mayor

    @property
    def porcentaje(self) -> int:
        """Hacia abajo: mientras falte algo nunca dice 100."""
        if not self.facturado:
            return 0
        p = int(100 * self.cobrado // self.facturado)
        return min(p, 99) if self.falta else p

    @property
    def relleno(self) -> int:
        return max(0, min(self.porcentaje, 100))

    @property
    def tono(self) -> str:
        if self.atrasado:
            return "vencida-p"
        return "completo" if self.porcentaje >= 100 else "parcial"


def estados_facturas(hoy):
    """[(factura, estado)] de todas las facturas, con una sola consulta de movimientos. Incluye las históricas."""
    qs = Factura.objects.select_related("obra_social").prefetch_related("movimientos")
    return [(f, estado_de(f, hoy)) for f in qs]


def _fila(nombre, pares, suma=False, **kw) -> Fila:
    """En una suma de varios períodos, una parte vieja no la marca entera como atrasada."""
    return Fila(
        nombre, sum((f.total for f, _ in pares), CERO), sum((e.cobrado for _, e in pares), CERO),
        sum((e.saldo for _, e in pares if e.saldo > settings.BACKLAB_TOLERANCIA), CERO),
        sum((e.debitado for _, e in pares), CERO), not suma and any(e.vieja for _, e in pares), **kw)


def _url_facturas(desde: str, hasta: str) -> str:
    return reverse("cobranza:facturas") + "?" + urlencode({"desde": desde, "hasta": hasta})


def plata_por_periodo(estados, hoy: date) -> dict | None:
    """Todo por el período de la factura: el año de `hoy` mes por mes y cada año anterior en una línea.
    Suma las históricas importadas del Excel (las métricas las siguen excluyendo)."""
    if not estados:
        return None
    por_mes, por_anio = defaultdict(list), defaultdict(list)
    for f, e in estados:
        if f.periodo.year < hoy.year:
            por_anio[f.periodo.year].append((f, e))
        else:
            por_mes[(f.periodo.year, f.periodo.month)].append((f, e))
    meses = [_fila(f"{MONTHS[m].capitalize()} {a}", por_mes[a, m], url=_url_facturas(f"{a}-{m:02}", f"{a}-{m:02}"))
             for a, m in sorted(por_mes, reverse=True)]
    anios = [_fila(str(a), por_anio[a], url=_url_facturas(f"{a}-01", f"{a}-12")) for a in sorted(por_anio, reverse=True)]
    # los años se dibujan por su promedio mensual (meses con facturas), en la misma escala que los meses
    promedios = [x.facturado / len({f.periodo.month for f, _ in por_anio[int(x.nombre)]}) for x in anios]
    tope = max([m.facturado for m in meses] + promedios, default=CERO)
    for fila, valor in zip(meses + anios, [m.facturado for m in meses] + promedios):
        fila.largo = int(100 * valor / tope) if tope > 0 else 0
    ultimo = max((f.periodo for f, _ in estados if not f.historica), default=None)  # el mismo mes que abre Métricas
    ultimo_mes = ultimo and _fila(
        f"{MONTHS[ultimo.month].capitalize()} {ultimo.year}",
        [p for p in estados if (p[0].periodo.year, p[0].periodo.month) == (ultimo.year, ultimo.month)], suma=True)
    cobros = [m.fecha for f, _ in estados for m in f.movimientos.all() if m.tipo in COBRO]
    return {
        "total": _fila("Total", estados, suma=True), "ultimo_mes": ultimo_mes, "meses": meses, "anios": anios, "anio_actual": hoy.year,
        "anio": _fila(f"Total {hoy.year}", [p for g in por_mes.values() for p in g], suma=True),
        "ultimo_cobro": max(cobros, default=None)}


def cargas_recientes() -> dict:
    """Lo último que se cargó de cada tipo, para que el acceso muestre qué está faltando."""
    return {
        "factura": Factura.objects.filter(historica=False).order_by("-periodo", "-fecha_recepcion").first(),
        "recibo": Recibo.objects.order_by("-fecha").first(),
        "derivacion": Derivacion.objects.order_by("-fecha").first()}


def grupos_de_diferencias() -> int:
    """Grupos (tipo, factura, código) abiertos, como los junta la bandeja."""
    return (Diferencia.objects.filter(estado__in=ABIERTAS)
            .values("tipo", "factura_id", "prestacion__codigo").order_by().distinct().count())


@dataclass
class Puesto:
    codigo: str
    descripcion: str
    valor: Decimal | int
    largo: int  # barra, en % del mayor valor absoluto de su lista
    aproximado: bool
    negativo: bool
    ganancia: Decimal | None = None  # en las de rentabilidad, junto al margen


def _puestos(analisis, valor, con_costo=True) -> list[Puesto]:
    valores = [valor(a) for a in analisis]
    tope = max(map(abs, valores), default=0)
    return [Puesto(a.codigo, a.descripcion, v, int(100 * abs(v) // tope) if tope else 0, con_costo and a.aproximado,
                   v < 0, a.ganancia_total if con_costo else None)
            for a, v in zip(analisis, valores)]


def rankings_inicio() -> dict | None:
    """Top 5 de análisis en toda la historia cargada por .TXT (las históricas del Excel no tienen renglones),
    con las mismas cuentas que Métricas. None si no hay ningún renglón."""
    extremos = Factura.objects.filter(historica=False).aggregate(a=Min("periodo"), b=Max("periodo"))
    if extremos["a"] is None:
        return None
    meses = {"desde": f"{extremos['a']:%Y-%m}", "hasta": f"{extremos['b']:%Y-%m}"}
    desde, hasta = periodo_de(meses)
    fs = filas(desde, hasta)  # ponytail: toda la historia en memoria en cada pedido; cachear si se nota lento
    if not fs:
        return None
    pedidos = analisis_mas_pedidos(fs)
    # rentabilidad = margen (ganancia / facturado con costo); empates por código, como en Métricas
    con_margen = sorted((a for a in pedidos if a.margen is not None), key=lambda a: a.codigo)
    margen = lambda a: a.margen
    return {
        "desde": desde,
        "pedidos": _puestos(pedidos[:5], lambda a: a.cantidad, con_costo=False),
        "rentables": _puestos(sorted(con_margen, key=margen, reverse=True)[:5], margen),
        "menos": _puestos(sorted(con_margen, key=margen)[:5], margen),
        "url_pedidos": reverse("metricas:rankings") + "?" + urlencode(meses),
        "url_analisis": reverse("metricas:analisis") + "?" + urlencode(meses)}
