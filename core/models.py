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

    tiene_logo = False  # lo fija el context processor

    @classmethod
    def con_logo(cls):
        """Fila con logo cargado: misma condición para /logo y para la cabecera."""
        return cls.objects.filter(pk=1).exclude(logo__isnull=True).exclude(logo=b"")
