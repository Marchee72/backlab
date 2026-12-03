from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.errores import ArchivoInvalido
from core.models import ArchivoSubido

from .turner import cargar_turner, vista_previa_turner

MAX_BYTES_TURNER = 5_000_000  # el PDF actual pesa 1,8 MB y crece: más margen que el tope de 2 MB de facturas y recibos


def subir_turner(request):
    errores = []
    if request.method == "POST":
        f = request.FILES.get("archivo")
        if f is None:
            errores.append("Elegí el PDF del nomenclador.")
        else:
            contenido = f.read(MAX_BYTES_TURNER + 1)
            try:
                if len(contenido) > MAX_BYTES_TURNER:
                    raise ArchivoInvalido("el archivo es demasiado grande para ser el nomenclador")
                previa = vista_previa_turner(contenido)
            except ArchivoInvalido as e:
                errores.append(f"{f.name}: {e}")
            else:  # un archivo ilegible no se guarda; uno legible queda para confirmar por id
                a = ArchivoSubido.objects.create(
                    tipo=ArchivoSubido.TURNER, nombre=f.name, contenido=contenido, subido_por=request.user)
                return _previa(request, a, previa)
    return render(request, "precios/turner_subir.html", {"errores": errores})


def _previa(request, archivo, previa):
    return render(request, "precios/turner_vista_previa.html", {"archivo": archivo, **previa})


@require_POST
def confirmar_turner(request):
    pk = request.POST.get("archivo", "")
    a = ArchivoSubido.objects.filter(pk=pk if pk.isdigit() else 0, tipo=ArchivoSubido.TURNER).first()
    if a is None:
        messages.error(request, "No se encontró el archivo; subilo de nuevo.")
        return redirect("precios:subir_turner")
    try:
        n, creado = cargar_turner(bytes(a.contenido), a)
    except (ArchivoInvalido, IntegrityError) as e:
        messages.error(request, str(e))
        return redirect("precios:subir_turner")
    if creado:
        messages.success(request, f"Nomenclador Turner del {n.fecha:%d/%m/%Y} cargado: {n.items.count()} análisis.")
    else:  # doble clic o confirmación repetida
        messages.info(request, "Ya estaba cargado.")
    return redirect("precios:subir_turner")
