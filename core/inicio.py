"""Datos de la pantalla de Inicio: indicaciones del día, cifras del mes, gráficos y últimos cambios."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.urls import reverse
from django.utils.dates import MONTHS, MONTHS_3

from cobranza.estados import estado_de
from cobranza.models import Factura, Recibo
from control.models import Diferencia
from core.templatetags.formatos import pesos, porcentaje
from metricas.calculos import comportamiento_pago, evolucion_mensual, filas, por_obra_social, resumen
from precios.models import ExcepcionUB, ObraSocial, RelacionTurner, ValorUB

ABIERTAS = ("PENDIENTE", "RECLAMADA")
EDADES = (("0–30 días", 0, 30), ("31–60 días", 31, 60), ("61–120 días", 61, 120), ("más de 120 días", 121, None))


@dataclass
class Indicacion:
    titulo: str
    detalle: str
    monto: Decimal | None
    url: str
    accion: str
    urgente: bool
    limite: date | None = None  # fecha límite de reclamo más próxima del grupo
    de_diferencias: bool = False  # sale de un grupo de diferencias (y no de una factura vieja o un mes sin subir)


@dataclass
class Cambio:
    quien: str
    cuando: datetime
    que: str
    antes: str
    despues: str
    url_historial: str


def _ub(x: Decimal) -> str:
    """5.0000 -> '5'; 11.25 -> '11,25'."""
    return f"{x.quantize(Decimal('0.01'), ROUND_HALF_UP):f}".rstrip("0").rstrip(".").replace(".", ",")


def _rango(valores) -> str:
    vs = sorted(set(valores))
    return _ub(vs[0]) if len(vs) == 1 else f"{_ub(vs[0])}–{_ub(vs[-1])}"


def _plural(n, uno, varios):
    return f"{n} {uno if n == 1 else varios}"


def _bandeja(**filtros):
    return reverse("control:diferencias") + "?" + urlencode(filtros)


def _de_diferencias(g, hoy) -> Indicacion:
    """Una indicación por grupo (tipo, factura, código). Nunca usa la descripción: puede traer datos del paciente."""
    d = g[0]
    tipo, fac, p = d.tipo, d.factura, d.prestacion
    os_ = fac.obra_social.grupo if fac else ""
    analisis = (p.descripcion.strip().lower() or f"el código {p.codigo}") if p else ""
    limites = [x.fecha_limite_reclamo for x in g if x.fecha_limite_reclamo]
    limite = min(limites, default=None)
    montos = [x.monto for x in g if x.monto is not None]
    monto = sum(montos, Decimal(0)) if montos else None
    url_fac = reverse("cobranza:factura", args=[fac.pk]) if fac else ""
    renglones = _plural(len(g), "renglón", "renglones")
    con_renglon = fac is not None and p is not None  # la prestación es SET_NULL: puede faltar
    if tipo == "DUPLICADO" and con_renglon:
        titulo, accion = f"Reclamar {p.descripcion.strip() or p.codigo} cobrado dos veces", "Ver renglones"
        cuando = f"{p.fecha:%d/%m} · afiliado {p.afiliado}" if len(g) == 1 else _plural(len(g), "caso", "casos")
        detalle, url = f"{os_} · factura {fac.numero} · {cuando}", url_fac
    elif tipo == "PRECIO" and con_renglon:
        ps = [x.prestacion for x in g if x.prestacion and x.prestacion.ub_esperada and x.prestacion.importe_esperado]
        titulo = f"Revisar {analisis} de {os_}"
        if ps:
            facturada = _rango(x.importe * x.ub_esperada / x.importe_esperado for x in ps)
            titulo += f" a {facturada} U.B. (NBU dice {_rango(x.ub_esperada for x in ps)})"
        detalle, url, accion = f"{os_} · factura {fac.numero} · {renglones} · código {p.codigo}", url_fac, "Abrir asistente"
    elif tipo == "SIN_PRECIO" and con_renglon:
        titulo = f"Cargar el precio de {analisis} para {os_}"
        detalle = f"{os_} · factura {fac.numero} · {renglones} sin precio · código {p.codigo}"
        url, accion = _bandeja(tipo=tipo, obra=os_), "Ver diferencias"
    elif fac and tipo in ("TOTAL_FACTURA", "PORCENTAJE_RECIBO"):
        que = "el total" if tipo == "TOTAL_FACTURA" else "el porcentaje cobrado"
        titulo, detalle = f"Revisar {que} de la factura {fac.numero} de {os_}", f"{os_} · factura {fac.numero}"
        url, accion = url_fac, "Ver factura"
    else:  # recibos, pacientes, derivaciones y renglones que ya no están
        titulo = f"Revisar {_plural(len(g), 'diferencia', 'diferencias')} de tipo {tipo.lower().replace('_', ' ')}"
        detalle = f"Recibo del {d.recibo.fecha:%d/%m/%Y}" if d.recibo else "En la bandeja de diferencias"
        url, accion = _bandeja(tipo=tipo), "Ver diferencias"
    urgente = limite is not None and (limite - hoy).days <= settings.BACKLAB_DIAS_AVISO_RECLAMO
    return Indicacion(titulo, detalle, monto, url, accion, urgente, limite, de_diferencias=True)


def estados_facturas(hoy):
    """[(factura, estado)] de todas las facturas, con una sola consulta de movimientos. Incluye las históricas: una
    importada sin cobrar es deuda y alerta igual (las métricas las siguen excluyendo)."""
    qs = Factura.objects.select_related("obra_social").prefetch_related("movimientos")
    return [(f, estado_de(f, hoy)) for f in qs]


def _mes_anterior(hoy: date) -> date:
    return (hoy.replace(day=1) - timedelta(days=1)).replace(day=1)


def indicaciones(hoy: date, estados=None) -> list[Indicacion]:
    """Diferencias abiertas agrupadas (por fecha límite; DUPLICADO primero; mayor |monto| primero), facturas viejas
    (más días primero) y, al final, el pedido de subir las facturas del mes anterior si no hay ninguna."""
    grupos = defaultdict(list)
    difs = (Diferencia.objects.filter(estado__in=ABIERTAS)
            .select_related("factura__obra_social", "prestacion", "recibo").order_by("pk"))
    for d in difs:
        grupos[(d.tipo, d.factura_id, d.prestacion.codigo if d.prestacion else "")].append(d)
    lejos = date.max
    orden = sorted(grupos.values(), key=lambda g: (
        min((d.fecha_limite_reclamo for d in g if d.fecha_limite_reclamo), default=lejos),
        g[0].tipo != "DUPLICADO", -abs(sum((d.monto for d in g if d.monto is not None), Decimal(0)))))
    out = [_de_diferencias(g, hoy) for g in orden]

    viejas = sorted(((f, e) for f, e in (estados if estados is not None else estados_facturas(hoy)) if e.vieja),
                    key=lambda fe: -fe[1].dias)
    out += [Indicacion(
        f"Seguir factura {f.numero} de {f.obra_social.grupo}: {e.dias} días sin cobrar",
        f"{f.obra_social.grupo} · período {f.periodo:%m/%Y} · cobrado {porcentaje(e.porcentaje_cobrado)}",
        e.saldo, reverse("cobranza:factura", args=[f.pk]), "Ver factura", False) for f, e in viejas]

    mes = _mes_anterior(hoy)
    if not Factura.objects.filter(periodo__gte=mes, periodo__lt=hoy.replace(day=1)).exists():
        out.append(Indicacion(f"Subí las facturas de {MONTHS[mes.month]}", "Todavía no hay ninguna del período",
                              None, reverse("cobranza:subir"), "Subir archivos", False))
    return out


# ---------------------------------------------------------------- últimos cambios

def _txt(campo, v):
    if v is None or v == "":
        return "—"
    if campo in ("valor", "precio_fijo", "costo_estimado"):
        return pesos(v)
    if campo == "componentes":  # «C, HDL, LDL» corta entre códigos, nunca adentro de uno
        return ", ".join(c.strip() for c in v.split(",") if c.strip())
    return _ub(v) if isinstance(v, Decimal) else str(v)


def _obra_social(h) -> str:
    """El FK del historial no tiene restricción: la obra social puede haberse borrado después."""
    try:
        return h.obra_social.grupo or h.obra_social.nombre
    except ObjectDoesNotExist:
        return f"obra social {h.obra_social_id} (borrada)"


def _que(h):
    """(qué cambió, campos que lo describen en orden de preferencia)."""
    tipo = h.instance_type
    if tipo is ValorUB:
        return f"U.B. {_obra_social(h)} desde {h.desde:%d/%m/%Y}", ("valor",)
    if tipo is ExcepcionUB:
        return f"Excepción {h.codigo_nbu} de {_obra_social(h)}", ("ub", "precio_fijo")
    if tipo is ObraSocial:
        return f"Obra social {h.nombre}", ("nombre",)
    return f"Relación Turner {h.codigo_factura}", ("codigo_turner", "costo_estimado", "componentes")


def _cambio(h) -> Cambio:
    que, campos = _que(h)
    principal = next((c for c in campos if getattr(h, c) not in (None, "")), campos[0])
    if h.history_type == "+":
        antes, despues = "—", _txt(principal, getattr(h, principal))
    elif h.history_type == "-":
        antes, despues = _txt(principal, getattr(h, principal)), "borrado"
    else:
        # no `prev_record`: compara history_date y dos guardados seguidos pueden compartir la marca de tiempo
        prev = h.instance_type.history.filter(id=h.id, history_id__lt=h.history_id).order_by("-history_id").first()
        cambios = h.diff_against(prev).changes if prev else []
        c = next((c for c in cambios if c.field == principal), cambios[0] if cambios else None)
        if c is None:
            antes = despues = _txt(principal, getattr(h, principal))
        else:
            antes, despues = _txt(c.field, c.old), _txt(c.field, c.new)
            if c.field != principal:
                que += f" ({h.instance_type._meta.get_field(c.field).verbose_name})"
    url = reverse(f"admin:precios_{h.instance_type._meta.model_name}_history", args=[h.id])
    quien = h.history_user.get_username() if h.history_user else "sistema"
    return Cambio(quien, h.history_date, que, antes, despues, url)


def cambios_recientes(n: int = 3) -> list[Cambio]:
    """Los n últimos cambios de la configuración de precios (U.B., excepciones, obras sociales, relaciones Turner)."""
    hs = []
    for modelo in (ValorUB, ExcepcionUB, ObraSocial, RelacionTurner):
        hs += modelo.history.select_related("history_user").order_by("-history_date", "-history_id")[:n]
    hs.sort(key=lambda h: (h.history_date, h.history_id), reverse=True)
    return [_cambio(h) for h in hs[:n]]


# ---------------------------------------------------------------- cifras y gráficos del mes

def _f(x):
    return None if x is None else float(x)


def _url_facturas(**q):
    return reverse("cobranza:facturas") + "?" + urlencode(q)


def _como_paga(p) -> str:
    if not p.con_pago:
        return "todavía no pagó ninguna factura"
    pct = porcentaje(p.pct_minimo) if p.pct_minimo == p.pct_maximo else \
        f"{porcentaje(p.pct_minimo).removesuffix(' %')}–{porcentaje(p.pct_maximo)}"
    texto = f"paga {pct} a los {p.dias_promedio:.0f} días"
    if p.reajustes:
        texto += ", reajusta después"
    if p.debitos:
        texto += f", debitó {pesos(p.debitos)}"
    return texto


def _edad(dias):
    return next(i for i, (_, a, b) in enumerate(EDADES) if b is None or dias <= b)


def tablero(desde: date, hasta: date, hoy: date, estados) -> dict:
    """Columna derecha y bajo el pliegue para el período [desde, hasta] (un mes)."""
    fs = filas(desde, hasta)
    r = resumen(fs)
    del_mes = [(f, e) for f, e in estados if desde <= f.periodo <= hasta and not f.historica]  # cifras del mes: métrica
    hace12 = (desde - timedelta(days=334)).replace(day=1)
    primero = Factura.objects.filter(historica=False).order_by("periodo").values_list("periodo", flat=True).first()
    meses = evolucion_mensual(min(max(hace12, primero.replace(day=1)) if primero else hace12, desde), hasta)
    previo = meses[-2] if len(meses) > 1 else None
    periodo = f"desde={desde:%Y-%m}&hasta={hasta:%Y-%m}"

    evolucion = {
        "etiquetas": [f"{MONTHS_3[m.mes.month]} {m.mes:%y}" for m in meses],
        "urls": [reverse("metricas:resumen") + f"?mes={m.mes:%Y-%m}" for m in meses], "marcar": len(meses) - 1,
        "series": [{"nombre": "Facturado", "valores": [_f(m.facturado) for m in meses], "color": "noche"},
                   {"nombre": "Cobrado", "valores": [_f(m.cobrado) for m in meses], "color": "cobrado"}]}

    recibo = (Recibo.objects.filter(movimientos__factura__periodo__gte=desde, movimientos__factura__periodo__lte=hasta)
              .order_by("-fecha").first())
    cobro = None
    if recibo:
        movs = list(recibo.movimientos.select_related("factura__obra_social").order_by("id"))
        url_recibo = _url_facturas(desde=f"{desde:%Y-%m}", hasta=f"{hasta:%Y-%m}")
        cobro = {"recibo": recibo, "movimientos": movs, "deducciones": [d for d in recibo.deducciones.all() if d.importe],
                 "grafico": {"total": _f(recibo.subtotal), "partes": [
                     {"nombre": "Retenciones", "valor": _f(recibo.total_retenciones), "color": "tinta-suave", "url": url_recibo},
                     {"nombre": "Neto", "valor": _f(recibo.neto), "color": "cobrado", "url": url_recibo}]}}

    deuda = sorted(((f, e) for f, e in estados if e.saldo > settings.BACKLAB_TOLERANCIA), key=lambda fe: -fe[1].saldo)
    por_edad = [Decimal(0)] * len(EDADES)
    for _, e in deuda:
        por_edad[_edad(e.dias)] += e.saldo
    total_deuda = sum(por_edad, Decimal(0))
    edades = []
    for (n, a, b), m in zip(EDADES, por_edad):
        d, h = meses_de_edad(hoy, a, b)
        filtro = {k: f"{v:%Y-%m}" for k, v in (("desde", d), ("hasta", h)) if v}
        edades.append({"nombre": n, "monto": m, "parte": m / total_deuda if total_deuda else None,
                       "url": _url_facturas(**filtro)})
    # rampa ordinal de --noche sobre --papel (dataviz --ordinal); cada paso deja su rótulo en AA con tinta o papel
    pesos_edad = (.4, .65, .82, 1)
    grafico_deuda = {"total": _f(total_deuda), "partes": [
        {"nombre": x["nombre"], "valor": _f(x["monto"]), "color": "noche", "mezcla": w, "url": x["url"]}
        for x, w in zip(edades, pesos_edad)]}

    oss = sorted(por_obra_social(fs, (desde, hasta)), key=lambda o: -o.total_facturado)
    grafico_os = {
        "etiquetas": [o.grupo for o in oss], "valores": [_f(o.total_facturado) for o in oss], "color": "noche",
        "rotulos": [("≈ " if o.aproximado else "") + "margen " + porcentaje(o.margen) for o in oss],
        "urls": [_url_facturas(grupo=o.grupo, desde=f"{desde:%Y-%m}", hasta=f"{hasta:%Y-%m}") for o in oss]}

    return {
        "mes": desde, "r": r, "facturas_mes": len(del_mes), "prestaciones_mes": len(fs),
        "sin_pago_mes": sum(1 for _, e in del_mes if e.estado == "NO_COBRADA"), "previo": previo,
        "qs_periodo": periodo, "meses": meses, "evolucion": evolucion, "cobro": cobro,
        "datos_desde": meses[0].mes if sum(1 for m in meses if m.facturado) < 3 else None,
        "pagos": [(p.grupo, _como_paga(p)) for p in comportamiento_pago(hace12, hasta)],
        "deuda": deuda, "edades": edades, "total_deuda": total_deuda, "grafico_deuda": grafico_deuda if deuda else None,
        "oss": oss, "grafico_os": grafico_os if oss else None}


def _fin_de_mes(d: date) -> date:
    return (d.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def meses_de_edad(hoy: date, a: int, b: int | None) -> tuple[date | None, date | None]:
    """(desde, hasta) en meses de período cuyas facturas tienen entre a y b días desde el fin del período (como
    `estado_de`). None = sin límite: el tramo desde 0 incluye el mes en curso; el último tramo no tiene piso."""
    desde = (hoy - timedelta(days=b)).replace(day=1) if b is not None else None
    hasta = None
    if a:
        tope = hoy - timedelta(days=a)  # el fin del período tiene que ser <= tope
        hasta = tope.replace(day=1) if _fin_de_mes(tope) <= tope else (tope.replace(day=1) - timedelta(days=1)).replace(day=1)
    return desde, hasta
