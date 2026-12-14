from django.conf import settings
from django.db import models


class ConfiguracionLaboratorio(models.Model):
    """Una sola fila: nombre y logo del laboratorio (el logo vive en la base)."""

    nombre = models.CharField(max_length=120, default="Laboratorio")
    logo = models.BinaryField(null=True, blank=True, editable=False)
    logo_tipo = models.CharField(max_length=30, blank=True, default="")
    GAMAS = [("naranja", "Naranja"), ("agua", "Verde agua"), ("celeste", "Celeste")]  # los colores, en backlab.css
    gama = models.CharField("Colores de la app", max_length=10, choices=GAMAS, default="naranja")

    class Meta:
        verbose_name = "configuración del laboratorio"
        verbose_name_plural = "configuración del laboratorio"

    def __str__(self):
        return self.nombre

    @classmethod
    def actual(cls):
        return cls.objects.get_or_create(pk=1)[0]

    tiene_logo = False  # lo fija el context processor

    @property
    def iniciales(self) -> str:
        """Marca sin logo: 'Laboratorio MB' -> 'MB'; 'Laboratorio de Análisis Rosario' -> 'AR'."""
        palabras = [p for p in self.nombre.split() if p.lower() not in ("laboratorio", "de", "del")]
        if not palabras:
            return self.nombre[:2].upper()
        if len(palabras) == 1:
            return palabras[0][:2].upper()
        return "".join(p[0] for p in palabras[:2]).upper()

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
