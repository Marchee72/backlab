from datetime import date, timedelta

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.errores import ArchivoInvalido
from core.models import ArchivoSubido
from core.utiles import entero, mes as _mes
from precios.models import ObraSocial, VersionNBU

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from control.models import Diferencia
from precios.servicios import valor_ub
from precios.turner import es_propio, tipos_propio

from .cargas import (
    ExcepcionConflicto, FacturaExistente, ObraSocialDesconocida, ReciboExistente, cargar_factura, cargar_recibos, crear_excepcion_desde_diferencia, marcar_error_ctb,
    vista_previa_factura, vista_previa_recibos)
from .estados import ETIQUETAS, estado_de, parsear_importe
from .models import Factura, Movimiento, Prestacion, Recibo

MAX_BYTES = 2_000_000


class _Deshacer(Exception):
    """Señal privada para revertir el lote entero; un ValueError real no se confunde con ella."""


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
    return [n for i in request.POST.getlist("archivo") + request.GET.getlist("archivo") if (n := entero(i)) is not None]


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
    a = ArchivoSubido.objects.filter(pk=entero(request.POST.get("crear")) or 0, tipo=ArchivoSubido.FACTURA).first()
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
    cargadas, errores, ya = [], [], 0
    try:
        with transaction.atomic():  # todo el lote o nada
            for a in ArchivoSubido.objects.filter(pk__in=ids, tipo=ArchivoSubido.FACTURA).order_by("pk"):
                reemplazar = request.POST.get(f"reemplazar_{a.pk}") == "1"
                try:
                    cargadas.append(cargar_factura(a, reemplazar=reemplazar))
                except (FacturaExistente, IntegrityError) as e:
                    if Factura.objects.filter(archivo=a).exists():  # doble clic o confirmación repetida
                        ya += 1
                    else:
                        errores.append(f"{e} Marcá «Reemplazar» para volver a cargarla.")
                except (ObraSocialDesconocida, ArchivoInvalido) as e:
                    errores.append(str(e))
            if errores:
                raise _Deshacer  # deshace las que sí se pudieron
    except _Deshacer:
        return _previa(request, ids, errores)
    if ya:
        messages.info(request, "Ya estaba cargado.")
    for f in cargadas:
        n = f.diferencias.exclude(estado="RESUELTA").count()
        messages.success(
            request, f"Factura {f.numero} de {f.obra_social.nombre} cargada: {f.prestaciones.count()} prestaciones, {n} diferencias")
    if len(cargadas) == 1:
        return redirect("cobranza:factura", pk=cargadas[0].pk)
    if cargadas:
        periodos = sorted(f.periodo for f in cargadas)
        return redirect(f"{reverse('cobranza:facturas')}?desde={periodos[0]:%Y-%m}&hasta={periodos[-1]:%Y-%m}")
    return redirect("cobranza:facturas")


def _filas(factura):
    """Diferencias PRECIO abiertas agrupadas por (código, U.B. implícita a 4 decimales)."""
    difs = (Diferencia.objects.filter(factura=factura, tipo="PRECIO").exclude(estado="RESUELTA")
            .select_related("prestacion").order_by("prestacion__codigo", "prestacion__fecha", "prestacion__renglon"))
    filas, valores = {}, {}
    for d in difs:
        p = d.prestacion
        if p.fecha not in valores:  # una consulta por fecha, no por renglón
            valores[p.fecha] = valor_ub(factura.obra_social, p.fecha)
        valor = valores[p.fecha]
        impl = (p.importe / valor).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) if valor else None
        f = filas.setdefault((p.codigo, impl), {
            "codigo": p.codigo, "descripcion": p.descripcion, "cantidad": 0, "ub_esperada": p.ub_esperada,
            "ub_implicita": impl, "nota": d.nota, "difs": []})
        f["cantidad"] += 1
        f["difs"].append(d)
    return list(filas.values())


def _fila(request, factura, codigo):
    """La fila que eligió el usuario (campo `ub`); sin él, la primera del código."""
    filas = [f for f in _filas(factura) if f["codigo"] == codigo]
    ub = request.POST.get("ub", "")
    for f in filas:
        if ub and f["ub_implicita"] is not None and f["ub_implicita"] == Decimal(ub):
            return f
    return filas[0] if filas and not ub else None


