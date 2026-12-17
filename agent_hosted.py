"""AI Deal Hunter — single-file Agentverse hosted agent.

Fetch.ai uAgents agent speaking the Agent Chat Protocol (ACP 0.3.0),
discoverable in ASI:One. Self-contained: stdlib + uagents + requests.

What it does (real tool execution, not a chat wrapper):
  1. Parses the user's tools / budget / risk tolerance from chat text.
  2. Searches a curated, twice-daily-verified dataset of mainstream-AI
     deals (free trials, promo credits, targeted discounts), refreshed
     live from the project's deals.json feed on GitHub, with an embedded
     fallback copy if the fetch fails.
  3. Filters out expired / over-budget / over-risk deals, ranks the rest
     by value, freshness and source reliability, and explains each pick.
  4. Risk-tags every deal (LOW/MEDIUM/HIGH + reason) cross-checking
     official terms vs community reports.
  5. Generates a step-by-step claim checklist (entry link, steps,
     deadline, cancel-renewal reminder) for a chosen deal.

Power-Ups:
  - Nebius: when NEBIUS_API_KEY is set, profile parsing + a one-line
    top-pick summary run on an open model via Nebius Token Factory
    (https://api.tokenfactory.nebius.com/v1), and replies carry a live
    badge (model · latency ms · tok/s). Unset/failing = rule fallback.
  - Luxor: deal records carry Luxor Sandbox vetting provenance
    (vetted_at / vet_session / vet_notes, produced by luxor_proof.py
    running tools/vet.py inside a sandbox VM); checklists surface it.

Deploy: paste this whole file into an Agentverse hosted agent; set
NEBIUS_API_KEY / NEBIUS_MODEL_ID in Agent Settings when available.
Local:  python agent_hosted.py

Hosted-runtime notes (Agentverse Hosted Agents):
  - In-memory state resets after every invocation, so all cross-message
    state lives in ctx.storage (Agent Storage): per-sender sessions under
    "session:<sender>" and the deals-feed cache under "deals_feed_cache".
  - HTTP goes through `requests` (allowlisted); no filesystem access.
  - Secrets come from environment variables set in Agent Settings.
"""

import asyncio
import json
import os
import re
import time
from dataclasses import dataclass, field, replace
from datetime import date

import requests
from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

FEED_URL = os.environ.get(
    "DEALS_FEED_URL",
    "https://raw.githubusercontent.com/Cheen99/ai-deal-hunter/main/deals.json",
)

