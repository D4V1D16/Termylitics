from __future__ import annotations

from datetime import UTC, datetime

import pytest

from stock_tui.domain.contracts import Currency, FxRate
from stock_tui.domain.fx import FxConversionError, conversion_rate, convert_amount

_NOW = datetime.now(UTC)


def _rate(base: Currency, quote: Currency, rate: float) -> FxRate:
    return FxRate(base=base, quote=quote, rate=rate, fetched_at=_NOW)


def test_identity_conversion_requires_no_rates() -> None:
    assert conversion_rate(Currency.USD, Currency.USD, []) == 1.0
    assert convert_amount(123.45, Currency.EUR, Currency.EUR, []) == 123.45


def test_direct_conversion() -> None:
    rates = [_rate(Currency.USD, Currency.COP, 4000.0)]

    assert conversion_rate(Currency.USD, Currency.COP, rates) == pytest.approx(4000.0)
    assert convert_amount(10.0, Currency.USD, Currency.COP, rates) == pytest.approx(40_000.0)


def test_inverse_direct_conversion() -> None:
    rates = [_rate(Currency.EUR, Currency.USD, 1.25)]

    assert conversion_rate(Currency.USD, Currency.EUR, rates) == pytest.approx(0.8)


def test_cross_rate_conversion_eur_to_usd_to_cop() -> None:
    rates = [
        _rate(Currency.EUR, Currency.USD, 1.1),
        _rate(Currency.USD, Currency.COP, 4000.0),
    ]

    assert conversion_rate(Currency.EUR, Currency.COP, rates) == pytest.approx(4400.0)
    assert convert_amount(2.0, Currency.EUR, Currency.COP, rates) == pytest.approx(8800.0)


def test_missing_path_raises_typed_error() -> None:
    rates = [_rate(Currency.EUR, Currency.USD, 1.1)]

    with pytest.raises(FxConversionError):
        conversion_rate(Currency.EUR, Currency.COP, rates)
