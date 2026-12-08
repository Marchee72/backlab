from decimal import Decimal
from urllib.parse import urlencode

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.errores import ArchivoInvalido
from core.models import ArchivoSubido
from core.utiles import entero

from pacientes.derivaciones import normalizar

from .models import ObraSocial, PracticaNBU
from .servicios import precio_esperado, ub_de, valor_ub, versiones_nbu
from .turner import cargar_turner, vista_previa_turner

LIMITE_RESULTADOS = 30
MAX_SELECCION = 100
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
    a = ArchivoSubido.objects.filter(pk=entero(request.POST.get("archivo")) or 0, tipo=ArchivoSubido.TURNER).first()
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


def _nbu(codigo):
    return "66" + codigo if len(codigo) == 4 else codigo  # código de factura -> NBU


def _descripcion(os, codigo, fecha):
    for version in versiones_nbu(os, fecha):  # la más cercana, igual que en el precio
        d = PracticaNBU.objects.filter(version=version, codigo=codigo).values_list("descripcion", flat=True).first()
        if d is not None:
            return d
    return PracticaNBU.objects.filter(codigo=codigo).values_list("descripcion", flat=True).first() or ""  # fuera de la cadena


def presupuesto(request):
    """Presupuesto para particulares: sin estado, la selección viaja en `?c=` repetido (URL compartible)."""
    os = ObraSocial.objects.filter(codigo="PARTICULAR").first()
    if os is None:  # la crea cargar_datos_iniciales, no una migración
        return render(request, "precios/presupuesto.html", {"sin_os": True})
    hoy = timezone.localdate()
    q = request.GET.get("q", "").strip()
    ubs, desconocidos = {}, []  # ubs: código -> U.B. (None si solo existe en otra versión)
    for c in request.GET.getlist("c"):
        if len(ubs) + len(desconocidos) >= MAX_SELECCION:
            break
        c = _nbu(c)
        if c in ubs or c in desconocidos:
            continue
        ub = ub_de(os, c, hoy)
        if ub is not None or PracticaNBU.objects.filter(codigo=c).exists():
            ubs[c] = ub
        else:
            desconocidos.append(c)
    elegidos = list(ubs)

    def url(codigos):
        return "?" + urlencode([("c", c) for c in codigos] + ([("q", q)] if q else []))

    valor = valor_ub(os, hoy)
    filas, total = [], Decimal(0)
    for c, ub in ubs.items():
        precio = precio_esperado(os, c, hoy)
        if precio is not None:
            total += precio
        filas.append({"codigo": c, "descripcion": _descripcion(os, c, hoy), "ub": ub, "precio": precio,
                      "quitar": url([x for x in elegidos if x != c])})
    resultados, truncado = [], False
    if q:
        # ponytail: filtra en Python (la normalización sin tildes no existe en SQLite); ok para miles de filas
        nq, qc = normalizar(q), _nbu(q)
        vistos = set()
        for version in versiones_nbu(os, hoy):  # la más cercana gana, igual que en los precios
            for p in PracticaNBU.objects.filter(version=version).order_by("codigo"):
                if p.codigo in vistos:
                    continue
                vistos.add(p.codigo)
                if p.codigo.startswith((qc, q)) or all(w in normalizar(p.descripcion) for w in nq.split()):
                    resultados.append({"codigo": p.codigo, "descripcion": p.descripcion,
                                       "elegido": p.codigo in ubs, "agregar": url(elegidos + [p.codigo])})
        resultados.sort(key=lambda r: r["codigo"])
        truncado = len(resultados) > LIMITE_RESULTADOS
        resultados = resultados[:LIMITE_RESULTADOS]
    return render(request, "precios/presupuesto.html", {
        "q": q, "elegidos": elegidos, "filas": filas, "total": total, "sin_valor": valor is None,
        "desconocidos": desconocidos, "os": os, "resultados": resultados, "truncado": truncado, "hoy": hoy,
    })
