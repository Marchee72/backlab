from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.db import models


class Presentacion(models.Model):
    fecha = models.DateField()
    nota = models.CharField(max_length=200, blank=True)
    cerrada = models.BooleanField(default=False)

    class Meta:
        ordering = ["-fecha", "-pk"]
        verbose_name = "presentación"
        verbose_name_plural = "presentaciones"

    def __str__(self):
        return f"Presentación {self.fecha:%d/%m/%Y}"


class PacientePresentado(models.Model):
    ATENDIO = [("YACO", "Yaco"), ("CANDE", "Cande")]

    presentacion = models.ForeignKey(Presentacion, verbose_name="presentación", on_delete=models.CASCADE, related_name="pacientes")
    obra_social = models.ForeignKey("precios.ObraSocial", on_delete=models.PROTECT)
    nombre = models.CharField(max_length=120)
    autorizacion = models.CharField("autorización", max_length=40, blank=True)
    atendio = models.CharField("atendió", max_length=5, choices=ATENDIO, blank=True)
    notas = models.CharField(max_length=300, blank=True)
    orden_manual = models.CharField(max_length=40, blank=True)
    total_presentado = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ["pk"]
        verbose_name_plural = "pacientes presentados"

    def __str__(self):
        return f"Paciente presentado #{self.pk}"  # sin el nombre: esto se copia al registro del admin


class Derivacion(models.Model):
    LABORATORIOS = [("TURNER", "Turner"), ("CIBIC", "CIBIC"), ("OTRO", "Otro")]

    paciente = models.ForeignKey(PacientePresentado, null=True, blank=True, on_delete=models.SET_NULL, related_name="derivaciones")
    laboratorio = models.CharField(max_length=6, choices=LABORATORIOS)
    analisis = models.CharField("análisis", max_length=255)
    codigo_turner = models.CharField("código Turner", max_length=30, blank=True)
    importe = models.DecimalField(max_digits=14, decimal_places=2)
    incluye_iva = models.BooleanField("incluye IVA", default=False)
    documento = models.CharField(max_length=60)
    fecha = models.DateField()

    class Meta:
        ordering = ["-fecha", "-pk"]
        verbose_name = "derivación"
        verbose_name_plural = "derivaciones"

    def __str__(self):
        return f"{self.analisis} ({self.fecha:%d/%m/%Y})"

    @property
    def importe_sin_iva(self):
        if not self.incluye_iva:
            return self.importe
        return (self.importe / (1 + settings.BACKLAB_IVA)).quantize(Decimal("0.01"), ROUND_HALF_UP)
