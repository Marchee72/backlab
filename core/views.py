from django.http import Http404, HttpResponse
from django.shortcuts import render

from .models import ConfiguracionLaboratorio


def inicio(request):
    return render(request, "core/inicio.html")


def logo(request):
    conf = ConfiguracionLaboratorio.actual()
    if not conf.logo:
        raise Http404
    r = HttpResponse(bytes(conf.logo), content_type=conf.logo_tipo)
    # un SVG subido puede traer scripts: se sirve sin permiso para ejecutarlos
    r["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
    r["X-Content-Type-Options"] = "nosniff"
    return r
