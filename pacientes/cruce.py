import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from cobranza.estados import estado_de
from cobranza.models import Factura, Prestacion
from control.models import Diferencia
from control.registro import cerrar_obsoletas, registrar

CENTAVO = Decimal("0.01")


@dataclass
class Cruce:
    estado: str  # ENCONTRADO | PROBABLE | NO_ENCONTRADO | SIN_AUTORIZACION | MANUAL
    prestaciones: list = field(default_factory=list)
    factura: Factura | None = None
    liquidado: Decimal = Decimal(0)
    cobrado: Decimal = Decimal(0)
    pendiente: Decimal = Decimal(0)


def normalizar(texto: str) -> str:
    """Solo dígitos, sin ceros a la izquierda."""
    return re.sub(r"\D", "", texto or "").lstrip("0")


def construir_indice(pacientes) -> dict:
    """{(obra_social_id, orden normalizada): [Prestacion]} con una sola consulta (más los movimientos)."""
    indice = defaultdict(list)
    qs = Prestacion.objects.filter(factura__obra_social_id__in={p.obra_social_id for p in pacientes}) \
        .select_related("factura").prefetch_related("factura__movimientos")
    for pr in qs:
        indice[(pr.factura.obra_social_id, normalizar(pr.orden))].append(pr)
    return indice


def _buscar(p, indice):
    manual = normalizar(p.orden_manual)
    if manual:
        return "MANUAL", indice.get((p.obra_social_id, manual), [])
    aut = normalizar(p.autorizacion)
    if not aut:
        return "SIN_AUTORIZACION", []
    claves = [aut]
    if len(aut) > 6:  # regla ULTIMOS6, después de IGUAL
        claves.append(normalizar(aut[-6:]))
    for k in claves:
        if indice.get((p.obra_social_id, k)):
            return "ENCONTRADO", indice[(p.obra_social_id, k)]
    return "NO_ENCONTRADO", []


def cruzar(p, indice=None) -> Cruce:
    if indice is None:
        indice = construir_indice([p])
    estado, prs = _buscar(p, indice)
    if not prs:
        return Cruce("NO_ENCONTRADO" if estado == "MANUAL" else estado)
    facturas = {pr.factura_id: pr.factura for pr in prs}
    if len(facturas) > 1:  # una persona decide: nunca se elige en silencio
        return Cruce("PROBABLE", prs)
    [f] = facturas.values()
    liquidado = sum((pr.importe for pr in prs), Decimal(0))
    cobrado = (liquidado * estado_de(f, timezone.localdate()).porcentaje_cobrado).quantize(CENTAVO, ROUND_HALF_UP)
    return Cruce(estado, prs, f, liquidado, cobrado, liquidado - cobrado)


@transaction.atomic
def cerrar_presentacion(pres) -> int:
    """Se puede repetir: registra los no encontrados y resuelve los que ya aparecieron."""
    pres.cerrada = True
    pres.save(update_fields=["cerrada"])
    pacientes = list(pres.pacientes.select_related("obra_social"))
    indice = construir_indice(pacientes)
    hoy = timezone.localdate()
    faltan = 0
    for p in pacientes:
        clave = f"PACIENTE:{p.id}:"
        c = cruzar(p, indice)
        if c.estado == "NO_ENCONTRADO":
            faltan += 1
            previo = Diferencia.objects.filter(clave=clave).values_list("fecha_limite_reclamo", flat=True).first()
            registrar(clave, "PACIENTE_NO_ENCONTRADO",
                      f"Paciente presentado sin factura: autorización {p.orden_manual or p.autorizacion} ({p.obra_social.nombre})",
                      p.total_presentado, paciente=p,
                      fecha_limite_reclamo=previo or hoy + timedelta(days=settings.BACKLAB_DIAS_RECLAMO))
        elif c.estado in ("ENCONTRADO", "MANUAL", "PROBABLE"):
            cerrar_obsoletas(clave, set())
    return faltan
