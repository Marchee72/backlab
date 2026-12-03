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
        try:
            with open(ruta_pdf, 'rb') as f:
                practicas = leer_nbu_pdf(f.read())
            version_base = VersionNBU.objects.get(nombre=base) if base else None
        except (OSError, ArchivoInvalido) as e:
            raise CommandError(str(e))
        except VersionNBU.DoesNotExist:
            raise CommandError(f'No existe la versión base "{base}"')
        with transaction.atomic():
            version, _ = VersionNBU.objects.update_or_create(nombre=nombre, defaults={'base': version_base})
            version.practicas.all().delete()
            bulk_create_with_history(
                [PracticaNBU(version=version, codigo=c, descripcion=d, ub=ub) for c, (d, ub) in practicas.items()],
                PracticaNBU)
        self.stdout.write(f'{nombre}: {len(practicas)} prácticas cargadas')