def facturas(request):
    g = request.GET
    desde, hasta = _mes(g.get("desde", "")), _mes(g.get("hasta", ""))
    qs = Factura.objects.select_related("obra_social").prefetch_related("movimientos")
    if desde:
        qs = qs.filter(periodo__gte=desde)
    if hasta:
        qs = qs.filter(periodo__lt=(hasta + timedelta(days=32)).replace(day=1))
    if g.get("grupo"):
        qs = qs.filter(obra_social__grupo=g["grupo"])
    hoy = timezone.localdate()
    filas = [(f, estado_de(f, hoy)) for f in qs.order_by("-periodo", "-numero")]
    if g.get("estado") in ETIQUETAS:
        filas = [(f, e) for f, e in filas if e.estado == g["estado"]]
    totales = {k: sum((getattr(e, k) for _, e in filas), Decimal(0)) for k in ("cobrado", "saldo")}
    totales["total"] = sum((f.total for f, _ in filas), Decimal(0))
    return render(request, "cobranza/facturas.html", {
        "filas": filas, "totales": totales, "estados": ETIQUETAS, "f": g,
        "n_filtros": sum(bool(g.get(k)) for k in ("desde", "hasta", "grupo")),
        "grupos": ObraSocial.objects.order_by("grupo").values_list("grupo", flat=True).distinct()})


def factura(request, pk):
    f = get_object_or_404(Factura.objects.select_related("obra_social").prefetch_related("movimientos__creado_por"), pk=pk)
    tipos = tipos_propio()
    prestaciones = list(f.prestaciones.all())
    for p in prestaciones:
        p.propio = es_propio(tipos, p.codigo, p.fecha)
    return render(request, "cobranza/factura_detalle.html", {
        "factura": f, "grupos": _filas(f), "estado": estado_de(f, timezone.localdate()),
        "movimientos": f.movimientos.all(), "prestaciones": prestaciones,
        "tipos": ("REAJUSTE", "DEBITO", "AJUSTE")})


@require_POST
def alternar_derivada(request, pk, renglon):
    """Marca (`derivada=1`) o desmarca que un análisis propio de este renglón se derivó (falla de equipo, falta de reactivo).
    Fija el valor pedido, no lo invierte: reenviar el formulario no deshace la marca."""
    p = get_object_or_404(Prestacion, factura_id=pk, renglon=renglon)
    p.derivada = request.POST.get("derivada") == "1"
    p.save(update_fields=["derivada"])
    return redirect(reverse("cobranza:factura", args=[pk]) + "#renglones")


@require_POST
def movimiento(request, pk):
    f = get_object_or_404(Factura, pk=pk)
    p = request.POST
    errores = []
    if p.get("tipo") not in ("REAJUSTE", "DEBITO", "AJUSTE"):
        errores.append("Elegí un tipo de movimiento: reajuste, débito o ajuste.")
    try:
        fecha = date.fromisoformat(p.get("fecha", ""))
    except ValueError:
        errores.append("La fecha no es válida.")
    try:
        importe = parsear_importe(p.get("importe", ""))
        if p.get("tipo") == "DEBITO" and importe < 0:
            errores.append("Un débito se carga con importe positivo.")
    except ValueError as e:
        errores.append(str(e))
    nota = p.get("nota", "").strip()
    if not nota:
        errores.append("La nota es obligatoria: explicá de dónde sale el movimiento.")
    if errores:
        for e in errores:
            messages.error(request, e)
    else:
        Movimiento.objects.create(
            factura=f, remito=f.numero, profesional_codigo=f.profesional_codigo, os_codigo=f.obra_social.codigo,
            tipo=p["tipo"], fecha=fecha, importe=importe, nota=nota, creado_por=request.user)
        messages.success(request, "Movimiento cargado.")
    return redirect("cobranza:factura", pk=pk)


@require_POST
def factura_datos(request, pk):
    f = get_object_or_404(Factura, pk=pk)
    try:
        nueva = date.fromisoformat(request.POST.get("fecha_recepcion", ""))
    except ValueError:
        messages.error(request, "La fecha de recepción no es válida.")
        return redirect("cobranza:factura", pk=pk)
    with transaction.atomic():
        anterior = f.fecha_recepcion
        f.observaciones = request.POST.get("observaciones", "").strip()
        f.fecha_recepcion = nueva
        f.save(update_fields=["observaciones", "fecha_recepcion"])
        if nueva != anterior:
            messages.success(
                request, f"Fecha de recepción cambiada de {anterior:%d/%m/%Y} a {nueva:%d/%m/%Y} por {request.user.get_username()}.")
        else:
            messages.success(request, "Datos guardados.")
    return redirect("cobranza:factura", pk=pk)