# Embedded fallback copy of deals.json (used when the live fetch fails).
EMBEDDED_DEALS_JSON = r'''[
  {
    "id": "chatgpt-business-plugin-credits",
    "product": "ChatGPT Business",
    "vendor": "OpenAI",
    "offer": "Plugin-marketplace credits: ~5,500 points ≈ $220 (cap ~$290), valid ~30 days; $0 Team seats eligible",
    "entry_url": "https://linux.do/t/topic/3348274",
    "steps": [
      "Open your ChatGPT Business/Team workspace plugin marketplace",
      "Install a participating plugin and register inside it",
      "Trigger the credit grant from a plugin conversation",
      "Spend credits before the ~30-day expiry"
    ],
    "deadline": null,
    "risk": "medium",
    "risk_reason": "Community-found official promo; seat states vary (some seats rate-limited or phone-verification gated); expiry ~30 days",
    "source_type": "community",
    "last_verified": "2026-12-13",
    "cost_usd": 0,
    "value_usd": 220,
    "tools": [
      "chatgpt",
      "openai"
    ],
    "cancel_reminder": "Credits expire ~30 days after grant; no renewal to cancel",
    "status": "active"
  },
  {
    "id": "chatgpt-plus-free-month",
    "product": "ChatGPT Plus",
    "vendor": "OpenAI",
    "offer": "1 month of Plus free via promo link (account-targeted)",
    "entry_url": "https://chatgpt.com/?promo_campaign=plus-1-month-free",
    "steps": [
      "Open the promo link while logged in",
      "Check whether the checkout shows $0 for month 1",
      "Bind a card only if $0 is shown; cancel auto-renew immediately after"
    ],
    "deadline": null,
    "risk": "medium",
    "risk_reason": "Account-targeted: many accounts only see $20; virtual/regional cards often fail; evidence weakened 2026-12-14 (no new successes)",
    "source_type": "community",
    "last_verified": "2026-12-14",
    "cost_usd": 0,
    "value_usd": 20,
    "tools": [
      "chatgpt",
      "openai"
    ],
    "cancel_reminder": "Cancel auto-renew the same day you subscribe",
    "status": "unstable"
  },
  {
    "id": "gemini-ios-discount",
    "product": "Gemini AI Pro (iOS)",
    "vendor": "Google",
    "offer": "Targeted iOS pricing: $1.99/mo (US-leaning) or $4.99/mo for 3 months, then $19.99/mo",
    "entry_url": "https://linux.do/t/topic/3345369",
    "steps": [
      "Open Gemini app on iPhone and check the subscription page for a targeted price",
      "Subscribe only if the discounted price is shown",
      "Set a reminder to cancel before month 4"
    ],
    "deadline": null,
    "risk": "medium",
    "risk_reason": "Tiered eligibility; risk-control cooldowns (>72h) reported; one case of Apple ID ban after prepaying 3 months — use a secondary Apple ID",
    "source_type": "community",
    "last_verified": "2026-12-14",
    "cost_usd": 1.99,
    "value_usd": 54,
    "tools": [
      "gemini",
      "google"
    ],
    "cancel_reminder": "Cancel before the 4th monthly charge ($19.99)",
    "status": "unstable"
  },
  {
    "id": "google-one-199x3",
    "product": "Google AI Pro (Google One)",
    "vendor": "Google",
    "offer": "$1.99/mo x 3 months (list $19.99/mo) via Google One app plan switching",
    "entry_url": "https://linux.do/t/topic/3352340",
    "steps": [
      "Open Google One app and toggle monthly/annual billing to surface the coupon",
      "Subscribe only if $1.99/mo x3 is shown",
      "Cancel before month 4"
    ],
    "deadline": null,
    "risk": "medium",
    "risk_reason": "Tiered eligibility (some accounts only see 16% off); benefit-loss reports conflict; use a secondary account first",
    "source_type": "community",
    "last_verified": "2026-12-13",
    "cost_usd": 1.99,
    "value_usd": 54,
    "tools": [
      "gemini",
      "google"
    ],
    "cancel_reminder": "Cancel before the 4th monthly charge ($19.99)",
    "status": "active"
  },
  {
    "id": "gemini-team-trial",
    "product": "Gemini Team Standard",
    "vendor": "Google",
    "offer": "Free 1-month Team trial; 1 main account can invite 5 members (~1 month each)",
    "entry_url": "https://enterprise.gemini.google.com/onboarding?is_free_trial_only=true",
    "steps": [
      "Open the onboarding link and complete SMS verification",
      "Activate the free trial and invite up to 5 members",
      "Cancel renewal before the trial ends"
    ],
    "deadline": null,
    "risk": "medium",
    "risk_reason": "Successful activations reported; card requirement unstated — check terms at activation; benefits mainly web Gemini (Antigravity limited); US-IP success rate higher",
    "source_type": "community",
    "last_verified": "2026-12-11",
    "cost_usd": 0,
    "value_usd": 30,
    "tools": [
      "gemini",
      "google"
    ],
    "cancel_reminder": "Cancel renewal before the 1-month trial ends",
    "status": "active"
  },
  {
    "id": "google-student-offer",
    "product": "Google AI Pro (student)",
    "vendor": "Google",
    "offer": "Student offer: free/discounted AI Pro via SheerID student verification",
    "entry_url": "https://one.google.com/ai-student",
    "steps": [
      "Open the student offer page",
      "Verify with a real student ID + class schedule (manual review ~5 days)",
      "Redeem before the deadline and keep the subscription uninterrupted"
    ],
    "deadline": "2026-12-31",
    "risk": "medium",
    "risk_reason": "Forged-document routes are dead and risky; real-document manual review still works but upload blocks and tightening reported 2026-12-14; granted tier varies (trial vs 1 year)",
    "source_type": "official",
    "last_verified": "2026-12-14",
    "cost_usd": 0,
    "value_usd": 240,
    "tools": [
      "gemini",
      "google"
    ],
    "cancel_reminder": "Redeem by 2026-12-31; do not interrupt the subscription",
    "status": "active"
  },
  {
    "id": "kiro-december-10k",
    "product": "Kiro Pro",
    "vendor": "AWS/Kiro",
    "offer": "$0 first Pro upgrade (then $20/mo) + community-reported 10,000 bonus credits for December openings",
    "entry_url": "https://linux.do/t/topic/3354098",
    "steps": [
      "Open Kiro upgrade checkout; proceed only if it shows $0.00 due today with the -$19.73 first-upgrade discount",
      "Keep ~$20 available on the card for verification (charge-then-reverse reported)",
      "After success, downgrade back to Free immediately and screenshot credit balance"
    ],
    "deadline": "2026-12-31",
    "risk": "medium",
    "risk_reason": "10k credits are a community report, not an official promise; arrivals inconsistent; some cards declined repeatedly — try once, stop on decline",
    "source_type": "community",
    "last_verified": "2026-12-14",
    "cost_usd": 0,
    "value_usd": 200,
    "tools": [
      "kiro",
      "cursor",
      "claude"
    ],
    "cancel_reminder": "Downgrade to Free right after upgrading; billing starts 2027-01-01 otherwise",
    "status": "active"
  },
  {
    "id": "zcode-glm-credits",
    "product": "ZCode (GLM)",
    "vendor": "Zhipu",
    "offer": "100M GLM-5.4 tokens in limited claim sessions (client popup)",
    "entry_url": "https://linux.do/t/topic/3351120",
    "steps": [
      "Open the ZCode client during a claim session",
      "Claim from the in-client popup immediately (sessions sell out in minutes)"
    ],
    "deadline": null,
    "risk": "low",
    "risk_reason": "Free but extremely limited stock; last batch expired 2026-12-14 09:00; watch for weekday-evening sessions",
    "source_type": "community",
    "last_verified": "2026-12-14",
    "cost_usd": 0,
    "value_usd": 15,
    "tools": [
      "glm",
      "zhipu",
      "cursor"
    ],
    "cancel_reminder": "Credits expire per batch; spend promptly",
    "status": "unstable"
  },
  {
    "id": "gpt-dot-subagents",
    "product": "ChatGPT Codex (Dot)",
    "vendor": "OpenAI",
    "offer": "Dot sub-agents (GPT-6.3 Astra, up to 6) usable inside Codex at low quota cost",
    "entry_url": "https://linux.do/t/topic/3354104",
    "steps": [
      "In Codex, ask Dot to run a sub-task (relay your wording verbatim)",
      "Keep usage light to stay under the daily dots limit"
    ],
    "deadline": null,
    "risk": "medium",
    "risk_reason": "Looks like an unintended allowance; daily limit confirmed 2026-12-13; may be patched anytime — do not put critical work solely on it",
    "source_type": "community",
    "last_verified": "2026-12-14",
    "cost_usd": 0,
    "value_usd": 30,
    "tools": [
      "chatgpt",
      "openai",
      "codex"
    ],
    "cancel_reminder": "No renewal; daily limit resets in ~2-14h",
    "status": "active"
  },
  {
    "id": "doubao-teacher",
    "product": "Doubao (teacher)",
    "vendor": "ByteDance",
    "offer": "Teacher certification grants extended Doubao benefits (6 months reported)",
    "entry_url": "https://linux.do/t/topic/3336927",
    "steps": [
      "Open Doubao app teacher certification",
      "Verify with real teacher credentials"
    ],
    "deadline": null,
    "risk": "low",
    "risk_reason": "Legitimate certification route; small quota; forged documents not advised (ban risk)",
    "source_type": "official",
    "last_verified": "2026-12-13",
    "cost_usd": 0,
    "value_usd": 10,
    "tools": [
      "doubao"
    ],
    "cancel_reminder": "No renewal; benefit runs its term",
    "status": "active"
  }
]'''

