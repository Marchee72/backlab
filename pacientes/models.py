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

    presentacion = models.ForeignKey(Presentacion, on_delete=models.CASCADE, related_name="pacientes")
    obra_social = models.ForeignKey("precios.ObraSocial", on_delete=models.PROTECT)
    nombre = models.CharField(max_length=120)
    autorizacion = models.CharField(max_length=40, blank=True)
    atendio = models.CharField(max_length=5, choices=ATENDIO, blank=True)
    notas = models.CharField(max_length=300, blank=True)
    orden_manual = models.CharField(max_length=40, blank=True)
    total_presentado = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ["pk"]
        verbose_name_plural = "pacientes presentados"
