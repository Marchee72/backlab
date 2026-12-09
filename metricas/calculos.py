"""Métricas de margen (§7.5). Todo se agrega en Python sobre `filas()`.
# ponytail: agregación en memoria; pasar a agregados SQL si se superan ~50k prestaciones por consulta.
"""
from collections import defaultdict
from dataclasses import dataclass, replace
import calendar
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Q
from django.utils import timezone

from cobranza.estados import COBRO, estado_de
from cobranza.models import Factura, Movimiento, Prestacion
from control.models import Diferencia
from core.utiles import mes as _mes
from precios.models import ObraSocial
from precios.servicios import valor_ub
from precios.turner import Costo, costos_turner, es_propio as _propio_a, tipos_propio

CERO = Decimal(0)
SIN_COSTO_PROPIO = Costo(None, "PROPIO", "", False)  # lo hace el laboratorio: todavía no se carga su costo




def periodo_de(g):
    """(desde, hasta) de `?mes=` o `?desde=&hasta=` (meses); por defecto, el último mes con facturas no históricas. None si no hay."""
    desde = hasta = _mes(g.get("mes", ""))
    if desde is None:
        desde, hasta = _mes(g.get("desde", "")), _mes(g.get("hasta", ""))
        desde, hasta = desde or hasta, hasta or desde
    if desde is None:
        ultimo = Factura.objects.filter(historica=False).order_by("-periodo").values_list("periodo", flat=True).first()
        if ultimo is None:
            return None
        desde = hasta = ultimo.replace(day=1)
    if hasta < desde:
        desde, hasta = hasta, desde
    return desde, (hasta + timedelta(days=32)).replace(day=1) - timedelta(days=1)


@dataclass
class FilaPrestacion:
    prestacion_id: int
    factura: str
    grupo_os: str
    fecha: date
    codigo: str
    descripcion: str
    facturado: Decimal
    esperado: Decimal | None
    costo: Decimal | None
    tipo_costo: str
    aproximado: bool
    ganancia: Decimal | None
    margen: Decimal | None
    factura_id: int = 0
    codigo_turner: str = ""
    orden: str = ""
    afiliado: str = ""


def _margen(ganancia, facturado):
    """ganancia / facturado; None si falta el costo o no se facturó nada."""
    if ganancia is None or not facturado:
        return None
    return ganancia / facturado


def filas(desde: date, hasta: date) -> list[FilaPrestacion]:
    """Prestaciones de facturas no históricas con `periodo` en [desde, hasta]. Costo Turner a la fecha de cada una."""
    qs = (Prestacion.objects.filter(factura__periodo__gte=desde, factura__periodo__lte=hasta, factura__historica=False)
          .select_related("factura__obra_social").order_by("factura__periodo", "factura__numero", "renglon"))
    prs = list(qs)
    tipos = tipos_propio()
    es_propio = {p.pk: _propio_a(tipos, p.codigo, p.fecha) and not p.derivada for p in prs}
    costos = costos_turner({(p.codigo, p.fecha) for p in prs if not es_propio[p.pk]})
    out = []
    for p in prs:
        c = SIN_COSTO_PROPIO if es_propio[p.pk] else costos[(p.codigo, p.fecha)]
        ganancia = None if c.importe is None else p.importe - c.importe
        out.append(FilaPrestacion(
            p.pk, p.factura.numero, p.factura.obra_social.grupo, p.fecha, p.codigo, p.descripcion, p.importe,
            p.importe_esperado, c.importe, c.tipo, c.aproximado and c.importe is not None, ganancia,
            _margen(ganancia, p.importe), p.factura_id, c.codigo_turner, p.orden, p.afiliado))
    return out


def _suma(xs):
    return sum(xs, CERO)


@dataclass
class Resumen:
    con_costo: int
    sin_costo: int
    facturado: Decimal
    facturado_con_costo: Decimal
    facturado_sin_costo: Decimal
    costo: Decimal
    ganancia: Decimal
    margen: Decimal | None
    analisis_que_pierden: int
    cobrado: Decimal
    saldo_pendiente: Decimal
    diferencias_pendientes: int
    aproximado: bool
    propios: int = 0
    facturado_propios: Decimal = CERO


def _es_propio(f) -> bool:
    return f.tipo_costo == "PROPIO"


