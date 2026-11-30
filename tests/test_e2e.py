"""End-to-end tests: spawn the real server and speak MCP over stdio.

This is the check that matters for distribution. Smithery and MCPize launch the
package exactly the way :class:`StdioServer` does, so a green run here is strong
evidence the published server will work.
"""

from __future__ import annotations

import pytest

from .mcp_stdio import StdioServer

pytestmark = [pytest.mark.e2e, pytest.mark.live]

EXPECTED_TOOLS = {"get_funding_rate", "get_top_funding_rates", "compare_funding_rates"}


@pytest.fixture(scope="module")
def server_en():
    with StdioServer(env={"MCP_LOCALE": "en"}) as instance:
        instance.initialize()
        yield instance


def test_initialize_reports_server_info(server_en: StdioServer) -> None:
    result = server_en.initialize()
    assert result["result"]["serverInfo"]["name"] == "bybit-funding-rate"
    assert result["result"]["protocolVersion"]


def test_tools_are_listed(server_en: StdioServer) -> None:
    tools = {tool["name"]: tool for tool in server_en.list_tools()}
    assert set(tools) == EXPECTED_TOOLS
    for tool in tools.values():
        assert tool["description"].strip()
        assert tool["inputSchema"]["type"] == "object"


def test_parameter_descriptions_are_present(server_en: StdioServer) -> None:
    tools = {tool["name"]: tool for tool in server_en.list_tools()}
    properties = tools["get_funding_rate"]["inputSchema"]["properties"]
    assert "symbol" in properties
    assert properties["symbol"]["description"].strip()


def test_get_funding_rate_live(server_en: StdioServer) -> None:
    body = server_en.payload("get_funding_rate", {"symbol": "BTCUSDT"})
    assert "error" not in body, body
    assert body["symbol"] == "BTCUSDT"
    assert isinstance(body["funding_rate"], float)
    assert isinstance(body["annualized_pct"], float)
    assert body["next_funding_time_utc"].endswith("Z")


def test_symbol_normalisation_over_the_wire(server_en: StdioServer) -> None:
    body = server_en.payload("get_funding_rate", {"symbol": "btc/usdt"})
    assert body["symbol"] == "BTCUSDT"


def test_empty_symbol_returns_error_payload(server_en: StdioServer) -> None:
    body = server_en.payload("get_funding_rate", {"symbol": ""})
    assert body["error"] == "empty_symbol"
    assert body["message"].strip()


def test_unknown_symbol_returns_suggestions(server_en: StdioServer) -> None:
    body = server_en.payload("get_funding_rate", {"symbol": "BTCUSDTT"})
    assert body["error"] == "symbol_not_found"
    assert isinstance(body["suggestions"], list)


def test_compare_funding_rates(server_en: StdioServer) -> None:
    body = server_en.payload(
        "compare_funding_rates", {"symbols_csv": "BTCUSDT,ETHUSDT,SOLUSDT"}
    )
    assert body["found"] == 3
    assert len(body["rates"]) == 3
    assert body["highest_annualized_pct"]["symbol"] in {"BTCUSDT", "ETHUSDT", "SOLUSDT"}


def test_compare_reports_missing_symbols_without_failing(server_en: StdioServer) -> None:
    body = server_en.payload("compare_funding_rates", {"symbols_csv": "BTCUSDT,ZZZZNOPEUSDT"})
    assert body["found"] == 1
    assert body["not_found"][0]["reason"] in {"not_listed", "invalid"}


def test_compare_rejects_too_many_symbols(server_en: StdioServer) -> None:
    body = server_en.payload(
        "compare_funding_rates", {"symbols_csv": ",".join(["BTCUSDT"] * 11)}
    )
    assert body["error"] == "too_many_symbols"


def test_top_funding_rates(server_en: StdioServer) -> None:
    body = server_en.payload("get_top_funding_rates", {"limit": 5})
    assert body["returned"] == 5
    assert len(body["rates"]) == 5
    magnitudes = [abs(item["annualized_pct"]) for item in body["rates"]]
    assert magnitudes == sorted(magnitudes, reverse=True)
    # The leader can be a negative rate: ranking is by magnitude, not sign.
    assert magnitudes[0] >= magnitudes[-1] >= 0


def test_out_of_range_limit_is_rejected_by_schema(server_en: StdioServer) -> None:
    """The declared ``le=50`` constraint must be enforced before our code runs."""
    result = server_en.call_tool("get_top_funding_rates", {"limit": 500})
    assert result.get("isError") is True
    assert "less than or equal to 50" in result["content"][0]["text"]


def test_min_abs_filter_is_applied(server_en: StdioServer) -> None:
    body = server_en.payload(
        "get_top_funding_rates", {"limit": 10, "min_abs_annualized_pct": 50}
    )
    assert "error" not in body
    assert all(abs(item["annualized_pct"]) >= 50 for item in body["rates"])


# --------------------------------------------------------------- localization


def test_russian_locale_translates_tool_metadata() -> None:
    with StdioServer(env={"MCP_LOCALE": "ru"}) as server:
        server.initialize()
        tools = {tool["name"]: tool for tool in server.list_tools()}
        description = tools["get_funding_rate"]["description"]
        assert "финансирования" in description
        assert tools["get_funding_rate"]["annotations"]["title"] == "Ставка финансирования"

        body = server.payload("get_funding_rate", {"symbol": ""})
        assert "Символ пуст" in body["message"]


def test_spanish_locale_translates_tool_metadata() -> None:
    with StdioServer(env={"MCP_LOCALE": "es"}) as server:
        server.initialize()
        tools = {tool["name"]: tool for tool in server.list_tools()}
        assert tools["get_funding_rate"]["description"].startswith("Devuelve")
        assert tools["get_funding_rate"]["annotations"]["title"] == "Obtener tasa de funding"

        body = server.payload("get_funding_rate", {"symbol": ""})
        assert "vacío" in body["message"]


def test_default_locale_is_english() -> None:
    with StdioServer(env={}) as server:
        server.initialize()
        tools = {tool["name"]: tool for tool in server.list_tools()}
        assert "funding rate" in tools["get_funding_rate"]["description"].lower()
