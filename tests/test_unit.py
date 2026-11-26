"""Offline unit tests: no network, everything deterministic."""

from __future__ import annotations

import asyncio
import time

import httpx
import pytest

from mcp_bybit_funding.bybit import (
    SymbolFormatError,
    SymbolNotFound,
    _raise_for_ret_code,
    _suggestions,
    funding_summary,
    normalize_symbol,
)
from mcp_bybit_funding.core import (
    HttpClient,
    TTLCache,
    UpstreamError,
    clamp,
    err,
    fmt_pct,
    ms_to_iso,
)
from mcp_bybit_funding.i18n import MESSAGES, SUPPORTED_LOCALES, Locale, detect_locale

from .helpers import bybit_client_with, json_route

# --------------------------------------------------------------------- symbols


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("BTCUSDT", "BTCUSDT"),
        ("btc", "BTCUSDT"),
        (" btc/usdt ", "BTCUSDT"),
        ("ETH-USDT", "ETHUSDT"),
        ("sol_usdt", "SOLUSDT"),
        ("1000PEPE", "1000PEPEUSDT"),
        ("ETHUSDC", "ETHUSDC"),
        ("BTCPERP", "BTCPERP"),
    ],
)
def test_normalize_symbol(raw: str, expected: str) -> None:
    assert normalize_symbol(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", None])
def test_normalize_symbol_empty(raw: str | None) -> None:
    with pytest.raises(SymbolFormatError) as excinfo:
        normalize_symbol(raw)  # type: ignore[arg-type]
    assert excinfo.value.code == "empty"


@pytest.mark.parametrize("raw", ["BTC$$", "btc usdt!", "@", "БТС"])
def test_normalize_symbol_invalid(raw: str) -> None:
    with pytest.raises(SymbolFormatError) as excinfo:
        normalize_symbol(raw)
    assert excinfo.value.code == "invalid"


# ---------------------------------------------------------------- funding math


def _ticker(**overrides: object) -> dict:
    base = {
        "symbol": "BTCUSDT",
        "fundingRate": "0.0001",
        "fundingIntervalHour": "8",
        "nextFundingTime": "1764200000000",
        "markPrice": "60000.5",
        "lastPrice": "60001.0",
        "openInterestValue": "1234.5",
        "turnover24h": "999.25",
    }
    base.update(overrides)
    return base


def test_funding_summary_eight_hour_interval() -> None:
    now = 1764200000.0 - 3600.0  # exactly one hour before settlement
    summary = funding_summary(_ticker(), now=now)
    expected_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(1764200000))

    assert summary["symbol"] == "BTCUSDT"
    assert summary["funding_rate"] == 0.0001
    assert summary["funding_rate_pct"] == 0.01
    assert summary["funding_interval_hours"] == 8.0
    assert summary["annualized_pct"] == 10.95  # 0.0001 * 3 * 365 * 100
    assert summary["seconds_to_funding"] == 3600
    assert summary["next_funding_time_utc"] == expected_iso
    assert summary["source"] == "bybit"


def test_funding_summary_four_hour_interval() -> None:
    summary = funding_summary(_ticker(fundingIntervalHour="4"))
    assert summary["annualized_pct"] == 21.9  # 0.0001 * 6 * 365 * 100


def test_funding_summary_negative_rate() -> None:
    summary = funding_summary(_ticker(fundingRate="-0.00025"))
    assert summary["funding_rate"] == -0.00025
    assert summary["annualized_pct"] == -27.375


def test_funding_summary_tolerates_missing_fields() -> None:
    summary = funding_summary({"symbol": "XUSDT"})
    assert summary["funding_rate"] is None
    assert summary["annualized_pct"] is None
    assert summary["next_funding_time_utc"] is None
    assert summary["seconds_to_funding"] is None
    assert summary["funding_interval_hours"] == 8.0  # default


def test_funding_summary_past_settlement_never_negative() -> None:
    now = 1764200000.0 + 500.0
    assert funding_summary(_ticker(), now=now)["seconds_to_funding"] == 0


def test_funding_summary_flags_extreme_rate() -> None:
    """A 1h-interval coin at the rate cap annualises into the thousands of %."""
    calm = funding_summary(_ticker())
    assert calm["warning"] is None

    hourly = funding_summary(_ticker(fundingRate="-0.02", fundingIntervalHour="1"))
    assert hourly["annualized_pct"] == -17520.0
    assert hourly["warning"] == "extreme_rate"


def test_funding_summary_extreme_threshold_boundary() -> None:
    # 0.001 per 8h  ->  0.001 * 3 * 365 * 100 = 109.5   (not extreme)
    # 0.01  per 8h  ->  1095                            (extreme)
    assert funding_summary(_ticker(fundingRate="0.001"))["warning"] is None
    assert funding_summary(_ticker(fundingRate="0.01"))["warning"] == "extreme_rate"


