"""Small fixtures shared by the test modules."""

from __future__ import annotations

from typing import Callable

import httpx

from mcp_bybit_funding.bybit import BybitClient
from mcp_bybit_funding.core import HttpClient

Handler = Callable[[httpx.Request], httpx.Response]


def bybit_client_with(handler: Handler, *, attempts: int = 2) -> BybitClient:
    """A BybitClient whose transport is an in-memory handler."""
    http = HttpClient(
        "https://api.bybit.com",
        transport=httpx.MockTransport(handler),
        base_delay=0.01,
        attempts=attempts,
    )
    return BybitClient(http)


def json_route(payload: dict) -> httpx.Response:
    return httpx.Response(200, json=payload)
