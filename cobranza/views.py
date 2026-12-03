from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from core.errores import ArchivoInvalido
from core.models import ArchivoSubido
from precios.models import ObraSocial, VersionNBU

from control.models import Diferencia
from precios.servicios import valor_ub

from .cargas import (
    FacturaExistente, ObraSocialDesconocida, cargar_factura, crear_excepcion_desde_diferencia, marcar_error_ctb,
    vista_previa_factura)
from .models import Factura

MAX_BYTES = 2_000_000


def subir(request):
    errores = []
    if request.method == "POST":
        archivos = request.FILES.getlist("archivos")
        if not archivos:
            errores.append("Elegí al menos un archivo .TXT.")
        validos = []
        for f in archivos:
            contenido = f.read(MAX_BYTES + 1)
            try:
                if len(contenido) > MAX_BYTES:
                    raise ArchivoInvalido("el archivo es demasiado grande para ser una factura")
                vista_previa_factura(contenido)
            except ArchivoInvalido as e:
                errores.append(f"{f.name}: {e}")
            else:
                validos.append(ArchivoSubido(
                    tipo=ArchivoSubido.FACTURA, nombre=f.name, contenido=contenido, subido_por=request.user))
        if not errores:  # un archivo ilegible rechaza todo el envío: no se guarda nada
            ArchivoSubido.objects.bulk_create(validos)
            return _previa(request, [a.id for a in validos])
    return render(request, "cobranza/subir.html", {"errores": errores})


def vista_previa(request):
    return _previa(request, _ids(request))


def _ids(request):
    return [int(i) for i in request.POST.getlist("archivo") + request.GET.getlist("archivo") if i.isdigit()]


def _previa(request, ids, errores=()):
    archivos = ArchivoSubido.objects.filter(pk__in=ids, tipo=ArchivoSubido.FACTURA).order_by("pk")
    items = []
    for a in archivos:
        try:
            items.append({"archivo": a, "vp": vista_previa_factura(bytes(a.contenido))})
        except ArchivoInvalido as e:
            items.append({"archivo": a, "invalido": str(e)})
    return render(request, "cobranza/vista_previa_factura.html", {"items": items, "errores": errores})


@require_POST
def crear_obra_social(request):
    a = ArchivoSubido.objects.filter(pk=request.POST.get("crear", "0") or 0, tipo=ArchivoSubido.FACTURA).first()
    if a:
        try:
            leida = vista_previa_factura(bytes(a.contenido)).leida
        except ArchivoInvalido:
            leida = None
        if leida:
            ObraSocial.objects.get_or_create(codigo=leida.os_codigo, defaults={
                "nombre": leida.os_nombre, "grupo": leida.os_nombre, "version_nbu": VersionNBU.objects.get(nombre="2016")})
            messages.success(request, f"Obra social {leida.os_codigo} {leida.os_nombre} creada. Cargale los valores de U.B. en Configuración.")
    return redirect(reverse("cobranza:vista_previa") + "?" + "&".join(f"archivo={i}" for i in _ids(request)))


@require_POST
def confirmar(request):
    ids = _ids(request)
    cargadas, errores = [], []
    try:
        with transaction.atomic():  # todo el lote o nada
            for a in ArchivoSubido.objects.filter(pk__in=ids, tipo=ArchivoSubido.FACTURA).order_by("pk"):
                reemplazar = request.POST.get(f"reemplazar_{a.pk}") == "1"
                try:
                    cargadas.append(cargar_factura(a, reemplazar=reemplazar))
                except FacturaExistente as e:
                    errores.append(f"{e} Marcá «Reemplazar» para volver a cargarla.")
                except (ObraSocialDesconocida, ArchivoInvalido) as e:
                    errores.append(str(e))
            if errores:
                raise ValueError  # deshace las que sí se pudieron
    except ValueError:
        return _previa(request, ids, errores)
    for f in cargadas:
        n = f.diferencias.exclude(estado="RESUELTA").count()
        messages.success(
            request, f"Factura {f.numero} de {f.obra_social.nombre} cargada: {f.prestaciones.count()} prestaciones, {n} diferencias")
    if len(cargadas) == 1:
        return redirect("cobranza:factura", pk=cargadas[0].pk)
    return redirect("inicio")  # Task 11: lista de facturas para lotes de varias


def _precio_del_grupo(factura, codigo):
    return (Diferencia.objects.filter(factura=factura, tipo="PRECIO", prestacion__codigo=codigo)
            .exclude(estado="RESUELTA").select_related("prestacion").order_by("prestacion__fecha", "prestacion__renglon"))


def factura(request, pk):
    f = get_object_or_404(Factura.objects.select_related("obra_social"), pk=pk)
    grupos = {}
    difs = (Diferencia.objects.filter(factura=f, tipo="PRECIO").exclude(estado="RESUELTA")
            .select_related("prestacion").order_by("prestacion__codigo", "prestacion__fecha", "prestacion__renglon"))
    for d in difs:
        p = d.prestacion
        g = grupos.get(p.codigo)
        if g is None:
            valor = valor_ub(f.obra_social, p.fecha)
            g = grupos[p.codigo] = {
                "codigo": p.codigo, "descripcion": p.descripcion, "cantidad": 0, "ub_esperada": p.ub_esperada,
                "ub_implicita": p.importe / valor if valor else None, "nota": d.nota}
        g["cantidad"] += 1
    return render(request, "cobranza/factura_detalle.html", {"factura": f, "grupos": grupos.values()})


@require_POST
def crear_excepcion(request, pk, codigo):
    f = get_object_or_404(Factura, pk=pk)
    d = _precio_del_grupo(f, codigo).first()
    if d is None:
        messages.error(request, f"No hay renglones del código {codigo} que no cierren.")
    else:
        exc = crear_excepcion_desde_diferencia(d, request.user)
        dato = f"{exc.ub:.4f}".replace(".", ",") + " U.B." if exc.ub is not None else "precio fijo"
        messages.success(request, f"Excepción creada para {codigo} ({dato}, desde {exc.desde:%d/%m/%Y}). Se recalcularon las facturas de {f.obra_social.nombre}.")
    return redirect("cobranza:factura", pk=f.pk)


@require_POST
def error_ctb(request, pk, codigo):
    f = get_object_or_404(Factura, pk=pk)
    nota = request.POST.get("nota", "").strip()
    if not nota:
        messages.error(request, "Escribí una nota para marcar el error del CTB.")
    else:
        difs = list(_precio_del_grupo(f, codigo))
        for d in difs:
            marcar_error_ctb(d, nota)
        messages.success(request, f"{len(difs)} renglón(es) del código {codigo} marcados como error del CTB.")
    return redirect("cobranza:factura", pk=f.pk)
