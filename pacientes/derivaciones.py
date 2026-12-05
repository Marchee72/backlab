import re
import unicodedata
from datetime import timedelta

from django.conf import settings

from control.registro import cerrar_obsoletas, registrar
from core.templatetags.formatos import pesos
from precios.turner import nomenclador_vigente

from .models import PacientePresentado

LIMITE_BUSQUEDA = 50


def normalizar(texto: str) -> str:
    """Sin tildes, sin puntuación, en minúsculas y con espacios simples."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", sin_tildes.lower()).split())


def buscar_pacientes(q: str) -> list[PacientePresentado]:
    """Presentados cuyo nombre contiene todas las palabras de `q`. Vacío: los más recientes.
    ponytail: filtra en Python sobre toda la tabla; pasar a una columna normalizada si crece a decenas de miles."""
    palabras = normalizar(q).split()
    pacientes = PacientePresentado.objects.select_related("presentacion").order_by("-presentacion__fecha", "-pk")
    if not palabras:
        return list(pacientes[:LIMITE_BUSQUEDA])
    res = []
    for p in pacientes.iterator():
        n = normalizar(p.nombre)
        if all(w in n for w in palabras):
            res.append(p)
            if len(res) == LIMITE_BUSQUEDA:
                break
    return res


def controlar_derivacion(d) -> None:
    """Registra o cierra las diferencias de una derivación. Llamar al guardar (alta o cambio)."""
    limite = d.fecha + timedelta(days=settings.BACKLAB_DIAS_RECLAMO)
    clave = f"DERIV:{d.id}:"
    if d.laboratorio == "TURNER" and d.codigo_turner:
        n, aprox = nomenclador_vigente(d.fecha)
        item = n.items.filter(codigo=d.codigo_turner).order_by("orden").first() if n else None
        nota = " (nomenclador aproximado: la fecha es anterior al primero cargado)" if aprox else ""
        if item is None:
            registrar(clave, "DERIVACION_PRECIO",
                      f"Derivación {d.documento}: el código {d.codigo_turner} no está en el nomenclador vigente{nota}.",
                      None, derivacion=d, fecha_limite_reclamo=limite)
        else:
            monto = d.importe_sin_iva - item.precio
            if abs(monto) > settings.BACKLAB_TOLERANCIA:
                registrar(clave, "DERIVACION_PRECIO",
                          f"Derivación {d.documento}: se pagó {pesos(d.importe_sin_iva)} sin IVA y el nomenclador dice {pesos(item.precio)}{nota}.",
                          monto, derivacion=d, fecha_limite_reclamo=limite)
            else:
                cerrar_obsoletas(f"DERIV:{d.id}:", set())
    else:
        cerrar_obsoletas(f"DERIV:{d.id}:", set())
    if d.paciente_id is None:
        registrar(f"DERIVSINPAC:{d.id}:", "DERIVACION_SIN_PACIENTE",
                  f"Derivación {d.documento} sin paciente asignado.", d.importe_sin_iva,
                  derivacion=d, fecha_limite_reclamo=limite)
    else:
        cerrar_obsoletas(f"DERIVSINPAC:{d.id}:", set())
