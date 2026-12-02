# COSCUP 2026: Microsoft Agent Framework × LangGraph over A2A

[繁體中文完整指南](README.zh-TW.md) · [COSCUP talk](https://pretalx.coscup.org/coscup-2026/talk/WDF9UG/) · [Try it locally](#run-locally) · [Deploy with App Service Builder](#deploy-with-azure-app-service-builder)

Can an agent built with one framework call an agent built with another without sharing a process or internal state? This demo uses **Microsoft Agent Framework (MAF)** as the caller and **LangGraph** as a separate inventory service. MAF discovers the service through its A2A Agent Card, invokes it as a tool over HTTP/JSON-RPC, and receives a machine-readable decision as an A2A artifact.

This project accompanies Kirk (Ko Ko)'s talk, *Is Microsoft Agent Framework “LangGraph for Enterprise”? A Source Code Deep Dive*, at COSCUP x UbuCon Asia 2026. COSCUP is a major annual open-source community conference in Taiwan.

![Architecture of the MAF and LangGraph A2A demo](assets/architecture.png)

## Run locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), clone this repo, then run:

```bash
git clone https://github.com/Ko-Ko-Kirk/2026-coscup-maf-langgraph-a2a-demo.git
cd 2026-coscup-maf-langgraph-a2a-demo
uv sync --locked --all-groups
uv run --locked python 01_coscup_inventory_demo.py --quantity 20
```

No Azure account, model, API key, or `.env` is needed. The script starts a real localhost A2A server, calls it, and shuts it down. The default product, `火雞肉飯` (turkey rice), has 30 servings in the fixture. Try `--quantity 31` for the insufficient-stock path. A successful round trip prints:

```text
DEMO PASSED: MAF A2A tool → HTTP/JSON-RPC → LangGraph → A2A artifact
```

See the [recorded local run](assets/demo-output.txt). If port 8003 is already in use, add `--port 8013`.

## Deploy with Azure App Service Builder

[App Service Builder](https://builder.appservice.azure.com/docs/) is an Azure development and test hosting preview. In this demo, **only the fixture-backed LangGraph HTTP service** runs in Builder; the MAF client stays on your machine. This path calls neither an LLM nor a live inventory API and does not reserve stock.

**Verified on December 2, 2026:** From an Intel Mac, the MAF client used a short-lived Microsoft Entra v2 API access token to discover the Agent Card and invoke the hosted service. Requesting 20 of 30 servings returned `sufficient`; requesting 31 returned `insufficient`. Both endpoints returned HTTP 401 without a token.

1. Prepare the source ZIP below. Leave out the repository's local `.python-version` file: in the tested deployment, including the Python 3.12 pin caused Builder to build a native dependency for the wrong Python version. The allowlisted ZIP started successfully with Python 3.13 and the same locked dependencies.
2. Deploy the ZIP to Builder. [`builder.yaml`](builder.yaml) declares Python 3.13, port 8080, and the `/healthz` probe. Set `BUILDER_INVENTORY_PUBLIC_URL` to the app's HTTPS origin. Keep **Required sign-in** on, configure the Entra API audience, and restrict access to the intended identities before allowing traffic. The Python app itself does not authenticate callers.
3. Follow the [Builder API token guide](https://builder.appservice.azure.com/docs/guides/authentication/#api-tokens-and-application-permissions). Supply a short-lived access token issued for this app to `INVENTORY_A2A_TOKEN` through a trusted local mechanism. Do not include tokens in command arguments, source files, or logs.

```bash
git archive --format=zip --output=coscup-builder.zip HEAD \
  LICENSE README.md builder.yaml pyproject.toml scripts/build_builder.sh src uv.lock

# Local regression checks; Azure credentials are not required.
uv run --locked pytest -q tests/test_builder_inventory.py

# Run after deployment and token setup.
uv run --locked python -m agent_duet.client.hosted_inventory https://YOUR-BUILDER-HOST \
  --quantity 20
```

## What crosses the A2A boundary?

1. The client discovers the remote Agent Card and wraps the agent as a tool using `A2AAgent.as_tool()`.
2. LangGraph parses the request, looks up stock, and follows a conditional edge before rendering the result.
3. The caller receives an artifact with `sufficient`, `insufficient`, or `manual_review`. The graph's internal state and checkpoints remain in its own process.

For the optional **model-driven Microsoft Foundry walkthrough**, see the [live setup guide](README.zh-TW.md) and [recorded output](assets/live-demo-output.txt). That path is separate from the Builder test above.

Start reading with the [local walkthrough](01_coscup_inventory_demo.py), the [hosted A2A client](src/agent_duet/client/hosted_inventory.py), and the [LangGraph workflow](src/agent_duet/scenarios/inventory/graph.py). See [architecture notes](docs/architecture.md), [security guidance](SECURITY.md), and the [MIT license](LICENSE).
