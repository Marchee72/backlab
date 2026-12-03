from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from metricas.calculos import periodo_de

from .inicio import cambios_recientes, estados_facturas, indicaciones, tablero
from .models import ConfiguracionLaboratorio

VISIBLES = 5


def inicio(request):
    hoy = timezone.localdate()
    estados = estados_facturas(hoy)
    ind = indicaciones(hoy, estados)
    limite = min((i.limite for i in ind if i.limite), default=None)
    periodo = periodo_de(request.GET)  # mes de la última factura cargada, o el elegido con ?mes=
    grupos = sum(1 for i in ind if i.de_diferencias)
    return render(request, "core/inicio.html", {
        "hoy": hoy, "indicaciones": ind[:VISIBLES], "restantes": ind[VISIBLES:], "visibles": VISIBLES,
        "total_indicaciones": len(ind), "limite": limite, "grupos_diferencias": grupos,
        "cambios": cambios_recientes(3), **(tablero(*periodo, hoy, estados) if periodo else {})})


@login_not_required  # el login también muestra el logo; es identidad de marca, no dato sensible
def logo(request):
    conf = ConfiguracionLaboratorio.con_logo().first()
    if conf is None:
        raise Http404
    r = HttpResponse(bytes(conf.logo), content_type=conf.logo_tipo)
    # un SVG subido puede traer scripts: se sirve sin permiso para ejecutarlos
    r["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    r["X-Content-Type-Options"] = "nosniff"
    return r