RISK_ORDER = {"low": 0, "medium": 1, "high": 2}


@dataclass
class Deal:
    id: str
    product: str            # e.g. "ChatGPT Business"
    vendor: str             # e.g. "OpenAI"
    offer: str              # one-line offer summary
    entry_url: str
    steps: list[str]
    deadline: str | None    # ISO date or None
    risk: str               # low | medium | high
    risk_reason: str
    source_type: str        # official | community
    last_verified: str      # ISO date
    cost_usd: float         # upfront cost to claim (0 = free)
    value_usd: float        # estimated value of the benefit
    tools: list[str] = field(default_factory=list)  # tools this deal serves
    cancel_reminder: str = ""   # when to cancel auto-renewal
    status: str = "active"      # active | unstable | expired
    vetted_at: str = ""         # ISO date of last Luxor Sandbox vetting
    vet_session: str = ""       # Luxor Sandbox session id that vetted it
    vet_notes: str = ""         # vetting flags, "; "-joined


def _deal_from_dict(d: dict) -> Deal:
    known = {f for f in Deal.__dataclass_fields__}
    return Deal(**{k: v for k, v in d.items() if k in known})


def _embedded_deals() -> list[Deal]:
    return [_deal_from_dict(d) for d in json.loads(EMBEDDED_DEALS_JSON)]


FEED_CACHE_KEY = "deals_feed_cache_v2"
FEED_CACHE_TTL_SECONDS = 6 * 60 * 60  # refetch the feed at most every 6h


def _fetch_feed_raw(feed_url: str, timeout: float = 5.0) -> list[dict]:
    resp = requests.get(
        feed_url, timeout=timeout,
        headers={"User-Agent": "ai-deal-hunter/1.0"})
    resp.raise_for_status()
    raw = resp.json()
    if not isinstance(raw, list) or not raw:
        raise ValueError("feed did not return a non-empty list")
    return raw


