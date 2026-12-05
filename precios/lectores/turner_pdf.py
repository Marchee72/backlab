import io
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

import pdfplumber

from core.errores import ArchivoInvalido

FECHA = re.compile(r'Fecha\s+(\d{1,2})/(\d{1,2})/(\d{4})')
COLUMNAS = ['analisis', 'codigo', 'precio', 'metodo', 'proceso', 'demora', 'material', 'condicion', 'nbu']


@dataclass(frozen=True)
class FilaTurner:
    codigo: str
    analisis: str
    precio: Decimal
    nbu: str
    metodo: str
    proceso: str
    demora: str
    material: str
    condicion: str
    orden: int


def _cortes(titulos: dict[str, dict]) -> list[float]:
    """x donde empieza cada columna a partir de los títulos de la página (el texto de los datos no está
    centrado como el título: codigo y metodo arrancan a la izquierda, precio y demora cierran a la derecha)."""
    t = titulos
    return [t['CODIGO']['x0'] - 15, t['PRECIO']['x0'] - 8, t['PRECIO']['x1'] + 4, t['PROCESO']['x0'] - 12,
            t['DEM']['x0'] - 8, t['DEM']['x1'] + 4, t['CONDICION']['x0'] - 6, t['NBU']['x0'] - 20]


def _renglones(palabras):
    """Agrupa palabras en renglones por altura (tolerancia 2 pt)."""
    renglones = []
    for w in sorted(palabras, key=lambda w: (w['top'], w['x0'])):
        if renglones and abs(w['top'] - renglones[-1][0]) <= 2:
            renglones[-1][1].append(w)
        else:
            renglones.append((w['top'], [w]))
    return [sorted(ws, key=lambda w: w['x0']) for _, ws in renglones]


def _numero(texto: str) -> Decimal:
    return Decimal(texto.replace('.', '').replace(',', '.'))


def leer_turner_pdf(contenido: bytes) -> tuple[date, list[FilaTurner], list[str]]:
    """(fecha del encabezado, filas, renglones no reconocidos). Lee por columnas según los títulos de cada página."""
    fecha, filas, sueltos = None, [], []
    try:
        with pdfplumber.open(io.BytesIO(contenido)) as pdf:
            for numero, pagina in enumerate(pdf.pages, 1):
                palabras = [dict(w, text=w['text'].replace('\xad', '-')) for w in pagina.extract_words()]
                titulos = {w['text']: w for w in palabras if w['top'] < 60}
                if fecha is None and (m := FECHA.search(' '.join(w['text'] for w in palabras if w['top'] < 60))):
                    d, mes, a = map(int, m.groups())
                    fecha = date(a, mes, d)
                if not all(k in titulos for k in ('ANALISIS', 'CODIGO', 'PRECIO', 'PROCESO', 'DEM', 'CONDICION', 'NBU')):
                    n = len(_renglones([w for w in palabras if w['top'] > 60 and w['top'] < pagina.height - 40]))
                    if n:  # una página con texto y sin títulos no se descarta en silencio
                        sueltos.append(f'Página {numero}: sin encabezado de tabla, {n} renglones no leídos')
                    continue
                cortes = _cortes(titulos)
                base = titulos['DEM']['bottom'] + 12  # debajo del título de dos renglones (DEM / DIA)
                for renglon in _renglones([w for w in palabras if base < w['top'] < pagina.height - 40]):  # el pie (Nota, direcciones, página) no es dato
                    celdas = [[] for _ in COLUMNAS]
                    for w in renglon:
                        celdas[sum(w['x0'] >= c for c in cortes)].append(w['text'])
                    c = dict(zip(COLUMNAS, (' '.join(x) for x in celdas)))
                    try:
                        if (not c['codigo'] or ' ' in c['codigo'] or len(c['codigo']) > 30 or not c['analisis']
                                or not (c['nbu'] == '' or re.fullmatch(r'\d{6}', c['nbu']))):
                            raise ValueError
                        precio = _numero(c['precio'])
                    except (ValueError, InvalidOperation):
                        sueltos.append(' '.join(w['text'] for w in renglon))
                        continue
                    filas.append(FilaTurner(
                        codigo=c['codigo'], analisis=c['analisis'][:255], precio=precio, nbu=c['nbu'].replace(' ', ''),
                        metodo=c['metodo'][:120], proceso=c['proceso'][:60], demora=c['demora'][:20],
                        material=c['material'][:120], condicion=c['condicion'][:60], orden=len(filas) + 1))
    except Exception as e:  # pdfminer lanza varios tipos según cómo esté roto el archivo
        raise ArchivoInvalido('El archivo no es un PDF legible') from e
    if fecha is None or not filas:
        raise ArchivoInvalido('No parece el nomenclador Turner: falta la fecha o no hay análisis con precio')
    return fecha, filas, sueltos
