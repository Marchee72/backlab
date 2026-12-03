from datetime import date
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from precios.models import ExcepcionUB, ValorUB


def test_excepcion_requiere_ub_o_precio_fijo(db, os_prueba):
    with pytest.raises(IntegrityError), transaction.atomic():
        ExcepcionUB.objects.create(obra_social=os_prueba, codigo_nbu="660475", desde=date(2026, 1, 1))


def test_excepcion_no_admite_ambos(db, os_prueba):
    with pytest.raises(IntegrityError), transaction.atomic():
        ExcepcionUB.objects.create(obra_social=os_prueba, codigo_nbu="660475", desde=date(2026, 1, 1),
                                   ub=Decimal("5"), precio_fijo=Decimal("100"))


def test_excepcion_valida(db, os_prueba):
    ExcepcionUB.objects.create(obra_social=os_prueba, codigo_nbu="660475", desde=date(2026, 1, 1), ub=Decimal("5"))


def test_cambio_de_valor_queda_en_historial(db, os_prueba):
    v = ValorUB.objects.create(obra_social=os_prueba, valor=Decimal("1446"), desde=date(2026, 1, 1))
    v.valor = Decimal("1497")
    v.save()
    assert [h.valor for h in v.history.all()] == [Decimal("1497"), Decimal("1446")]
