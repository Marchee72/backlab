from decimal import ROUND_HALF_UP, Decimal

from .models import ExcepcionUB, PracticaNBU, ValorUB, VersionNBUObraSocial


def _excepcion_vigente(os, codigo_nbu, fecha, **filtros):
    # desde más reciente; ante empate, la última creada (id mayor)
    return (
        ExcepcionUB.objects.filter(obra_social=os, codigo_nbu=codigo_nbu, desde__lte=fecha, **filtros)
        .order_by('-desde', '-id')
        .first()
    )


def _vigencias(os):
    """[(desde, versión)] de la obra social, la más nueva primero. Se lee una vez por instancia: una carga de factura
    consulta cientos de renglones. ponytail: una instancia de vida larga no ve vigencias cargadas después."""
    if not hasattr(os, '_vigencias_nbu'):
        os._vigencias_nbu = [(v.desde, v.version) for v in VersionNBUObraSocial.objects.filter(
            obra_social=os).select_related('version').order_by('-desde')]
    return os._vigencias_nbu


def versiones_nbu(os, fecha):
    """Versión NBU vigente a `fecha` (o la inicial de la obra social) y sus `base`, la más cercana primero (corta ciclos)."""
    vigente = next((v for desde, v in _vigencias(os) if desde <= fecha), None)
    version, vistas = vigente or os.version_nbu, set()
    while version and version.pk not in vistas:
        vistas.add(version.pk)
        yield version
        version = version.base


def ub_de(os, codigo_nbu, fecha):
    exc = _excepcion_vigente(os, codigo_nbu, fecha, ub__isnull=False)
    if exc:
        return exc.ub
    for version in versiones_nbu(os, fecha):
        ub = PracticaNBU.objects.filter(version=version, codigo=codigo_nbu).values_list('ub', flat=True).first()
        if ub is not None:
            return ub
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