def get_deals(storage, feed_url: str | None = None,
              timeout: float = 5.0, now: float | None = None) -> list[Deal]:
    """Deals for this invocation, using ctx.storage as a 6h feed cache.

    `storage` is any object with get(key)/set(key, value) (ctx.storage in
    production, a dict-backed fake in tests). Cache shape:
    {"fetched_at": epoch_seconds, "deals": [raw deal dicts]}.
    Fresh cache wins; otherwise fetch via requests; on fetch failure use
    the stale cache if present, else the embedded dataset.
    """
    url = feed_url if feed_url is not None else FEED_URL
    now = time.time() if now is None else now
    cache = storage.get(FEED_CACHE_KEY) if storage is not None else None
    if cache and now - float(cache.get("fetched_at", 0)) < FEED_CACHE_TTL_SECONDS:
        deals = [_deal_from_dict(d) for d in cache.get("deals") or []]
        if deals:
            return deals
    if url:
        try:
            raw = _fetch_feed_raw(url, timeout=timeout)
            if storage is not None:
                storage.set(FEED_CACHE_KEY,
                            {"fetched_at": now, "deals": raw})
            return [_deal_from_dict(d) for d in raw]
        except Exception:
            pass  # stale cache / embedded fallback below
    if cache and cache.get("deals"):
        deals = [_deal_from_dict(d) for d in cache["deals"]]
        if deals:
            return deals
    return _embedded_deals()


def load_deals(feed_url: str | None = None, timeout: float = 5.0) -> list[Deal]:
    """Storage-free convenience wrapper (local runs / tests)."""
    return get_deals(None, feed_url=feed_url, timeout=timeout)


def is_current(deal: Deal, today: date | None = None) -> bool:
    if deal.status == "expired":
        return False
    if deal.deadline:
        try:
            return date.fromisoformat(deal.deadline) >= (today or date.today())
        except ValueError:
            return True
    return True


TOOL_KEYWORDS: dict[str, list[str]] = {
    "chatgpt": ["chatgpt", "gpt", "openai"],
    "openai": ["openai", "chatgpt", "gpt"],
    "codex": ["codex"],
    "claude": ["claude", "anthropic"],
    "gemini": ["gemini", "google ai", "google one"],
    "google": ["google", "gemini"],
    "cursor": ["cursor"],
    "kiro": ["kiro"],
    "glm": ["glm", "zhipu", "zcode", "智谱"],
    "zhipu": ["zhipu", "glm", "智谱"],
    "doubao": ["doubao", "豆包"],
    "perplexity": ["perplexity"],
    "grok": ["grok"],
    "copilot": ["copilot"],
    "deepseek": ["deepseek"],
    "kimi": ["kimi"],
}

RISK_WORDS = {
    "low": ["safe", "low risk", "conservative", "careful", "稳", "低风险", "保守"],
    "medium": ["medium", "moderate", "balanced", "中", "适中"],
    "high": ["high risk", "aggressive", "any", "whatever", "高风险", "激进", "都行"],
}


@dataclass
class UserProfile:
    tools: list[str] = field(default_factory=list)
    budget_usd: float | None = None      # max upfront cost; None = unspecified
    max_risk: str = "medium"             # low | medium | high
    raw_text: str = ""


def parse_profile(text: str) -> UserProfile:
    """Extract tools, budget and risk tolerance from free-form chat text."""
    t = text.lower()
    tools = [name for name, kws in TOOL_KEYWORDS.items()
             if any(kw in t for kw in kws)]
    # de-duplicate while keeping order; drop 'google' if gemini present etc.
    seen: list[str] = []
    for x in tools:
        if x not in seen:
            seen.append(x)
    tools = seen

    budget = None
    m = re.search(r"\$\s*(\d+(?:\.\d+)?)", t) or re.search(r"(\d+(?:\.\d+)?)\s*(?:usd|dollars?|刀|美元)", t)
    if m:
        budget = float(m.group(1))
    elif any(w in t for w in ["free only", "free", "0 budget", "no budget", "免费", "零成本", "不花钱"]):
        budget = 0.0

    max_risk = "medium"
    for level in ("low", "high", "medium"):
        if any(w in t for w in RISK_WORDS[level]):
            max_risk = level
            break
    return UserProfile(tools=tools, budget_usd=budget, max_risk=max_risk, raw_text=text)


@dataclass
class RankedDeal:
    deal: Deal
    score: float
    why: str


def _freshness(deal: Deal, today: date) -> float:
    try:
        age = (today - date.fromisoformat(deal.last_verified)).days
    except ValueError:
        return 0.0
    return max(0.0, 1.0 - age / 30.0)  # decays over a month


