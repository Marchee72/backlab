from django.conf import settings
from django.contrib import messages
from django.db.models import F
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from precios.models import ObraSocial

from .models import Diferencia
from .registro import cambiar_estado

ESTADOS_DEFECTO = ["PENDIENTE", "RECLAMADA"]


def diferencias(request):
    g = request.GET
    estados = [e for e in g.getlist("estado") if e in dict(Diferencia.ESTADOS)] or ESTADOS_DEFECTO
    qs = Diferencia.objects.select_related("factura__obra_social", "recibo", "paciente", "derivacion", "prestacion").filter(estado__in=estados)
    if g.get("tipo") in dict(Diferencia.TIPOS):
        qs = qs.filter(tipo=g["tipo"])
    if g.get("obra"):
        qs = qs.filter(factura__obra_social__grupo=g["obra"])
    filas = list(qs.order_by(F("fecha_limite_reclamo").asc(nulls_last=True), "detectada", "pk"))
    hoy = timezone.localdate()
    for d in filas:
        d.dias = (d.fecha_limite_reclamo - hoy).days if d.fecha_limite_reclamo else None
        d.alerta = "" if d.dias is None else "vencida" if d.dias < 0 else (
            "urgente" if d.dias <= settings.BACKLAB_DIAS_AVISO_RECLAMO else "")
    tope = max((abs(d.monto) for d in filas if d.monto), default=1)  # barra llena = la mayor diferencia mostrada
    return render(request, "control/diferencias.html", {
        "tope": tope,
        "diferencias": filas, "estados_sel": estados, "estados": [e for e, _ in Diferencia.ESTADOS],
        "tipos": [t for t, _ in Diferencia.TIPOS], "f": g, "query": request.GET.urlencode(),
        "n_filtros": sum(bool(g.get(k)) for k in ("tipo", "obra")),
        "grupos": ObraSocial.objects.order_by("grupo").values_list("grupo", flat=True).distinct()})


@require_POST
def cambiar(request, pk):
    d = get_object_or_404(Diferencia, pk=pk)
    try:
        cambiar_estado(d, request.POST.get("estado", ""), request.POST.get("nota", ""))
    except ValueError as e:
        messages.error(request, str(e))
    else:
        messages.success(request, f"Diferencia pasada a {d.estado}.")
    q = request.GET.urlencode()
    return redirect(reverse("control:diferencias") + (f"?{q}" if q else ""))
