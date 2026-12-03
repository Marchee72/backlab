from decimal import ROUND_HALF_UP, Decimal

from .models import ExcepcionUB, PracticaNBU, ValorUB


def _excepcion_vigente(os, codigo_nbu, fecha, **filtros):
    # desde más reciente; ante empate, la última creada (id mayor)
    return (
        ExcepcionUB.objects.filter(obra_social=os, codigo_nbu=codigo_nbu, desde__lte=fecha, **filtros)
        .order_by('-desde', '-id')
        .first()
    )


def ub_de(os, codigo_nbu, fecha):
    exc = _excepcion_vigente(os, codigo_nbu, fecha, ub__isnull=False)
    if exc:
        return exc.ub
    version, vistas = os.version_nbu, set()
    while version and version.pk not in vistas:  # corta ciclos de `base`
        vistas.add(version.pk)
        ub = PracticaNBU.objects.filter(version=version, codigo=codigo_nbu).values_list('ub', flat=True).first()
        if ub is not None:
            return ub
        version = version.base
    return None


def valor_ub(os, fecha):
    return ValorUB.objects.filter(obra_social=os, desde__lte=fecha).order_by('-desde').values_list('valor', flat=True).first()


def precio_esperado(os, codigo_nbu, fecha):
    exc = _excepcion_vigente(os, codigo_nbu, fecha)
    if exc and exc.precio_fijo is not None:
        return exc.precio_fijo
    ub, valor = ub_de(os, codigo_nbu, fecha), valor_ub(os, fecha)
    if ub is None or valor is None:
        return None
    return (ub * valor).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
