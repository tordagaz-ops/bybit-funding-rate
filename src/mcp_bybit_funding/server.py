"""MCP server: Bybit perpetual funding rates.

Three read-only tools, all backed by one cached upstream endpoint:
``get_funding_rate``, ``get_top_funding_rates`` and ``compare_funding_rates``.

Note: annotations are evaluated eagerly here on purpose. Tool signatures are
built inside :func:`build_server` and reference the locale lookup closure, which
``from __future__ import annotations`` would turn into unresolvable strings.
"""

import os
import time
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from .bybit import (
    BybitClient,
    SymbolFormatError,
    SymbolNotFound,
    funding_summary,
    normalize_symbol,
)
from .core import UpstreamError, clamp, err
from .i18n import Locale

__all__ = ["build_server", "main"]

SERVER_NAME = "bybit-funding-rate"
MAX_COMPARE_SYMBOLS = 10
MAX_TOP_LIMIT = 50

_ERROR_KEYS = (
    "timeout",
    "network_error",
    "upstream_unavailable",
    "upstream_rejected",
    "bad_payload",
)


def _upstream_payload(exc: UpstreamError, locale: Locale) -> dict[str, Any]:
    """Translate an internal transport failure into a stable, localized payload."""
    key = exc.code if exc.code in _ERROR_KEYS else "upstream_unavailable"
    extra: dict[str, Any] = {}
    if exc.status is not None:
        extra["upstream_status"] = exc.status
    if exc.detail:
        extra["detail"] = exc.detail[:200]
    return err(exc.code, locale.t(f"err.{key}"), **extra)


def _as_of(now: float | None = None) -> str:
    return time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() if now is None else now)
    )


def _localize_warnings(items: list[dict[str, Any]], locale: Locale) -> list[dict[str, Any]]:
    """Turn ``warning`` codes into sentences the model can act on."""
    for item in items:
        code = item.get("warning")
        if code:
            item["warning_message"] = locale.t(f"msg.{code}")
    return items


