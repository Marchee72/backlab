from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from core.errores import ArchivoInvalido
from core.models import ArchivoSubido
from precios.models import ObraSocial, VersionNBU

from .cargas import FacturaExistente, ObraSocialDesconocida, cargar_factura, vista_previa_factura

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
    return redirect("inicio")  # Task 11: redirigir al detalle de la factura / lista de facturas
