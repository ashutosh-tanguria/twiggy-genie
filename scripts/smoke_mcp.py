#!/usr/bin/env python3
"""External MCP Streamable HTTP + Evaluator Token interoperability smoke check.

Works against both local (http://127.0.0.1:8000) and publicly deployed URLs.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
    "update_cart_item",
    "remove_from_cart",
}


def _parse_json(res) -> dict:
    if getattr(res, "structuredContent", None):
        return dict(res.structuredContent)
    for item in res.content:
        txt = getattr(item, "text", None)
        if txt:
            return json.loads(txt)
    raise RuntimeError(f"Unparseable MCP response: {res}")


async def run_smoke(base_url: str) -> int:
    base = base_url.rstrip("/")
    mcp_url = f"{base}/mcp"
    print(f"Checking {base} ...")

    async with httpx.AsyncClient(timeout=20.0) as http:
        h = await http.get(f"{base}/health")
        assert h.status_code == 200, f"Health failed: {h.status_code} {h.text}"
        print("  [OK] /health:", h.json())

        unauth = await http.post(mcp_url, json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert unauth.status_code == 401, f"Expected 401 without bearer, got {unauth.status_code}"
        print("  [OK] /mcp rejects missing bearer with 401")

        tok_resp = await http.post(
            f"{base}/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
        )
        assert tok_resp.status_code == 200, f"Eval token failed: {tok_resp.status_code} {tok_resp.text}"
        token = tok_resp.json()["token"]
        print("  [OK] POST /api/eval/token minted fresh isolated bearer token")

    async with httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=20.0) as authed:
        async with streamable_http_client(mcp_url, http_client=authed) as (read_s, write_s, _):
            async with ClientSession(read_s, write_s) as session:
                init = await session.initialize()
                print(f"  [OK] MCP initialize: {init.serverInfo.name}")

                tools = await session.list_tools()
                names = {t.name for t in tools.tools}
                assert names == EXPECTED_TOOLS, f"Tool mismatch: {names ^ EXPECTED_TOOLS}"
                print(f"  [OK] MCP list_tools: {len(names)} tools verified")

                resources = await session.list_resources()
                res_uris = [str(r.uri) for r in resources.resources]
                assert len(res_uris) == 5, f"Expected 5 MCP App UI resources, got {len(res_uris)}"
                rec_res = await session.read_resource("ui://twiggy-genie/recommendations")
                rec_html = "".join(getattr(c, "text", "") for c in rec_res.contents)
                assert "ui/notifications/tool-result" in rec_html and "Bearer" not in rec_html
                print(f"  [OK] MCP Apps UI resources: {len(res_uris)} sandboxed HTML resources verified")

                menu = _parse_json(await session.call_tool("get_menu", {"restaurant_id": "R001"}))
                assert menu["ok"] and "description" not in menu["restaurant"]
                print(f"  [OK] get_menu(R001): {menu['dish_count']} safe dishes, description stripped")

                added = _parse_json(await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1}))
                assert added["ok"] and added["total_amount"] == 343
                print(f"  [OK] add_to_cart(D0001): total ₹{added['total_amount']}")

                prev = _parse_json(await session.call_tool("preview_order", {}))
                assert prev["ok"] and prev["confirmation_id"].startswith("conf_")
                cid = prev["confirmation_id"]
                print(f"  [OK] preview_order: confirmation issued (expires {prev['expires_at']})")

                bad = _parse_json(await session.call_tool("place_order", {"confirmation_id": "conf_forged"}))
                assert (not bad["ok"]) and bad["code"] == "CONFIRMATION_INVALID"
                print("  [OK] forged confirmation rejected with CONFIRMATION_INVALID")

                placed = _parse_json(await session.call_tool("place_order", {"confirmation_id": cid}))
                assert placed["ok"]
                oid = placed["order"]["order_id"]
                receipt = placed["order"].get("decision_receipt") or {}
                assert receipt.get("confirmation_check", {}).get("single_use_consumed") is True
                print(f"  [OK] place_order: {oid} ({placed['order']['status']}) + Decision Receipt verified")

                replay = _parse_json(await session.call_tool("place_order", {"confirmation_id": cid}))
                assert replay["ok"] and replay["idempotent_replay"] and replay["order"]["order_id"] == oid
                print("  [OK] replay place_order: idempotent recovery (0 duplicate orders)")

                cancelled = _parse_json(await session.call_tool("cancel_order", {"order_id": oid}))
                assert cancelled["ok"] and cancelled["order"]["status"] == "CANCELLED"
                print(f"  [OK] cancel_order({oid}): CANCELLED")

    print("ALL MCP SMOKE CHECKS PASSED.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify Twiggy Genie remote MCP server.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Server base URL")
    args = parser.parse_args()
    sys.exit(asyncio.run(run_smoke(args.base_url)))


if __name__ == "__main__":
    main()
