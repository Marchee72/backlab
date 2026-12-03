import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db import transaction

from core.models import ArchivoSubido

from .lectores.turner_pdf import leer_turner_pdf
from .models import ItemTurner, NomencladorTurner, RelacionTurner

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


def costo_turner(codigo_factura: str, fecha: date) -> Costo:
    """Costo de derivar el código de factura (4 dígitos, ej. "0005") con el nomenclador vigente a `fecha`."""
    if not re.fullmatch(r'\d{4}', codigo_factura):
        raise ValueError(f'código de factura inválido: {codigo_factura!r} (se esperan 4 dígitos)')
    relacion = RelacionTurner.objects.filter(codigo_factura=codigo_factura).first()
    if relacion and not relacion.codigo_turner and relacion.costo_estimado is not None:
        return Costo(relacion.costo_estimado, 'ESTIMADO', '', False)  # importe cargado a mano
    n, aproximado = nomenclador_vigente(fecha)
    if n is None:
        return Costo(None, 'SIN_COSTO', '', False)
    items = n.items.order_by('orden')  # ABASEAR y ABASE comparten NBU: gana el primero del PDF
    if relacion and relacion.codigo_turner:
        item = items.filter(codigo=relacion.codigo_turner).first()
        return Costo(item.precio if item else None, 'MANUAL', relacion.codigo_turner, aproximado)
    if relacion and relacion.componentes:
        codigos = [c.strip() for c in relacion.componentes.split(',') if c.strip()]
        precios = {i.codigo: i.precio for i in items.filter(codigo__in=codigos).reverse()}  # con repetidos, el primero
        faltan = any(c not in precios for c in codigos)  # no se suma un conjunto parcial
        return Costo(None if faltan else sum(precios[c] for c in codigos), 'ESTIMADO', '', aproximado)
    item = items.filter(nbu='66' + codigo_factura).first()
    if item:
        return Costo(item.precio, 'NBU', item.codigo, aproximado)
    return Costo(None, 'SIN_COSTO', '', False)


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
