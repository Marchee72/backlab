from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from cobranza.lectores.factura_txt import FacturaLeida, leer_factura_txt
from cobranza.lectores.recibo_pdf import ReciboLeido, leer_recibos_pdf
from cobranza.models import DeduccionRecibo, Factura, Movimiento, Prestacion, Recibo
from control.models import Diferencia
from control.registro import cerrar_obsoletas, registrar
from core.templatetags.formatos import pesos
from precios.models import ExcepcionUB, ObraSocial
from precios.servicios import precio_esperado, ub_de, valor_ub


class FacturaExistente(Exception):
    """Ya hay una factura con ese número y profesional; falta confirmar el reemplazo."""


class ObraSocialDesconocida(Exception):
    """La obra social del archivo no está dada de alta."""


@dataclass
class VistaPreviaFactura:
    leida: FacturaLeida
    obra_social: ObraSocial | None
    existente: Factura | None
    controles: list[str]
    renglones_que_no_cierran: int


def _controles(total, cant_ordenes, cant_prestaciones, renglones) -> list[str]:
    """Problemas de totales y conteos; sirve a renglones leídos y a prestaciones guardadas."""
    problemas = []
    suma = sum((r.importe for r in renglones), Decimal("0"))
    if abs(suma - total) > settings.BACKLAB_TOLERANCIA:
        problemas.append(f"La suma de los renglones ({pesos(suma)}) no coincide con el total de la factura ({pesos(total)}).")
    if cant_prestaciones is not None and len(renglones) != cant_prestaciones:
        problemas.append(f"El pie dice {cant_prestaciones} prestaciones y hay {len(renglones)} renglones.")
    ordenes = len({r.orden for r in renglones})
    if cant_ordenes is not None and ordenes != cant_ordenes:
        problemas.append(f"El pie dice {cant_ordenes} órdenes y hay {ordenes} distintas.")
    return problemas


def _esperados(os_, renglones):
    """[(ub_esperada, importe_esperado)] por renglón; una consulta por (código, fecha) distintos."""
    cache = {}
    salida = []
    for r in renglones:
        k = ("66" + r.codigo, r.fecha)
        if k not in cache:
            cache[k] = (ub_de(os_, *k), precio_esperado(os_, *k), valor_ub(os_, r.fecha))
        salida.append(cache[k])
    return salida


def _no_cierra(importe, esperado) -> bool:
    return esperado is None or abs(importe - esperado) > settings.BACKLAB_TOLERANCIA


def vista_previa_factura(contenido: bytes) -> VistaPreviaFactura:
    leida = leer_factura_txt(contenido)
    os_ = ObraSocial.objects.filter(codigo=leida.os_codigo).first()
    existente = Factura.objects.filter(numero=leida.numero, profesional_codigo=leida.profesional_codigo).first()
    no_cierran = 0
    if os_:
        no_cierran = sum(
            _no_cierra(r.importe, e[1]) for r, e in zip(leida.renglones, _esperados(os_, leida.renglones)))
    return VistaPreviaFactura(
        leida, os_, existente,
        _controles(leida.total, leida.cant_ordenes, leida.cant_prestaciones, leida.renglones), no_cierran)


def _ub_txt(x) -> str:
    return "—" if x is None else f"{x:.2f}".replace(".", ",")


@transaction.atomic
def cargar_factura(archivo, reemplazar: bool = False) -> Factura:
    leida = leer_factura_txt(bytes(archivo.contenido))  # ArchivoInvalido: no se toca nada
    os_ = ObraSocial.objects.filter(codigo=leida.os_codigo).first()
    if os_ is None:
        raise ObraSocialDesconocida(f"Obra social {leida.os_codigo} desconocida.")
    existente = Factura.objects.filter(numero=leida.numero, profesional_codigo=leida.profesional_codigo).first()
    if existente and not reemplazar:
        raise FacturaExistente(f"La factura {leida.numero} ya existe.")
    campos = dict(
        profesional_nombre=leida.profesional_nombre, obra_social=os_, periodo=leida.periodo, hoja=leida.hoja,
        total=leida.total, cant_ordenes=leida.cant_ordenes, cant_prestaciones=leida.cant_prestaciones,
        a_cargo_afiliado=leida.a_cargo_afiliado, a_cargo_mutual=leida.a_cargo_mutual, archivo=archivo)
    if existente and existente.historica:  # el .TXT reemplaza a la fila del Excel: pasa a contar en métricas y plazos
        campos.update(historica=False, fecha_recepcion=timezone.localdate())
    if existente:
        for k, v in campos.items():
            setattr(existente, k, v)
        existente.save()
        existente.prestaciones.all().delete()
        factura = existente
    else:
        factura = Factura.objects.create(
            numero=leida.numero, profesional_codigo=leida.profesional_codigo,
            fecha_recepcion=timezone.localdate(), **campos)
    Prestacion.objects.bulk_create(
        Prestacion(factura=factura, renglon=i, fecha=r.fecha, orden=r.orden, afiliado=r.afiliado,
                   codigo=r.codigo, descripcion=r.descripcion, importe=r.importe)
        for i, r in enumerate(leida.renglones, 1))
    recalcular_factura(factura)
    vincular_movimientos_pendientes(factura)
    return factura