def resumen(fs) -> Resumen:
    con = [f for f in fs if f.ganancia is not None]
    sin = [f for f in fs if f.ganancia is None and not _es_propio(f)]
    propios = [f for f in fs if _es_propio(f)]
    fact_con = _suma(f.facturado for f in con)
    ganancia = _suma(f.ganancia for f in con)
    ids = {f.factura_id for f in fs}
    hoy = timezone.localdate()
    estados = [estado_de(f, hoy) for f in Factura.objects.filter(pk__in=ids).prefetch_related("movimientos")]
    return Resumen(
        len(con), len(sin), _suma(f.facturado for f in fs), fact_con, _suma(f.facturado for f in sin),
        _suma(f.costo for f in con), ganancia, _margen(ganancia, fact_con), len(perdidas(fs)[0]),
        _suma(e.cobrado for e in estados), _suma(e.saldo for e in estados if e.saldo > 0),
        Diferencia.objects.filter(factura_id__in=ids, estado="PENDIENTE").count(),
        any(f.aproximado for f in con), len(propios), _suma(f.facturado for f in propios))


def cobrado_posterior(facturas_ids: set[int], hasta: date) -> list[tuple[date | None, Decimal]]:
    """Cobros de esas facturas con fecha posterior a `hasta`, por fecha del recibo (None: ajuste manual sin recibo).
    Ordenados por fecha, los manuales al final."""
    por_recibo = defaultdict(Decimal)
    for fecha, importe in Movimiento.objects.filter(
            factura_id__in=facturas_ids, tipo__in=COBRO, fecha__gt=hasta).values_list("recibo__fecha", "importe"):
        por_recibo[fecha] += importe
    return sorted(por_recibo.items(), key=lambda x: (x[0] is None, x[0] or date.min))


@dataclass
class FilaAnalisis:
    codigo: str
    descripcion: str
    codigo_turner: str
    tipo_costo: str
    costo_unitario: Decimal | None
    cantidad: int
    facturado_total: Decimal
    facturado_promedio: Decimal
    costo_total: Decimal | None
    ganancia_total: Decimal | None
    ganancia_promedio: Decimal | None
    margen: Decimal | None
    perdidas: int
    resultado: str  # GANA | PIERDE | SIN COSTO
    aproximado: bool


def por_analisis(fs) -> list[FilaAnalisis]:
    grupos = defaultdict(list)
    for f in fs:
        grupos[f.codigo].append(f)
    out = []
    for codigo, g in grupos.items():
        con = [f for f in g if f.ganancia is not None]
        fact_con = _suma(f.facturado for f in con)
        ganancia = _suma(f.ganancia for f in con) if con else None
        costo = _suma(f.costo for f in con) if con else None
        total = _suma(f.facturado for f in g)
        out.append(FilaAnalisis(
            codigo, g[0].descripcion, con[0].codigo_turner if con else "", (con or g)[0].tipo_costo,
            costo / len(con) if con else None, len(g), total, total / len(g), costo, ganancia,
            ganancia / len(con) if con else None, _margen(ganancia, fact_con),
            sum(1 for f in con if f.ganancia < 0),
            ("PROPIO" if all(_es_propio(f) for f in g) else "SIN COSTO") if not con else "PIERDE" if ganancia < 0 else "GANA", any(f.aproximado for f in con)))
    return sorted(out, key=lambda a: a.codigo)


@dataclass
class FilaOS:
    grupo: str
    facturas: str
    prestaciones: int
    con_costo: int
    total_facturado: Decimal
    facturado_con_costo: Decimal
    costo: Decimal
    ganancia: Decimal
    margen: Decimal | None
    con_perdida: int
    perdida: Decimal
    facturado_sin_costo: Decimal
    control: Decimal  # suma de |suma de renglones − total| por factura: los errores no se compensan
    aproximado: bool
    facturas_con_diferencia: str = ""  # números de las facturas cuyo control no da cero
    valor_ub: Decimal | None = None  # solo en `ranking_obras_sociales`
    facturado_propios: Decimal = CERO
    ordenes: int = 0
    pacientes: int = 0

    @property
    def por_orden(self) -> Decimal | None:
        return (self.total_facturado / self.ordenes).quantize(Decimal("0.01"), ROUND_HALF_UP) if self.ordenes else None


