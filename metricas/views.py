from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from django.shortcuts import render
from django.urls import reverse

from core.exportar import respuesta_xlsx
from precios.models import ObraSocial

from . import calculos as c


def _pct(m):
    return None if m is None else (m * 100).quantize(Decimal("0.1"), ROUND_HALF_UP)


def _num(x):
    return None if x is None else float(x)


def _pct_num(m):
    return None if m is None else float((m * 100).quantize(Decimal("0.1"), ROUND_HALF_UP))


def _recortar(txt, max_len=28):
    return txt if len(txt) <= max_len else txt[: max_len - 1] + "…"


def _pantalla(request, nombre, titulo, plantilla, ctx_fn, tabla_fn, filtros=()):
    """ctx_fn(desde, hasta) -> contexto; tabla_fn(ctx) -> (encabezados, filas) para `?formato=xlsx`."""
    g = request.GET
    periodo = c.periodo_de(g)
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
        r = c.resumen(c.filas(d, h))
        g_comp = None
        if r.facturado > 0:
            g_comp = {
                "horizontal": True,
                "etiquetas": ["Facturado", "Costo", "Ganancia", "Cobrado", "Pendiente"],
                "series": [{
                    "nombre": "Importe",
                    "valores": [_num(r.facturado), _num(r.costo), _num(r.ganancia), _num(r.cobrado), _num(r.saldo_pendiente)],
                    "colores": ["tinta", "tinta-suave", "cobrado" if (r.ganancia or 0) >= 0 else "vencido", "resalte", "titulo"],
                    "aprox": [False, r.aproximado, r.aproximado, False, False],
                }],
            }
        g_cob = None
        if (r.cobrado or 0) > 0 or (r.saldo_pendiente or 0) > 0:
            g_cob = {
                "etiquetas": ["Cobrado", "Saldo pendiente"],
                "valores": [_num(r.cobrado), _num(r.saldo_pendiente)],
                "colores": ["cobrado", "resalte"],
            }
        return {"r": r, "g_comp": g_comp, "g_cob": g_cob}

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
    def ctx(d, h):
        fs = c.por_analisis(c.filas(d, h))
        g_ana = None
        if len(fs) >= 2:
            con_gan = [a for a in fs if a.ganancia_total is not None]
            top_gan = sorted(con_gan, key=lambda a: a.ganancia_total, reverse=True)[:12]
            top_per = sorted([a for a in con_gan if a.ganancia_total < 0], key=lambda a: a.ganancia_total)[:12]
            top_fac = sorted(fs, key=lambda a: a.facturado_total, reverse=True)[:12]
            modos = [
                {
                    "id": "ganancia", "etiqueta": "Mayor ganancia", "formato": "pesos",
                    "color": "cobrado", "negativo": "vencido",
                    "etiquetas": [f"{a.codigo} · {_recortar(a.descripcion, 22)}" for a in top_gan],
                    "claves": [a.codigo for a in top_gan],
                    "valores": [_num(a.ganancia_total) for a in top_gan],
                    "aprox": [a.aproximado for a in top_gan],
                },
                {
                    "id": "facturado", "etiqueta": "Más facturados", "formato": "pesos",
                    "color": "tinta",
                    "etiquetas": [f"{a.codigo} · {_recortar(a.descripcion, 22)}" for a in top_fac],
                    "claves": [a.codigo for a in top_fac],
                    "valores": [_num(a.facturado_total) for a in top_fac],
                },
            ]
            if top_per:
                modos.append({
                    "id": "perdida", "etiqueta": "Con pérdida", "formato": "pesos",
                    "color": "vencido", "negativo": "vencido",
                    "etiquetas": [f"{a.codigo} · {_recortar(a.descripcion, 22)}" for a in top_per],
                    "claves": [a.codigo for a in top_per],
                    "valores": [_num(a.ganancia_total) for a in top_per],
                    "aprox": [a.aproximado for a in top_per],
                })
            g_ana = {"horizontal": True, "tabla": "analisis", "modos": modos}
        return {"filas": fs, "g_ana": g_ana}

    def tabla(x):
        return (["Código", "Descripción", "Código Turner", "Tipo de costo", "Costo unitario", "Cantidad", "Facturado total",
                 "Facturado promedio", "Costo total", "Ganancia total", "Ganancia promedio", "Margen %", "Prestaciones con pérdida",
                 "Resultado"],
                [[a.codigo, a.descripcion, a.codigo_turner, a.tipo_costo, a.costo_unitario, a.cantidad, a.facturado_total,
                  a.facturado_promedio, a.costo_total, a.ganancia_total, a.ganancia_promedio, _pct(a.margen), a.perdidas,
                  a.resultado] for a in x["filas"]])
    return _pantalla(request, "analisis", "Margen por análisis", "metricas/analisis.html", ctx, tabla)