def recalcular_factura(factura: Factura) -> None:
    prestaciones = list(factura.prestaciones.all())
    limite = factura.fecha_recepcion + timedelta(days=settings.BACKLAB_DIAS_RECLAMO)
    vigentes = set()

    def reg(clave, tipo, descripcion, monto, **refs):
        vigentes.add(clave)
        registrar(clave, tipo, descripcion, monto, factura=factura, fecha_limite_reclamo=limite, **refs)

    for p, (ub, esperado, valor) in zip(prestaciones, _esperados(factura.obra_social, prestaciones)):
        p.ub_esperada, p.importe_esperado = ub, esperado
        base = f"{p.codigo} {p.descripcion}"
        if esperado is None:
            reg(f"SIN_PRECIO:{factura.id}:{p.renglon}", "SIN_PRECIO",
                f"{base}: facturado {pesos(p.importe)}, no hay precio esperado (falta U.B. o valor de U.B.)",
                None, prestacion=p)
        elif _no_cierra(p.importe, esperado):
            implicita = p.importe / valor if valor else None
            reg(f"PRECIO:{factura.id}:{p.renglon}", "PRECIO",
                f"{base}: facturado {pesos(p.importe)}, esperado {pesos(esperado)}. "
                f"U.B. implícita {_ub_txt(implicita)} (esperada {_ub_txt(ub)})",
                p.importe - esperado, prestacion=p)
    Prestacion.objects.bulk_update(prestaciones, ["ub_esperada", "importe_esperado"])

    problemas = _controles(factura.total, factura.cant_ordenes, factura.cant_prestaciones, prestaciones)
    if problemas:
        suma = sum((p.importe for p in prestaciones), Decimal("0"))
        reg(f"TOTAL:{factura.id}:", "TOTAL_FACTURA", " ".join(problemas), suma - factura.total)

    grupos = {}
    for p in prestaciones:
        grupos.setdefault((p.fecha, p.afiliado, p.codigo), []).append(p)
    for (fecha, afiliado, codigo), g in grupos.items():
        if len(g) > 1:
            repetido = sum((p.importe for p in g[1:]), Decimal("0"))
            reg(f"DUP:{factura.id}:{fecha.isoformat()}:{afiliado}:{codigo}", "DUPLICADO",
                f"{codigo} {g[0].descripcion} facturada {len(g)} veces el {fecha:%d/%m/%Y}: "
                f"{pesos(repetido)} repetidos", repetido, prestacion=g[1])

    for prefijo in (f"PRECIO:{factura.id}:", f"SIN_PRECIO:{factura.id}:", f"TOTAL:{factura.id}:", f"DUP:{factura.id}:"):
        cerrar_obsoletas(prefijo, vigentes)


class ExcepcionConflicto(Exception):
    """Ya hay una excepción con el mismo `desde` y otro valor: no se pisa en silencio."""


