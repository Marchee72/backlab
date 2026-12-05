import io
import re
from decimal import Decimal

import pdfplumber

from core.errores import ArchivoInvalido

# código (66xxxx, o xxxx en el formato 2023) ... número con coma decimal al final del renglón
RENGLON = re.compile(r'^(66\d{4}|\d{4})\s+(.*?)\s*(\d{1,3}(?:\.\d{3})*,\d+)$')
MARCAS_FINALES = re.compile(r'(?:\s+(?:U|N|PMO|PE|\(#\)|\(\*\)|\d+,\d+))+$')


def leer_nbu_pdf(contenido: bytes) -> dict[str, tuple[str, Decimal]]:
    """Código de 6 dígitos -> (descripción, U.B.). Si un código se repite vale el primero."""
    practicas = {}
    anterior = ''
    try:
        with pdfplumber.open(io.BytesIO(contenido)) as pdf:
            for pagina in pdf.pages:
                for renglon in (pagina.extract_text() or '').splitlines():
                    renglon = renglon.strip()
                    m = RENGLON.match(renglon)
                    if m:
                        codigo, resto, ub = m.groups()
                        if len(codigo) == 4:
                            codigo = '66' + codigo
                        descripcion = MARCAS_FINALES.sub('', ' ' + resto).strip() or anterior
                        practicas.setdefault(codigo, (descripcion[:255], Decimal(ub.replace('.', '').replace(',', '.'))))
                    anterior = renglon
    except Exception as e:  # pdfminer lanza varios tipos según cómo esté roto el archivo
        raise ArchivoInvalido('El archivo no es un PDF legible') from e
    if not practicas:
        raise ArchivoInvalido('No se encontraron prácticas del NBU en el archivo')
    return practicas
