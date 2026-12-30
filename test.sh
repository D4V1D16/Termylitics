#!/usr/bin/env bash
# Termylitics manual test runner.
#
# Edit TICKERS below to choose which symbols appear in the live table, then run
# from anywhere:
#
#   ./test.sh                      # project checks + live table for TICKERS
#   ./test.sh --live               # live table only (skip pytest/ruff/pyright)
#   ./test.sh --checks             # pytest + ruff + pyright only
#   ./test.sh --live TSLA NVDA     # override TICKERS for a single run
#
# Live data comes from Yahoo Finance, so it needs internet access.
# Requires `uv` on PATH (https://docs.astral.sh/uv/).

set -uo pipefail

# =============================================================================
# EDIT ME: your Yahoo Finance tickers, one quoted symbol per entry.
#
# Any symbol that works on https://finance.yahoo.com/ is accepted, for example:
#   AAPL, MSFT, NVDA, TSLA, AMZN, BRK-B, ^GSPC, BTC-USD
# Use the exact Yahoo symbol for non-US listings (often with a market suffix).
# =============================================================================
TICKERS=(
  "AAOI"
  "AGLT"
  "OKLO"
  "GE"
)

usage() {
  cat <<'EOF'
Usage: ./test.sh [--all | --live | --checks] [TICKER ...]

  --all       Run project checks, then show the live table (default).
  --live      Only fetch and show live data for the configured tickers.
  --checks    Only run pytest, ruff check, ruff format --check, and pyright.
  -h, --help  Show this help.

Any TICKER arguments override the TICKERS list at the top of this file for
this run only; edit TICKERS to make the change permanent.

Examples:
  ./test.sh
  ./test.sh --live TSLA AMZN
  ./test.sh --checks
EOF
}

MODE="all"
CLI_TICKERS=()
while (($# > 0)); do
  case "$1" in
    --all) MODE="all" ;;
    --live | --live-only) MODE="live" ;;
    --checks | --checks-only) MODE="checks" ;;
    -h | --help)
      usage
      exit 0
      ;;
    --)
      shift
      CLI_TICKERS+=("$@")
      break
      ;;
    -*)
      echo "Unknown option: $1" >&2
      echo >&2
      usage >&2
      exit 2
      ;;
    *) CLI_TICKERS+=("$1") ;;
  esac
  shift
done