@transaction.atomic
def crear_excepcion_desde_diferencia(diferencia: Diferencia, usuario) -> ExcepcionUB:
    """Fija la U.B. implícita (o el precio) del código de la diferencia y recalcula las facturas afectadas."""
    p = diferencia.prestacion
    factura = p.factura
    os_ = factura.obra_social
    mas_antigua = factura.prestaciones.filter(codigo=p.codigo).order_by("fecha").first()
    desde = mas_antigua.fecha.replace(day=1)
    valor = valor_ub(os_, p.fecha)
    ub = (p.importe / valor).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) if valor else None
    # U.B. periódica (no cierra a 4 decimales): el importe facturado se fija tal cual
    if ub is not None and (ub * valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) == p.importe:
        datos = {"ub": ub}
    else:
        datos = {"precio_fijo": p.importe}
    previa = ExcepcionUB.objects.filter(obra_social=os_, codigo_nbu=p.codigo_nbu, desde=desde).first()
    if previa:
        if (previa.ub, previa.precio_fijo) != (datos.get("ub"), datos.get("precio_fijo")):
            valor = f"{previa.ub:.4f} U.B.".replace(".", ",") if previa.ub is not None else pesos(previa.precio_fijo)
            raise ExcepcionConflicto(
                f"Ya existe una excepción para {p.codigo} desde {desde:%d/%m/%Y} con {valor}; editala en Configuración")
        exc = previa  # idempotente: solo se recalcula
    else:
        exc = _guardar_excepcion(os_, p, desde, factura, datos, usuario)
    for f in Factura.objects.filter(obra_social=os_, periodo__gte=desde):
        recalcular_factura(f)
    return exc


def _guardar_excepcion(os_, p, desde, factura, datos, usuario):
    exc = ExcepcionUB(obra_social=os_, codigo_nbu=p.codigo_nbu, desde=desde,
                      nota=f"Creada desde factura {factura.numero}", **datos)
    if usuario is not None:
        exc._history_user = usuario
    exc._change_reason = f"Asistente de excepciones, factura {factura.numero}"
    exc.save()
    return exc


def marcar_error_ctb(diferencia: Diferencia, nota: str) -> None:
    if not nota or not nota.strip():
        raise ValueError("La nota es obligatoria")
    if diferencia.estado != "RECLAMADA":  # una reclamada no vuelve a pendiente
        diferencia.estado = "PENDIENTE"
    diferencia.nota = f"Error del CTB: {nota.strip()}"
    diferencia.save(update_fields=["estado", "nota"])


# ---------------------------------------------------------------- recibos

class ReciboExistente(Exception):
    """Ya hay un recibo de esa fecha y profesional; falta confirmar el reemplazo."""


@dataclass
class VistaPreviaRecibo:
    leido: ReciboLeido
    existente: Recibo | None
    renglones: list  # [(RenglonRecibo, Factura | None)]
    controles: list[str]


