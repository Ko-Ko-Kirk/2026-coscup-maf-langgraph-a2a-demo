"""Exercise the hosted client against a loopback proxy, never an Azure account."""

from __future__ import annotations

import asyncio
import socket

import httpx
import pytest
import uvicorn
from a2a.client.errors import AgentCardResolutionError
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse, Response

from agent_duet.client.hosted_inventory import check_inventory, inventory_origin
from agent_duet.scenarios.inventory.contracts import InventoryRequest
from agent_duet.scenarios.inventory.offline_server import create_fixture_app

FAKE_TOKEN = "fixture-only-not-a-real-token"
REQUEST = InventoryRequest(product="火雞肉飯", quantity=20)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.invalid/",
        "https://user@example.invalid/",
        "https://example.invalid/rpc",
        "https://example.invalid/?x=1",
        "https://example.invalid/#frag",
    ],
)
def test_client_rejects_non_https_origins(url: str) -> None:
    with pytest.raises(ValueError):
        inventory_origin(url)


@pytest.mark.parametrize("mode", ["ok", "bare_origin", "different_origin", "redirect"])
async def test_hosted_inventory_round_trip(mode: str) -> None:
    authorized: list[tuple[str, str]] = []
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}/"
    advertised = base if mode != "different_origin" else "https://another-agent.invalid/"
    app = create_fixture_app(host="127.0.0.1", port=port, public_url=advertised)

    async def simulate_builder_edge(request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path != "/healthz":
            if request.headers.get("authorization") != f"Bearer {FAKE_TOKEN}":
                return JSONResponse({"error": "unauthorized"}, status_code=401)
            authorized.append((request.method, request.url.path))
        if mode == "redirect" and request.method == "GET" and request.url.path != "/healthz":
            return RedirectResponse("/not-the-card")
        return await call_next(request)

    app.add_middleware(BaseHTTPMiddleware, dispatch=simulate_builder_edge)
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="error"))
    serving = asyncio.create_task(server.serve(sockets=[sock]))
    try:
        async with asyncio.timeout(5):
            while not server.started:
                if serving.done():
                    await serving
                    raise RuntimeError("Fixture exited before it started")
                await asyncio.sleep(0.01)
        async with httpx.AsyncClient(trust_env=False) as http:
            assert (await http.get(base + "healthz")).status_code == 200
            assert (await http.get(base + ".well-known/agent-card.json")).status_code == 401
            assert (await http.post(base, json={})).status_code == 401
        if mode == "different_origin":
            with pytest.raises(ValueError, match="Agent Card"):
                await check_inventory(base, FAKE_TOKEN, REQUEST, allow_loopback_http=True)
        elif mode == "redirect":
            with pytest.raises(AgentCardResolutionError):
                await check_inventory(base, FAKE_TOKEN, REQUEST, allow_loopback_http=True)
        else:
            configured = base.rstrip("/") if mode == "bare_origin" else base
            result = await check_inventory(configured, FAKE_TOKEN, REQUEST, allow_loopback_http=True)
            assert '"status": "sufficient"' in result
            assert '"inventory": 30' in result
            assert '"source": "fixture"' in result
        assert authorized == [("GET", "/.well-known/agent-card.json")] + (
            [("POST", "/")] if mode in {"ok", "bare_origin"} else []
        )
    finally:
        server.should_exit = True
        try:
            await asyncio.wait_for(serving, 5)
        finally:
            sock.close()