if ((${#CLI_TICKERS[@]} > 0)); then
  TICKERS=("${CLI_TICKERS[@]}")
fi

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_ROOT"

if ! command -v uv >/dev/null 2>&1; then
  echo "Error: 'uv' is not installed or not on PATH." >&2
  exit 127
fi

overall_status=0

# -----------------------------------------------------------------------------
# 1. Static checks and unit tests
# -----------------------------------------------------------------------------
if [[ "$MODE" == "all" || "$MODE" == "checks" ]]; then
  echo "==> Project checks"
  checks_status=0

  echo "-- pytest"
  uv run pytest -q || checks_status=1

  echo "-- ruff check"
  uv run ruff check . || checks_status=1

  echo "-- ruff format --check"
  uv run ruff format --check . || checks_status=1

  echo "-- pyright"
  uv run pyright || checks_status=1

  if ((checks_status == 0)); then
    echo "Checks passed."
  else
    echo "Checks FAILED." >&2
    overall_status=1
  fi
  echo
fi

# -----------------------------------------------------------------------------
# 2. Live watchlist: YOUR tickers, not the hard-coded verify script symbols
# -----------------------------------------------------------------------------
if [[ "$MODE" == "all" || "$MODE" == "live" ]]; then
  if ((${#TICKERS[@]} == 0)); then
    echo "No tickers configured. Add symbols to TICKERS at the top of $0." >&2
    exit 2
  fi

  echo "==> Live watchlist"
  if ! uv run python - "${TICKERS[@]}" <<'PY'
from __future__ import annotations

import asyncio
import sys
from collections.abc import Sequence

from rich.console import Console
from rich.markup import escape
from rich.table import Table

from stock_tui.adapters.providers.yahoo import YahooFinanceAdapter
from stock_tui.domain.contracts import FetchResult, Quote, ScreenerMetrics, TickerStatus

console = Console()


def _format_price(value: float | None, currency: str | None) -> str:
    if value is None:
        return "-"
    return f"{value:,.2f} {currency}" if currency else f"{value:,.2f}"


def _format_pct(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:+.2f}%"


def _format_ratio(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:.1f}"


def _format_compact(value: float | None) -> str:
    if value is None:
        return "-"
    for divisor, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= divisor:
            return f"{value / divisor:,.2f}{suffix}"
    return f"{value:,.0f}"


def _is_ok(result: FetchResult[Quote] | FetchResult[ScreenerMetrics]) -> bool:
    return result.status is TickerStatus.OK and result.data is not None


def _status_markup(
    quote_result: FetchResult[Quote], metrics_result: FetchResult[ScreenerMetrics]
) -> str:
    quote_ok = _is_ok(quote_result)
    metrics_ok = _is_ok(metrics_result)
    if quote_ok and metrics_ok:
        return "[green]OK[/green]"
    if quote_ok:
        return f"[yellow]QUOTE OK / METRICS {metrics_result.status.value}[/yellow]"
    if metrics_ok:
        return f"[yellow]QUOTE {quote_result.status.value} / METRICS OK[/yellow]"
    return "[red]ERROR[/red]"


def _clean_symbols(raw_symbols: Sequence[str]) -> list[str]:
    symbols: list[str] = []
    for raw in raw_symbols:
        symbol = raw.strip().upper()
        if symbol and symbol not in symbols:
            symbols.append(symbol)
    return symbols


async def main(raw_symbols: Sequence[str]) -> int:
    symbols = _clean_symbols(raw_symbols)
    if not symbols:
        console.print("[red]No tickers given.[/red]")
        return 2

    adapter = YahooFinanceAdapter()
    quotes, metrics = await asyncio.gather(
        adapter.fetch_quotes(symbols),
        adapter.fetch_metrics(symbols),
    )

    table = Table(title="Termylitics live watchlist", title_style="bold")
    table.add_column("Ticker", style="bold", no_wrap=True)
    table.add_column("Name", no_wrap=True, max_width=16, overflow="crop")
    table.add_column("Price", justify="right", no_wrap=True)
    table.add_column("Chg%", justify="right", no_wrap=True)
    table.add_column("P/E", justify="right", no_wrap=True)
    table.add_column("MktCap", justify="right", no_wrap=True)
    table.add_column("Status", no_wrap=True)

    failures: list[str] = []
    ok_count = 0

    for symbol in symbols:
        quote_result = quotes[symbol]
        metrics_result = metrics[symbol]
        quote = quote_result.data
        metric = metrics_result.data

        quote_ok = _is_ok(quote_result) and quote is not None
        metrics_ok = _is_ok(metrics_result) and metric is not None
        if quote_ok and metrics_ok:
            ok_count += 1

        if not quote_ok:
            failures.append(
                f"{symbol} quote: {quote_result.error or quote_result.status.value}"
            )
        if not metrics_ok:
            failures.append(
                f"{symbol} metrics: {metrics_result.error or metrics_result.status.value}"
            )

        price = _format_price(quote.price, quote.native_currency) if quote else "-"
        change = _format_pct(quote.change_pct) if quote else "-"
        pe = _format_ratio(metric.pe_trailing) if metric else "-"
        market_cap = _format_compact(metric.market_cap) if metric else "-"
        name = (metric.name if metric else None) or "-"

        table.add_row(
            escape(symbol),
            escape(name),
            price,
            change,
            pe,
            market_cap,
            _status_markup(quote_result, metrics_result),
        )

    console.print(table)

    if failures:
        console.print("\n[red]Problems:[/red]")
        for failure in failures:
            console.print(f"  - {escape(failure)}")
        console.print(f"\n[yellow]{ok_count}/{len(symbols)} ticker(s) complete.[/yellow]")
        return 1

    console.print(f"\n[green]OK: {ok_count}/{len(symbols)} ticker(s) complete.[/green]")
    return 0


raise SystemExit(asyncio.run(main(sys.argv[1:])))
PY
  then
    overall_status=1
  fi
fi

exit "$overall_status"
