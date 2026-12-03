from .models import Diferencia

NOTA_AUTO = "Resuelta automáticamente: ya no se detecta"


def registrar(clave, tipo, descripcion, monto, **refs) -> Diferencia:
    """Crea o actualiza por clave; conserva estado y nota salvo una RESUELTA automática, que reabre."""
    d, creada = Diferencia.objects.get_or_create(
        clave=clave, defaults={"tipo": tipo, "descripcion": descripcion, "monto": monto, **refs})
    if not creada:
        d.tipo, d.descripcion, d.monto = tipo, descripcion, monto
        for k, v in refs.items():
            setattr(d, k, v)
        if d.estado == "RESUELTA" and d.nota == NOTA_AUTO:
            d.estado, d.nota = "PENDIENTE", ""
        d.save()
    return d


def cerrar_obsoletas(prefijo, vigentes) -> int:
    assert prefijo.endswith(":"), "el prefijo debe terminar en ':' para no cerrar claves de otros ids"
    obsoletas = Diferencia.objects.filter(
        clave__startswith=prefijo, estado__in=["PENDIENTE", "RECLAMADA"]).exclude(clave__in=vigentes)
    return obsoletas.update(estado="RESUELTA", nota=NOTA_AUTO)


def cambiar_estado(d, estado, nota) -> Diferencia:
    """Cambio manual: fija estado y nota tal cual. DESCARTADA exige nota."""
    if estado not in dict(Diferencia.ESTADOS):
        raise ValueError("Estado no válido.")
    nota = nota.strip()
    if estado == "DESCARTADA" and not nota:
        raise ValueError("Para descartar una diferencia escribí una nota que explique por qué.")
    d.estado, d.nota = estado, nota
    d.save(update_fields=["estado", "nota"])
    return d
