"""Lector puro de recibos de honorarios (PDF) del CTB: bytes -> dataclasses, sin base de datos."""
import io
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pdfplumber

from core.errores import ArchivoInvalido


@dataclass(frozen=True)
class RenglonRecibo:
    periodo: date
    os_codigo: str
    remito: str
    concepto: str
    porcentaje: Decimal | None
    liquidado: Decimal
    retencion: Decimal


@dataclass(frozen=True)
class Deduccion:
    concepto: str
    porcentaje: Decimal | None
    importe: Decimal


@dataclass(frozen=True)
class ReciboLeido:
    numero: str
    fecha: date
    profesional_codigo: str
    profesional_nombre: str
    renglones: list[RenglonRecibo]
    deducciones: list[Deduccion]
    subtotal: Decimal
    total_retenciones: Decimal
    neto: Decimal


M = r"(\d[\d,]*\.\d\d)"
RE_RECIBO = re.compile(r"^Recibos(\d+)\b")
RE_FECHA = re.compile(r"^PAGO DE HONORARIOS (\d\d)/(\d\d)/(\d\d)$")
RE_PROF = re.compile(r"^(\d+) (.+) \d{4}$")
RE_RENGLON = re.compile(rf"^(\d\d)/(\d\d) (\d+) (\d+) (.+?) {M}(?: {M})?$")
RE_DEDUC = re.compile(rf"^(?:(\d+(?:\.\d+)?))?% (.+?) {M}$")
RE_SUBT = re.compile(rf"^SUBTOTALES {M} {M}$")
RE_TOT = re.compile(rf"^TOTALES {M} {M}$")
RE_NETO = re.compile(rf"^NETO A COBRAR {M}$")


def _monto(txt: str) -> Decimal:
    return Decimal(txt.replace(",", ""))


def _pct(concepto: str) -> Decimal | None:
    m = re.search(r"(\d+(?:\.\d+)?)%", concepto)
    return Decimal(m[1]) if m else None


def _parsear(texto: str) -> list[ReciboLeido]:
    recibos, r = [], None  # r: dict del recibo en curso
    for n, crudo in enumerate(texto.split("\n"), 1):
        linea = re.sub(r"\s*::$", "", crudo.strip())
        if not linea or set(linea) <= set("*-"):
            continue
        if m := RE_RECIBO.match(linea):
            if r:
                raise ArchivoInvalido(f"Recibo incompleto antes de la línea {n}: falta el cierre.")
            r = dict(numero=m[1], estado="cab", renglones=[], deducciones=[])
            continue
        if r is None:
            continue
        est = r["estado"]
        if est == "cab":
            if m := RE_FECHA.match(linea):
                r["fecha"] = date(2000 + int(m[3]), int(m[2]), int(m[1]))
            elif linea.startswith("MES/P"):
                r["estado"] = "reng"
            elif m := RE_PROF.match(linea):
                r.setdefault("prof", (m[1], m[2]))
        elif est == "reng":
            if m := RE_RENGLON.match(linea):
                r["renglones"].append(RenglonRecibo(
                    date(2000 + int(m[2]), int(m[1]), 1), m[3].lstrip("0"), m[4].lstrip("0"),
                    m[5], _pct(m[5]), _monto(m[6]), _monto(m[7] or "0")))
            elif RE_SUBT.match(linea):
                r["estado"] = "ded"
            else:
                raise ArchivoInvalido(f"Línea {n} del recibo no reconocida.")
        elif est == "ded":
            if m := RE_DEDUC.match(linea):
                r["deducciones"].append(Deduccion(m[2], Decimal(m[1]) if m[1] else None, _monto(m[3])))
            elif m := RE_TOT.match(linea):
                r["subtotal"], r["retenciones"] = _monto(m[1]), _monto(m[2])
                r["estado"] = "pie"
            else:
                raise ArchivoInvalido(f"Línea {n} del recibo no reconocida.")
        elif m := RE_NETO.match(linea):
            if "fecha" not in r or "prof" not in r:
                raise ArchivoInvalido(f"Recibo {r['numero']} sin fecha o profesional.")
            recibos.append(ReciboLeido(
                r["numero"], r["fecha"], r["prof"][0], r["prof"][1], r["renglones"], r["deducciones"],
                r["subtotal"], r["retenciones"], _monto(m[1])))
            r = None
    if r or not recibos:
        raise ArchivoInvalido("No es un recibo de honorarios del CTB válido.")
    return recibos


def leer_recibos_pdf(contenido: bytes) -> list[ReciboLeido]:
    try:
        with pdfplumber.open(io.BytesIO(contenido)) as pdf:
            # un recibo siempre abre en la primera página: un PDF grande ajeno se descarta sin leerlo entero
            if not pdf.pages or not re.search(r"^Recibos\d+", pdf.pages[0].extract_text() or "", re.M):
                raise ArchivoInvalido("No es un recibo de honorarios del CTB válido.")
            texto = "\n".join(p.extract_text() or "" for p in pdf.pages)
    except ArchivoInvalido:
        raise
    except Exception as e:
        raise ArchivoInvalido("No se pudo leer el PDF del recibo.") from e
    return _parsear(texto)
