"""Lector puro de facturas .TXT del CTB: bytes -> dataclasses, sin base de datos."""
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from core.errores import ArchivoInvalido

MESES = {
    m: i for i, m in enumerate(
        "ENERO FEBRERO MARZO ABRIL MAYO JUNIO JULIO AGOSTO SETIEMBRE OCTUBRE NOVIEMBRE DICIEMBRE".split(), 1)
}
MESES["SEPTIEMBRE"] = 9


@dataclass(frozen=True)
class RenglonFactura:
    fecha: date
    orden: str
    afiliado: str
    codigo: str
    descripcion: str
    importe: Decimal


@dataclass(frozen=True)
class FacturaLeida:
    numero: str
    periodo: date  # primer día del mes
    hoja: int
    os_codigo: str
    os_nombre: str
    profesional_codigo: str
    profesional_nombre: str
    total: Decimal
    cant_ordenes: int
    cant_prestaciones: int
    a_cargo_afiliado: Decimal
    a_cargo_mutual: Decimal
    renglones: list[RenglonFactura]


def _monto(txt: str) -> Decimal:
    return Decimal(txt.replace(",", ""))


def _buscar(patron: str, texto: str, dato: str) -> re.Match:
    m = re.search(patron, texto, re.M)
    if not m:
        raise ArchivoInvalido(f"No es una factura del CTB válida: falta {dato}.")
    return m


def leer_factura_txt(contenido: bytes) -> FacturaLeida:
    texto = contenido.decode("latin-1")
    hoja = _buscar(r"Hoja Nro\s*:\s*(\d+)", texto, "el número de hoja")
    per = _buscar(r"^\s*([A-ZÑ]+)\s+(\d{4})\s*$", texto, "el período")
    mes = MESES.get(per[1])
    if not mes:
        raise ArchivoInvalido(f"No es una factura del CTB válida: mes del período desconocido ({per[1]}).")
    periodo = date(int(per[2]), mes, 1)
    numero = _buscar(r"Nro-Factura:\s*(\d+)", texto, "el número de factura")
    os_ = _buscar(r"^OBRA SOCIAL:\s*(\d+)\s+(.+?)\s*$", texto, "la obra social")
    prof = _buscar(r"^PROF\.(\d+)\s+(.+?)\s{2,}", texto, "el profesional")
    total = _buscar(r"Total\s+Aranceles\s+Profesionales\s*:\s*\$\s*([\d,]+\.\d\d)", texto, "el total del pie")
    cants = _buscar(r"Cantidad Ordenes:\s*(\d+)\s+Cantidad Prestaciones:\s*(\d+)", texto, "las cantidades del pie")
    cargo = _buscar(r"A C/AFILIADO\s*:\s*([\d,]+\.\d\d)\s+A C/ MUTUAL\s+([\d,]+\.\d\d)", texto, "los montos a cargo del pie")

    renglones = []
    for n, linea in enumerate(texto.splitlines(), 1):
        if not re.match(r"\d{3}\*", linea):
            continue
        try:
            _, dm, orden, afiliado, resto = linea.split("*", 4)
            dia, m = (int(x) for x in dm.split("/"))
            codigo, _, tras = resto.partition("-")
            if not re.fullmatch(r"\d{4}", codigo.strip()):
                raise ArchivoInvalido(f"No es una factura del CTB válida: en la línea {n} el código de la práctica no tiene 4 dígitos.")
            fecha = date(periodo.year - (m > periodo.month), m, dia)
            renglones.append(RenglonFactura(
                fecha, orden.strip(), afiliado.strip(), codigo.strip(),
                tras[:16].strip(), _monto(linea.split()[-1])))
        except (ValueError, ArithmeticError) as e:
            raise ArchivoInvalido(f"Renglón ilegible en la factura: {linea[:3]}... ({type(e).__name__}).") from e

    return FacturaLeida(
        numero[1], periodo, int(hoja[1]), os_[1], os_[2], prof[1], prof[2],
        _monto(total[1]), int(cants[1]), int(cants[2]), _monto(cargo[1]), _monto(cargo[2]), renglones)
