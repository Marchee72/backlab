import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

import openpyxl
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from openpyxl.utils.datetime import from_excel

from cobranza.estados import parsear_importe
from cobranza.models import Factura, Movimiento
from pacientes.models import PacientePresentado, Presentacion
from precios.models import ObraSocial, VersionNBU

HOJA_PACIENTES = "Listado de pac presentados"
COLUMNAS = ["PERIODO", "OBRA SOCIAL", "CODIGO", "FACTURA", "IMPORTE", "CANCELADO", "OBSERVACIONES"]
ANIO = 2026
TITULO = re.compile(r"^PRESENTADO EN CTB (\d{1,2})/(\d{1,2})$", re.I)
DIA_MES = re.compile(r"(\d{1,2})-(\d{1,2})")
GRUPOS = {"FEDERADA": "MUTUAL FEDERADA"}


def monto(v):
    """Celda numérica o texto es-AR -> Decimal de 2 decimales; vacío -> None. Texto inválido: ValueError."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    d = parsear_importe(v) if isinstance(v, str) else Decimal(str(v))
    return d.quantize(Decimal("0.01"), ROUND_HALF_UP)


def fecha(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)):  # fecha con formato de número: serial de Excel
        return from_excel(v).date()
    raise ValueError("PERIODO inválido")


def abrir(ruta):
    try:
        return openpyxl.load_workbook(ruta, data_only=True)
    except Exception:
        raise CommandError(f"No se pudo leer «{ruta}» como libro de Excel (.xlsx).")


def hoja_de(wb, nombre):
    if nombre not in wb.sheetnames:
        raise CommandError(f"El libro no tiene la hoja «{nombre}».")
    return wb[nombre]


class Command(BaseCommand):
    help = "Carga una vez el historial de facturas y de pacientes presentados desde los Excel del laboratorio."

    def add_arguments(self, parser):
        parser.add_argument("--facturas", required=True, help="xlsx con la hoja de liquidación")
        parser.add_argument("--hoja", default="2026")
        parser.add_argument("--profesional", required=True, help="código del profesional")
        parser.add_argument("--pacientes", help="xlsx con la hoja «Listado de pac presentados»")

    def handle(self, *args, **o):
        self.ignoradas = []
        self.obras_creadas = []
        self.n = dict(creadas=0, actualizadas=0, reajustes=0, presentaciones=0, pacientes=0)
        with transaction.atomic():  # un error estructural revierte todo
            self.facturas(abrir(o["facturas"]), o["hoja"], o["profesional"])
            if o["pacientes"]:
                self.pacientes(abrir(o["pacientes"]))
        w = self.stdout.write
        n = self.n
        w(f"Facturas creadas: {n['creadas']}; actualizadas: {n['actualizadas']}; reajustes agregados: {n['reajustes']}")
        if self.obras_creadas:
            w("Obras sociales creadas: " + ", ".join(self.obras_creadas))
        if o["pacientes"]:
            w(f"Presentaciones creadas: {n['presentaciones']}; pacientes creados: {n['pacientes']}")
        w(f"Filas ignoradas: {len(self.ignoradas)}")
        for hoja, fila, motivo in self.ignoradas:
            w(f"  hoja {hoja} fila {fila}: {motivo}")

    def ignorar(self, hoja, fila, motivo):
        self.ignoradas.append((hoja, fila, motivo))

    # --- facturas ---
    def obra_social(self, codigo_txt, grupo):
        m = re.match(r"\s*(\d+)\s*(.*)$", str(codigo_txt or ""))
        if not m:
            return None
        os_, creada = ObraSocial.objects.get_or_create(codigo=m[1], defaults=dict(
            nombre=(m[2].strip() or m[1])[:120], grupo=str(grupo or "").strip()[:60],
            version_nbu=VersionNBU.objects.get(nombre="2016")))
        if creada:
            self.obras_creadas.append(os_.nombre)
        return os_

    def facturas(self, wb, nombre, prof):
        ws = hoja_de(wb, nombre)
        cab = {str(c.value).strip().upper(): i for i, c in enumerate(ws[1]) if c.value}
        if faltan := [c for c in COLUMNAS if c not in cab]:
            raise CommandError(f"La hoja «{nombre}» no tiene los encabezados: {', '.join(faltan)}.")
        if not VersionNBU.objects.filter(nombre="2016").exists():
            raise CommandError("Falta la versión NBU 2016 (corré cargar_datos_iniciales).")
        for fila, r in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
            if not any(c is not None for c in r):
                continue
            g = {c: r[i] for c, i in cab.items()}
            try:
                self.fila_factura(nombre, fila, g, prof)
            except ValueError as e:
                self.ignorar(nombre, fila, str(e))

    def fila_factura(self, hoja, fila, g, prof):
        numero = str(g["FACTURA"]).strip() if g["FACTURA"] is not None else ""
        if numero.endswith(".0"):
            numero = numero[:-2]
        if not numero:
            raise ValueError("sin número de FACTURA")
        importe, cancelado = monto(g["IMPORTE"]), monto(g["CANCELADO"])
        obs = str(g["OBSERVACIONES"] or "").strip()
        existente = Factura.objects.filter(numero=numero, profesional_codigo=prof).first()
        if importe is None:  # fila de reajuste sobre la factura del mismo número
            if existente is None:
                raise ValueError(f"reajuste sin factura {numero}")
            if cancelado:
                _, nuevo = Movimiento.objects.get_or_create(
                    factura=existente, tipo="REAJUSTE", importe=cancelado, nota=obs, defaults=dict(
                        remito=numero, profesional_codigo=prof, os_codigo=existente.obra_social.codigo,
                        fecha=self.fecha_de(obs, existente.periodo)))
                self.n["reajustes"] += nuevo
            return
        if existente:  # ya cargada (p. ej. desde el .TXT): solo suma las observaciones
            if obs and obs not in existente.observaciones:
                existente.observaciones = f"{existente.observaciones}\n{obs}".strip()
                existente.save(update_fields=["observaciones"])
                self.n["actualizadas"] += 1
            return
        obra = self.obra_social(g["CODIGO"], g["OBRA SOCIAL"])
        if obra is None:
            raise ValueError("CODIGO sin número de obra social")
        periodo = fecha(g["PERIODO"])
        f = Factura.objects.create(
            numero=numero, profesional_codigo=prof, profesional_nombre=prof, obra_social=obra, periodo=periodo,
            total=importe, a_cargo_afiliado=Decimal("0.00"), a_cargo_mutual=importe, fecha_recepcion=periodo,
            historica=True, observaciones=obs)
        self.n["creadas"] += 1
        if cancelado:
            Movimiento.objects.create(
                factura=f, remito=numero, profesional_codigo=prof, os_codigo=obra.codigo, tipo="AJUSTE",
                fecha=self.fecha_de(obs, periodo), importe=cancelado, nota=obs)

    @staticmethod
    def fecha_de(obs, por_defecto):
        """'abonado el 30-04' -> 30/04/2026; sin fecha en la nota, la del período."""
        m = DIA_MES.search(obs)
        try:
            return date(ANIO, int(m[2]), int(m[1])) if m else por_defecto
        except ValueError:
            return por_defecto

    # --- pacientes ---
    def pacientes(self, wb):
        ws = hoja_de(wb, HOJA_PACIENTES)
        pres, titulos = None, 0
        for fila, r in enumerate(ws.iter_rows(values_only=True), 1):
            a = str(r[0]).strip() if r[0] is not None else ""
            if not any(c is not None for c in r) or a.upper() == "OBRA SOCIAL":
                continue
            if m := TITULO.match(a):
                titulos += 1
                pres, nueva = Presentacion.objects.get_or_create(fecha=date(ANIO, int(m[2]), int(m[1])))
                self.n["presentaciones"] += nueva
                continue
            if pres is None:
                self.ignorar(HOJA_PACIENTES, fila, "fila antes del primer título de presentación")
                continue
            grupo = GRUPOS.get(a.upper(), a.upper())
            obra = ObraSocial.objects.filter(grupo__iexact=grupo).order_by("codigo").first()
            nombre = str(r[1] or "").strip()
            if obra is None or not nombre:
                self.ignorar(HOJA_PACIENTES, fila, "obra social desconocida" if obra is None else "sin paciente")
                continue
            total = r[3] if isinstance(r[3], (int, float)) else None
            _, nuevo = PacientePresentado.objects.get_or_create(
                presentacion=pres, obra_social=obra, nombre=nombre[:120],
                autorizacion=str(r[2]).strip()[:40] if r[2] is not None else "",
                defaults=dict(total_presentado=monto(total), notas=str(r[4] or "")[:300] if isinstance(r[4], str) else ""))
            self.n["pacientes"] += nuevo
        if not titulos:
            raise CommandError(f"La hoja «{HOJA_PACIENTES}» no tiene títulos «PRESENTADO EN CTB dd/mm».")
