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
    version = models.ForeignKey(VersionNBU, verbose_name="versión", on_delete=models.CASCADE, related_name='practicas')
    codigo = models.CharField("código", max_length=6)
    descripcion = models.CharField("descripción", max_length=255, blank=True)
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

    codigo = models.CharField("código", max_length=10, unique=True)
    nombre = models.CharField(max_length=120)
    grupo = models.CharField(max_length=60, blank=True)
    version_nbu = models.ForeignKey(VersionNBU, verbose_name="versión NBU", on_delete=models.PROTECT)
    regla_autorizacion = models.CharField("regla de autorización", max_length=10, choices=REGLAS, default=IGUAL)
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
        return f'{self.obra_social.nombre}: {self.valor} desde {self.desde:%d/%m/%Y}'


class VersionNBUObraSocial(models.Model):
    """Versión NBU que usa una obra social desde una fecha. Antes de la primera vale `ObraSocial.version_nbu`."""

    obra_social = models.ForeignKey(ObraSocial, on_delete=models.CASCADE, related_name='versiones')
    version = models.ForeignKey(VersionNBU, verbose_name="versión", on_delete=models.PROTECT, related_name='+')
    desde = models.DateField()
    history = HistoricalRecords()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['obra_social', 'desde'], name='versionnbu_os_unica')]
        verbose_name = 'versión NBU vigente'
        verbose_name_plural = 'versiones NBU vigentes'

    def __str__(self):
        return f'{self.obra_social.nombre}: {self.version} desde {self.desde:%d/%m/%Y}'


class ExcepcionUB(models.Model):
    obra_social = models.ForeignKey(ObraSocial, on_delete=models.CASCADE, related_name='excepciones')
    codigo_nbu = models.CharField("código NBU", max_length=6)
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
        return f'{self.obra_social.nombre}: {self.codigo_nbu}'


class NomencladorTurner(models.Model):
    """Una versión del nomenclador de aranceles del laboratorio de derivación (Turner), fechada."""

    fecha = models.DateField(unique=True)
    archivo = models.ForeignKey('core.ArchivoSubido', null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        verbose_name = 'nomenclador Turner'
        verbose_name_plural = 'nomencladores Turner'
        ordering = ['-fecha']

    def __str__(self):
        return f'Turner {self.fecha:%d/%m/%Y}'


class ItemTurner(models.Model):
    nomenclador = models.ForeignKey(NomencladorTurner, on_delete=models.CASCADE, related_name='items')
    codigo = models.CharField("código", max_length=30)  # el PDF repite códigos: no es único
    analisis = models.CharField("análisis", max_length=255)
    precio = models.DecimalField(max_digits=14, decimal_places=2)
    nbu = models.CharField("NBU", max_length=6, blank=True)
    metodo = models.CharField("método", max_length=120, blank=True)
    proceso = models.CharField(max_length=60, blank=True)
    demora = models.CharField(max_length=20, blank=True)
    material = models.CharField(max_length=120, blank=True)
    condicion = models.CharField("condición", max_length=60, blank=True)
    orden = models.PositiveIntegerField()

    class Meta:
        verbose_name = 'ítem Turner'
        verbose_name_plural = 'ítems Turner'
        ordering = ['nomenclador', 'orden']
        indexes = [models.Index(fields=['nomenclador', 'codigo']), models.Index(fields=['nomenclador', 'nbu'])]

    def __str__(self):
        return f'{self.codigo} {self.analisis}'


class RelacionTurner(models.Model):
    """Código de factura (4 dígitos) -> análisis Turner, o costos cargados a mano (`costos`) cuando no hay equivalencia directa."""

    codigo_factura = models.CharField("código en la factura", max_length=4, unique=True)
    codigo_turner = models.CharField("código Turner", max_length=30, blank=True)
    componentes = models.CharField(max_length=255, blank=True, help_text='códigos Turner separados por comas; el costo es la suma de sus precios')
    nota = models.CharField(max_length=255, blank=True)
    history = HistoricalRecords()

    class Meta:
        verbose_name = 'análisis (costo)'
        verbose_name_plural = 'análisis (costos)'

    def __str__(self):
        return f'{self.codigo_factura} -> {self.codigo_turner or self.componentes or "costo manual"}'


class CostoDerivacion(models.Model):
    """Costo de derivar un análisis cargado a mano, desde una fecha. Pisa a `componentes` y al NBU, no a `codigo_turner`."""

    relacion = models.ForeignKey(RelacionTurner, on_delete=models.CASCADE, related_name='costos')
    importe = models.DecimalField(max_digits=14, decimal_places=2)
    desde = models.DateField()
    nota = models.CharField(max_length=255, blank=True)
    history = HistoricalRecords()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['relacion', 'desde'], name='costoderivacion_unico')]
        verbose_name = 'costo de derivación'
        verbose_name_plural = 'costos de derivación'

    def __str__(self):
        return f'{self.importe} desde {self.desde:%d/%m/%Y}'


class TipoAnalisis(models.Model):
    """Desde `desde`, el análisis lo hace el laboratorio (`propio`) o se deriva. Sin filas: derivado."""

    relacion = models.ForeignKey(RelacionTurner, on_delete=models.CASCADE, related_name='tipos')
    propio = models.BooleanField("propio", default=True, help_text="Tildado: lo hace el laboratorio. Sin tildar: se deriva.")
    desde = models.DateField()
    history = HistoricalRecords()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['relacion', 'desde'], name='tipoanalisis_unico')]
        verbose_name = 'propio o derivado'
        verbose_name_plural = 'propio o derivado (por fecha)'

    def __str__(self):
        return f'{"Propio" if self.propio else "Derivado"} desde {self.desde:%d/%m/%Y}'
