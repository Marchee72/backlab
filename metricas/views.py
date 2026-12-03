from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.shortcuts import render

from cobranza.models import Factura
from core.exportar import respuesta_xlsx

from . import calculos as c


def _mes(texto):
    try:
        return datetime.strptime(texto, "%Y-%m").date()
    except ValueError:
        return None


def _periodo(g):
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


def _pct(m):
    return None if m is None else (m * 100).quantize(Decimal("0.1"), ROUND_HALF_UP)


def _pantalla(request, nombre, titulo, plantilla, ctx_fn, tabla_fn, filtros=()):
    """ctx_fn(desde, hasta) -> contexto; tabla_fn(ctx) -> (encabezados, filas) para `?formato=xlsx`."""
    g = request.GET
    periodo = _periodo(g)
    if periodo is None:
        return render(request, "metricas/vacio.html", {"titulo": titulo})
    desde, hasta = periodo
    qs = g.copy()
    for k in ("mes", "formato", "desde", "hasta", "tabla"):
        qs.pop(k, None)
    qs_periodo = f"desde={desde:%Y-%m}&hasta={hasta:%Y-%m}"
    ctx = ctx_fn(desde, hasta)
    if g.get("formato") == "xlsx":
        enc, filas = tabla_fn(ctx)
        return respuesta_xlsx(f"{nombre}{'_' + g['tabla'] if g.get('tabla') else ''}_{desde:%Y-%m}_{hasta:%Y-%m}", enc, filas)
    qs_filtros = qs.urlencode()
    return render(request, plantilla, {
        **ctx, "titulo": titulo, "pagina": nombre, "desde": f"{desde:%Y-%m}", "hasta": f"{hasta:%Y-%m}",
        "qs_periodo": qs_periodo, "qs_export": "&".join(x for x in (qs_periodo, qs_filtros, "formato=xlsx") if x),
        "get": g})


def resumen(request):
    def ctx(d, h):
        return {"r": c.resumen(c.filas(d, h))}

    def tabla(x):
        r = x["r"]
        return (["Concepto", "Valor"], [
            ["Prestaciones con costo", r.con_costo], ["Prestaciones sin costo", r.sin_costo],
            ["Facturado", r.facturado], ["Facturado con costo", r.facturado_con_costo],
            ["Facturado sin costo", r.facturado_sin_costo], ["Costo", r.costo], ["Ganancia", r.ganancia],
            ["Margen %", _pct(r.margen)], ["Análisis que pierden", r.analisis_que_pierden],
            ["Cobrado", r.cobrado], ["Saldo pendiente", r.saldo_pendiente],
            ["Diferencias pendientes", r.diferencias_pendientes], ["Incluye costos aproximados", "Sí" if r.aproximado else "No"]])
    return _pantalla(request, "resumen", "Resumen", "metricas/resumen.html", ctx, tabla)


def analisis(request):
    def tabla(x):
        return (["Código", "Descripción", "Código Turner", "Tipo de costo", "Costo unitario", "Cantidad", "Facturado total",
                 "Facturado promedio", "Costo total", "Ganancia total", "Ganancia promedio", "Margen %", "Prestaciones con pérdida",
                 "Resultado"],
                [[a.codigo, a.descripcion, a.codigo_turner, a.tipo_costo, a.costo_unitario, a.cantidad, a.facturado_total,
                  a.facturado_promedio, a.costo_total, a.ganancia_total, a.ganancia_promedio, _pct(a.margen), a.perdidas,
                  a.resultado] for a in x["filas"]])
    return _pantalla(request, "analisis", "Margen por análisis", "metricas/analisis.html",
                     lambda d, h: {"filas": c.por_analisis(c.filas(d, h))}, tabla)


