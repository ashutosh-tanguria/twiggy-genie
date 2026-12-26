#!/usr/bin/env python3
"""Verify configured LLM provider and model compatibility for Twiggy Genie.

Tests basic response, native tool calling, structured JSON arguments, multi-turn tool-result
handling, token reporting, and optional fallback configuration without printing any secret keys.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.llm_provider import (  # noqa: E402
    LLMProviderError,
    is_fallback_llm_configured,
    verify_provider_capabilities,
)


async def _run(check_fallback: bool) -> int:
    try:
        report = await verify_provider_capabilities(fallback=False)
    except LLMProviderError as err:
        print(json.dumps({"ok": False, "code": err.code, "message": err.message}, indent=2))
        return 2

    print("=== PRIMARY LLM CAPABILITY REPORT ===")
    print(json.dumps(report, indent=2))
    exit_code = 0 if report.get("ok") else 1

    if check_fallback:
        if not is_fallback_llm_configured():
            print("\n=== FALLBACK LLM ===\nDisabled or not configured (LLM_FALLBACK_ENABLED=false).")
        else:
            fb_report = await verify_provider_capabilities(fallback=True)
            print("\n=== FALLBACK LLM CAPABILITY REPORT ===")
            print(json.dumps(fb_report, indent=2))
            if not fb_report.get("ok"):
                exit_code = 1
    return exit_code


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify configured Twiggy Genie LLM capabilities.")
    parser.add_argument("--check-fallback", action="store_true", help="Also verify fallback provider if enabled.")
    args = parser.parse_args()
    sys.exit(asyncio.run(_run(args.check_fallback)))


if __name__ == "__main__":
    main()
