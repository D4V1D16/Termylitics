"""Live check for the Yahoo Finance adapter (Ticket 1, Phase 1)."""

from __future__ import annotations

import asyncio

from stock_tui.adapters.providers.yahoo import YahooFinanceAdapter
from stock_tui.domain.contracts import TickerStatus

VALID_SYMBOLS = ("AAPL", "MSFT")
INVALID_SYMBOL = "INVALIDTICKER"
SYMBOLS = (*VALID_SYMBOLS, INVALID_SYMBOL)


async def main() -> int:
    adapter = YahooFinanceAdapter()
    quotes = await adapter.fetch_quotes(SYMBOLS)
    metrics = await adapter.fetch_metrics(SYMBOLS)

    print("Quotes:")
    for symbol in SYMBOLS:
        result = quotes[symbol]
        data = result.data
        detail = (
            f"price={data.price} currency={data.native_currency}"
            if data is not None
            else f"error={result.error}"
        )
        print(f"  {symbol}: {result.status.value} {detail}")

    print("Screener metrics:")
    for symbol in SYMBOLS:
        result = metrics[symbol]
        data = result.data
        detail = (
            f"name={data.name} sector={data.sector} pe={data.pe_trailing} "
            f"forward_pe={data.pe_forward} beta={data.beta}"
            if data is not None
            else f"error={result.error}"
        )
        print(f"  {symbol}: {result.status.value} {detail}")

    valid_ok = all(
        quotes[symbol].status is TickerStatus.OK
        and quotes[symbol].data is not None
        and metrics[symbol].status is TickerStatus.OK
        and metrics[symbol].data is not None
        for symbol in VALID_SYMBOLS
    )
    invalid_error = (
        quotes[INVALID_SYMBOL].status is TickerStatus.ERROR
        and metrics[INVALID_SYMBOL].status is TickerStatus.ERROR
    )
    if not valid_ok or not invalid_error:
        print("FAILED: expected valid tickers OK and invalid ticker ERROR")
        return 1
    print("OK: valid tickers returned data and invalid ticker returned ERROR")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