def por_obra_social(fs, periodo: tuple[date, date]) -> list[FilaOS]:
    """`periodo` = (desde, hasta), obligatorio: suma las facturas del período sin renglones (su diferencia es su total)."""
    grupos = defaultdict(list)
    for f in fs:
        grupos[f.grupo_os].append(f)
    cond = Q(pk__in={f.factura_id for f in fs}) | Q(periodo__gte=periodo[0], periodo__lte=periodo[1], historica=False)
    facturas = list(Factura.objects.filter(cond).select_related("obra_social"))
    por_grupo = defaultdict(list)
    for fac in facturas:
        por_grupo[fac.obra_social.grupo].append(fac)
        grupos.setdefault(fac.obra_social.grupo, [])
    renglones = defaultdict(Decimal)
    for f in fs:
        renglones[f.factura_id] += f.facturado
    out = []
    for grupo, g in sorted(grupos.items()):
        con = [f for f in g if f.ganancia is not None]
        fact_con = _suma(f.facturado for f in con)
        ganancia = _suma(f.ganancia for f in con)
        total = _suma(f.facturado for f in g)
        difs = {fac.numero: renglones[fac.pk] - fac.total for fac in por_grupo[grupo]}
        out.append(FilaOS(
            grupo, ", ".join(sorted(fac.numero for fac in por_grupo[grupo])), len(g), len(con), total, fact_con,
            _suma(f.costo for f in con), ganancia, _margen(ganancia, fact_con),
            sum(1 for f in con if f.ganancia < 0), _suma(f.ganancia for f in con if f.ganancia < 0),
            total - fact_con - _suma(f.facturado for f in g if _es_propio(f)), _suma(abs(d) for d in difs.values()),
            any(f.aproximado for f in con), ", ".join(n for n, d in sorted(difs.items()) if d != 0),
            facturado_propios=_suma(f.facturado for f in g if _es_propio(f)),
            ordenes=len({f.orden for f in g}), pacientes=len({f.afiliado for f in g})))
    return out


def matriz(fs):
    """(obras sociales, [(código, descripción, [ganancia por obra social | None], total | None)])."""
    grupos = sorted({f.grupo_os for f in fs})
    celdas = defaultdict(list)
    desc = {}
    for f in fs:
        desc.setdefault(f.codigo, f.descripcion)
        if f.ganancia is not None:
            celdas[(f.codigo, f.grupo_os)].append(f.ganancia)
    filas_ = []
    for codigo in sorted(desc):
        vals = [_suma(celdas[(codigo, g)]) if celdas[(codigo, g)] else None for g in grupos]
        con = [v for v in vals if v is not None]
        filas_.append((codigo, desc[codigo], vals, _suma(con) if con else None))
    return grupos, filas_


def perdidas(fs):
    """(análisis con resultado total negativo, de mayor a menor pérdida; prestaciones individuales con pérdida)."""
    analisis = sorted((a for a in por_analisis(fs) if a.resultado == "PIERDE"), key=lambda a: a.ganancia_total)
    return analisis, sorted((f for f in fs if f.ganancia is not None and f.ganancia < 0), key=lambda f: f.ganancia)


def celdas_aproximadas(fs) -> set:
    """{(código, obra social)} cuya ganancia usa algún costo aproximado."""
    return {(f.codigo, f.grupo_os) for f in fs if f.ganancia is not None and f.aproximado}


@dataclass
class FilaMes:
    mes: date
    facturado: Decimal
    cobrado: Decimal
    costo: Decimal
    ganancia: Decimal
    margen: Decimal | None
    aproximado: bool


def _meses(desde: date, hasta: date):
    m = desde.replace(day=1)
    while m <= hasta:
        yield m
        m = (m + timedelta(days=32)).replace(day=1)


