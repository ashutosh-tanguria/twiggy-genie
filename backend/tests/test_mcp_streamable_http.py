from __future__ import annotations

import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from backend.app.main import create_app
from backend.app.mcp_server import ALL_MCP_TOOL_NAMES


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def live_http_server(migrated_seeded_db: str):
    port = _free_port()
    app = create_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/health", timeout=1.0)
            if r.status_code == 200:
                break
        except Exception:
            pass
        time.sleep(0.1)
    else:
        raise RuntimeError("Live test uvicorn server failed to start")

    try:
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


def _parse_mcp_tool_json(call_result) -> dict:
    if getattr(call_result, "structuredContent", None):
        return dict(call_result.structuredContent)
    for item in call_result.content:
        text = getattr(item, "text", None)
        if text:
            return json.loads(text)
    raise AssertionError(f"Unparseable MCP tool result: {call_result}")


@pytest.mark.asyncio
async def test_real_mcp_streamable_http_end_to_end(live_http_server: str):
    mcp_url = f"{live_http_server}/mcp"

    # 1. Unauthenticated / invalid bearer requests to /mcp MUST return 401 (no redirect)
    async with httpx.AsyncClient() as raw:
        r_no_auth = await raw.post(mcp_url, json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert r_no_auth.status_code == 401
        r_bad_auth = await raw.post(
            mcp_url,
            headers={"Authorization": "Bearer invalid_token_xyz"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
        )
        assert r_bad_auth.status_code == 401

        # 2. Obtain fresh isolated evaluator token via EXACT official contract POST /api/eval/token
        eval_resp = await raw.post(
            f"{live_http_server}/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
        )
        assert eval_resp.status_code == 200
        token_a = eval_resp.json()["token"]

        eval_resp_b = await raw.post(
            f"{live_http_server}/api/eval/token",
            json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 5000},
        )
        token_b = eval_resp_b.json()["token"]

    # 3. Connect with REAL official MCP Streamable HTTP client using token_a
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {token_a}"}, timeout=15.0) as http_a:
        async with streamable_http_client(mcp_url, http_client=http_a) as (read_s, write_s, _get_sid):
            async with ClientSession(read_s, write_s) as session:
                init_res = await session.initialize()
                assert init_res.serverInfo.name == "Twiggy Genie MCP Server"

                tools_res = await session.list_tools()
                names = [t.name for t in tools_res.tools]
                for required in ALL_MCP_TOOL_NAMES:
                    assert required in names, f"Missing tool {required}"
                assert len(names) == 10

                # get_menu R001 (exact competition check)
                menu = _parse_mcp_tool_json(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
                assert menu["ok"] is True
                assert menu["restaurant"]["restaurant_id"] == "R001"
                assert "description" not in menu["restaurant"]
                assert any(d["dish_id"] == "D0001" for d in menu["dishes"])

                # search_restaurants respecting veg + no peanut + <= 500
                search = _parse_mcp_tool_json(
                    await session.call_tool("search_restaurants", {"query": "dosa", "max_price": 400})
                )
                assert search["ok"] is True
                assert search["count"] >= 1

                # add_to_cart D0001
                added = _parse_mcp_tool_json(await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}))
                assert added["ok"] is True
                assert added["total_amount"] == 343

                # view_cart
                cart = _parse_mcp_tool_json(await session.call_tool("view_cart", {}))
                assert cart["item_count"] == 1

                # preview_order
                prev = _parse_mcp_tool_json(await session.call_tool("preview_order", {}))
                assert prev["ok"] is True
                conf_id = prev["confirmation_id"]
                assert conf_id.startswith("conf_")

                # forged confirmation rejected
                forged = _parse_mcp_tool_json(
                    await session.call_tool("place_order", {"confirmation_id": "conf_fake_000"})
                )
                assert forged["ok"] is False
                assert forged["code"] == "CONFIRMATION_INVALID"

                # valid place_order
                placed = _parse_mcp_tool_json(await session.call_tool("place_order", {"confirmation_id": conf_id}))
                assert placed["ok"] is True
                order_id = placed["order"]["order_id"]
                assert placed["order"]["status"] == "PLACED"

                # idempotent replay returns same order_id without duplicate
                replay = _parse_mcp_tool_json(await session.call_tool("place_order", {"confirmation_id": conf_id}))
                assert replay["ok"] is True
                assert replay["idempotent_replay"] is True
                assert replay["order"]["order_id"] == order_id

                # track_order
                tracked = _parse_mcp_tool_json(await session.call_tool("track_order", {"order_id": order_id}))
                assert tracked["ok"] is True
                assert tracked["order"]["order_id"] == order_id

                # cancel_order while PLACED/ACCEPTED succeeds
                cancelled = _parse_mcp_tool_json(await session.call_tool("cancel_order", {"order_id": order_id}))
                assert cancelled["ok"] is True
                assert cancelled["order"]["status"] == "CANCELLED"

    # 4. User B isolation check over real MCP Streamable HTTP
    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {token_b}"}, timeout=15.0) as http_b:
        async with streamable_http_client(mcp_url, http_client=http_b) as (read_s, write_s, _get_sid):
            async with ClientSession(read_s, write_s) as session:
                await session.initialize()
                cross_track = _parse_mcp_tool_json(await session.call_tool("track_order", {"order_id": order_id}))
                assert cross_track["ok"] is False
                assert cross_track["code"] == "NOT_FOUND"