def obra_social(request):
    def ctx(d, h):
        fs = c.por_obra_social(c.filas(d, h), (d, h))
        g_os = None
        if len(fs) >= 2:
            top = sorted(fs, key=lambda o: o.total_facturado, reverse=True)[:14]
            etiquetas = [o.grupo for o in top]
            g_os = {
                "horizontal": True, "tabla": "obra-social", "etiquetas": etiquetas, "claves": etiquetas,
                "modos": [
                    {"id": "ganancia", "etiqueta": "Ganancia $", "formato": "pesos", "color": "cobrado", "negativo": "vencido",
                     "valores": [_num(o.ganancia) for o in top], "aprox": [o.aproximado for o in top]},
                    {"id": "margen", "etiqueta": "Margen %", "formato": "pct", "color": "resalte", "negativo": "vencido",
                     "valores": [_pct_num(o.margen) for o in top], "aprox": [o.aproximado for o in top]},
                    {"id": "facturado", "etiqueta": "Facturado $", "formato": "pesos", "color": "tinta",
                     "valores": [_num(o.total_facturado) for o in top]},
                ],
            }
        return {"filas": fs, "g_os": g_os}

    def tabla(x):
        return (["Obra social", "Facturas", "Prestaciones", "Con costo", "Total facturado", "Facturado con costo", "Costo",
                 "Ganancia", "Margen %", "Prestaciones con pérdida", "Pérdida $", "Facturado sin costo",
                 "Control (renglones − total)", "Facturas con diferencia"],
                [[o.grupo, o.facturas, o.prestaciones, o.con_costo, o.total_facturado, o.facturado_con_costo, o.costo,
                  o.ganancia, _pct(o.margen), o.con_perdida, o.perdida, o.facturado_sin_costo, o.control, o.facturas_con_diferencia] for o in x["filas"]])
    return _pantalla(request, "obra_social", "Margen por obra social", "metricas/obra_social.html", ctx, tabla)


