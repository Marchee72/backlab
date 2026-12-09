import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db import transaction

from core.models import ArchivoSubido

from .lectores.turner_pdf import leer_turner_pdf
from .models import CostoDerivacion, ItemTurner, NomencladorTurner, RelacionTurner, TipoAnalisis

LIMITE_LISTA = 50
PERFIL_LIPIDICO = ('C', 'HDL', 'LDL', 'TGL')  # colesterol total, HDL, LDL, triglicéridos


@dataclass(frozen=True)
class Costo:
    importe: Decimal | None
    tipo: str  # "MANUAL" | "ESTIMADO" | "NBU" | "SIN_COSTO"
    codigo_turner: str
    aproximado: bool


def nomenclador_vigente(fecha: date) -> tuple[NomencladorTurner | None, bool]:
    """(nomenclador vigente a `fecha`, aproximado). Antes del primero se usa el más antiguo, aproximado."""
    n = NomencladorTurner.objects.filter(fecha__lte=fecha).first()  # orden por defecto: el más nuevo
    if n is not None:
        return n, False
    n = NomencladorTurner.objects.last()
    return n, n is not None


def _indices(items) -> tuple[dict, dict]:
    """({código: ítem}, {nbu: ítem}) de ítems ordenados por `orden` (ABASEAR y ABASE comparten NBU: gana el primero del PDF).
    Se arman una vez por nomenclador: rehacerlos por prestación era lo más lento de Inicio y de Métricas."""
    por_codigo, por_nbu = {}, {}
    for i in items:
        por_codigo.setdefault(i.codigo, i)
        por_nbu.setdefault(i.nbu, i)
    return por_codigo, por_nbu


def _manual_vigente(costos, fecha: date):
    """Importe del costo manual vigente a `fecha`. `costos`: [(desde, importe)] del más nuevo al más viejo."""
    return next((importe for desde, importe in costos if desde <= fecha), None)


def _costo(codigo_factura: str, relacion, n, aproximado: bool, indices, manual=None) -> Costo:
    """Lógica única del costo. `indices`: `_indices` de los ítems del nomenclador `n`; `manual`: costo cargado a mano vigente."""
    if relacion and not relacion.codigo_turner and manual is not None:
        return Costo(manual, 'ESTIMADO', '', False)
    if n is None:
        return Costo(None, 'SIN_COSTO', '', False)
    por_codigo, por_nbu = indices
    if relacion and relacion.codigo_turner:
        item = por_codigo.get(relacion.codigo_turner)
        return Costo(item.precio if item else None, 'MANUAL', relacion.codigo_turner, aproximado)
    if relacion and relacion.componentes:
        codigos = [c.strip() for c in relacion.componentes.split(',') if c.strip()]
        faltan = any(c not in por_codigo for c in codigos)  # no se suma un conjunto parcial
        return Costo(None if faltan else sum(por_codigo[c].precio for c in codigos), 'ESTIMADO', '', aproximado)
    item = por_nbu.get('66' + codigo_factura)
    if item:
        return Costo(item.precio, 'NBU', item.codigo, aproximado)
    return Costo(None, 'SIN_COSTO', '', False)


def _validar(codigo_factura: str):
    if not re.fullmatch(r'\d{4}', codigo_factura):
        raise ValueError(f'código de factura inválido: {codigo_factura!r} (se esperan 4 dígitos)')


def tipos_propio() -> dict[str, list[tuple[date, bool]]]:
    """{código de factura: [(desde, propio)]} del más nuevo al más viejo, en una consulta."""
    tipos = defaultdict(list)
    for codigo, desde, propio in TipoAnalisis.objects.order_by('-desde').values_list('relacion__codigo_factura', 'desde', 'propio'):
        tipos[codigo].append((desde, propio))
    return tipos


def es_propio(tipos, codigo_factura: str, fecha: date) -> bool:
    """Si el laboratorio hacía ese análisis a `fecha` (`tipos`: de `tipos_propio`). Sin configurar: derivado."""
    return next((propio for desde, propio in tipos.get(codigo_factura, ()) if desde <= fecha), False)


def costo_turner(codigo_factura: str, fecha: date) -> Costo:
    """Costo de derivar el código de factura (4 dígitos, ej. "0005") con el nomenclador vigente a `fecha`."""
    _validar(codigo_factura)
    relacion = RelacionTurner.objects.filter(codigo_factura=codigo_factura).first()
    n, aproximado = nomenclador_vigente(fecha)
    costos = list(relacion.costos.order_by('-desde').values_list('desde', 'importe')) if relacion else []
    return _costo(codigo_factura, relacion, n, aproximado, _indices(n.items.order_by('orden') if n else []),
                  _manual_vigente(costos, fecha))


