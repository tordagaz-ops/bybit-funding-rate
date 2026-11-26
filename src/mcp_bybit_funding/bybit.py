"""Bybit public market data (v5 REST, linear perpetuals, no API key).

Only the endpoints this server needs: ``/v5/market/tickers``. Funding rate,
next-settlement timestamp and settlement interval all arrive in one payload,
so a single upstream request answers every tool.
"""

from __future__ import annotations

import re
import time
from typing import Any

from .core import HttpClient, TTLCache, UpstreamError, ms_to_iso, round_or_none

__all__ = [
    "BybitClient",
    "SymbolFormatError",
    "SymbolNotFound",
    "normalize_symbol",
]

BASE_URL = "https://api.bybit.com"

# |annualised| above this is flagged: it means the exchange cap was hit or the
# symbol settles hourly, and the raw figure is easy to misread.
EXTREME_ANNUALIZED_PCT = 1000.0


class SymbolFormatError(Exception):
    """Raised when the caller supplied something that is not a symbol at all."""

    def __init__(self, code: str, symbol: str = "") -> None:
        super().__init__(code)
        self.code = code  # "empty" | "invalid"
        self.symbol = symbol


class SymbolNotFound(Exception):
    """Raised when the symbol is well-formed but not a Bybit perpetual."""

    def __init__(self, symbol: str, suggestions: list[str] | None = None) -> None:
        super().__init__(symbol)
        self.symbol = symbol
        self.suggestions = suggestions or []


_CLEAN_RE = re.compile(r"[/\-_:\s]")
_ALNUM_RE = re.compile(r"^[A-Z0-9]+$")
_QUOTE_SUFFIXES = ("USDT", "USDC", "USD", "PERP")


def normalize_symbol(raw: str) -> str:
    """Turn ``btc/usdt`` or ``BTC`` into the Bybit ticker ``BTCUSDT``.

    A bare base coin is expanded with a USDT quote, which is what nearly every
    caller means on linear perpetuals.
    """
    if raw is None:
        raise SymbolFormatError("empty")
    text = _CLEAN_RE.sub("", str(raw).strip().upper())
    if not text:
        raise SymbolFormatError("empty")
    if not _ALNUM_RE.match(text):
        raise SymbolFormatError("invalid", str(raw))
    if not text.endswith(_QUOTE_SUFFIXES):
        text = f"{text}USDT"
    return text


def _to_float(value: Any) -> float | None:
    if value in (None, "", "0"):
        return 0.0 if value == "0" else None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class BybitClient:
    """Cached, retrying facade over the Bybit public market endpoints."""

    ALL_TICKERS_TTL = 30.0
    SINGLE_TICKER_TTL = 5.0
    SYMBOL_UNIVERSE_TTL = 900.0

    def __init__(self, http: HttpClient | None = None) -> None:
        self._http = http or HttpClient(BASE_URL)
        self._cache = TTLCache()

    # ------------------------------------------------------------------ data
    async def _load_all_tickers(self) -> list[dict[str, Any]]:
        payload = await self._http.get_json(
            "/v5/market/tickers", {"category": "linear"}
        )
        _raise_for_ret_code(payload)
        rows = (payload.get("result") or {}).get("list") or []
        # Symbols without a funding rate (pre-launch, non-perpetual) are useless here.
        return [row for row in rows if _to_float(row.get("fundingRate")) is not None]

    async def all_tickers(self) -> list[dict[str, Any]]:
        return await self._cache.get_or_set(
            "tickers:linear", self.ALL_TICKERS_TTL, self._load_all_tickers
        )

    async def ticker(self, symbol: str) -> dict[str, Any] | None:
        async def _load() -> dict[str, Any] | None:
            payload = await self._http.get_json(
                "/v5/market/tickers", {"category": "linear", "symbol": symbol}
            )
            if payload.get("retCode") not in (0, None):
                message = str(payload.get("retMsg") or "")
                if "symbol" in message.lower():
                    return None
                raise UpstreamError("upstream_rejected", message[:200])
            rows = (payload.get("result") or {}).get("list") or []
            return rows[0] if rows else None

        return await self._cache.get_or_set(
            f"ticker:{symbol}", self.SINGLE_TICKER_TTL, _load
        )

    async def symbol_universe(self) -> list[str]:
        async def _load() -> list[str]:
            rows = await self.all_tickers()
            return sorted({str(row.get("symbol")) for row in rows if row.get("symbol")})

        return await self._cache.get_or_set(
            "symbols:linear", self.SYMBOL_UNIVERSE_TTL, _load
        )

    # --------------------------------------------------------------- helpers
    async def resolve(self, raw_symbol: str) -> dict[str, Any]:
        """Normalize a symbol, verify it exists and return its raw ticker row."""
        symbol = normalize_symbol(raw_symbol)
        row = await self.ticker(symbol)
        if row is None:
            universe = await self.symbol_universe()
            raise SymbolNotFound(symbol, _suggestions(symbol, universe))
        return row


