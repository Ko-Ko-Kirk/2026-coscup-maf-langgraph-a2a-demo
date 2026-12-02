"""Call a fixture inventory agent through an authenticated A2A endpoint."""

from __future__ import annotations

import argparse
import asyncio
import os

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.client.errors import AgentCardResolutionError
from agent_framework.a2a import A2AAgent

from agent_duet.scenarios.inventory.contracts import InventoryRequest


def inventory_origin(base_url: str, *, allow_loopback_http: bool = False) -> httpx.URL:
    """Accept only an origin; allow plain HTTP only in explicit loopback tests."""
    url = httpx.URL(base_url)
    if (
        not url.host
        or url.userinfo
        or url.raw_path != b"/"
        or url.fragment
        or (
            url.scheme != "https"
            and not (allow_loopback_http and url.scheme == "http" and url.host in {"127.0.0.1", "::1"})
        )
    ):
        raise ValueError("Expected an HTTPS origin without credentials, path, query, or fragment")
    # HTTPX compares empty and explicit root paths differently.
    return url.copy_with(path="/")


async def check_inventory(
    base_url: str,
    bearer: str,
    inventory: InventoryRequest,
    *,
    allow_loopback_http: bool = False,
) -> str:
    """Read the card, invoke the framework tool and release the HTTP client."""
    origin = inventory_origin(base_url, allow_loopback_http=allow_loopback_http)
    if not bearer or any(not 33 <= ord(char) <= 126 for char in bearer):
        raise ValueError("A nonempty bearer token without whitespace is required")
    async with httpx.AsyncClient(
        timeout=30,
        headers={"Authorization": f"Bearer {bearer}"},
        follow_redirects=False,
        trust_env=False,
    ) as http:
        card = await A2ACardResolver(httpx_client=http, base_url=str(origin)).get_agent_card()
        endpoints = [
            httpx.URL(interface.url)
            for interface in card.supported_interfaces
            if interface.protocol_binding == "JSONRPC"
        ]
        if endpoints != [origin]:
            raise ValueError("Agent Card must advertise exactly the configured JSON-RPC origin")
        config = ClientConfig(httpx_client=http, streaming=False, supported_protocol_bindings=["JSONRPC"])
        # Pass an A2A client rather than http_client= to preserve SDK ownership
        # semantics on the pinned wheel. The outer context owns the transport.
        remote = A2AAgent(agent_card=card, client=ClientFactory(config).create(card))
        tool = remote.as_tool(
            name="check_inventory_via_a2a",
            description="Review availability without reserving stock.",
            arg_name="request_json",
            propagate_session=False,
        )
        tool.max_invocations = 1
        async with remote:
            result = await tool.invoke(
                arguments={"request_json": inventory.model_dump_json()},
                skip_parsing=True,
            )
        if not isinstance(result, str):
            raise TypeError("The remote inventory tool did not return text")
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--product", default="火雞肉飯")
    parser.add_argument("--quantity", type=int, default=20)
    args = parser.parse_args()
    token = os.environ.get("INVENTORY_A2A_TOKEN")
    if not token:
        parser.error("Set INVENTORY_A2A_TOKEN to the access token for this app")
    try:
        print(
            asyncio.run(
                check_inventory(
                    args.origin, token, InventoryRequest(product=args.product, quantity=args.quantity)
                )
            )
        )
    except (ValueError, TypeError, httpx.HTTPError, AgentCardResolutionError) as exc:
        # Failure details can include remote text or response content.
        raise SystemExit(f"Inventory request failed ({type(exc).__name__})") from None


if __name__ == "__main__":
    main()