def costos_turner(pares) -> dict:
    """{(codigo_factura, fecha): Costo} igual a llamar costo_turner por par, con una consulta por nomenclador distinto."""
    pares = set(pares)
    for codigo, _ in pares:
        _validar(codigo)
    relaciones = {r.codigo_factura: r for r in RelacionTurner.objects.all()}
    costos = defaultdict(list)  # relacion_id -> [(desde, importe)] del más nuevo al más viejo
    for rel_id, desde, importe in CostoDerivacion.objects.order_by('-desde').values_list('relacion_id', 'desde', 'importe'):
        costos[rel_id].append((desde, importe))
    nomencladores = list(NomencladorTurner.objects.all())  # el más nuevo primero, como nomenclador_vigente

    def vigente(fecha):
        n = next((n for n in nomencladores if n.fecha <= fecha), None)
        return (n, False) if n else (nomencladores[-1], True) if nomencladores else (None, False)
    vigentes = {f: vigente(f) for f in {f for _, f in pares}}
    indices = {n.pk: _indices(n.items.order_by('orden')) for n in {n.pk: n for n, _ in vigentes.values() if n}.values()}  # una vez por nomenclador
    def manual(c, f):
        rel = relaciones.get(c)
        return _manual_vigente(costos[rel.pk], f) if rel else None
    return {(c, f): _costo(c, relaciones.get(c), *vigentes[f], indices[vigentes[f][0].pk] if vigentes[f][0] else ({}, {}), manual(c, f))
            for c, f in pares}


def vista_previa_turner(contenido: bytes) -> dict:
    """Lee el PDF y lo compara con el nomenclador anterior por código. No guarda nada."""
    fecha, filas, no_reconocidas = leer_turner_pdf(contenido)
    previa = {'fecha': fecha, 'filas': filas, 'no_reconocidas': no_reconocidas, 'existente': None,
              'anterior': None, 'cambiaron': [], 'n_cambiaron': 0, 'nuevos_lista': [], 'n_nuevos': 0,
              'ausentes_lista': [], 'n_ausentes': 0}
    previa['existente'] = NomencladorTurner.objects.filter(fecha=fecha).first()
    anterior = NomencladorTurner.objects.filter(fecha__lt=fecha).first()
    if anterior is None:
        return previa
    viejos = {}
    for i in anterior.items.order_by('-orden'):  # con códigos repetidos vale el primero del PDF
        viejos[i.codigo] = i
    nuevos = {}
    for f in reversed(filas):
        nuevos[f.codigo] = f
    cambiaron = [{'codigo': c, 'analisis': f.analisis, 'antes': viejos[c].precio, 'ahora': f.precio}
                 for c, f in nuevos.items() if c in viejos and viejos[c].precio != f.precio]
    altas = [f for c, f in nuevos.items() if c not in viejos]
    bajas = [i for c, i in viejos.items() if c not in nuevos]
    previa.update(
        anterior=anterior, n_cambiaron=len(cambiaron), cambiaron=cambiaron[:LIMITE_LISTA],
        n_nuevos=len(altas), nuevos_lista=sorted(altas, key=lambda f: f.orden)[:LIMITE_LISTA],
        n_ausentes=len(bajas), ausentes_lista=sorted(bajas, key=lambda i: i.orden)[:LIMITE_LISTA])
    return previa


def cargar_turner(contenido: bytes, archivo: ArchivoSubido | None = None, leido=None) -> tuple[NomencladorTurner, bool]:
    """Crea la versión del nomenclador. Devuelve (nomenclador, creado); si esa fecha ya estaba, no toca nada.
    `leido`: resultado de leer_turner_pdf(contenido), si el que llama ya lo tiene (leer el PDF tarda segundos)."""
    fecha, filas, _ = leido or leer_turner_pdf(contenido)
    with transaction.atomic():
        n, creado = NomencladorTurner.objects.get_or_create(fecha=fecha, defaults={'archivo': archivo})
        if creado:
            ItemTurner.objects.bulk_create([
                ItemTurner(nomenclador=n, codigo=f.codigo, analisis=f.analisis, precio=f.precio, nbu=f.nbu,
                           metodo=f.metodo, proceso=f.proceso, demora=f.demora, material=f.material,
                           condicion=f.condicion, orden=f.orden) for f in filas])
    return n, creado


def crear_relacion_perfil_lipidico() -> bool:
    """8298 (perfil lipídico) = suma de sus cuatro componentes en el nomenclador vigente. Solo si falta."""
    _, creada = RelacionTurner.objects.get_or_create(codigo_factura='8298', defaults={
        'componentes': ','.join(PERFIL_LIPIDICO), 'nota': 'estimado: suma de componentes'})
    return creada
