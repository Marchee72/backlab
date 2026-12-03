from datetime import date

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from cobranza.estados import parsear_importe
from precios.models import ObraSocial

from .cruce import cerrar_presentacion, construir_indice, cruzar
from .models import PacientePresentado, Presentacion
from .pegado import parsear_filas


def _volver(pres):
    return redirect("pacientes:detalle", pres.pk)


def lista(request):
    if request.method == "POST":
        try:
            fecha = date.fromisoformat(request.POST.get("fecha", ""))
        except ValueError:
            messages.error(request, "La fecha no es válida.")
        else:
            pres = Presentacion.objects.create(fecha=fecha, nota=request.POST.get("nota", "").strip()[:200])
            return _volver(pres)
    return render(request, "pacientes/lista.html", {
        "presentaciones": Presentacion.objects.prefetch_related("pacientes"), "hoy": timezone.localdate()})


def detalle(request, pk):
    pres = get_object_or_404(Presentacion, pk=pk)
    pacientes = list(pres.pacientes.select_related("obra_social"))
    indice = construir_indice(pacientes)
    filas = []
    for p in pacientes:
        c = cruzar(p, indice)
        dif = p.total_presentado - c.liquidado if p.total_presentado is not None and c.factura else None
        filas.append((p, c, dif))
    return render(request, "pacientes/detalle.html", {
        "pres": pres, "filas": filas, "obras": ObraSocial.objects.filter(activa=True).order_by("grupo", "nombre"),
        "atendio": PacientePresentado.ATENDIO})


@require_POST
def agregar(request, pk):
    pres = get_object_or_404(Presentacion, pk=pk)
    p = request.POST
    os_ = ObraSocial.objects.filter(pk=p.get("obra_social") or 0).first()
    total = None
    try:
        if p.get("total", "").strip():
            total = parsear_importe(p["total"])
    except ValueError as e:
        messages.error(request, str(e)); return _volver(pres)
    if not os_ or not p.get("nombre", "").strip() or p.get("atendio", "") not in ("", "YACO", "CANDE"):
        messages.error(request, "Elegí la obra social y escribí el nombre del paciente.")
    else:
        PacientePresentado.objects.create(
            presentacion=pres, obra_social=os_, nombre=p["nombre"].strip(), autorizacion=p.get("autorizacion", "").strip(),
            atendio=p.get("atendio", ""), notas=p.get("notas", "").strip(), total_presentado=total)
        messages.success(request, "Paciente agregado.")
    return _volver(pres)


@require_POST
def pegar(request, pk):
    pres = get_object_or_404(Presentacion, pk=pk)
    texto = request.POST.get("filas", "")
    filas = parsear_filas(texto)
    if request.POST.get("accion") != "confirmar":  # vista previa sin estado: el texto vuelve en el formulario
        return render(request, "pacientes/vista_previa.html", {
            "pres": pres, "filas": filas, "texto": texto, "validas": sum(1 for f in filas if not f["error"])})
    validas = [f for f in filas if not f["error"]]
    PacientePresentado.objects.bulk_create([
        PacientePresentado(presentacion=pres, obra_social=f["obra_social"], nombre=f["nombre"], autorizacion=f["autorizacion"],
                           atendio=f["atendio"], notas=f["notas"]) for f in validas])
    omitidas = len(filas) - len(validas)
    messages.success(request, f"{len(validas)} pacientes agregados" + (f"; {omitidas} filas omitidas por error." if omitidas else "."))
    return _volver(pres)


@require_POST
def orden(request, pk):
    p = get_object_or_404(PacientePresentado, pk=pk)
    p.orden_manual = request.POST.get("orden_manual", "").strip()[:40]
    p.save(update_fields=["orden_manual"])
    messages.success(request, "Orden guardada." if p.orden_manual else "Orden a mano quitada.")
    return _volver(p.presentacion)


@require_POST
def cerrar(request, pk):
    pres = get_object_or_404(Presentacion, pk=pk)
    n = cerrar_presentacion(pres)
    messages.success(request, f"Presentación cerrada: {n} pacientes sin factura quedaron en Diferencias.")
    return _volver(pres)
