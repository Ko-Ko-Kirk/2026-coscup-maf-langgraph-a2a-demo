"""Credential-free A2A server used by the guided COSCUP demo."""

from __future__ import annotations

import argparse
import os

import uvicorn
from pydantic import HttpUrl
from starlette.applications import Starlette

from agent_duet.scenarios.inventory.gateway import InventoryGateway
from agent_duet.scenarios.inventory.graph import build_inventory_graph
from agent_duet.scenarios.inventory.server import create_app
from agent_duet.settings import Settings


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the fixture-backed inventory A2A service.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8003)
    parser.add_argument("--public-url", default=None)
    return parser


def create_fixture_app(*, host: str, port: int, public_url: str) -> Starlette:
    """Serve only the synthetic inventory catalog; no live source or model."""
    gateway = InventoryGateway(
        base_url="https://unused.example/inventory/",
        mode="fixture",
        timeout_seconds=1,
        max_attempts=1,
        retry_delay_seconds=0,
        fallback_to_fixture=False,
    )
    graph = build_inventory_graph(gateway)
    settings = Settings(
        inventory_agent_host=host,
        inventory_agent_port=port,
        inventory_agent_public_url=HttpUrl(public_url),
    )
    return create_app(settings=settings, graph=graph)


def main() -> None:
    parser = _parser()
    args = parser.parse_args()
    if args.host != "127.0.0.1" and not args.public_url:
        args.public_url = os.getenv("BUILDER_INVENTORY_PUBLIC_URL")
    if args.host != "127.0.0.1" and not args.public_url:
        parser.error("--public-url is required when not listening on loopback")
    public_url = args.public_url or f"http://{args.host}:{args.port}/"
    if args.public_url:
        url = HttpUrl(args.public_url)
        if (
            url.scheme != "https"
            or url.path != "/"
            or any((url.username, url.password, url.query, url.fragment))
        ):
            parser.error("--public-url must be an HTTPS origin without credentials, path, query, or fragment")
    app = create_fixture_app(host=args.host, port=args.port, public_url=public_url)
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level="warning",
        access_log=False,
    )


if __name__ == "__main__":
    main()
