from __future__ import annotations

import asyncio
import math
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import yfinance as yf

from stock_tui.domain.contracts import FetchResult, Quote, ScreenerMetrics
from stock_tui.ports.market_data import MarketDataPort

_SOURCE = "yahoo"


class YahooFinanceAdapter(MarketDataPort):
    """Yahoo Finance adapter backed by yfinance running in worker threads."""

    def __init__(
        self,
        max_concurrency: int = 4,
        *,
        timeout: float = 10.0,
        semaphore: asyncio.Semaphore | None = None,
    ) -> None:
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be at least 1")
        if timeout <= 0:
            raise ValueError("timeout must be greater than 0")
        self._timeout = timeout
        self._semaphore = semaphore if semaphore is not None else asyncio.Semaphore(max_concurrency)

    async def fetch_quotes(self, symbols: Sequence[str]) -> dict[str, FetchResult[Quote]]:
        results = await asyncio.gather(*(self._fetch_quote(symbol) for symbol in _unique(symbols)))
        return {result.symbol: result for result in results}

    async def fetch_metrics(
        self, symbols: Sequence[str]
    ) -> dict[str, FetchResult[ScreenerMetrics]]:
        results = await asyncio.gather(
            *(self._fetch_metrics(symbol) for symbol in _unique(symbols))
        )
        return {result.symbol: result for result in results}

    async def _fetch_quote(self, symbol: str) -> FetchResult[Quote]:
        try:
            info = await self._get_info(symbol)
            return FetchResult[Quote].success(symbol, _build_quote(symbol, info))
        except Exception as exc:
            return FetchResult[Quote].failure(symbol, _format_error(exc))

    async def _fetch_metrics(self, symbol: str) -> FetchResult[ScreenerMetrics]:
        try:
            info = await self._get_info(symbol)
            return FetchResult[ScreenerMetrics].success(symbol, _build_metrics(symbol, info))
        except Exception as exc:
            return FetchResult[ScreenerMetrics].failure(symbol, _format_error(exc))

    async def _get_info(self, symbol: str) -> dict[str, Any]:
        if not symbol.strip():
            raise ValueError("symbol cannot be empty")
        async with self._semaphore:
            return await asyncio.wait_for(
                asyncio.to_thread(_load_info, symbol),
                timeout=self._timeout,
            )


def _unique(symbols: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(symbols))


def _load_info(symbol: str) -> dict[str, Any]:
    info = yf.Ticker(symbol).info
    if not isinstance(info, dict):
        raise ValueError(f"Unexpected Yahoo info payload for {symbol!r}")
    return info


def _build_quote(symbol: str, info: dict[str, Any]) -> Quote:
    price = _first_float(info, "currentPrice", "regularMarketPrice")
    if price is None:
        raise ValueError(f"No quote data returned for symbol {symbol!r}")

    raw_currency = info.get("currency")
    native_currency = raw_currency if isinstance(raw_currency, str) and raw_currency else "USD"
    return Quote(
        symbol=symbol,
        price=price,
        change=_first_float(info, "regularMarketChange"),
        change_pct=_first_float(info, "regularMarketChangePercent"),
        volume=_to_int(_first_value(info, "regularMarketVolume", "volume")),
        day_high=_first_float(info, "regularMarketDayHigh", "dayHigh"),
        day_low=_first_float(info, "regularMarketDayLow", "dayLow"),
        prev_close=_first_float(info, "regularMarketPreviousClose", "previousClose"),
        native_currency=native_currency,
        source=_SOURCE,
        fetched_at=datetime.now(UTC),
    )


def _build_metrics(symbol: str, info: dict[str, Any]) -> ScreenerMetrics:
    name = _to_str(info.get("longName")) or _to_str(info.get("shortName"))
    sector = _to_str(info.get("sector"))
    market_cap = _first_float(info, "marketCap")
    pe_trailing = _first_float(info, "trailingPE")
    pe_forward = _first_float(info, "forwardPE")
    dividend_yield = _first_float(info, "dividendYield")
    beta = _first_float(info, "beta")
    week_52_high = _first_float(info, "fiftyTwoWeekHigh")
    week_52_low = _first_float(info, "fiftyTwoWeekLow")

    if all(
        value is None
        for value in (
            name,
            sector,
            market_cap,
            pe_trailing,
            pe_forward,
            dividend_yield,
            beta,
            week_52_high,
            week_52_low,
        )
    ):
        raise ValueError(f"No screener metrics returned for symbol {symbol!r}")

    return ScreenerMetrics(
        symbol=symbol,
        name=name,
        sector=sector,
        market_cap=market_cap,
        pe_trailing=pe_trailing,
        pe_forward=pe_forward,
        dividend_yield=dividend_yield,
        beta=beta,
        week_52_high=week_52_high,
        week_52_low=week_52_low,
        source=_SOURCE,
        fetched_at=datetime.now(UTC),
    )


def _first_value(info: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = info.get(key)
        if value is not None:
            return value
    return None


def _first_float(info: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = _to_float(info.get(key))
        if value is not None:
            return value
    return None


def _to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _to_int(value: Any) -> int | None:
    number = _to_float(value)
    return int(number) if number is not None else None


def _to_str(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _format_error(exc: Exception) -> str:
    message = str(exc).strip()
    return f"{type(exc).__name__}: {message}" if message else type(exc).__name__
