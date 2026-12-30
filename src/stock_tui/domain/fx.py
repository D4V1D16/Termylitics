from __future__ import annotations

from collections import deque
from collections.abc import Iterable

from stock_tui.domain.contracts import Currency, FxRate


class FxConversionError(LookupError):
    """Raised when no conversion path exists between two currencies."""


def conversion_rate(
    source: Currency,
    target: Currency,
    rates: Iterable[FxRate],
) -> float:
    """Return the multiplicative rate to convert ``source`` into ``target``.

    Identity conversions (``USD -> USD``) always return ``1.0``. Direct pairs
    are preferred; otherwise the shortest inverse or cross-rate path is used
    (for example ``EUR -> USD -> COP``). Raises ``FxConversionError`` when no
    path can be built from the supplied rates.
    """
    if source == target:
        return 1.0

    graph = _build_graph(rates)
    queue: deque[tuple[Currency, float]] = deque([(source, 1.0)])
    visited: set[Currency] = {source}

    while queue:
        current, accumulated = queue.popleft()
        neighbours = graph.get(current)
        if neighbours is None:
            continue
        for neighbour, rate in neighbours.items():
            if neighbour in visited:
                continue
            combined = accumulated * rate
            if neighbour == target:
                return combined
            visited.add(neighbour)
            queue.append((neighbour, combined))

    raise FxConversionError(f"No FX conversion path from {source.value} to {target.value}")


def convert_amount(
    amount: float,
    source: Currency,
    target: Currency,
    rates: Iterable[FxRate],
) -> float:
    """Convert a monetary amount at read time using the supplied rates."""
    return amount * conversion_rate(source, target, rates)


def _build_graph(rates: Iterable[FxRate]) -> dict[Currency, dict[Currency, float]]:
    graph: dict[Currency, dict[Currency, float]] = {}
    for fx_rate in rates:
        if fx_rate.base == fx_rate.quote:
            continue
        graph.setdefault(fx_rate.base, {})[fx_rate.quote] = fx_rate.rate
        graph.setdefault(fx_rate.quote, {})[fx_rate.base] = 1.0 / fx_rate.rate
    return graph
