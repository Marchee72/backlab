from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from simple_history.utils import bulk_create_with_history

from core.errores import ArchivoInvalido
from precios.lectores.nbu_pdf import leer_nbu_pdf
from precios.models import PracticaNBU, VersionNBU


class Command(BaseCommand):
    help = 'Carga (o reemplaza) las prácticas de una versión del NBU desde un PDF.'

    def add_arguments(self, parser):
        parser.add_argument('nombre')
        parser.add_argument('ruta_pdf')
        parser.add_argument('--base', help='nombre de la versión NBU de la que deriva')

    def handle(self, nombre, ruta_pdf, base=None, **opciones):
        if base == nombre:
            raise CommandError('Una versión no puede ser base de sí misma')
        try:
            with open(ruta_pdf, 'rb') as f:
                practicas = leer_nbu_pdf(f.read())
            version_base = VersionNBU.objects.get(nombre=base) if base else None
        except (OSError, ArchivoInvalido) as e:
            raise CommandError(str(e))
        except VersionNBU.DoesNotExist:
            raise CommandError(f'No existe la versión base "{base}"')
        with transaction.atomic():
            version, _ = VersionNBU.objects.get_or_create(nombre=nombre)
            if base and version.base != version_base:  # sin --base se conserva la base anterior
                version.base = version_base
                version.save()
            self.sincronizar(version, practicas)
        self.stdout.write(f'{nombre}: {len(practicas)} prácticas cargadas')

    @staticmethod
    def sincronizar(version, practicas):
        """Diferencia contra lo existente: solo se tocan las filas que cambian (queda historial)."""
        existentes = {p.codigo: p for p in version.practicas.all()}
        nuevas = []
        for codigo, (descripcion, ub) in practicas.items():
            p = existentes.pop(codigo, None)
            if p is None:
                nuevas.append(PracticaNBU(version=version, codigo=codigo, descripcion=descripcion, ub=ub))
            elif (p.ub, p.descripcion) != (ub, descripcion):
                p.ub, p.descripcion = ub, descripcion
                p.save()
        bulk_create_with_history(nuevas, PracticaNBU)
        for p in existentes.values():  # los que ya no están en el archivo
            p.delete()
