"""Ayudas compartidas para leer lo que llega del navegador y para cargas idempotentes."""
import re
from datetime import date, datetime


def entero(s) -> int | None:
    """Id o número enviado por el navegador -> int; None si no son solo dígitos ASCII ('²'.isdigit() es True)."""
    return int(s) if re.fullmatch(r"[0-9]{1,18}", s or "") else None


def mes(texto) -> date | None:
    """'aaaa-mm' -> primer día del mes; None si no es válido o el año está fuera de 1900–9998: el 9999 desborda al
    sumar un mes, y antes de 1900 desborda al restar un año y `%y` falla en Windows."""
    try:
        d = datetime.strptime(texto or "", "%Y-%m").date()
    except ValueError:
        return None
    return d if 1900 <= d.year <= 9998 else None


def faltan_en_bd(qs, vistas, clave) -> bool:
    """La N-ésima fila repetida de la corrida se crea solo si en la base hay menos de N: idempotente sin perder filas."""
    vistas[clave] = vistas.get(clave, 0) + 1
    return qs.count() < vistas[clave]