@require_POST
def crear_excepcion(request, pk, codigo):
    f = get_object_or_404(Factura, pk=pk)
    try:
        fila = _fila(request, f, codigo)
    except InvalidOperation:
        fila = None
    if fila is None:
        messages.error(request, f"No hay renglones del código {codigo} que no cierren.")
    else:
        try:
            exc = crear_excepcion_desde_diferencia(fila["difs"][0], request.user)
        except ExcepcionConflicto as e:
            messages.error(request, str(e))
        else:
            dato = f"{exc.ub:.4f}".replace(".", ",") + " U.B." if exc.ub is not None else "precio fijo"
            messages.success(request, f"Excepción creada para {codigo} ({dato}, desde {exc.desde:%d/%m/%Y}). Se recalcularon las facturas de {f.obra_social.nombre}.")
    return redirect("cobranza:factura", pk=f.pk)


@require_POST
def error_ctb(request, pk, codigo):
    f = get_object_or_404(Factura, pk=pk)
    nota = request.POST.get("nota", "").strip()
    try:
        fila = _fila(request, f, codigo)
    except InvalidOperation:
        fila = None
    if not nota:
        messages.error(request, "Escribí una nota para marcar el error del CTB.")
    elif fila is None:
        messages.error(request, f"No hay renglones del código {codigo} que no cierren.")
    else:
        for d in fila["difs"]:
            marcar_error_ctb(d, nota)
        messages.success(request, f"{len(fila['difs'])} renglón(es) del código {codigo} marcados como error del CTB.")
    return redirect("cobranza:factura", pk=f.pk)


def subir_recibo(request):
    errores = []
    if request.method == "POST":
        archivos = request.FILES.getlist("archivos")
        if not archivos:
            errores.append("Elegí al menos un archivo PDF.")
        validos = []
        for f in archivos:
            contenido = f.read(MAX_BYTES + 1)
            try:
                if len(contenido) > MAX_BYTES:
                    raise ArchivoInvalido("el archivo es demasiado grande para ser un recibo")
                vista_previa_recibos(contenido)
            except ArchivoInvalido as e:
                errores.append(f"{f.name}: {e}")
            else:
                validos.append(ArchivoSubido(
                    tipo=ArchivoSubido.RECIBO, nombre=f.name, contenido=contenido, subido_por=request.user))
        if not errores:  # un archivo ilegible rechaza todo el envío: no se guarda nada
            ArchivoSubido.objects.bulk_create(validos)
            return _previa_recibo(request, [a.id for a in validos])
    return render(request, "cobranza/subir_recibo.html", {"errores": errores})


def vista_previa_recibo(request):
    return _previa_recibo(request, _ids(request))


def _previa_recibo(request, ids, errores=()):
    items = []
    for a in ArchivoSubido.objects.filter(pk__in=ids, tipo=ArchivoSubido.RECIBO).order_by("pk"):
        try:
            items.append({"archivo": a, "previas": vista_previa_recibos(bytes(a.contenido))})
        except ArchivoInvalido as e:
            items.append({"archivo": a, "invalido": str(e)})
    return render(request, "cobranza/vista_previa_recibo.html", {"items": items, "errores": errores})


@require_POST
def confirmar_recibo(request):
    ids = _ids(request)
    cargados, errores, ya = [], [], 0
    try:
        with transaction.atomic():  # todo el lote o nada
            for a in ArchivoSubido.objects.filter(pk__in=ids, tipo=ArchivoSubido.RECIBO).order_by("pk"):
                try:
                    cargados += cargar_recibos(a, reemplazar=request.POST.get(f"reemplazar_{a.pk}") == "1")
                except (ReciboExistente, IntegrityError) as e:
                    if Recibo.objects.filter(archivo=a).exists():  # doble clic o confirmación repetida
                        ya += 1
                    else:
                        errores.append(f"{e} Marcá «Reemplazar» para volver a cargarlo.")
                except ArchivoInvalido as e:
                    errores.append(str(e))
            if errores:
                raise _Deshacer  # deshace los que sí se pudieron
    except _Deshacer:
        return _previa_recibo(request, ids, errores)
    if ya:
        messages.info(request, "Ya estaba cargado.")
    for r in cargados:
        con_factura = r.movimientos.exclude(factura=None).count()
        messages.success(
            request, f"Recibo del {r.fecha:%d/%m/%Y} cargado: {r.movimientos.count()} movimientos, "
                     f"{con_factura} con factura encontrada, {r.diferencias.exclude(estado='RESUELTA').count()} diferencias")
    return redirect("inicio")
