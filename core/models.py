from django.db import models


class ConfiguracionLaboratorio(models.Model):
    """Una sola fila: nombre y logo del laboratorio (el logo vive en la base)."""

    nombre = models.CharField(max_length=120, default="Laboratorio")
    logo = models.BinaryField(null=True, blank=True, editable=False)
    logo_tipo = models.CharField(max_length=30, blank=True, default="")

    class Meta:
        verbose_name = "configuración del laboratorio"
        verbose_name_plural = "configuración del laboratorio"

    def __str__(self):
        return self.nombre

    @classmethod
    def actual(cls):
        return cls.objects.get_or_create(pk=1)[0]

    @property
    def tiene_logo(self):
        return bool(self.logo_tipo)
