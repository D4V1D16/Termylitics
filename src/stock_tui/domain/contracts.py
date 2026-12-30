from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Currency(StrEnum):
    USD = "USD"
    EUR = "EUR"
    COP = "COP"


class TickerStatus(StrEnum):
    OK = "OK"
    STALE = "STALE"
    ERROR = "ERROR"


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")


class Quote(_StrictModel):
    """Tier 1: Price data (TTL: 15-30s during market hours)."""

    symbol: str
    price: float
    change: float | None = None
    change_pct: float | None = None
    volume: int | None = None
    day_high: float | None = None
    day_low: float | None = None
    prev_close: float | None = None
    native_currency: str = "USD"
    source: str
    fetched_at: datetime


class ScreenerMetrics(_StrictModel):
    """Tier 2: Fundamentals/slow metrics (TTL: 6-24h)."""

    symbol: str
    name: str | None = None
    sector: str | None = None
    market_cap: float | None = None
    pe_trailing: float | None = None
    pe_forward: float | None = None
    dividend_yield: float | None = None
    beta: float | None = None
    week_52_high: float | None = None
    week_52_low: float | None = None
    source: str
    fetched_at: datetime


class FetchResult[T](_StrictModel):
    """Per-ticker outcome so one failure never aborts a batch."""

    symbol: str
    status: TickerStatus
    data: T | None = None
    error: str | None = None

    @classmethod
    def success(cls, symbol: str, data: T) -> FetchResult[T]:
        return cls(symbol=symbol, status=TickerStatus.OK, data=data)

    @classmethod
    def failure(cls, symbol: str, message: str) -> FetchResult[T]:
        return cls(symbol=symbol, status=TickerStatus.ERROR, error=message)


class FxRate(_StrictModel):
    """Tier 3: Exchange rate against base (TTL: 15-30m)."""

    base: Currency = Currency.USD
    quote: Currency
    rate: float = Field(gt=0)
    fetched_at: datetime


class ScreenerRow(_StrictModel):
    """Unified final contract rendered by the UI (Rich / Textual)."""

    symbol: str
    name: str | None = None
    price: float | None = None
    display_currency: Currency = Currency.USD
    change_pct: float | None = None
    volume: int | None = None
    market_cap: float | None = None
    pe_trailing: float | None = None
    pe_forward: float | None = None
    dividend_yield: float | None = None
    week_52_high: float | None = None
    week_52_low: float | None = None
    status: TickerStatus = TickerStatus.OK
    last_updated: datetime | None = None
    error_message: str | None = None
