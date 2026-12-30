from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from stock_tui.domain.contracts import FetchResult, Quote, ScreenerMetrics


@runtime_checkable
class MarketDataPort(Protocol):
    """Market data provider contract."""

    async def fetch_quotes(self, symbols: Sequence[str]) -> dict[str, FetchResult[Quote]]:
        """Fetch Tier 1 quotes, returning a result per requested symbol."""
        ...

    async def fetch_metrics(
        self, symbols: Sequence[str]
    ) -> dict[str, FetchResult[ScreenerMetrics]]:
        """Fetch Tier 2 screener metrics, returning a result per requested symbol."""
        ...