def _problemas_recibo(subtotal, total_retenciones, neto, deducciones):
    """[(tag, indice, tipo, descripcion, monto)] de deducciones y neto; sirve a lo leído y a lo guardado."""
    tol = settings.BACKLAB_TOLERANCIA
    problemas = []
    for i, d in enumerate(deducciones):
        if d.porcentaje is None:
            continue
        esperado = (subtotal * d.porcentaje / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if abs(d.importe - esperado) > tol:
            problemas.append(("DED", i, "DEDUCCION",
                              f"{d.concepto}: descontaron {pesos(d.importe)}, el {d.porcentaje}% del subtotal es {pesos(esperado)}",
                              d.importe - esperado))
    suma = sum((d.importe for d in deducciones), Decimal("0"))
    if abs(subtotal - total_retenciones - neto) > tol or abs(suma - total_retenciones) > tol:
        problemas.append(("NETO", None, "DEDUCCION",
                          f"El neto ({pesos(neto)}) no cierra: subtotal {pesos(subtotal)}, retenciones {pesos(total_retenciones)}, "
                          f"suma de deducciones {pesos(suma)}", subtotal - total_retenciones - neto))
    return problemas


def _tipo_movimiento(concepto: str) -> str:
    return "REAJUSTE" if "REAJ" in concepto.upper() else "PAGO"


def vista_previa_recibos(contenido: bytes) -> list[VistaPreviaRecibo]:
    previas = []
    for r in leer_recibos_pdf(contenido):
        facturas = {f.numero: f for f in Factura.objects.filter(
            profesional_codigo=r.profesional_codigo, numero__in={x.remito for x in r.renglones})}
        previas.append(VistaPreviaRecibo(
            r, Recibo.objects.filter(fecha=r.fecha, profesional_codigo=r.profesional_codigo).first(),
            [(x, facturas.get(x.remito)) for x in r.renglones],
            [p[3] for p in _problemas_recibo(r.subtotal, r.total_retenciones, r.neto, r.deducciones)]))
    return previas


@transaction.atomic
def cargar_recibos(archivo, reemplazar: bool = False) -> list[Recibo]:
    leidos = leer_recibos_pdf(bytes(archivo.contenido))  # ArchivoInvalido: no se toca nada
    recibos = []
    for r in leidos:
        existente = Recibo.objects.filter(fecha=r.fecha, profesional_codigo=r.profesional_codigo).first()
        if existente and not reemplazar:
            raise ReciboExistente(f"El recibo del {r.fecha:%d/%m/%Y} ya existe.")
        campos = dict(numero=r.numero, profesional_nombre=r.profesional_nombre, subtotal=r.subtotal,
                      total_retenciones=r.total_retenciones, neto=r.neto, archivo=archivo)
        if existente:
            for k, v in campos.items():
                setattr(existente, k, v)
            existente.save()
            existente.deducciones.all().delete()
            existente.movimientos.all().delete()
            recibo = existente
        else:
            recibo = Recibo.objects.create(fecha=r.fecha, profesional_codigo=r.profesional_codigo, **campos)
        DeduccionRecibo.objects.bulk_create(
            DeduccionRecibo(recibo=recibo, concepto=d.concepto, porcentaje=d.porcentaje, importe=d.importe)
            for d in r.deducciones)
        facturas = {f.numero: f for f in Factura.objects.filter(
            profesional_codigo=r.profesional_codigo, numero__in={x.remito for x in r.renglones})}
        Movimiento.objects.bulk_create(
            Movimiento(factura=facturas.get(x.remito), remito=x.remito, profesional_codigo=r.profesional_codigo,
                       os_codigo=x.os_codigo, tipo=_tipo_movimiento(x.concepto), fecha=r.fecha, importe=x.liquidado,
                       porcentaje=x.porcentaje, concepto=x.concepto, recibo=recibo)
            for x in r.renglones)
        controlar_recibo(recibo)
        recibos.append(recibo)
    return recibos


def controlar_recibo(recibo: Recibo) -> None:
    """PCT, REMITO, DED y NETO del recibo. Las claves usan el id del recibo y el renglón, no el del movimiento,
    para que los estados sobrevivan a un reemplazo (que recrea los movimientos). El plazo de reclamo corre desde
    la fecha del recibo."""
    vigentes = set()
    limite = recibo.fecha + timedelta(days=settings.BACKLAB_DIAS_RECLAMO)

    def reg(clave, tipo, descripcion, monto, **refs):
        vigentes.add(clave)
        registrar(clave, tipo, descripcion, monto, recibo=recibo, fecha_limite_reclamo=limite, **refs)

    for i, m in enumerate(recibo.movimientos.select_related("factura").order_by("id")):
        f = m.factura
        if f is None:
            reg(f"REMITO:{recibo.id}:{i}:", "REMITO_SIN_FACTURA",
                f"Recibo del {recibo.fecha:%d/%m/%Y}: se pagaron {pesos(m.importe)} del remito {m.remito} "
                f"y no hay factura cargada con ese número", m.importe, factura=None)
        elif m.porcentaje is not None and m.tipo == "PAGO":  # un reajuste es un monto parcial: no se controla
            esperado = (f.total * m.porcentaje / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if abs(m.importe - esperado) > settings.BACKLAB_TOLERANCIA:
                reg(f"PCT:{recibo.id}:{i}:", "PORCENTAJE_RECIBO",
                    f"Remito {m.remito}: liquidado {pesos(m.importe)}, el {m.porcentaje}% de {pesos(f.total)} es {pesos(esperado)}",
                    m.importe - esperado, factura=f)
    for tag, i, tipo, desc, monto in _problemas_recibo(
            recibo.subtotal, recibo.total_retenciones, recibo.neto, list(recibo.deducciones.order_by("id"))):
        reg(f"{tag}:{recibo.id}:" + ("" if i is None else f"{i}:"), tipo, desc, monto)
    for prefijo in ("PCT", "REMITO", "DED", "NETO"):
        cerrar_obsoletas(f"{prefijo}:{recibo.id}:", vigentes)


def vincular_movimientos_pendientes(factura: Factura) -> int:
    """Asigna los movimientos sin factura con su remito y profesional; re-controla los recibos de la factura
    (cierra REMITO de lo vinculado y revisa el porcentaje contra el total actual)."""
    n = Movimiento.objects.filter(
        factura=None, remito=factura.numero, profesional_codigo=factura.profesional_codigo).update(factura=factura)
    for recibo in Recibo.objects.filter(movimientos__factura=factura).distinct():
        controlar_recibo(recibo)
    return n
