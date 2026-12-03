from django.conf import settings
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


class ArchivoSubido(models.Model):
    """Archivo original subido por el usuario; el contenido vive en la base."""

    FACTURA, RECIBO, TURNER = "FACTURA", "RECIBO", "TURNER"
    TIPOS = [(FACTURA, "Factura"), (RECIBO, "Recibo"), (TURNER, "Nomenclador Turner")]

    tipo = models.CharField(max_length=10, choices=TIPOS)
    nombre = models.CharField(max_length=255)
    contenido = models.BinaryField()
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    subido = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.nombre
