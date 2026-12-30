from __future__ import annotations

import asyncio
import math
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import httpx

from stock_tui.domain.contracts import Currency, FetchResult, FxRate
from stock_tui.ports.fx_data import FxDataPort

_DEFAULT_BASE_URL = "https://open.er-api.com/v6/latest"


class FxApiAdapter(FxDataPort):
    """Keyless FX adapter backed by open.er-api.com JSON endpoints."""

    def __init__(
        self,
        *,
        base_url: str = _DEFAULT_BASE_URL,
        timeout: float = 10.0,
        max_concurrency: int = 4,
        semaphore: asyncio.Semaphore | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be at least 1")
        if timeout <= 0:
            raise ValueError("timeout must be greater than 0")
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._client = client
        self._semaphore = semaphore if semaphore is not None else asyncio.Semaphore(max_concurrency)

    async def fetch_rates(
        self, pairs: Sequence[tuple[Currency, Currency]]
    ) -> dict[tuple[Currency, Currency], FetchResult[FxRate]]:
        unique_pairs = list(dict.fromkeys(pairs))
        if not unique_pairs:
            return {}

        results: dict[tuple[Currency, Currency], FetchResult[FxRate]] = {}
        now = datetime.now(UTC)
        quotes_by_base: dict[Currency, set[Currency]] = {}

        for base, quote in unique_pairs:
            if base == quote:
                symbol = _pair_symbol(base, quote)
                results[(base, quote)] = FetchResult[FxRate].success(
                    symbol,
                    FxRate(base=base, quote=quote, rate=1.0, fetched_at=now),
                )
            else:
                quotes_by_base.setdefault(base, set()).add(quote)

        if quotes_by_base:
            bases = list(quotes_by_base)
            if self._client is not None:
                fetched = await self._fetch_all_bases(self._client, bases)
            else:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    fetched = await self._fetch_all_bases(client, bases)

            for base in bases:
                outcome = fetched[base]
                for quote in quotes_by_base[base]:
                    pair = (base, quote)
                    symbol = _pair_symbol(base, quote)
                    if isinstance(outcome, str):
                        results[pair] = FetchResult[FxRate].failure(symbol, outcome)
                        continue
                    rate = outcome.get(quote)
                    if rate is None:
                        results[pair] = FetchResult[FxRate].failure(
                            symbol, f"Missing FX rate for pair {symbol}"
                        )
                        continue
                    results[pair] = FetchResult[FxRate].success(
                        symbol,
                        FxRate(
                            base=base,
                            quote=quote,
                            rate=rate,
                            fetched_at=datetime.now(UTC),
                        ),
                    )

        return {pair: results[pair] for pair in unique_pairs}

    async def _fetch_all_bases(
        self, client: httpx.AsyncClient, bases: list[Currency]
    ) -> dict[Currency, dict[Currency, float] | str]:
        outcomes = await asyncio.gather(*(self._fetch_base_safe(client, base) for base in bases))
        return dict(outcomes)

    async def _fetch_base_safe(
        self, client: httpx.AsyncClient, base: Currency
    ) -> tuple[Currency, dict[Currency, float] | str]:
        try:
            return base, await self._fetch_base_rates(client, base)
        except Exception as exc:
            return base, _format_error(exc)

    async def _fetch_base_rates(
        self, client: httpx.AsyncClient, base: Currency
    ) -> dict[Currency, float]:
        async with self._semaphore:
            response = await client.get(
                f"{self._base_url}/{base.value}",
                timeout=self._timeout,
            )
        response.raise_for_status()
        payload: Any = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Unexpected FX response payload")
        if payload.get("result") != "success":
            error_type = payload.get("error-type")
            detail = str(error_type) if error_type is not None else "unknown error"
            raise ValueError(f"FX provider error: {detail}")
        raw_rates = payload.get("rates")
        if not isinstance(raw_rates, dict):
            raise ValueError("FX response is missing rates")

        rates: dict[Currency, float] = {}
        for code, raw_rate in raw_rates.items():
            if not isinstance(code, str):
                continue
            try:
                currency = Currency(code)
            except ValueError:
                continue
            rate = _to_positive_float(raw_rate)
            if rate is not None:
                rates[currency] = rate
        return rates


def _pair_symbol(base: Currency, quote: Currency) -> str:
    return f"{base.value}/{quote.value}"


def _to_positive_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def _format_error(exc: Exception) -> str:
    message = str(exc).strip()
    return f"{type(exc).__name__}: {message}" if message else type(exc).__name__