def matriz(request):
    def ctx(d, h):
        fs = c.filas(d, h)
        grupos, filas = c.matriz(fs)
        aprox = c.celdas_aproximadas(fs)
        # Umbrales para el mapa de calor (mediana positiva / negativa para distinguir magnitud sin distorsionar)
        pos = sorted(v for _, _, vals, _ in filas for v in vals if v is not None and v > 0)
        neg = sorted(abs(v) for _, _, vals, _ in filas for v in vals if v is not None and v < 0)
        umbral_pos = pos[len(pos) * 2 // 3] if pos else Decimal(1)
        umbral_neg = neg[len(neg) * 2 // 3] if neg else Decimal(1)

        def tono(v):
            if v is None or v == 0:
                return ""
            if v < 0:
                return "hm-n2" if abs(v) >= umbral_neg else "hm-n1"
            return "hm-p2" if v >= umbral_pos else "hm-p1"

        filas_t = [
            (cod, desc, [(v, (cod, g) in aprox, tono(v)) for v, g in zip(vals, grupos)],
             (t, any((cod, g) in aprox for g in grupos)))
            for cod, desc, vals, t in filas
        ]
        return {"grupos": grupos, "filas": filas, "filas_t": filas_t,
                "hay_sin_costo": any(v is None for _, _, vals, _ in filas for v in vals)}

    def tabla(x):
        return (["Código", "Descripción", *x["grupos"], "Total"], [[a, b, *v, t] for a, b, v, t in x["filas"]])
    return _pantalla(request, "matriz", "Análisis × obra social", "metricas/matriz.html", ctx, tabla)


def perdidas(request):
    g = request.GET

    def ctx(d, h):
        a, p = c.perdidas(c.filas(d, h))
        g_per = None
        if len(a) >= 2:
            top = a[:12]  # ya ordenados de mayor pérdida a menor
            g_per = {
                "horizontal": True, "tabla": "perdidas-analisis",
                "etiquetas": [f"{x.codigo} · {_recortar(x.descripcion, 24)}" for x in top],
                "claves": [x.codigo for x in top],
                "series": [{
                    "nombre": "Pérdida total", "color": "vencido", "negativo": "vencido",
                    "valores": [_num(x.ganancia_total) for x in top],
                    "aprox": [x.aproximado for x in top],
                }],
            }
        return {"analisis": a, "prestaciones": p, "g_per": g_per}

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
        g_prest = None
        por_os = defaultdict(lambda: [Decimal(0), Decimal(0)])
        for f in fs:
            por_os[f.grupo_os][0] += f.facturado
            if f.ganancia is not None:
                por_os[f.grupo_os][1] += f.ganancia
        if len(por_os) >= 2:
            top = sorted(por_os.items(), key=lambda kv: kv[1][0], reverse=True)[:12]
            et = [k for k, _ in top]
            g_prest = {
                "horizontal": True, "tabla": "prestaciones", "etiquetas": et, "claves": et,
                "modos": [
                    {"id": "ganancia", "etiqueta": "Ganancia $", "formato": "pesos", "color": "cobrado", "negativo": "vencido",
                     "valores": [_num(v[1]) for _, v in top]},
                    {"id": "facturado", "etiqueta": "Facturado $", "formato": "pesos", "color": "tinta",
                     "valores": [_num(v[0]) for _, v in top]},
                ],
            }
        return {"filas": fs, "grupos": grupos, "g_prest": g_prest}

    def tabla(x):
        return (["Factura", "Obra social", "Fecha", "Código", "Descripción", "Facturado", "Esperado", "Costo", "Ganancia", "Margen %"],
                [[f.factura, f.grupo_os, f.fecha, f.codigo, f.descripcion, f.facturado, f.esperado, f.costo, f.ganancia,
                  _pct(f.margen)] for f in x["filas"]])
    return _pantalla(request, "prestaciones", "Prestaciones", "metricas/prestaciones.html", ctx, tabla)


def atendio(request):
    def ctx(d, h):
        fs = c.por_quien_atendio(d, h)
        g_at = None
        if len(fs) >= 2:
            et = [a.etiqueta for a in fs]
            g_at = {
                "horizontal": True, "etiquetas": et,
                "modos": [
                    {"id": "liquidado", "etiqueta": "Importe liquidado", "formato": "pesos", "color": "resalte",
                     "valores": [_num(a.liquidado) for a in fs]},
                    {"id": "pacientes", "etiqueta": "Pacientes", "formato": "numero", "color": "tinta",
                     "valores": [a.pacientes for a in fs]},
                ],
            }
        return {"filas": fs, "g_at": g_at}

    def tabla(x):  # sin nombres de pacientes: §7.5 pide solo cantidad e importe
        return (["Atendió", "Pacientes presentados", "Importe liquidado"], [[a.etiqueta, a.pacientes, a.liquidado] for a in x["filas"]])
    return _pantalla(request, "atendio", "Por quién atendió", "metricas/atendio.html", ctx, tabla)


def evolucion(request):
    g = request.GET

    def ctx(d, h):
        grupo = g.get("grupo") or None
        meses = c.evolucion_mensual(d, h, grupo)
        resumen_url = reverse("metricas:resumen")
        datos = {
            "etiquetas": [f"{m.mes:%m/%Y}" for m in meses],
            "urls": [f"{resumen_url}?mes={m.mes:%Y-%m}" for m in meses],
            "series": [
                {"nombre": "Facturado", "valores": [_num(m.facturado) for m in meses], "color": "tinta"},
                {"nombre": "Cobrado", "valores": [_num(m.cobrado) for m in meses], "color": "resalte"},
                {"nombre": "Ganancia", "valores": [_num(m.ganancia) for m in meses], "color": "tinta-suave",
                 "negativo": "vencido", "punteado": True, "aprox": [m.aproximado for m in meses]}]}
        datos_margen = None
        if len(meses) >= 2 and any(m.margen is not None for m in meses):
            datos_margen = {
                "etiquetas": [f"{m.mes:%m/%Y}" for m in meses],
                "formato": "pct",
                "series": [{
                    "nombre": "Margen %", "color": "cobrado", "negativo": "vencido",
                    "valores": [_pct_num(m.margen) for m in meses],
                    "aprox": [m.aproximado for m in meses],
                }],
            }
        grupos = ObraSocial.objects.exclude(grupo="").order_by("grupo").values_list("grupo", flat=True).distinct()
        return {"meses": meses, "datos": datos, "datos_margen": datos_margen, "grupos": list(grupos), "grupo": grupo or "",
                "aproximado": any(m.aproximado for m in meses)}

    def tabla(x):
        return (["Mes", "Facturado", "Cobrado", "Costo", "Ganancia", "Margen %"],
                [[f"{m.mes:%m/%Y}", m.facturado, m.cobrado, m.costo, m.ganancia, _pct(m.margen)] for m in x["meses"]])
    return _pantalla(request, "evolucion", "Evolución mensual", "metricas/evolucion.html", ctx, tabla)


def pagos(request):
    def ctx(d, h):
        fs = c.comportamiento_pago(d, h)
        g_disp = None
        con_datos = [o for o in fs if o.dias_promedio is not None and o.pct_promedio is not None]
        if len(con_datos) >= 2:
            rapidos, lentos = [], []
            for o in con_datos:
                pt = {"x": round(float(o.dias_promedio), 1), "y": _pct_num(o.pct_promedio), "etiqueta": o.grupo, "clave": o.grupo}
                if pt["x"] <= 45 and pt["y"] >= 80:
                    rapidos.append(pt)
                else:
                    lentos.append(pt)
            series = []
            if rapidos:
                series.append({"nombre": "Pago ágil (≤45 d y ≥80 %)", "color": "cobrado", "puntos": rapidos})
            if lentos:
                series.append({"nombre": "Pago lento o parcial", "color": "vencido", "puntos": lentos})
            g_disp = {
                "tabla": "pagos", "eje_x": "Días promedio al 1.er pago", "eje_y": "% promedio 1.er pago",
                "formato_x": "dias", "formato_y": "pct", "y_min": 0, "y_max": 105, "series": series,
            }
        g_saldo = None
        con_saldo = sorted([o for o in fs if o.saldo_pendiente > 0], key=lambda o: o.saldo_pendiente, reverse=True)
        if len(con_saldo) >= 2:
            top = con_saldo[:5]
            resto = sum(o.saldo_pendiente for o in con_saldo[5:])
            et = [o.grupo for o in top] + (["Otras"] if resto > 0 else [])
            vals = [_num(o.saldo_pendiente) for o in top] + ([_num(resto)] if resto > 0 else [])
            claves = [o.grupo for o in top] + ([""] if resto > 0 else [])
            g_saldo = {"tabla": "pagos", "etiquetas": et, "claves": claves, "valores": vals}
        return {"filas": fs, "g_disp": g_disp, "g_saldo": g_saldo}

    def tabla(x):
        return (["Obra social", "Facturas", "Con pago", "% promedio del primer pago", "% mínimo", "% máximo",
                 "Días promedio hasta el primer pago", "Débitos", "Reajustes", "Saldo pendiente"],
                [[o.grupo, o.facturas, o.con_pago, _pct(o.pct_promedio), _pct(o.pct_minimo), _pct(o.pct_maximo),
                  None if o.dias_promedio is None else round(o.dias_promedio, 1), o.debitos, o.reajustes,
                  o.saldo_pendiente] for o in x["filas"]])
    return _pantalla(request, "pagos", "Comportamiento de pago", "metricas/pagos.html", ctx, tabla)


def rankings(request):
    g = request.GET
    criterio = "ganancia" if g.get("criterio") == "ganancia" else "cantidad"

    def ctx(d, h):
        fs = c.filas(d, h)
        por_ganancia, por_margen = c.ranking_obras_sociales(fs, (d, h))
        pedidos = c.analisis_mas_pedidos(fs, criterio)
        g_os = None
        if len(por_ganancia) >= 2:
            top_g = por_ganancia[:10]
            top_m = [o for o in por_margen if o.margen is not None][:10]
            modos = [{
                "id": "ganancia", "etiqueta": "Por ganancia", "formato": "pesos", "color": "cobrado", "negativo": "vencido",
                "etiquetas": [o.grupo for o in top_g], "claves": [o.grupo for o in top_g],
                "valores": [_num(o.ganancia) for o in top_g], "aprox": [o.aproximado for o in top_g],
            }]
            if top_m:
                modos.append({
                    "id": "margen", "etiqueta": "Por margen %", "formato": "pct", "color": "resalte", "negativo": "vencido",
                    "etiquetas": [o.grupo for o in top_m], "claves": [o.grupo for o in top_m],
                    "valores": [_pct_num(o.margen) for o in top_m], "aprox": [o.aproximado for o in top_m],
                })
            g_os = {"horizontal": True, "tabla": "ranking-os", "modos": modos}
        g_ped = None
        if len(pedidos) >= 2:
            top_p = pedidos[:10]
            es_gan = criterio == "ganancia"
            g_ped = {
                "horizontal": True, "tabla": "ranking-pedidos",
                "etiquetas": [f"{a.codigo} · {_recortar(a.descripcion, 22)}" for a in top_p],
                "claves": [a.codigo for a in top_p],
                "formato": "pesos" if es_gan else "numero",
                "series": [{
                    "nombre": "Ganancia" if es_gan else "Cantidad",
                    "color": "cobrado" if es_gan else "resalte",
                    "negativo": "vencido" if es_gan else None,
                    "valores": [_num(a.ganancia_total) if es_gan else a.cantidad for a in top_p],
                    "aprox": [a.aproximado for a in top_p] if es_gan else None,
                }],
            }
        return {"por_ganancia": por_ganancia, "por_margen": por_margen,
                "ordenes": [("Por ganancia", por_ganancia), ("Por margen", por_margen)], "pedidos": pedidos,
                "criterio": criterio, "g_os": g_os, "g_ped": g_ped}

    def tabla(x):
        if g.get("tabla") == "pedidos":
            return (["Código", "Descripción", "Cantidad", "Facturado total", "Ganancia total", "Margen %", "Resultado"],
                    [[a.codigo, a.descripcion, a.cantidad, a.facturado_total, a.ganancia_total, _pct(a.margen), a.resultado]
                     for a in x["pedidos"]])
        orden = x["por_margen"] if g.get("tabla") == "margen" else x["por_ganancia"]
        return (["Obra social", "Facturado", "Costo", "Ganancia", "Margen %", "Valor U.B. vigente hoy"],
                [[o.grupo, o.total_facturado, o.costo, o.ganancia, _pct(o.margen), o.valor_ub] for o in orden])
    return _pantalla(request, "rankings", "Rankings", "metricas/rankings.html", ctx, tabla)
