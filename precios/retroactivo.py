"""Detecta los cambios que tocan meses ya pasados y guarda versiones «desde hoy» sin pisar lo viejo."""
from dataclasses import dataclass
from datetime import date

from django.utils.text import capfirst

from core.templatetags.formatos import pesos

from .models import (
    CostoDerivacion,
    ExcepcionUB,
    ItemTurner,
    NomencladorTurner,
    ObraSocial,
    PracticaNBU,
    RelacionTurner,
    TipoAnalisis,
    ValorUB,
    VersionNBU,
    VersionNBUObraSocial,
)

# modelo -> (campos de la clave, campos de valor). Cada fila vale desde `desde` hasta la siguiente de su clave.
FECHADOS = {
    ValorUB: (("obra_social",), ("valor",)),
    VersionNBUObraSocial: (("obra_social",), ("version",)),
    ExcepcionUB: (("obra_social", "codigo_nbu"), ("ub", "precio_fijo")),
    TipoAnalisis: (("relacion",), ("propio",)),
    CostoDerivacion: (("relacion",), ("importe",)),
}

# modelo -> campos sin vigencia: cambiarlos cambia todos los meses.
SIN_FECHA = {
    PracticaNBU: ("ub",),
    ObraSocial: ("version_nbu",),
    VersionNBU: ("base",),
    RelacionTurner: ("codigo_turner", "componentes"),
    ItemTurner: ("precio",),
    NomencladorTurner: ("fecha",),  # turner.nomenclador_vigente elige por fecha
}


@dataclass(frozen=True)
class Cambio:
    texto: str
    permite_desde_hoy: bool

    @property
    def firma(self):
        """Lo que el panel manda de vuelta por cada cambio que mostró: la elección vale solo para esos."""
        return f"{self.permite_desde_hoy:d} {self.texto}"


_MESES_ANTERIORES = Cambio("Esto cambia también los meses anteriores", False)


def _desde_mes(desde):
    return Cambio(f"Cambia los números desde {desde:%m/%Y}", False)


def _mostrar(obj):
    # en ExcepcionUB solo uno de ub / precio_fijo tiene valor
    campo, valor = next((c, getattr(obj, c)) for c in FECHADOS[type(obj)][1] if getattr(obj, c) is not None)
    if campo == "propio":
        return "Propio" if valor else "Derivado"
    if campo == "ub":
        return f"{valor.normalize():f}".replace(".", ",") + " U.B."
    if campo == "version":
        return str(valor)
    return pesos(valor)


def _es_vigente(obj, hoy):
    modelo = type(obj)
    clave = {c: getattr(obj, c) for c in FECHADOS[modelo][0]}
    # ante igual `desde` manda la última cargada, como en servicios._excepcion_vigente
    vigente = modelo._default_manager.filter(**clave, desde__lte=hoy).order_by("-desde", "-id").first()
    return vigente is not None and vigente.pk == obj.pk


def aviso_borrar(obj, hoy: date) -> Cambio | None:
    if type(obj) in FECHADOS:
        return _desde_mes(obj.desde) if obj.desde < hoy else None
    return _MESES_ANTERIORES if type(obj) in SIN_FECHA else None


def cambio_de_form(form, hoy: date, borrar: bool = False) -> Cambio | None:
    """`form` es un ModelForm válido (o marcado para borrar). None: no toca meses anteriores."""
    obj = form.instance
    modelo = type(obj)
    if obj._state.adding:
        # el renglón extra en blanco de un formset es válido y no trae `desde`
        if borrar or modelo not in FECHADOS or obj.desde is None:
            return None
        return _desde_mes(obj.desde) if obj.desde < hoy else None

    # de la base: el form ya copió lo nuevo sobre `obj`
    viejo = modelo._default_manager.get(pk=obj.pk)
    if borrar:
        return aviso_borrar(viejo, hoy)
    cambiados = set(form.changed_data)
    if modelo in SIN_FECHA:
        return _MESES_ANTERIORES if cambiados & set(SIN_FECHA[modelo]) else None
    if modelo not in FECHADOS:
        return None

    claves, valores = FECHADOS[modelo]
    # mover la fecha o la clave no se puede hacer «desde hoy»: es corregir
    if cambiados & {"desde", *claves}:
        desde = min(viejo.desde, obj.desde)
        return _desde_mes(desde) if desde < hoy else None
    if not cambiados & set(valores) or viejo.desde >= hoy:
        return None
    clave = ", ".join(str(getattr(viejo, c)) for c in claves)
    texto = (
        f"{capfirst(modelo._meta.verbose_name)} de {clave}: {_mostrar(viejo)} → {_mostrar(obj)} "
        f"(vigente desde {viejo.desde:%d/%m/%Y})"
    )
    return Cambio(texto, _es_vigente(viejo, hoy))


def guardar_desde_hoy(obj, hoy: date):
    """Guarda los valores de `obj` como fila `desde=hoy` de su clave (la crea o actualiza); la fila vieja no se toca."""
    modelo = type(obj)
    claves, valores = FECHADOS[modelo]
    clave = {c: getattr(obj, c) for c in claves}
    nuevo = modelo._default_manager.filter(**clave, desde=hoy).order_by("-id").first() or modelo(**clave, desde=hoy)
    for campo in (*valores, "nota"):
        if hasattr(obj, campo):
            setattr(nuevo, campo, getattr(obj, campo))
    nuevo.save()
    return nuevo