def _raise_for_ret_code(payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise UpstreamError("bad_payload", "unexpected payload type")
    code = payload.get("retCode")
    if code not in (0, None):
        raise UpstreamError(
            "upstream_rejected", str(payload.get("retMsg") or f"retCode={code}")[:200]
        )


def _suggestions(symbol: str, universe: list[str], limit: int = 3) -> list[str]:
    """Cheap typo correction: same base coin, or closest ticker by edit distance."""
    import difflib

    if not universe:
        return []
    close = difflib.get_close_matches(symbol, universe, n=limit, cutoff=0.6)
    if close:
        return close
    # "BTC" was expanded to "BTCUSDT"; a miss may still share the base coin.
    base = symbol.rstrip("USDT")
    if base and base != symbol:
        return [name for name in universe if name.startswith(base)][:limit]
    return []


def funding_summary(ticker: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    """Project a raw Bybit ticker row into the response shape used by every tool."""
    now = time.time() if now is None else now
    rate = _to_float(ticker.get("fundingRate"))
    interval_hours = _to_float(ticker.get("fundingIntervalHour")) or 8.0
    if interval_hours <= 0:
        interval_hours = 8.0
    intervals_per_year = (24.0 / interval_hours) * 365.0
    annualized_pct = rate * intervals_per_year * 100.0 if rate is not None else None

    next_ms = ticker.get("nextFundingTime")
    seconds_to_funding: int | None = None
    try:
        if next_ms not in (None, ""):
            seconds_to_funding = max(0, int(float(next_ms) / 1000.0 - now))
    except (TypeError, ValueError):
        seconds_to_funding = None

    # Annualising a coin that settles hourly produces absurd-looking numbers
    # (a -2% rate becomes -17520%/yr). Such rates are real but almost always
    # sit at the exchange cap on illiquid contracts, so flag them explicitly
    # instead of letting the figure look like a bug.
    warning = None
    if annualized_pct is not None and abs(annualized_pct) >= EXTREME_ANNUALIZED_PCT:
        warning = "extreme_rate"

    return {
        "symbol": ticker.get("symbol"),
        "funding_rate": round_or_none(rate, 8),
        "funding_rate_pct": round_or_none(rate * 100.0, 6) if rate is not None else None,
        "annualized_pct": round_or_none(annualized_pct, 3),
        "funding_interval_hours": interval_hours,
        "next_funding_time_utc": ms_to_iso(next_ms),
        "seconds_to_funding": seconds_to_funding,
        "mark_price": round_or_none(_to_float(ticker.get("markPrice")), 8),
        "last_price": round_or_none(_to_float(ticker.get("lastPrice")), 8),
        "open_interest_usd": round_or_none(_to_float(ticker.get("openInterestValue")), 2),
        "turnover_24h_usd": round_or_none(_to_float(ticker.get("turnover24h")), 2),
        "warning": warning,
        "source": "bybit",
    }