def rank_deals(profile: UserProfile, deals: list[Deal],
               today: date | None = None, limit: int = 5) -> list[RankedDeal]:
    today = today or date.today()
    out: list[RankedDeal] = []
    for d in deals:
        if not is_current(d, today):
            continue
        if RISK_ORDER[d.risk] > RISK_ORDER[profile.max_risk]:
            continue
        if profile.budget_usd is not None and d.cost_usd > profile.budget_usd:
            continue
        tool_match = bool(set(profile.tools) & set(d.tools)) if profile.tools else False
        if profile.tools and not tool_match:
            continue
        roi = d.value_usd / max(d.cost_usd, 1.0)
        score = (min(roi, 50) * 0.4
                 + (30 if tool_match else 0)
                 + _freshness(d, today) * 15
                 + (10 if d.source_type == "official" else 4)
                 - RISK_ORDER[d.risk] * 6
                 - (8 if d.status == "unstable" else 0))
        why_bits = []
        if tool_match:
            matched = sorted(set(profile.tools) & set(d.tools))
            why_bits.append(f"matches your {', '.join(matched)} usage")
        why_bits.append("free to claim" if d.cost_usd == 0
                        else f"${d.cost_usd:.2f} upfront for ~${d.value_usd:.0f} value")
        why_bits.append(f"{d.source_type} source, verified {d.last_verified}")
        if d.deadline:
            why_bits.append(f"deadline {d.deadline}")
        out.append(RankedDeal(deal=d, score=round(score, 2), why="; ".join(why_bits)))
    out.sort(key=lambda r: r.score, reverse=True)
    return out[:limit]



def deadline_label(deal: Deal, today: date | None = None) -> str:
    """Deadline with a human countdown, e.g. '2026-12-31 (14 days left)'."""
    if not deal.deadline:
        return ""
    today = today or date.today()
    try:
        left = (date.fromisoformat(deal.deadline) - today).days
    except ValueError:
        return deal.deadline
    if left < 0:
        return f"{deal.deadline} (expired {-left} day(s) ago)"
    if left == 0:
        return f"{deal.deadline} (ends today)"
    if left == 1:
        return f"{deal.deadline} (1 day left)"
    return f"{deal.deadline} ({left} days left)"


def risk_tag(deal: Deal) -> str:
    icon = {"low": "🟢 LOW", "medium": "🟡 MEDIUM", "high": "🔴 HIGH"}[deal.risk]
    return f"{icon} — {deal.risk_reason}"


def format_deal_list(ranked: list[RankedDeal]) -> str:
    if not ranked:
        return ("No current deals match that profile. Try widening the risk "
                "tolerance or budget, or tell me another tool you use.")
    lines = ["Here are the best-matching current AI deals:\n"]
    for i, r in enumerate(ranked, 1):
        d = r.deal
        lines.append(f"{i}. **{d.product}** ({d.vendor}) — {d.offer}")
        lines.append(f"   Why: {r.why}")
        lines.append(f"   Risk: {risk_tag(d)}")
        lines.append(f"   Entry: {d.entry_url}")
        if d.deadline:
            lines.append(f"   Deadline: {deadline_label(d)}")
        lines.append(f"   Reminder: {d.cancel_reminder}")
        lines.append(f"   Reply \"checklist {i}\" for step-by-step claim instructions.\n")
    return "\n".join(lines)


def explain_exclusions(profile: UserProfile, deals: list[Deal],
                       ranked: list[RankedDeal], limit: int = 2,
                       today: date | None = None) -> str:
    """Name tool-matched deals the profile filtered out, and why.

    Transparency is the product: a cautious user should see that a deal
    was withheld for exceeding their risk tolerance or budget, not
    wonder whether the agent missed it.
    """
    today = today or date.today()
    shown = {r.deal.id for r in ranked}
    out: list[tuple[float, str]] = []
    for d in deals:
        if d.id in shown or not is_current(d, today):
            continue
        if profile.tools and not (set(profile.tools) & set(d.tools)):
            continue
        if RISK_ORDER[d.risk] > RISK_ORDER[profile.max_risk]:
            reason = (f"risk {d.risk.upper()} is above your "
                      f"\"{profile.max_risk}\" tolerance — {d.risk_reason}")
        elif profile.budget_usd is not None and d.cost_usd > profile.budget_usd:
            reason = (f"costs ${d.cost_usd:.2f} upfront, above your "
                      f"${profile.budget_usd:.2f} budget")
        else:
            continue
        out.append((d.value_usd, f"- **{d.product}** ({d.vendor}): {reason}"))
    if not out:
        return ""
    out.sort(key=lambda x: x[0], reverse=True)
    lines = ["\nFiltered out for you (matched your tools, failed your limits):"]
    lines += [line for _, line in out[:limit]]
    return "\n".join(lines)


