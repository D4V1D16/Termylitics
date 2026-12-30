from __future__ import annotations

import asyncio

import httpx
import pytest

from stock_tui.adapters.providers import fx_api
from stock_tui.domain.contracts import Currency, FetchResult, FxRate, TickerStatus
from stock_tui.ports.fx_data import FxDataPort


def test_adapter_implements_port() -> None:
    adapter = fx_api.FxApiAdapter()
    assert isinstance(adapter, FxDataPort)


def test_fetch_rates_returns_success_and_typed_errors() -> None:
    requested_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_paths.append(request.url.path)
        if request.url.path.endswith("/USD"):
            return httpx.Response(
                200,
                json={
                    "result": "success",
                    "base_code": "USD",
                    "rates": {"USD": 1, "EUR": 0.9, "COP": 4000, "GBP": 0.8},
                },
            )
        return httpx.Response(
            200,
            json={"result": "error", "error-type": "unsupported-code"},
        )

    async def run() -> dict[tuple[Currency, Currency], FetchResult[FxRate]]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = fx_api.FxApiAdapter(client=client)
            return await adapter.fetch_rates(
                [
                    (Currency.USD, Currency.COP),
                    (Currency.USD, Currency.USD),
                    (Currency.EUR, Currency.USD),
                ]
            )

    results = asyncio.run(run())

    usd_cop = results[(Currency.USD, Currency.COP)]
    assert usd_cop.status is TickerStatus.OK
    assert usd_cop.data is not None
    assert usd_cop.data.rate == pytest.approx(4000.0)
    assert usd_cop.data.base is Currency.USD
    assert usd_cop.data.quote is Currency.COP

    identity = results[(Currency.USD, Currency.USD)]
    assert identity.status is TickerStatus.OK
    assert identity.data is not None
    assert identity.data.rate == 1.0

    eur_usd = results[(Currency.EUR, Currency.USD)]
    assert eur_usd.status is TickerStatus.ERROR
    assert eur_usd.data is None
    assert eur_usd.error is not None
    assert "unsupported-code" in eur_usd.error

    assert requested_paths == ["/v6/latest/USD", "/v6/latest/EUR"]


def test_fetch_rates_handles_http_failure_without_raising() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"result": "error"})

    async def run() -> dict[tuple[Currency, Currency], FetchResult[FxRate]]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            adapter = fx_api.FxApiAdapter(client=client)
            return await adapter.fetch_rates([(Currency.USD, Currency.EUR)])

    results = asyncio.run(run())

    result = results[(Currency.USD, Currency.EUR)]
    assert result.status is TickerStatus.ERROR
    assert result.data is None
    assert result.error is not None
