from django.db import models
from django.utils import timezone


class Diferencia(models.Model):
    TIPOS = [(t, t) for t in (
        "PRECIO SIN_PRECIO TOTAL_FACTURA DUPLICADO PORCENTAJE_RECIBO REMITO_SIN_FACTURA DEDUCCION "
        "PACIENTE_NO_ENCONTRADO DERIVACION_PRECIO DERIVACION_SIN_PACIENTE").split()]
    ESTADOS = [(e, e) for e in "PENDIENTE RECLAMADA RESUELTA DESCARTADA".split()]

    clave = models.CharField(max_length=200, unique=True)
    tipo = models.CharField(max_length=30, choices=TIPOS)
    descripcion = models.TextField()
    monto = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    estado = models.CharField(max_length=12, choices=ESTADOS, default="PENDIENTE")
    nota = models.TextField(blank=True)
    detectada = models.DateField(default=timezone.localdate)
    fecha_limite_reclamo = models.DateField(null=True, blank=True)
    factura = models.ForeignKey("cobranza.Factura", null=True, blank=True, on_delete=models.CASCADE, related_name="diferencias")
    prestacion = models.ForeignKey("cobranza.Prestacion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    recibo = models.ForeignKey("cobranza.Recibo", null=True, blank=True, on_delete=models.CASCADE, related_name="diferencias")
    paciente = models.ForeignKey("pacientes.PacientePresentado", null=True, blank=True, on_delete=models.SET_NULL, related_name="diferencias")
    derivacion = models.ForeignKey("pacientes.Derivacion", null=True, blank=True, on_delete=models.SET_NULL, related_name="diferencias")

    class Meta:
        verbose_name_plural = "diferencias"

    def __str__(self):
        return f"{self.tipo} {self.clave}"