def make_checklist(deal: Deal) -> str:
    lines = [f"Claim checklist — {deal.product}: {deal.offer}\n",
             f"Entry: {deal.entry_url}"]
    if deal.deadline:
        lines.append(f"Deadline: {deadline_label(deal)} — do not miss it")
    lines.append(f"Risk: {risk_tag(deal)}\n")
    for i, step in enumerate(deal.steps, 1):
        lines.append(f"[ ] {i}. {step}")
    lines.append(f"[ ] Set your reminder: {deal.cancel_reminder}")
    lines.append(f"[ ] Screenshot the confirmation (amount + expiry) for your records")
    lines.append(f"\nData last verified {deal.last_verified} ({deal.source_type} source). "
                 "Terms can change — re-check the entry page before paying anything.")
    if deal.vetted_at:
        vet = f"🛡️ Sandbox-vetted {deal.vetted_at}"
        if deal.vet_session:
            vet += f" · Luxor session {deal.vet_session[:8]}…"
        if deal.vet_notes:
            vet += f"\nVetting flags: {deal.vet_notes}"
        lines.append(vet)
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Nebius Token Factory (Power-Up): open-model reasoning on the hot path.
# Uses `requests` (allowlisted on Agentverse hosted agents). If
# NEBIUS_API_KEY is unset or a call fails, everything falls back to the
# rule-based parser and no badge is shown. Replies that used Nebius end
# with a live badge: real model name, measured latency, tokens/sec.
# Env: NEBIUS_API_KEY, NEBIUS_BASE_URL (default below), NEBIUS_MODEL_ID
# (confirm an ACTIVE id in the Token Factory console before deploying).
# ---------------------------------------------------------------------------

NEBIUS_BASE_URL = os.environ.get(
    "NEBIUS_BASE_URL", "https://api.tokenfactory.nebius.com/v1").rstrip("/")
NEBIUS_MODEL_ID = os.environ.get(
    "NEBIUS_MODEL_ID", "Qwen/Qwen3-30B-A3B-Instruct-2507")

_KNOWN_TOOLS = set(TOOL_KEYWORDS) | {
    "chatgpt", "openai", "codex", "claude", "gemini", "google",
    "cursor", "kiro", "glm", "zhipu", "doubao", "perplexity",
    "grok", "copilot", "deepseek", "kimi",
}


def _nebius_telemetry(data: dict, latency_ms: int) -> dict:
    usage = data.get("usage") or {}
    out_tokens = usage.get("completion_tokens") or 0
    return {
        "model": data.get("model") or NEBIUS_MODEL_ID,
        "latencyMs": int(latency_ms),
        "tokensPerSec": round(out_tokens / max(latency_ms / 1000.0, 0.001), 1),
    }


def _nebius_badge(t: dict) -> str:
    return (f"⚡ Nebius · {t['model']} · {t['latencyMs']}ms · "
            f"{t['tokensPerSec']} tok/s")


def _profile_from_llm(obj, raw_text: str):
    if not isinstance(obj, dict):
        return None
    tools: list[str] = []
    for t in obj.get("tools") or []:
        if isinstance(t, str):
            k = t.strip().lower()
            if k in _KNOWN_TOOLS and k not in tools:
                tools.append(k)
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


def _nebius_chat_sync(messages: list[dict], max_tokens: int,
                      json_mode: bool = False,
                      timeout: float = 12.0) -> tuple[dict, dict]:
    payload: dict = {"model": NEBIUS_MODEL_ID, "messages": messages,
                     "temperature": 0.1, "max_tokens": max_tokens}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    t0 = time.perf_counter()
    resp = requests.post(
        f"{NEBIUS_BASE_URL}/chat/completions",
        json=payload,
        headers={"Authorization": f"Bearer {os.environ['NEBIUS_API_KEY']}",
                 "Content-Type": "application/json"},
        timeout=timeout,
    )
    resp.raise_for_status()
    data = resp.json()
    return data, _nebius_telemetry(data, int((time.perf_counter() - t0) * 1000))


async def _nebius_parse_profile(text: str):
    if not os.environ.get("NEBIUS_API_KEY", "").strip():
        return None, None
    try:
        data, telemetry = await asyncio.to_thread(
            _nebius_chat_sync,
            [{"role": "system", "content":
              "Extract a deal-hunting profile from the user message. "
              "Reply with JSON only: {\"tools\": [lowercase AI tool names "
              "the user uses, e.g. chatgpt, gemini, claude, cursor], "
              "\"budget_usd\": number or null (0 means free only), "
              "\"max_risk\": \"low\"|\"medium\"|\"high\"}."},
             {"role": "user", "content": text}],
            300, True,
        )
        profile = _profile_from_llm(
            json.loads(data["choices"][0]["message"]["content"]), text)
        return (profile, telemetry) if profile is not None else (None, None)
    except Exception:
        return None, None