def test_ms_to_iso() -> None:
    expected = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(1764200000))
    assert ms_to_iso(1764200000000) == expected
    assert ms_to_iso("1764200000000") == expected
    assert ms_to_iso(None) is None
    assert ms_to_iso("nonsense") is None


# ---------------------------------------------------------------- suggestions


def test_suggestions_finds_close_ticker() -> None:
    universe = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    assert "BTCUSDT" in _suggestions("BTCUSDTX", universe)


def test_suggestions_respects_limit() -> None:
    universe = [f"COIN{i}USDT" for i in range(50)]
    assert len(_suggestions("COIN1USDT", universe, limit=2)) <= 2


def test_suggestions_empty_universe() -> None:
    assert _suggestions("BTCUSDT", []) == []


# --------------------------------------------------------------- ret-code path


def test_raise_for_ret_code_ok() -> None:
    _raise_for_ret_code({"retCode": 0, "retMsg": "OK"})


def test_raise_for_ret_code_error() -> None:
    with pytest.raises(UpstreamError) as excinfo:
        _raise_for_ret_code({"retCode": 10001, "retMsg": "params error"})
    assert excinfo.value.code == "upstream_rejected"
    assert "params error" in excinfo.value.detail


# ------------------------------------------------------------------- TTLCache


def test_cache_single_flight() -> None:
    async def scenario() -> tuple[int, list[int]]:
        cache = TTLCache()
        calls: list[int] = []

        async def factory() -> int:
            calls.append(1)
            await asyncio.sleep(0.05)
            return 42

        results = await asyncio.gather(
            *[cache.get_or_set("key", 60.0, factory) for _ in range(8)]
        )
        return len(calls), results

    call_count, results = asyncio.run(scenario())
    assert call_count == 1, "concurrent callers must share one upstream request"
    assert results == [42] * 8


def test_cache_expiry() -> None:
    async def factory() -> str:
        return "value"

    cache = TTLCache()
    assert asyncio.run(cache.get_or_set("k", 0.05, factory)) == "value"
    assert cache.peek("k") == "value"
    time.sleep(0.08)
    assert cache.peek("k") != "value"


def test_cache_prunes_when_full() -> None:
    cache = TTLCache(max_entries=4)
    for index in range(10):
        cache.store(f"k{index}", index, 60.0)
    assert len(cache._data) <= 4  # noqa: SLF001 - inspecting the bounded store


# ---------------------------------------------------------------- HTTP retries


def test_http_retries_then_succeeds() -> None:
    attempts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(str(request.url))
        if len(attempts) < 3:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, json={"ok": True})

    client = HttpClient(
        "https://example.test",
        transport=httpx.MockTransport(handler),
        base_delay=0.01,
    )
    assert asyncio.run(client.get_json("/x")) == {"ok": True}
    assert len(attempts) == 3


def test_http_client_error_is_not_retried() -> None:
    attempts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(str(request.url))
        return httpx.Response(404, text="nope")

    client = HttpClient(
        "https://example.test",
        transport=httpx.MockTransport(handler),
        base_delay=0.01,
    )
    with pytest.raises(UpstreamError) as excinfo:
        asyncio.run(client.get_json("/x"))
    assert excinfo.value.code == "upstream_rejected"
    assert len(attempts) == 1


def test_http_timeout_exhausts_attempts() -> None:
    attempts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(str(request.url))
        raise httpx.ConnectTimeout("too slow", request=request)

    client = HttpClient(
        "https://example.test",
        transport=httpx.MockTransport(handler),
        base_delay=0.01,
        attempts=3,
    )
    with pytest.raises(UpstreamError) as excinfo:
        asyncio.run(client.get_json("/x"))
    assert excinfo.value.code == "timeout"
    assert len(attempts) == 3


def test_http_honours_retry_after_header() -> None:
    attempts: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(time.monotonic())
        if len(attempts) == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json={"rate": 1})

    client = HttpClient(
        "https://example.test",
        transport=httpx.MockTransport(handler),
        base_delay=5.0,  # would stall the test if Retry-After were ignored
    )
    started = time.monotonic()
    assert asyncio.run(client.get_json("/x")) == {"rate": 1}
    assert time.monotonic() - started < 2.0


def test_http_rejects_non_json_body() -> None:
    client = HttpClient(
        "https://example.test",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text="<html>")),
        base_delay=0.01,
    )
    with pytest.raises(UpstreamError) as excinfo:
        asyncio.run(client.get_json("/x"))
    assert excinfo.value.code == "bad_payload"


