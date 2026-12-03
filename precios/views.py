from decimal import Decimal
from urllib.parse import urlencode

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.errores import ArchivoInvalido
from core.models import ArchivoSubido

from pacientes.derivaciones import normalizar

from .models import ObraSocial, PracticaNBU
from .servicios import precio_esperado, ub_de, valor_ub, versiones_nbu
from .turner import cargar_turner, vista_previa_turner

LIMITE_RESULTADOS = 30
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


def presupuesto(request):
    """Presupuesto para particulares: sin estado, la selección viaja en `?c=` repetido (URL compartible)."""
    os = ObraSocial.objects.get(codigo="PARTICULAR")
    hoy = timezone.localdate()
    q = request.GET.get("q", "").strip()
    elegidos, desconocidos = [], []
    for c in request.GET.getlist("c"):
        c = "66" + c if len(c) == 4 else c  # código de factura -> NBU
        if c in elegidos or c in desconocidos:
            continue
        conocido = PracticaNBU.objects.filter(codigo=c).exists() or ub_de(os, c, hoy) is not None
        (elegidos if conocido else desconocidos).append(c)

    def url(codigos):
        return "?" + urlencode([("c", c) for c in codigos] + ([("q", q)] if q else []))

    valor = valor_ub(os, hoy)
    filas, total = [], Decimal(0)
    for c in elegidos:
        p = (PracticaNBU.objects.filter(codigo=c, version=os.version_nbu).first()
             or PracticaNBU.objects.filter(codigo=c).first())  # None: solo existe como excepción de U.B.
        ub, precio = ub_de(os, c, hoy), precio_esperado(os, c, hoy)
        if precio is not None:
            total += precio
        filas.append({"codigo": c, "descripcion": p.descripcion if p else "", "ub": ub, "precio": precio,
                      "quitar": url([x for x in elegidos if x != c])})
    resultados = []
    if q:
        # ponytail: filtra en Python (la normalización sin tildes no existe en SQLite); ok para miles de filas
        nq = normalizar(q)
        vistos = set()
        for version in versiones_nbu(os):  # la más cercana gana, igual que en los precios
            for p in PracticaNBU.objects.filter(version=version).order_by("codigo"):
                if p.codigo in vistos:
                    continue
                vistos.add(p.codigo)
                if p.codigo.startswith(q) or all(w in normalizar(p.descripcion) for w in nq.split()):
                    resultados.append({"codigo": p.codigo, "descripcion": p.descripcion,
                                       "elegido": p.codigo in elegidos, "agregar": url(elegidos + [p.codigo])})
        resultados = sorted(resultados, key=lambda r: r["codigo"])[:LIMITE_RESULTADOS]
    return render(request, "precios/presupuesto.html", {
        "q": q, "elegidos": elegidos, "filas": filas, "total": total, "sin_valor": valor is None,
        "desconocidos": desconocidos, "resultados": resultados, "hoy": hoy,
    })