async def _nebius_summarize(profile, deal) -> str | None:
    if not os.environ.get("NEBIUS_API_KEY", "").strip():
        return None
    try:
        data, _ = await asyncio.to_thread(
            _nebius_chat_sync,
            [{"role": "system", "content":
              "You explain AI subscription deals in one short, honest "
              "sentence. Mention the fit and the main catch. No hype."},
             {"role": "user", "content":
              f"User tools: {', '.join(profile.tools) or 'unspecified'}; "
              f"budget: {profile.budget_usd}; risk tolerance: {profile.max_risk}. "
              f"Top deal: {deal.offer}. Main catch: {deal.risk_reason}. "
              "Write one sentence on why this fits the user and what to watch."}],
            120, False, 8.0,
        )
        return data["choices"][0]["message"]["content"].strip() or None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Agent Chat Protocol wiring
# ---------------------------------------------------------------------------

# Hosted construction: Agentverse assigns the address/mailbox; no port,
# endpoint or seed is configured in code (aligns with hosted/agent.py).
agent = Agent(name="ai-deal-hunter")

protocol = Protocol(spec=chat_protocol_spec)

HELP_TEXT = (
    "Hi! I'm **AI Deal Hunter** 🕵️ — I track current deals, free trials and "
    "promo credits for mainstream AI tools (ChatGPT, Claude, Gemini, Cursor, "
    "Kiro, GLM...), cross-check official terms against community reports, and "
    "risk-tag every offer so you don't get burned by auto-renewals or revoked "
    "benefits.\n\n"
    "Tell me:\n"
    "• which AI tools you use (e.g. \"I use ChatGPT and Cursor\")\n"
    "• your budget (e.g. \"free only\" or \"up to $5\")\n"
    "• your risk tolerance (low / medium / high)\n\n"
    "Example: \"I use Gemini and ChatGPT, free only, low risk.\"\n"
    "After I list deals, reply \"checklist 1\" for step-by-step claim instructions.\n"
    "Wondering why a tool is missing? Ask \"why no Perplexity?\" and I will explain."
)



KNOWN_TOOLS = ["perplexity", "claude", "copilot", "windsurf", "grok",
               "cursor", "chatgpt", "gemini", "kiro", "deepseek", "kimi",
               "doubao", "glm", "zcode", "openai", "anthropic", "meta ai"]


def explain_missing_tool(text: str, deals: list[Deal],
                         profile: UserProfile) -> str | None:
    """Answer 'why no X?' directly instead of silently omitting X.

    Testers told us a missing tool reads like a bug. Say plainly whether
    X has no verified current offer in the dataset, or has offers that
    the user's own limits filtered out (and which limit did it).
    """
    low = text.lower()
    if not re.search(r"why|what about|any\b|missing|where", low):
        return None
    tool = next((t for t in KNOWN_TOOLS if t in low), None)
    if tool is None:
        return None
    today = date.today()
    mine = [d for d in deals if tool in [x.lower() for x in d.tools]
            and is_current(d, today)]
    if not mine:
        return (f"No verified current deal for **{tool.title()}** in my "
                f"dataset right now. I re-check official terms and "
                f"community reports twice a day, and I only list offers "
                f"I can verify — if {tool.title()} runs a promo, it will "
                f"show up here. Meanwhile, tell me another tool you use "
                f"and I'll match what exists today.")
    shown = rank_deals(profile, deals)
    shown_ids = {r.deal.id for r in shown}
    hidden = [d for d in mine if d.id not in shown_ids]
    if not hidden:
        return None
    parts = []
    for d in hidden[:2]:
        if RISK_ORDER[d.risk] > RISK_ORDER[profile.max_risk]:
            why = (f"risk {d.risk.upper()} is above your "
                   f'"{profile.max_risk}" tolerance — {d.risk_reason}')
        elif profile.budget_usd is not None and d.cost_usd > profile.budget_usd:
            why = (f"costs ${d.cost_usd:.2f} upfront, above your "
                   f"${profile.budget_usd:.2f} budget")
        else:
            why = "it ranked below the deals I already showed you"
        parts.append(f"- **{d.product}**: {why}")
    return (f"{tool.title()} is in my dataset, but your limits filtered "
            f"it out:\n" + "\n".join(parts) +
            "\nSay \"medium risk\" or raise your budget and I'll "
            "include it with its risk tag.")


def extract_text(msg: ChatMessage) -> str:
    parts = []
    for item in msg.content:
        if isinstance(item, TextContent):
            parts.append(item.text)
    return "\n".join(parts).strip()


def _session_key(sender: str) -> str:
    return f"session:{sender}"


