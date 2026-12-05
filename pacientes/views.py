from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from cobranza.estados import parsear_importe
from core.utiles import entero, faltan_en_bd, mes as mes_de
from precios.models import ObraSocial

from .cruce import cerrar_presentacion, construir_indice, cruzar
from .derivaciones import buscar_pacientes, controlar_derivacion, normalizar
from .forms import DocumentoForm, FilasFormSet
from .models import Derivacion, PacientePresentado, Presentacion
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
    os_ = ObraSocial.objects.filter(pk=entero(p.get("obra_social")) or 0).first()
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
    vistas = {}  # pegar dos veces lo mismo (doble envío) no duplica; dos filas iguales en un pegado sí son dos pacientes
    nuevas = [f for f in validas if faltan_en_bd(
        pres.pacientes.filter(obra_social=f["obra_social"], nombre=f["nombre"], autorizacion=f["autorizacion"]),
        vistas, (f["obra_social"].pk, f["nombre"], f["autorizacion"]))]
    PacientePresentado.objects.bulk_create([
        PacientePresentado(presentacion=pres, obra_social=f["obra_social"], nombre=f["nombre"], autorizacion=f["autorizacion"],
                           atendio=f["atendio"], notas=f["notas"]) for f in nuevas])
    omitidas, ya = len(filas) - len(validas), len(validas) - len(nuevas)
    messages.success(request, f"{len(nuevas)} pacientes agregados" + (f"; {ya} ya estaban cargados" if ya else "")
                     + (f"; {omitidas} filas omitidas por error." if omitidas else "."))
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


def derivaciones(request):
    g = request.GET
    qs = Derivacion.objects.select_related("paciente")
    mes = g.get("mes", "")
    if d := mes_de(mes):
        qs = qs.filter(fecha__year=d.year, fecha__month=d.month)
    else:
        mes = ""
    lab = g.get("laboratorio") if g.get("laboratorio") in dict(Derivacion.LABORATORIOS) else ""
    if lab:
        qs = qs.filter(laboratorio=lab)
    filas = list(qs)
    por_pac, por_mes, nombres = defaultdict(Decimal), defaultdict(Decimal), {}
    for d in filas:
        clave = normalizar(d.paciente.nombre) if d.paciente else None
        nombres.setdefault(clave, d.paciente.nombre if d.paciente else None)  # se muestra la primera grafía
        por_pac[clave] += d.importe_sin_iva
        por_mes[(d.fecha.year, d.fecha.month)] += d.importe_sin_iva
    return render(request, "pacientes/derivaciones.html", {
        "derivaciones": filas, "mes": mes, "lab": lab, "laboratorios": Derivacion.LABORATORIOS,
        "por_paciente": sorted(((nombres[k], t) for k, t in por_pac.items()), key=lambda kv: (kv[0] is None, -kv[1])),
        "q": g.get("q", ""), "opciones": buscar_pacientes(g.get("q", "")) if any(d.paciente_id is None for d in filas) else [],
        "por_mes": [(f"{m:02d}/{y}", t) for (y, m), t in sorted(por_mes.items(), reverse=True)]})


def cargar_derivaciones(request):
    q = request.GET.get("q", "")
    pacientes = buscar_pacientes(q)
    queryset = PacientePresentado.objects.filter(pk__in=[p.pk for p in pacientes]).select_related("presentacion")
    kw = {"form_kwargs": {"pacientes": queryset}}
    if request.method == "POST":
        doc, filas = DocumentoForm(request.POST), FilasFormSet(request.POST, **kw)
        cargadas = [f for f in filas.forms if f.has_changed()] if filas.is_valid() and doc.is_valid() else []
        if doc.is_valid() and filas.is_valid():
            if not cargadas:
                messages.error(request, "Cargá al menos una fila.")
            else:
                with transaction.atomic():
                    nuevas = [Derivacion.objects.create(
                        paciente=f.cleaned_data["paciente"], analisis=f.cleaned_data["analisis"],
                        codigo_turner=f.cleaned_data["codigo_turner"].strip(), importe=f.cleaned_data["importe"],
                        incluye_iva=f.cleaned_data["incluye_iva"], **doc.cleaned_data) for f in cargadas]
                    for d in nuevas:
                        controlar_derivacion(d)
                messages.success(request, f"{len(nuevas)} derivaciones cargadas.")
                return redirect("pacientes:derivaciones")
    else:
        doc, filas = DocumentoForm(initial={"fecha": timezone.localdate()}), FilasFormSet(**kw)
    return render(request, "pacientes/cargar_derivaciones.html", {"doc": doc, "filas": filas, "q": q, "n_pacientes": len(pacientes)})


@require_POST
def asignar_derivacion(request, pk):
    d = get_object_or_404(Derivacion, pk=pk)
    pid = entero(request.POST.get("paciente_id"))
    p = PacientePresentado.objects.filter(pk=pid).first() if pid is not None else None
    if p is None:
        messages.error(request, "Elegí un paciente de la lista.")
    else:
        d.paciente = p
        d.save(update_fields=["paciente"])
        controlar_derivacion(d)
        messages.success(request, "Paciente asignado.")
    return redirect("pacientes:derivaciones")
