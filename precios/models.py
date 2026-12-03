from django.db import models
from django.db.models import Q
from simple_history.models import HistoricalRecords


class VersionNBU(models.Model):
    nombre = models.CharField(max_length=20, unique=True)
    base = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT, related_name='derivadas')
    history = HistoricalRecords()

    class Meta:
        verbose_name = 'versión NBU'
        verbose_name_plural = 'versiones NBU'

    def __str__(self):
        return self.nombre


class PracticaNBU(models.Model):
    version = models.ForeignKey(VersionNBU, on_delete=models.CASCADE, related_name='practicas')
    codigo = models.CharField(max_length=6)
    descripcion = models.CharField(max_length=255, blank=True)
    ub = models.DecimalField('U.B.', max_digits=10, decimal_places=4)
    history = HistoricalRecords()

    class Meta:
        unique_together = [('version', 'codigo')]
        verbose_name = 'práctica NBU'
        verbose_name_plural = 'prácticas NBU'

    def __str__(self):
        return f'{self.codigo} {self.descripcion}'


class ObraSocial(models.Model):
    IGUAL = 'IGUAL'
    ULTIMOS6 = 'ULTIMOS6'
    REGLAS = [(IGUAL, 'Autorización igual'), (ULTIMOS6, 'Últimos 6 dígitos')]

    codigo = models.CharField(max_length=10, unique=True)
    nombre = models.CharField(max_length=120)
    grupo = models.CharField(max_length=60, blank=True)
    version_nbu = models.ForeignKey(VersionNBU, on_delete=models.PROTECT)
    regla_autorizacion = models.CharField(max_length=10, choices=REGLAS, default=IGUAL)
    activa = models.BooleanField(default=True)
    history = HistoricalRecords()

    class Meta:
        verbose_name_plural = 'obras sociales'
        ordering = ['nombre']

    def __str__(self):
        return f'{self.codigo} {self.nombre}'


class ValorUB(models.Model):
    obra_social = models.ForeignKey(ObraSocial, on_delete=models.CASCADE, related_name='valores_ub')
    valor = models.DecimalField(max_digits=14, decimal_places=2)
    desde = models.DateField()
    history = HistoricalRecords()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['obra_social', 'desde'], name='valorub_unico')]
        verbose_name = 'valor U.B.'
        verbose_name_plural = 'valores U.B.'

    def __str__(self):
        return f'{self.obra_social_id} {self.valor} desde {self.desde}'


class ExcepcionUB(models.Model):
    obra_social = models.ForeignKey(ObraSocial, on_delete=models.CASCADE, related_name='excepciones')
    codigo_nbu = models.CharField(max_length=6)
    ub = models.DecimalField('U.B.', max_digits=10, decimal_places=4, null=True, blank=True)
    precio_fijo = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    desde = models.DateField()
    nota = models.CharField(max_length=255, blank=True)
    history = HistoricalRecords()

    class Meta:
        verbose_name = 'excepción de U.B.'
        verbose_name_plural = 'excepciones de U.B.'
        constraints = [
            models.CheckConstraint(
                condition=(Q(ub__isnull=False) & Q(precio_fijo__isnull=True))
                | (Q(ub__isnull=True) & Q(precio_fijo__isnull=False)),
                name='excepcion_ub_xor_precio_fijo',
            ),
        ]

    def __str__(self):
        return f'{self.obra_social_id} {self.codigo_nbu}'