def test_http_drops_none_query_params() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.query.decode())
        return httpx.Response(200, json={})

    client = HttpClient(
        "https://example.test/api",
        transport=httpx.MockTransport(handler),
        base_delay=0.01,
    )
    asyncio.run(client.get_json("/x", {"a": 1, "b": None, "c": "z"}))
    assert seen == ["a=1&c=z"]


# ------------------------------------------------------------- BybitClient glue


def test_resolve_raises_symbol_not_found() -> None:
    client = bybit_client_with(lambda request: json_route({"retCode": 0, "result": {"list": []}}))
    with pytest.raises(SymbolNotFound):
        asyncio.run(client.resolve("NOPEUSDT"))


def test_resolve_returns_matching_row() -> None:
    row = _ticker()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"retCode": 0, "result": {"list": [row]}})

    client = bybit_client_with(handler)
    assert asyncio.run(client.resolve("btc/usdt"))["symbol"] == "BTCUSDT"


def test_all_tickers_skips_rows_without_funding() -> None:
    rows = [
        {"symbol": "BTCUSDT", "fundingRate": "0.0001"},
        {"symbol": "PRELAUNCH", "fundingRate": ""},
    ]
    client = bybit_client_with(
        lambda request: json_route({"retCode": 0, "result": {"list": rows}})
    )
    assert [row["symbol"] for row in asyncio.run(client.all_tickers())] == ["BTCUSDT"]


def test_perp_error_maps_to_upstream_rejected() -> None:
    client = bybit_client_with(
        lambda request: json_route({"retCode": 10001, "retMsg": "params error"})
    )
    with pytest.raises(UpstreamError) as excinfo:
        asyncio.run(client.all_tickers())
    assert excinfo.value.code == "upstream_rejected"


# ----------------------------------------------------------------------- i18n


def test_all_locales_expose_the_same_keys() -> None:
    reference = set(MESSAGES["en"])
    for code in SUPPORTED_LOCALES:
        assert set(MESSAGES[code]) == reference, f"key mismatch in locale {code}"


def test_no_empty_translations() -> None:
    for code in SUPPORTED_LOCALES:
        for key, value in MESSAGES[code].items():
            assert value.strip(), f"empty translation {code}/{key}"


def test_placeholders_match_across_locales() -> None:
    import re

    pattern = re.compile(r"\{(\w+)\}")
    for key, english in MESSAGES["en"].items():
        expected = set(pattern.findall(english))
        for code in SUPPORTED_LOCALES:
            assert set(pattern.findall(MESSAGES[code][key])) == expected, (
                f"placeholder mismatch for {code}/{key}"
            )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("en_US.UTF-8", "en"),
        ("ru_RU.UTF-8", "ru"),
        ("ru", "ru"),
        ("RU", "ru"),
        ("es-419", "es"),
        ("de_DE", "en"),
        ("", "en"),
        (None, "en"),
    ],
)
def test_detect_locale(raw: str | None, expected: str) -> None:
    assert detect_locale((raw,)) == expected


def test_locale_falls_back_to_english_for_unknown_code() -> None:
    assert Locale("de").code == "en"


def test_locale_reads_environment_when_no_code_given(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regression: an argument-less Locale() used to ignore MCP_LOCALE."""
    monkeypatch.setenv("MCP_LOCALE", "ru")
    assert Locale().code == "ru"

    monkeypatch.setenv("MCP_LOCALE", "es")
    assert Locale().code == "es"

    monkeypatch.setenv("MCP_LOCALE", "de")
    monkeypatch.delenv("LANGUAGE", raising=False)
    monkeypatch.setenv("LANG", "ru_RU.UTF-8")
    assert Locale().code == "ru", "unsupported MCP_LOCALE must fall through to LANG"


def test_locale_returns_key_for_unknown_message() -> None:
    assert Locale("en").t("does.not.exist") == "does.not.exist"


def test_locale_formats_messages() -> None:
    assert "ABCUSDT" in Locale("en").t("err.symbol_not_found", symbol="ABCUSDT")
    assert "ABCUSDT" in Locale("ru").t("err.symbol_not_found", symbol="ABCUSDT")


def test_locale_missing_placeholder_is_safe() -> None:
    assert Locale("en").t("err.symbol_not_found") == MESSAGES["en"]["err.symbol_not_found"]


# ------------------------------------------------------------------- utilities


def test_err_payload_shape() -> None:
    payload = err("timeout", "try later", detail="x")
    assert payload == {"error": "timeout", "message": "try later", "detail": "x"}


def test_clamp() -> None:
    assert clamp(0, 1, 50) == 1
    assert clamp(999, 1, 50) == 50
    assert clamp(7, 1, 50) == 7


def test_fmt_pct() -> None:
    assert fmt_pct(0.0001) == 0.01
    assert fmt_pct(None) is None
