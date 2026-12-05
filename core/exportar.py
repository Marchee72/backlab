import re
from datetime import date
from decimal import Decimal

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Font

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def respuesta_xlsx(nombre: str, encabezados: list[str], filas: list[list]) -> HttpResponse:
    """Planilla con montos como números (#,##0.00) y fechas reales. `nombre` se sanea para el encabezado HTTP."""
    wb = Workbook()
    ws = wb.active
    ws.append(encabezados)
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.freeze_panes = "A2"
    for fila in filas:
        ws.append(fila)
        for c in ws[ws.max_row]:
            if isinstance(c.value, Decimal):
                c.number_format = "#,##0.00"
            elif isinstance(c.value, date):
                c.number_format = "DD/MM/YYYY"
    seguro = re.sub(r"[^A-Za-z0-9_-]+", "_", nombre).strip("_") or "backlab"
    r = HttpResponse(content_type=XLSX)
    r["Content-Disposition"] = f'attachment; filename="{seguro}.xlsx"'
    wb.save(r)
    return r
