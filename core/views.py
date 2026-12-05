from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from .inicio import cargas_recientes, estados_facturas, grupos_de_diferencias, plata_por_periodo, rankings_inicio
from .models import ConfiguracionLaboratorio


def inicio(request):
    hoy = timezone.localdate()
    return render(request, "core/inicio.html", {
        "plata": plata_por_periodo(estados_facturas(hoy), hoy), "cargas": cargas_recientes(),
        "grupos_diferencias": grupos_de_diferencias()})


def rankings(request):
    """Fragmento que el Inicio pide después de cargar: recorre toda la historia y no tiene que frenar la plata."""
    return render(request, "core/_rankings.html", {"r": rankings_inicio()})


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
