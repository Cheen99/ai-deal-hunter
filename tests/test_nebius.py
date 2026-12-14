"""Offline tests for the Nebius integration helpers (no network, no key).

Run: python tests/test_nebius.py
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.pop("NEBIUS_API_KEY", None)  # force unconfigured fallback

from tools.nebius import (  # noqa: E402
    badge_line,
    nebius_configured,
    parse_profile_llm,
    profile_from_llm_json,
    summarize_top_pick,
    telemetry_from_response,
)

PASS = 0
FAIL = 0


def check(name: str, cond: bool) -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok  {name}")
    else:
        FAIL += 1
        print(f"FAIL  {name}")


def main() -> None:
    # telemetry math from a realistic Token Factory response
    data = {"model": "Qwen/Qwen3-30B-A3B-Instruct-2507",
            "usage": {"prompt_tokens": 812, "completion_tokens": 61}}
    t = telemetry_from_response(data, 1000)
    check("telemetry model from response", t["model"].startswith("Qwen/"))
    check("telemetry latency", t["latencyMs"] == 1000)
    check("telemetry tok/s", t["tokensPerSec"] == 61.0)
    t2 = telemetry_from_response({}, 0)
    check("telemetry zero-latency safe", t2["tokensPerSec"] == 0.0)
    check("badge line", badge_line(t).startswith("⚡ Nebius · Qwen/"))

    # profile sanitization
    p = profile_from_llm_json(
        {"tools": ["ChatGPT", "gemini", "not-a-tool", "chatgpt"],
         "budget_usd": 0, "max_risk": "low"}, "raw")
    check("profile tools sanitized+deduped",
          p is not None and p.tools == ["chatgpt", "gemini"])
    check("profile budget 0 kept", p is not None and p.budget_usd == 0.0)
    check("profile risk", p is not None and p.max_risk == "low")
    check("empty profile rejected",
          profile_from_llm_json({"tools": [], "budget_usd": None}, "x") is None)
    check("non-dict rejected", profile_from_llm_json([], "x") is None)  # type: ignore[arg-type]
    p2 = profile_from_llm_json({"tools": ["kiro"], "budget_usd": "5",
                                "max_risk": "wild"}, "x")
    check("string budget coerced", p2 is not None and p2.budget_usd == 5.0)
    check("bad risk -> medium", p2 is not None and p2.max_risk == "medium")

    # unconfigured fallback: no key -> (None, None), never raises
    check("not configured without key", not nebius_configured())
    prof, tel = asyncio.run(parse_profile_llm("I use ChatGPT, free only"))
    check("parse fallback", prof is None and tel is None)
    from tools.matcher import UserProfile
    line, tel2 = asyncio.run(summarize_top_pick(
        UserProfile(tools=["chatgpt"]), "offer", "catch"))
    check("summary fallback", line is None and tel2 is None)

    print(f"\n{PASS} passed, {FAIL} failed")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
