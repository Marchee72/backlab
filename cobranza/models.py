from django.db import models


class Factura(models.Model):
    numero = models.CharField(max_length=20)
    profesional_codigo = models.CharField(max_length=10)
    profesional_nombre = models.CharField(max_length=120)
    obra_social = models.ForeignKey("precios.ObraSocial", on_delete=models.PROTECT)
    periodo = models.DateField()
    hoja = models.IntegerField(null=True, blank=True)
    total = models.DecimalField(max_digits=14, decimal_places=2)
    cant_ordenes = models.IntegerField(null=True, blank=True)
    cant_prestaciones = models.IntegerField(null=True, blank=True)
    a_cargo_afiliado = models.DecimalField(max_digits=14, decimal_places=2)
    a_cargo_mutual = models.DecimalField(max_digits=14, decimal_places=2)
    fecha_recepcion = models.DateField()
    archivo = models.ForeignKey("core.ArchivoSubido", null=True, blank=True, on_delete=models.SET_NULL)
    historica = models.BooleanField(default=False)
    observaciones = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["numero", "profesional_codigo"], name="factura_unica")]
        ordering = ["-periodo", "-numero"]

    def __str__(self):
        return f"Factura {self.numero}"


class Prestacion(models.Model):
    factura = models.ForeignKey(Factura, on_delete=models.CASCADE, related_name="prestaciones")
    renglon = models.IntegerField()
    fecha = models.DateField()
    orden = models.CharField(max_length=30)
    afiliado = models.CharField(max_length=30)
    codigo = models.CharField(max_length=4)
    descripcion = models.CharField(max_length=60)
    importe = models.DecimalField(max_digits=14, decimal_places=2)
    ub_esperada = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    importe_esperado = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ["renglon"]
        verbose_name_plural = "prestaciones"

    @property
    def codigo_nbu(self) -> str:
        return "66" + self.codigo
