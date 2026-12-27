# AGENTS.md — stock-tui

## Stack
- Python 3.12+ | `uv` (pkg/run) | `ruff` (lint/format) | `pyright` (types)
- Core: `asyncio`, `httpx`, `polars`, `duckdb`, `pydantic` (v2)
- UI Etapa 1: `rich` (`Live` + `Table`) | Etapa 2: `textual`

## Commands
- Install: `uv sync`
- Run MVP: `uv run python -m stock_tui.main`
- Check: `uv run ruff check . && uv run ruff format --check . && uv run pyright`
- Test: `uv run pytest`
- Search: prefer `rg` (text), `fd` (files), `ast-grep` (AST) over broad reads.

## Architecture Rules (STRICT)
Flow: `ui` -> `services` -> `ports` <- `adapters` | all may import `domain`.
- `domain/`: Pure data, enums, `market_clock`. NO imports from `httpx`, `duckdb`, `polars`, `ui`, `adapters`, `services`.
- `ports/`: `typing.Protocol` interfaces only.
- `adapters/`: External I/O only (`providers/`, `storage/`). Implement `ports/`.
- `services/`: Async orchestration (`asyncio.Semaphore` + backoff) & Polars transforms.
- `ui/`: Presentation only. Never fetch data or run SQL directly.

## Hard Constraints
- NO synchronous HTTP (`requests`, `urllib`) inside `async` flows. Use `httpx.AsyncClient`.
- NO Redis or external daemons. Local cache/history lives in `data/cache.duckdb`.
- NO polling faster than 15s on free endpoints. Respect TTLs: Quote 15–30s, Metrics 6–24h, FX 15–30m.
- Partial failure tolerance: NEVER crash the whole batch if 1 ticker fails; mark `TickerStatus.STALE` or `ERROR` and retain last cached value.
- Currency normalization: always store `native_currency` + raw price; convert `USD`/`EUR`/`COP` in Polars at read time.
- Keep `AGENTS.md` untouched unless explicitly asked. Do not add dependencies without approval.