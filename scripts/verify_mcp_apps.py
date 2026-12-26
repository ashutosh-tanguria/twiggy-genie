#!/usr/bin/env python3
"""Independent MCP Apps & Scoped Remote MCP Verification Script (V3.0).

Explicitly distinguishes between:
- Resource discovery & retrieval verified over real Streamable HTTP `/mcp`
- Sandboxing, CSP, MIME type (`text/html;profile=mcp-app`), zero-credential checks
- Tool-to-UI `_meta.ui.resourceUri` association & structured fallback for unsupported hosts
- Scoped MCP credential enforcement (`INSUFFICIENT_SCOPE` on disallowed tools)
- What still requires interactive external desktop GUI hosts (Claude Desktop / Cursor / MCP Inspector UI)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

EXPECTED_RESOURCES = (
    "ui://twiggy-genie/recommendations",
    "ui://twiggy-genie/meal-plan",
    "ui://twiggy-genie/cart",
    "ui://twiggy-genie/preview",
    "ui://twiggy-genie/tracking",
)


async def verify_mcp_apps(base_url: str, out_path: Path | None) -> int:
    base = base_url.rstrip("/")
    report: dict[str, Any] = {
        "base_url": base,
        "mcp_endpoint": f"{base}/mcp",
        "verification_levels": {
            "resource_discovery_verified": False,
            "resource_retrieval_verified": False,
            "sandbox_csp_and_zero_secrets_verified": False,
            "tool_ui_association_verified": False,
            "structured_fallback_verified": False,
            "scoped_token_enforcement_verified": False,
            "external_desktop_gui_host_verified": False,
            "external_desktop_gui_host_note": (
                "Verified programmatically with official Python MCP SDK streamable_http_client. "
                "Interactive rendering inside external desktop GUI hosts (MCP Inspector UI / Claude Desktop / Cursor) "
                "must be confirmed manually after public HTTPS deployment."
            ),
        },
        "resources": {},
        "tool_ui_links": {},
    }

    async with httpx.AsyncClient(timeout=20.0) as client:
        # 1. Mint isolated evaluator token (full 10-tool compatibility)
        tok_r = await client.post(
            f"{base}/api/eval/token",
            json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 1000},
        )
        tok_r.raise_for_status()
        eval_token = tok_r.json()["token"]

    auth_client = httpx.AsyncClient(
        headers={"Authorization": f"Bearer {eval_token}"},
        timeout=20.0,
    )
    async with auth_client:
        async with streamable_http_client(f"{base}/mcp", http_client=auth_client) as (read_s, write_s, _):
            async with ClientSession(read_s, write_s) as session:
                await session.initialize()

                # Check tools & `_meta.ui.resourceUri` links
                tools_resp = await session.list_tools()
                tool_names = [t.name for t in tools_resp.tools]
                for t in tools_resp.tools:
                    meta = getattr(t, "meta", None) or {}
                    ui_meta = meta.get("ui") if isinstance(meta, dict) else None
                    if isinstance(ui_meta, dict) and ui_meta.get("resourceUri"):
                        report["tool_ui_links"][t.name] = ui_meta["resourceUri"]

                report["verification_levels"]["tool_ui_association_verified"] = (
                    len(tool_names) == 10
                    and report["tool_ui_links"].get("search_restaurants") == "ui://twiggy-genie/recommendations"
                    and report["tool_ui_links"].get("view_cart") == "ui://twiggy-genie/cart"
                    and report["tool_ui_links"].get("preview_order") == "ui://twiggy-genie/preview"
                    and report["tool_ui_links"].get("track_order") == "ui://twiggy-genie/tracking"
                )

                # Check resource discovery & retrieval
                res_list = await session.list_resources()
                found_uris = {str(r.uri): r for r in res_list.resources}
                report["verification_levels"]["resource_discovery_verified"] = all(
                    u in found_uris for u in EXPECTED_RESOURCES
                )

                all_retrieved = True
                all_safe = True
                for uri in EXPECTED_RESOURCES:
                    read_r = await session.read_resource(uri)
                    contents = read_r.contents or []
                    if not contents:
                        all_retrieved = False
                        continue
                    c0 = contents[0]
                    html = getattr(c0, "text", "") or ""
                    mime = getattr(c0, "mimeType", "") or ""
                    has_postmessage = "ui/notifications/tool-result" in html and "ui/notifications/initialized" in html
                    no_secrets = (
                        eval_token not in html
                        and "Bearer " not in html
                        and "sk-or-v1-" not in html
                        and "http://" not in html
                        and "https://" not in html
                    )
                    res_obj = found_uris.get(uri)
                    res_meta = getattr(res_obj, "meta", None) or {}
                    csp = ((res_meta.get("ui") or {}).get("csp") or {}) if isinstance(res_meta, dict) else {}
                    strict_csp = csp.get("connectDomains") == [] and csp.get("resourceDomains") == []

                    if not (mime == "text/html;profile=mcp-app" and has_postmessage and no_secrets and strict_csp):
                        all_safe = False
                    report["resources"][uri] = {
                        "mime_type": mime,
                        "bytes": len(html.encode("utf-8")),
                        "has_host_postmessage_protocol": has_postmessage,
                        "zero_embedded_credentials_or_external_urls": no_secrets,
                        "strict_empty_csp": strict_csp,
                    }

                report["verification_levels"]["resource_retrieval_verified"] = all_retrieved
                report["verification_levels"]["sandbox_csp_and_zero_secrets_verified"] = all_safe

                # Verify structured JSON fallback works cleanly for unsupported hosts
                sr = await session.call_tool("search_restaurants", {"query": "dosa", "limit": 2})
                sr_text = sr.content[0].text if sr.content else ""
                sr_json = json.loads(sr_text)
                report["verification_levels"]["structured_fallback_verified"] = bool(
                    sr_json.get("ok")
                    and (isinstance(sr_json.get("restaurants"), list) or isinstance(sr_json.get("dishes"), list))
                )

    # Verify least-privilege scoped MCP credential enforcement over real Streamable HTTP /mcp
    async with httpx.AsyncClient(timeout=20.0) as client:
        # Mint read-only personal MCP token using eval user's auth
        mint_r = await client.post(
            f"{base}/api/mcp/tokens",
            headers={"Authorization": f"Bearer {eval_token}"},
            json={"label": "Verify-ReadOnly", "ttl_minutes": 30, "scopes": ["catalogue:read", "cart:read"]},
        )
        mint_r.raise_for_status()
        ro_token = mint_r.json()["token"]
        ro_jti = mint_r.json()["jti"]

    ro_client = httpx.AsyncClient(headers={"Authorization": f"Bearer {ro_token}"}, timeout=20.0)
    async with ro_client:
        async with streamable_http_client(f"{base}/mcp", http_client=ro_client) as (read_s, write_s, _):
            async with ClientSession(read_s, write_s) as session:
                await session.initialize()
                vc = await session.call_tool("view_cart", {})
                vc_json = json.loads(vc.content[0].text)
                po = await session.call_tool("place_order", {"confirmation_id": "conf_any"})
                po_json = json.loads(po.content[0].text)
                report["verification_levels"]["scoped_token_enforcement_verified"] = bool(
                    vc_json.get("ok") is True
                    and po_json.get("ok") is False
                    and po_json.get("code") == "INSUFFICIENT_SCOPE"
                )

    # Revoke the test read-only token
    async with httpx.AsyncClient(timeout=20.0) as client:
        rev_r = await client.post(
            f"{base}/api/mcp/tokens/revoke",
            headers={"Authorization": f"Bearer {eval_token}"},
            json={"jti": ro_jti},
        )
        rev_r.raise_for_status()

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps(report, indent=2))
    lv = report["verification_levels"]
    passed = all(
        lv[k]
        for k in (
            "resource_discovery_verified",
            "resource_retrieval_verified",
            "sandbox_csp_and_zero_secrets_verified",
            "tool_ui_association_verified",
            "structured_fallback_verified",
            "scoped_token_enforcement_verified",
        )
    )
    return 0 if passed else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify MCP Apps & scoped remote MCP over /mcp.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--out", type=Path, default=Path("evals/results/mcp_apps_verification_v3.json"))
    args = parser.parse_args()
    sys.exit(asyncio.run(verify_mcp_apps(args.base_url, args.out)))


if __name__ == "__main__":
    main()
