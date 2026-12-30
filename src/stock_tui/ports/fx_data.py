from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from stock_tui.domain.contracts import Currency, FetchResult, FxRate


@runtime_checkable
class FxDataPort(Protocol):
    """Foreign exchange rate provider contract."""

    async def fetch_rates(
        self, pairs: Sequence[tuple[Currency, Currency]]
    ) -> dict[tuple[Currency, Currency], FetchResult[FxRate]]:
        """Fetch FX rates for the requested ``(base, quote)`` pairs.

        Each requested pair maps to its own result so a single failed pair
        never aborts the batch.
        """
        ...
