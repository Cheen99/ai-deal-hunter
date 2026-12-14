"""Nebius Token Factory integration (Merry Shipmas Nebius Power-Up).

Load-bearing use on the user-facing hot path:
  1. Parse the user's free-form chat text into a structured deal-hunting
     profile (tools / budget / risk tolerance) via an open model served
     by Nebius Token Factory (OpenAI-compatible API).
  2. Generate a one-line personalized "why this fits you" summary for
     the top-ranked deal.

Every reply that used Nebius carries a live runtime badge with the real
model name, measured latency and tokens/sec from that call's usage
report — nothing is hardcoded.

Fallback contract: if NEBIUS_API_KEY is unset or any call fails/times
out, callers fall back to the rule-based parser in tools.matcher and no
badge is shown. The agent stays fully functional without Nebius.

Env (server-side only):
  NEBIUS_API_KEY   Token Factory API key
  NEBIUS_BASE_URL  default https://api.tokenfactory.nebius.com/v1
  NEBIUS_MODEL_ID  active catalog model id (confirm in the console —
                   retired ids are disqualified by the Power-Up brief)
"""
from __future__ import annotations

import json
import os
import time

from tools.matcher import TOOL_KEYWORDS, UserProfile

DEFAULT_BASE_URL = "https://api.tokenfactory.nebius.com/v1"
DEFAULT_MODEL_ID = "Qwen/Qwen3-30B-A3B-Instruct-2507"
TIMEOUT_SECONDS = 12.0

# Tool tags the matcher/deals understand; LLM output is sanitized to these.
KNOWN_TOOLS = set(TOOL_KEYWORDS) | {
    "chatgpt", "openai", "codex", "claude", "gemini", "google",
    "cursor", "kiro", "glm", "zhipu", "doubao", "perplexity",
    "grok", "copilot", "deepseek", "kimi",
}


def nebius_configured() -> bool:
    return bool(os.environ.get("NEBIUS_API_KEY", "").strip())


def _base_url() -> str:
    return os.environ.get("NEBIUS_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def _model_id() -> str:
    return os.environ.get("NEBIUS_MODEL_ID", DEFAULT_MODEL_ID)


def telemetry_from_response(data: dict, latency_ms: int) -> dict:
    """Build live badge telemetry from a real chat-completions response."""
    usage = data.get("usage") or {}
    out_tokens = usage.get("completion_tokens") or 0
    seconds = max(latency_ms / 1000.0, 0.001)
    return {
        "model": data.get("model") or _model_id(),
        "latencyMs": int(latency_ms),
        "tokensPerSec": round(out_tokens / seconds, 1),
        "completionTokens": out_tokens,
    }


def badge_line(telemetry: dict) -> str:
    return (f"⚡ Nebius · {telemetry['model']} · "
            f"{telemetry['latencyMs']}ms · {telemetry['tokensPerSec']} tok/s")


def profile_from_llm_json(obj: dict, raw_text: str) -> UserProfile | None:
    """Sanitize LLM-extracted profile JSON into a UserProfile.

    Returns None when the payload is unusable (caller falls back).
    """
    if not isinstance(obj, dict):
        return None
    tools_raw = obj.get("tools") or []
    tools: list[str] = []
    for t in tools_raw:
        if isinstance(t, str):
            key = t.strip().lower()
            if key in KNOWN_TOOLS and key not in tools:
                tools.append(key)
    budget = obj.get("budget_usd")
    if budget is not None:
        try:
            budget = float(budget)
            if budget < 0:
                budget = None
        except (TypeError, ValueError):
            budget = None
    risk = str(obj.get("max_risk") or "medium").lower()
    if risk not in ("low", "medium", "high"):
        risk = "medium"
    if not tools and budget is None:
        return None
    return UserProfile(tools=tools, budget_usd=budget,
                       max_risk=risk, raw_text=raw_text)


async def _chat(messages: list[dict], *, max_tokens: int,
                json_mode: bool = False,
                timeout: float = TIMEOUT_SECONDS) -> tuple[dict, dict]:
    """One Token Factory chat call. Returns (response_json, telemetry)."""
    import httpx  # local import: keeps offline rule-only runs light

    payload: dict = {
        "model": _model_id(),
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(
            f"{_base_url()}/chat/completions",
            headers={
                "Authorization": f"Bearer {os.environ['NEBIUS_API_KEY']}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return data, telemetry_from_response(data, latency_ms)


async def parse_profile_llm(text: str) -> tuple[UserProfile | None, dict | None]:
    """Extract a UserProfile with Nebius. (None, None) on any failure."""
    if not nebius_configured():
        return None, None
    try:
        data, telemetry = await _chat(
            [
                {"role": "system", "content":
                 "Extract a deal-hunting profile from the user message. "
                 "Reply with JSON only: {\"tools\": [lowercase AI tool names "
                 "the user uses, e.g. chatgpt, gemini, claude, cursor], "
                 "\"budget_usd\": number or null (0 means free only), "
                 "\"max_risk\": \"low\"|\"medium\"|\"high\"}."},
                {"role": "user", "content": text},
            ],
            max_tokens=300, json_mode=True,
        )
        content = data["choices"][0]["message"]["content"]
        profile = profile_from_llm_json(json.loads(content), text)
        if profile is None:
            return None, None
        return profile, telemetry
    except Exception:
        return None, None


async def summarize_top_pick(profile: UserProfile, deal_offer: str,
                             deal_risk_reason: str) -> tuple[str | None, dict | None]:
    """One-line personalized summary for the top deal. (None, None) on failure."""
    if not nebius_configured():
        return None, None
    try:
        data, telemetry = await _chat(
            [
                {"role": "system", "content":
                 "You explain AI subscription deals in one short, honest "
                 "sentence. Mention the fit and the main catch. No hype."},
                {"role": "user", "content":
                 f"User tools: {', '.join(profile.tools) or 'unspecified'}; "
                 f"budget: {profile.budget_usd}; risk tolerance: {profile.max_risk}. "
                 f"Top deal: {deal_offer}. Main catch: {deal_risk_reason}. "
                 "Write one sentence on why this fits the user and what to watch."},
            ],
            max_tokens=120, timeout=8.0,
        )
        line = data["choices"][0]["message"]["content"].strip()
        return (line or None), telemetry
    except Exception:
        return None, None
