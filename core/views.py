from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpResponse
from django.shortcuts import render

from .models import ConfiguracionLaboratorio


def inicio(request):
    return render(request, "core/inicio.html")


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