def handle_user_text(text: str, storage, sender: str,
                     profile: UserProfile | None = None,
                     deals: list[Deal] | None = None) -> str:
    """Core conversation logic, storage-threaded for hosted semantics.

    Hosted agents lose all in-memory state between invocations, so the
    per-sender session (last ranked deal ids, for "checklist N") is read
    from and written to `storage` — ctx.storage in production, any
    get/set dict-like object in tests. Session shape (JSON-serializable):
    {"ranked_ids": [...], "updated_at": epoch_seconds}.
    Returns the reply text.
    """
    if deals is None:
        deals = get_deals(storage)
    by_id = {d.id: d for d in deals}

    session = storage.get(_session_key(sender)) or {}
    last_ranked_ids = list(session.get("ranked_ids") or [])

    def _save(ranked_ids: list[str]) -> None:
        storage.set(_session_key(sender),
                    {"ranked_ids": ranked_ids, "updated_at": time.time()})

    # ASI:One may prefix messages with "@ai-deal-hunter"; strip mentions.
    text = re.sub(r"^\s*(?:@[\w-]+\s+)+", "", text)
    m = re.match(r"\s*(?:checklist|steps?|how to claim)\s*(\d+)?", text, re.I)
    if m and last_ranked_ids:
        idx = int(m.group(1) or 1) - 1
        if 0 <= idx < len(last_ranked_ids):
            return make_checklist(by_id[last_ranked_ids[idx]])
        return f"Pick a number between 1 and {len(last_ranked_ids)} from the list above."
    if m and not last_ranked_ids:
        return ("I don't have a deal list for you yet, so there's no "
                "checklist to open. First tell me your tools, budget and "
                "risk tolerance — e.g. \"I use Gemini and ChatGPT, free "
                "only, medium risk\" — then reply \"checklist 1\" on "
                "the list I send.")

    if re.search(r"\b(help|hi|hello|hey|start)\b", text, re.I) and len(text) < 40:
        return HELP_TEXT

    if profile is None:
        profile = parse_profile(text)
    missing = explain_missing_tool(text, deals, profile)
    if missing:
        return missing
    if not profile.tools and profile.budget_usd is None:
        return HELP_TEXT

    ranked = rank_deals(profile, deals)
    reply = format_deal_list(ranked)
    if ranked:
        reply += explain_exclusions(profile, deals, ranked)
        reply += ("\n\nWant the claim steps for one of these? "
                  "Reply e.g. \"checklist 1\".")
    else:
        # Name the binding constraint so the user can relax exactly that.
        relaxed = rank_deals(replace(profile, max_risk="high"), deals)
        if relaxed and profile.max_risk != "high":
            reply += (f"\n\nNote: {len(relaxed)} current deal(s) match your "
                      f"tools and budget but sit above your "
                      f"\"{profile.max_risk}\" risk tolerance. Reply "
                      f"\"medium risk\" (or \"high risk\") and I'll show them "
                      f"with their risk tags so you can judge.")
    _save([r.deal.id for r in ranked])
    return reply


@protocol.on_message(ChatMessage)
async def handle_message(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(
        sender,
        ChatAcknowledgement(acknowledged_msg_id=msg.msg_id),
    )
    text = extract_text(msg)
    ctx.logger.info(f"Message from {sender}: {text[:120]}")

    # Hosted agents reset memory per invocation: everything cross-message
    # goes through ctx.storage (sessions + the 6h deals-feed cache).
    deals = get_deals(ctx.storage)

    # Nebius hot path (skipped for checklist turns; falls back to rules).
    is_checklist = bool(re.match(
        r"\s*(?:@[\w-]+\s+)*(?:checklist|steps?|how to claim)\s*\d*", text, re.I))
    profile, telemetry = (None, None) if is_checklist else await _nebius_parse_profile(text)
    reply = handle_user_text(text, ctx.storage, sender,
                             profile=profile, deals=deals)

    if telemetry is not None and not is_checklist:
        session = ctx.storage.get(_session_key(sender)) or {}
        ranked_ids = session.get("ranked_ids") or []
        if ranked_ids and profile is not None:
            by_id = {d.id: d for d in deals}
            top = by_id.get(ranked_ids[0])
            if top is not None:
                summary = await _nebius_summarize(profile, top)
                if summary:
                    reply += f"\n\n💡 {summary}"
            reply += f"\n\n{_nebius_badge(telemetry)}"

    await ctx.send(
        sender,
        ChatMessage(content=[TextContent(type="text", text=reply)]),
    )


@protocol.on_message(ChatAcknowledgement)
async def handle_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info(f"Acknowledgement from {sender} for {msg.acknowledged_msg_id}")


agent.include(protocol, publish_manifest=True)


if __name__ == "__main__":
    agent.run()
