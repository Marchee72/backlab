from datetime import date
from decimal import Decimal as D
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from precios.lectores.turner_pdf import leer_turner_pdf
from precios.models import ExcepcionUB, NomencladorTurner, ObraSocial, ValorUB, VersionNBU
from precios.turner import cargar_turner as crear_nomenclador, crear_relacion_perfil_lipidico

PDFS = [  # (versión, PDF)
    ('2012', 'N.B.U.-_Version_2.012.pdf'),
    ('2016', 'NBU-Version-2012-Act.-2016.pdf'),
    ('2023', 'NBU2012 ACT. 2023.pdf'),
]
TURNER_PDF = 'Nomenclador_LaboratorioTurner.pdf'
D26 = date(2026, 1, 1)
# (codigo, nombre, grupo, versión, regla, [(valor, desde)])
OBRAS_SOCIALES = [
    ('1713', 'AVALIAN ON LINE GRAVADO', 'AVALIAN', '2023', 'IGUAL', [(D('1414.41'), D26)]),
    ('5800', 'IAPOS (Rosario)', 'IAPOS', '2024', 'IGUAL', [(D('1326.00'), D26)]),
    ('13000', 'OSPAC PMI ON LINE', 'OSPAC', '2016', 'ULTIMOS6', [(D('1600.87'), D26)]),
    ('20000', 'O.S.UNR ON LINE EXENTO', 'UNR', '2012', 'IGUAL', [(D('1412.00'), D26)]),
    ('38400', 'MEDIFE ASOCIACION CIVIL', 'MEDIFE', '2016', 'IGUAL', [(D('1381.90'), D26)]),
    ('52000', 'MUTUAL FEDERADA ON LINE', 'MUTUAL FEDERADA', '2016', 'IGUAL', [(D('1446.00'), D26)]),
    ('60000', 'NRO.35849 PAMI ROSARIO', 'PAMI', '2016', 'IGUAL',
     [(D('700'), D26), (D('750'), date(2026, 8, 1))]),
    ('88000', 'ASOC.MUTUAL SANCOR ON LI', 'SANCOR', '2023', 'IGUAL', [(D('1389.84'), D26)]),
    ('PARTICULAR', 'PARTICULAR', 'PARTICULAR', '2016', 'IGUAL', []),  # los valores los carga el laboratorio
]
# (obra social, código NBU, U.B., nota)
EXCEPCIONES = [
    ('1713', '660001', D('3'), 'verificado contra factura 70621'),
    ('1713', '660837', D('9'), 'verificado contra factura 70621'),
    ('20000', '668315', D('11.25'), 'no existen en NBU 2012; tomado de factura 70597'),
    ('20000', '669913', D('34.6875'), 'no existen en NBU 2012; tomado de factura 70597'),
]


class Command(BaseCommand):
    help = 'Carga las versiones NBU, obras sociales, valores U.B. y excepciones iniciales (idempotente).'

    def add_arguments(self, parser):
        parser.add_argument('--assets', default=str(settings.BASE_DIR / 'assets'), help='carpeta con los PDF del NBU y de Turner')

    def handle(self, assets=None, **opciones):
        assets = Path(assets or settings.BASE_DIR / 'assets')
        for nombre, pdf in PDFS:
            # una versión que ya tiene prácticas no se vuelve a sincronizar: pisaría lo que el laboratorio editó
            if VersionNBU.objects.filter(nombre=nombre, practicas__isnull=False).exists():
                continue
            call_command('cargar_nbu', nombre, str(assets / pdf), stdout=self.stdout)
        with transaction.atomic():
            base = VersionNBU.objects.get(nombre='2023')
            VersionNBU.objects.get_or_create(nombre='2024', defaults={'base': base})
            # get_or_create: lo que el laboratorio edite después no se pisa al volver a correr
            for codigo, nombre, grupo, version, regla, valores in OBRAS_SOCIALES:
                os_, _ = ObraSocial.objects.get_or_create(codigo=codigo, defaults={
                    'nombre': nombre, 'grupo': grupo, 'regla_autorizacion': regla,
                    'version_nbu': VersionNBU.objects.get(nombre=version)})
                for valor, desde in valores:
                    ValorUB.objects.get_or_create(obra_social=os_, desde=desde, defaults={'valor': valor})
            for codigo, codigo_nbu, ub, nota in EXCEPCIONES:
                ExcepcionUB.objects.get_or_create(
                    obra_social=ObraSocial.objects.get(codigo=codigo), codigo_nbu=codigo_nbu, desde=D26,
                    defaults={'ub': ub, 'nota': nota})
        self.cargar_turner(assets / TURNER_PDF)
        self.stdout.write('Datos iniciales cargados')

    def cargar_turner(self, ruta):
        contenido = ruta.read_bytes()
        leido = leer_turner_pdf(contenido)
        fecha = leido[0]
        with transaction.atomic():
            # un nomenclador de esa fecha que ya existe no se toca; la relación 8298 solo se crea si falta
            if not NomencladorTurner.objects.filter(fecha=fecha).exists():
                crear_nomenclador(contenido, leido=leido)
            crear_relacion_perfil_lipidico()
