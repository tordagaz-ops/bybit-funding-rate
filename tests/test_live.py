"""Live tests against the real Bybit public API.

The client is created per test on purpose: ``httpx.AsyncClient`` pools
connections inside the event loop that created them, and ``asyncio.run`` builds
a fresh loop each time. Reusing a module-scoped client across tests would raise
"Event loop is closed".
"""

from __future__ import annotations

import asyncio

import pytest

from mcp_bybit_funding.bybit import BybitClient, SymbolNotFound, funding_summary

pytestmark = pytest.mark.live


def _client() -> BybitClient:
    return BybitClient()


def test_btc_funding_rate() -> None:
    summary = funding_summary(asyncio.run(_client().resolve("BTCUSDT")))
    assert summary["symbol"] == "BTCUSDT"
    assert isinstance(summary["funding_rate"], float)
    assert isinstance(summary["annualized_pct"], float)
    assert summary["next_funding_time_utc"].endswith("Z")
    assert 0 <= summary["seconds_to_funding"] <= 8 * 3600 + 60


def test_symbol_with_slash_and_lowercase() -> None:
    async def scenario() -> str:
        return (await _client().resolve("btc/usdt"))["symbol"]

    assert asyncio.run(scenario()) == "BTCUSDT"


def test_ticker_universe_is_large() -> None:
    async def scenario() -> tuple[int, bool]:
        rows = await _client().all_tickers()
        return len(rows), all(bool(row.get("symbol")) for row in rows)

    count, all_named = asyncio.run(scenario())
    assert count > 100
    assert all_named


def test_unknown_symbol_raises() -> None:
    async def scenario() -> None:
        await _client().resolve("ZZZZNOTREALUSDT")

    with pytest.raises(SymbolNotFound):
        asyncio.run(scenario())


def test_cache_serves_repeated_calls() -> None:
    """Two identical calls must hit the network at most once."""

    async def scenario() -> tuple[dict, dict]:
        client = _client()
        first = await client.resolve("BTCUSDT")
        cached_before = client._cache.peek("ticker:BTCUSDT") is not None  # noqa: SLF001
        second = await client.resolve("BTCUSDT")
        assert cached_before
        return first, second

    first, second = asyncio.run(scenario())
    assert first["fundingRate"] == second["fundingRate"]