def evolucion_mensual(desde: date, hasta: date, grupo: str | None = None) -> list[FilaMes]:
    """Un renglón por mes de [desde, hasta] (con ceros si no hay facturas), agrupando por `periodo` de la factura.
    Cobrado = PAGO + REAJUSTE + AJUSTE de esas facturas, sin importar la fecha del movimiento."""
    fs = [f for f in filas(desde, hasta) if grupo is None or f.grupo_os == grupo]
    facs = {fac.pk: fac for fac in Factura.objects.filter(pk__in={f.factura_id for f in fs}).prefetch_related("movimientos")}
    cobrado, por_mes = defaultdict(Decimal), defaultdict(list)
    for fac in facs.values():
        cobrado[fac.periodo.replace(day=1)] += _suma(m.importe for m in fac.movimientos.all() if m.tipo in COBRO)
    for f in fs:
        por_mes[facs[f.factura_id].periodo.replace(day=1)].append(f)
    out = []
    for m in _meses(desde, hasta):
        g = por_mes[m]
        con = [f for f in g if f.ganancia is not None]
        fact_con = _suma(f.facturado for f in con)
        ganancia = _suma(f.ganancia for f in con)
        out.append(FilaMes(m, _suma(f.facturado for f in g), cobrado[m], _suma(f.costo for f in con), ganancia,
                           _margen(ganancia, fact_con), any(f.aproximado for f in con)))
    return out


@dataclass
class FilaPagoOS:
    grupo: str
    facturas: int
    con_pago: int
    pct_promedio: Decimal | None  # primer PAGO / total de la factura
    pct_minimo: Decimal | None
    pct_maximo: Decimal | None
    dias_promedio: Decimal | None  # último día del período -> primer PAGO
    debitos: Decimal
    reajustes: Decimal
    saldo_pendiente: Decimal


def comportamiento_pago(desde: date, hasta: date) -> list[FilaPagoOS]:
    """Por grupo de obra social, facturas con `periodo` en [desde, hasta], históricas incluidas."""
    hoy = timezone.localdate()
    por_grupo = defaultdict(list)
    for fac in (Factura.objects.filter(periodo__gte=desde, periodo__lte=hasta).select_related("obra_social")
                .prefetch_related("movimientos")):
        por_grupo[fac.obra_social.grupo].append(fac)
    out = []
    for grupo, facs in sorted(por_grupo.items()):
        pcts, dias, debitos, reajustes, saldo = [], [], CERO, CERO, CERO
        for fac in facs:
            movs = list(fac.movimientos.all())
            pagos = sorted((m for m in movs if m.tipo == "PAGO"), key=lambda m: (m.fecha, m.pk))
            if pagos and fac.total:
                pcts.append(pagos[0].importe / fac.total)
            if pagos:
                dias.append((pagos[0].fecha - fac.periodo.replace(day=calendar.monthrange(fac.periodo.year, fac.periodo.month)[1])).days)
            debitos += _suma(m.importe for m in movs if m.tipo == "DEBITO")
            reajustes += _suma(m.importe for m in movs if m.tipo == "REAJUSTE")
            saldo += max(estado_de(fac, hoy).saldo, CERO)
        out.append(FilaPagoOS(
            grupo, len(facs), len(dias), sum(pcts, CERO) / len(pcts) if pcts else None, min(pcts, default=None),
            max(pcts, default=None), Decimal(sum(dias)) / len(dias) if dias else None, debitos, reajustes, saldo))
    return out


def ranking_obras_sociales(fs, periodo: tuple[date, date]):
    """(por ganancia desc, por margen desc con None al final), con el valor U.B. vigente hoy de cada grupo."""
    hoy = timezone.localdate()
    ub = {}
    for os_ in ObraSocial.objects.order_by("codigo"):  # ponytail: grupos con varias obras sociales muestran la primera con valor
        v = valor_ub(os_, hoy)
        if v is not None:
            ub.setdefault(os_.grupo, v)
    filas_os = [replace(o, valor_ub=ub.get(o.grupo)) for o in por_obra_social(fs, periodo)]
    return (sorted(filas_os, key=lambda o: -o.ganancia),
            sorted(filas_os, key=lambda o: (o.margen is None, -(o.margen or 0))))


def analisis_mas_pedidos(fs, criterio: str = "cantidad") -> list[FilaAnalisis]:
    """Empates por código ascendente. `ganancia` deja al final los análisis sin costo."""
    if criterio == "cantidad":
        return sorted(por_analisis(fs), key=lambda a: (-a.cantidad, a.codigo))
    if criterio == "ganancia":
        return sorted(por_analisis(fs), key=lambda a: (a.ganancia_total is None, -(a.ganancia_total or 0), a.codigo))
    raise ValueError(f"criterio desconocido: {criterio}")