def obra_social(request):
    def tabla(x):
        return (["Obra social", "Facturas", "Prestaciones", "Con costo", "Total facturado", "Facturado con costo", "Costo",
                 "Ganancia", "Margen %", "Prestaciones con pérdida", "Pérdida $", "Facturado sin costo",
                 "Control (renglones − total)", "Facturas con diferencia"],
                [[o.grupo, o.facturas, o.prestaciones, o.con_costo, o.total_facturado, o.facturado_con_costo, o.costo,
                  o.ganancia, _pct(o.margen), o.con_perdida, o.perdida, o.facturado_sin_costo, o.control, o.facturas_con_diferencia] for o in x["filas"]])
    return _pantalla(request, "obra_social", "Margen por obra social", "metricas/obra_social.html",
                     lambda d, h: {"filas": c.por_obra_social(c.filas(d, h), (d, h))}, tabla)


def matriz(request):
    def ctx(d, h):
        fs = c.filas(d, h)
        grupos, filas = c.matriz(fs)
        aprox = c.celdas_aproximadas(fs)
        # cada celda: (valor, aproximada); el total es aproximado si lo es alguna celda de la fila
        filas_t = [(cod, desc, [(v, (cod, g) in aprox) for v, g in zip(vals, grupos)], (t, any((cod, g) in aprox for g in grupos)))
                   for cod, desc, vals, t in filas]
        return {"grupos": grupos, "filas": filas, "filas_t": filas_t,
                "hay_sin_costo": any(v is None for _, _, vals, _ in filas for v in vals)}

    def tabla(x):
        return (["Código", "Descripción", *x["grupos"], "Total"], [[a, b, *v, t] for a, b, v, t in x["filas"]])
    return _pantalla(request, "matriz", "Análisis × obra social", "metricas/matriz.html", ctx, tabla)


def perdidas(request):
    g = request.GET

    def ctx(d, h):
        a, p = c.perdidas(c.filas(d, h))
        return {"analisis": a, "prestaciones": p}

    def tabla(x):
        if g.get("tabla") == "prestaciones":
            return (["Factura", "Obra social", "Fecha", "Código", "Descripción", "Facturado", "Costo", "Ganancia", "Margen %"],
                    [[f.factura, f.grupo_os, f.fecha, f.codigo, f.descripcion, f.facturado, f.costo, f.ganancia, _pct(f.margen)]
                     for f in x["prestaciones"]])
        return (["Código", "Descripción", "Cantidad", "Facturado total", "Costo total", "Ganancia total", "Margen %"],
                [[a.codigo, a.descripcion, a.cantidad, a.facturado_total, a.costo_total, a.ganancia_total, _pct(a.margen)]
                 for a in x["analisis"]])
    return _pantalla(request, "perdidas", "Pérdidas", "metricas/perdidas.html", ctx, tabla)


def prestaciones(request):
    g = request.GET

    def ctx(d, h):
        fs = c.filas(d, h)
        grupos = sorted({f.grupo_os for f in fs})
        if g.get("grupo"):
            fs = [f for f in fs if f.grupo_os == g["grupo"]]
        if g.get("codigo"):
            fs = [f for f in fs if f.codigo == g["codigo"].strip()]
        return {"filas": fs, "grupos": grupos}

    def tabla(x):
        return (["Factura", "Obra social", "Fecha", "Código", "Descripción", "Facturado", "Esperado", "Costo", "Ganancia", "Margen %"],
                [[f.factura, f.grupo_os, f.fecha, f.codigo, f.descripcion, f.facturado, f.esperado, f.costo, f.ganancia,
                  _pct(f.margen)] for f in x["filas"]])
    return _pantalla(request, "prestaciones", "Prestaciones", "metricas/prestaciones.html", ctx, tabla)


def atendio(request):
    def tabla(x):  # sin nombres de pacientes: §7.5 pide solo cantidad e importe
        return (["Atendió", "Pacientes presentados", "Importe liquidado"], [[a.etiqueta, a.pacientes, a.liquidado] for a in x["filas"]])
    return _pantalla(request, "atendio", "Por quién atendió", "metricas/atendio.html",
                     lambda d, h: {"filas": c.por_quien_atendio(d, h)}, tabla)