def build_server(locale: Locale | None = None, client: BybitClient | None = None) -> FastMCP:
    """Create the FastMCP server with descriptions rendered in ``locale``."""
    locale = locale or Locale()
    bybit = client or BybitClient()
    t = locale.t

    server = FastMCP(name=SERVER_NAME, instructions=t("server.instructions"))

    # ---------------------------------------------------------------- tools
    @server.tool(
        name="get_funding_rate",
        description=t("tool.get_funding_rate.description"),
        annotations=ToolAnnotations(
            title=t("tool.get_funding_rate.title"),
            readOnlyHint=True,
            openWorldHint=True,
        ),
    )
    async def get_funding_rate(
        symbol: Annotated[str, Field(description=t("param.symbol"))] = "BTCUSDT",
    ) -> dict[str, Any]:
        try:
            row = await bybit.resolve(symbol)
        except SymbolFormatError as exc:
            if exc.code == "empty":
                return err("empty_symbol", t("err.empty_symbol"))
            return err(
                "invalid_symbol",
                t("err.invalid_symbol", symbol=str(symbol)[:32]),
                input=str(symbol)[:64],
            )
        except SymbolNotFound as exc:
            message = t("err.symbol_not_found", symbol=exc.symbol)
            if exc.suggestions:
                message += t("msg.did_you_mean", suggestions=", ".join(exc.suggestions))
            return err(
                "symbol_not_found",
                message,
                symbol=exc.symbol,
                suggestions=exc.suggestions,
            )
        except UpstreamError as exc:
            return _upstream_payload(exc, locale)

        return _localize_warnings([funding_summary(row)], locale)[0]

    @server.tool(
        name="get_top_funding_rates",
        description=t("tool.get_top_funding_rates.description"),
        annotations=ToolAnnotations(
            title=t("tool.get_top_funding_rates.title"),
            readOnlyHint=True,
            openWorldHint=True,
        ),
    )
    async def get_top_funding_rates(
        limit: Annotated[int, Field(description=t("param.limit"), ge=1, le=MAX_TOP_LIMIT)] = 10,
        min_abs_annualized_pct: Annotated[
            float | None, Field(description=t("param.min_abs_annualized_pct"))
        ] = None,
    ) -> dict[str, Any]:
        try:
            rows = await bybit.all_tickers()
        except UpstreamError as exc:
            return _upstream_payload(exc, locale)

        summaries = [funding_summary(row) for row in rows]
        summaries = [item for item in summaries if item["annualized_pct"] is not None]
        if min_abs_annualized_pct is not None:
            summaries = [
                item
                for item in summaries
                if abs(item["annualized_pct"]) >= min_abs_annualized_pct
            ]
        if not summaries:
            return err("no_data", t("err.no_data"))

        summaries = _localize_warnings(summaries, locale)

        summaries.sort(key=lambda item: abs(item["annualized_pct"]), reverse=True)
        limit_value = clamp(int(limit), 1, MAX_TOP_LIMIT)
        return {
            "as_of": _as_of(),
            "universe": len(rows),
            "returned": min(limit_value, len(summaries)),
            "filter": {"min_abs_annualized_pct": min_abs_annualized_pct},
            "rates": summaries[:limit_value],
            "source": "bybit",
        }

    @server.tool(
        name="compare_funding_rates",
        description=t("tool.compare_funding_rates.description"),
        annotations=ToolAnnotations(
            title=t("tool.compare_funding_rates.title"),
            readOnlyHint=True,
            openWorldHint=True,
        ),
    )
    async def compare_funding_rates(
        symbols_csv: Annotated[str, Field(description=t("param.symbols_csv"))] = (
            "BTCUSDT,ETHUSDT,SOLUSDT"
        ),
    ) -> dict[str, Any]:
        raw_items = [part for part in str(symbols_csv).replace(";", ",").split(",")]
        raw_items = [part for part in raw_items if part.strip()]
        if not raw_items:
            return err("no_symbols", t("err.no_symbols"))
        if len(raw_items) > MAX_COMPARE_SYMBOLS:
            return err(
                "too_many_symbols",
                t("err.too_many_symbols", count=len(raw_items), max=MAX_COMPARE_SYMBOLS),
                max=MAX_COMPARE_SYMBOLS,
            )

        found: list[dict[str, Any]] = []
        not_found: list[dict[str, Any]] = []
        seen: set[str] = set()

        for raw in raw_items:
            try:
                symbol = normalize_symbol(raw)
            except SymbolFormatError as exc:
                not_found.append(
                    {"input": raw.strip()[:32], "reason": exc.code or "invalid"}
                )
                continue
            if symbol in seen:
                continue
            seen.add(symbol)
            try:
                row = await bybit.ticker(symbol)
            except UpstreamError as exc:
                return _upstream_payload(exc, locale)
            if row is None:
                not_found.append({"input": raw.strip()[:32], "reason": "not_listed"})
                continue
            found.append(funding_summary(row))

        if not found:
            return err(
                "symbol_not_found",
                t("err.symbol_not_found", symbol=", ".join(n["input"] for n in not_found)),
                not_found=not_found,
            )

        found = _localize_warnings(found, locale)
        found.sort(key=lambda item: item["annualized_pct"] or 0.0, reverse=True)
        return {
            "as_of": _as_of(),
            "requested": len(raw_items),
            "found": len(found),
            "rates": found,
            "not_found": not_found,
            "highest_annualized_pct": {
                "symbol": found[0]["symbol"],
                "annualized_pct": found[0]["annualized_pct"],
            },
            "lowest_annualized_pct": {
                "symbol": found[-1]["symbol"],
                "annualized_pct": found[-1]["annualized_pct"],
            },
            "source": "bybit",
        }

    return server


def main() -> None:
    """Entry point: stdio by default, streamable HTTP when ``MCP_TRANSPORT=http``."""
    locale = Locale()
    server = build_server(locale)
    transport = os.getenv("MCP_TRANSPORT", "stdio").strip().lower().replace("_", "-")
    if transport in {"http", "streamable-http"}:
        server.settings.host = os.getenv("MCP_HOST", "0.0.0.0")
        server.settings.port = int(os.getenv("MCP_PORT", "8000"))
        server.run(transport="streamable-http")
    else:
        server.run(transport="stdio")


if __name__ == "__main__":  # pragma: no cover
    main()
