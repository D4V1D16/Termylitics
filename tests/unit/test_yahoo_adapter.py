from __future__ import annotations

import asyncio
from typing import Any

import pytest

from stock_tui.adapters.providers import yahoo
from stock_tui.domain.contracts import TickerStatus
from stock_tui.ports.market_data import MarketDataPort


class _FakeTicker:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol

    @property
    def info(self) -> dict[str, Any]:
        if self.symbol == "INVALIDTICKER":
            return {"trailingPegRatio": None}
        if self.symbol == "BOOM":
            raise RuntimeError("provider exploded")
        return {
            "currentPrice": 123.45,
            "regularMarketChange": 1.5,
            "regularMarketChangePercent": 1.2,
            "regularMarketVolume": 1000,
            "regularMarketDayHigh": 125.0,
            "regularMarketDayLow": 120.0,
            "regularMarketPreviousClose": 121.95,
            "currency": "GBP",
            "longName": "Example PLC",
            "sector": "Technology",
            "marketCap": 1_000_000,
            "trailingPE": 20.0,
            "forwardPE": float("nan"),
            "dividendYield": None,
            "beta": float("nan"),
            "fiftyTwoWeekHigh": 150.0,
            "fiftyTwoWeekLow": 90.0,
        }


@pytest.fixture
def fake_yahoo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(yahoo.yf, "Ticker", _FakeTicker)


def test_adapter_implements_port() -> None:
    adapter = yahoo.YahooFinanceAdapter()
    assert isinstance(adapter, MarketDataPort)


def test_fetch_quotes_isolates_failures(fake_yahoo: None) -> None:
    adapter = yahoo.YahooFinanceAdapter(max_concurrency=2)

    results = asyncio.run(adapter.fetch_quotes(["AAPL", "INVALIDTICKER", "BOOM"]))

    assert results["AAPL"].status is TickerStatus.OK
    assert results["AAPL"].data is not None
    assert results["AAPL"].data.price == 123.45
    assert results["AAPL"].data.native_currency == "GBP"

    assert results["INVALIDTICKER"].status is TickerStatus.ERROR
    assert results["INVALIDTICKER"].data is None
    assert results["INVALIDTICKER"].error is not None

    assert results["BOOM"].status is TickerStatus.ERROR
    assert "provider exploded" in (results["BOOM"].error or "")


def test_fetch_metrics_accepts_null_and_nan_optional_fields(fake_yahoo: None) -> None:
    adapter = yahoo.YahooFinanceAdapter()

    results = asyncio.run(adapter.fetch_metrics(["AAPL", "INVALIDTICKER"]))

    assert results["AAPL"].status is TickerStatus.OK
    metrics = results["AAPL"].data
    assert metrics is not None
    assert metrics.pe_trailing == 20.0
    assert metrics.pe_forward is None
    assert metrics.dividend_yield is None
    assert metrics.beta is None

    assert results["INVALIDTICKER"].status is TickerStatus.ERROR
