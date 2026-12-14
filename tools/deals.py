"""Deal data layer for AI Deal Hunter.

Seed dataset curated from a twice-daily deals monitor (Linux Do + V2EX,
last verified 2026-12-14). A live-refresh stub can pull a JSON feed from
DEALS_FEED_URL so data updates without code changes; any failure falls
back to the seed dataset.
"""
from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass, field
from datetime import date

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
    vetted_at: str = ""         # ISO date of last sandbox vetting run
    vet_session: str = ""       # Luxor Sandbox session id that vetted it
    vet_notes: str = ""         # vetting flags, "; "-joined


SEED_DEALS: list[Deal] = [
    Deal(
        id="chatgpt-business-plugin-credits",
        product="ChatGPT Business", vendor="OpenAI",
        offer="Plugin-marketplace credits: ~5,500 points ≈ $220 (cap ~$290), valid ~30 days; $0 Team seats eligible",
        entry_url="https://linux.do/t/topic/3348274",
        steps=["Open your ChatGPT Business/Team workspace plugin marketplace",
               "Install a participating plugin and register inside it",
               "Trigger the credit grant from a plugin conversation",
               "Spend credits before the ~30-day expiry"],
        deadline=None, risk="medium",
        risk_reason="Community-found official promo; seat states vary (some seats rate-limited or phone-verification gated); expiry ~30 days",
        source_type="community", last_verified="2026-12-13",
        cost_usd=0, value_usd=220, tools=["chatgpt", "openai"],
        cancel_reminder="Credits expire ~30 days after grant; no renewal to cancel",
    ),
    Deal(
        id="chatgpt-plus-free-month",
        product="ChatGPT Plus", vendor="OpenAI",
        offer="1 month of Plus free via promo link (account-targeted)",
        entry_url="https://chatgpt.com/?promo_campaign=plus-1-month-free",
        steps=["Open the promo link while logged in",
               "Check whether the checkout shows $0 for month 1",
               "Bind a card only if $0 is shown; cancel auto-renew immediately after"],
        deadline=None, risk="medium",
        risk_reason="Account-targeted: many accounts only see $20; virtual/regional cards often fail; evidence weakened 2026-12-14 (no new successes)",
        source_type="community", last_verified="2026-12-14",
        cost_usd=0, value_usd=20, tools=["chatgpt", "openai"],
        cancel_reminder="Cancel auto-renew the same day you subscribe",
        status="unstable",
    ),
    Deal(
        id="gemini-ios-discount",
        product="Gemini AI Pro (iOS)", vendor="Google",
        offer="Targeted iOS pricing: $1.99/mo (US-leaning) or $4.99/mo for 3 months, then $19.99/mo",
        entry_url="https://linux.do/t/topic/3345369",
        steps=["Open Gemini app on iPhone and check the subscription page for a targeted price",
               "Subscribe only if the discounted price is shown",
               "Set a reminder to cancel before month 4"],
        deadline=None, risk="medium",
        risk_reason="Tiered eligibility; risk-control cooldowns (>72h) reported; one case of Apple ID ban after prepaying 3 months — use a secondary Apple ID",
        source_type="community", last_verified="2026-12-14",
        cost_usd=1.99, value_usd=54, tools=["gemini", "google"],
        cancel_reminder="Cancel before the 4th monthly charge ($19.99)",
        status="unstable",
    ),
    Deal(
        id="google-one-199x3",
        product="Google AI Pro (Google One)", vendor="Google",
        offer="$1.99/mo x 3 months (list $19.99/mo) via Google One app plan switching",
        entry_url="https://linux.do/t/topic/3352340",
        steps=["Open Google One app and toggle monthly/annual billing to surface the coupon",
               "Subscribe only if $1.99/mo x3 is shown",
               "Cancel before month 4"],
        deadline=None, risk="medium",
        risk_reason="Tiered eligibility (some accounts only see 16% off); benefit-loss reports conflict; use a secondary account first",
        source_type="community", last_verified="2026-12-13",
        cost_usd=1.99, value_usd=54, tools=["gemini", "google"],
        cancel_reminder="Cancel before the 4th monthly charge ($19.99)",
    ),
    Deal(
        id="gemini-team-trial",
        product="Gemini Team Standard", vendor="Google",
        offer="Free 1-month Team trial; 1 main account can invite 5 members (~1 month each)",
        entry_url="https://enterprise.gemini.google.com/onboarding?is_free_trial_only=true",
        steps=["Open the onboarding link and complete SMS verification",
               "Activate the free trial and invite up to 5 members",
               "Cancel renewal before the trial ends"],
        deadline=None, risk="medium",
        risk_reason="Successful activations reported; card requirement unstated — check terms at activation; benefits mainly web Gemini (Antigravity limited); US-IP success rate higher",
        source_type="community", last_verified="2026-12-11",
        cost_usd=0, value_usd=30, tools=["gemini", "google"],
        cancel_reminder="Cancel renewal before the 1-month trial ends",
    ),
    Deal(
        id="google-student-offer",
        product="Google AI Pro (student)", vendor="Google",
        offer="Student offer: free/discounted AI Pro via SheerID student verification",
        entry_url="https://one.google.com/ai-student",
        steps=["Open the student offer page",
               "Verify with a real student ID + class schedule (manual review ~5 days)",
               "Redeem before the deadline and keep the subscription uninterrupted"],
        deadline="2026-12-31", risk="medium",
        risk_reason="Forged-document routes are dead and risky; real-document manual review still works but upload blocks and tightening reported 2026-12-14; granted tier varies (trial vs 1 year)",
        source_type="official", last_verified="2026-12-14",
        cost_usd=0, value_usd=240, tools=["gemini", "google"],
        cancel_reminder="Redeem by 2026-12-31; do not interrupt the subscription",
    ),
    Deal(
        id="kiro-december-10k",
        product="Kiro Pro", vendor="AWS/Kiro",
        offer="$0 first Pro upgrade (then $20/mo) + community-reported 10,000 bonus credits for December openings",
        entry_url="https://linux.do/t/topic/3354098",
        steps=["Open Kiro upgrade checkout; proceed only if it shows $0.00 due today with the -$19.73 first-upgrade discount",
               "Keep ~$20 available on the card for verification (charge-then-reverse reported)",
               "After success, downgrade back to Free immediately and screenshot credit balance"],
        deadline="2026-12-31", risk="medium",
        risk_reason="10k credits are a community report, not an official promise; arrivals inconsistent; some cards declined repeatedly — try once, stop on decline",
        source_type="community", last_verified="2026-12-14",
        cost_usd=0, value_usd=200, tools=["kiro", "cursor", "claude"],
        cancel_reminder="Downgrade to Free right after upgrading; billing starts 2027-01-01 otherwise",
    ),
    Deal(
        id="zcode-glm-credits",
        product="ZCode (GLM)", vendor="Zhipu",
        offer="100M GLM-5.4 tokens in limited claim sessions (client popup)",
        entry_url="https://linux.do/t/topic/3351120",
        steps=["Open the ZCode client during a claim session",
               "Claim from the in-client popup immediately (sessions sell out in minutes)"],
        deadline=None, risk="low",
        risk_reason="Free but extremely limited stock; last batch expired 2026-12-14 09:00; watch for weekday-evening sessions",
        source_type="community", last_verified="2026-12-14",
        cost_usd=0, value_usd=15, tools=["glm", "zhipu", "cursor"],
        cancel_reminder="Credits expire per batch; spend promptly",
        status="unstable",
    ),
    Deal(
        id="gpt-dot-subagents",
        product="ChatGPT Codex (Dot)", vendor="OpenAI",
        offer="Dot sub-agents (GPT-6.3 Astra, up to 6) usable inside Codex at low quota cost",
        entry_url="https://linux.do/t/topic/3354104",
        steps=["In Codex, ask Dot to run a sub-task (relay your wording verbatim)",
               "Keep usage light to stay under the daily dots limit"],
        deadline=None, risk="medium",
        risk_reason="Looks like an unintended allowance; daily limit confirmed 2026-12-13; may be patched anytime — do not put critical work solely on it",
        source_type="community", last_verified="2026-12-14",
        cost_usd=0, value_usd=30, tools=["chatgpt", "openai", "codex"],
        cancel_reminder="No renewal; daily limit resets in ~2-14h",
    ),
    Deal(
        id="doubao-teacher",
        product="Doubao (teacher)", vendor="ByteDance",
        offer="Teacher certification grants extended Doubao benefits (6 months reported)",
        entry_url="https://linux.do/t/topic/3336927",
        steps=["Open Doubao app teacher certification",
               "Verify with real teacher credentials"],
        deadline=None, risk="low",
        risk_reason="Legitimate certification route; small quota; forged documents not advised (ban risk)",
        source_type="official", last_verified="2026-12-13",
        cost_usd=0, value_usd=10, tools=["doubao"],
        cancel_reminder="No renewal; benefit runs its term",
    ),
]


def _deal_from_dict(d: dict) -> Deal:
    known = {f for f in Deal.__dataclass_fields__}
    return Deal(**{k: v for k, v in d.items() if k in known})


def load_deals(feed_url: str | None = None, timeout: float = 5.0) -> list[Deal]:
    """Return deals from the live feed if reachable, else the seed dataset.

    Feed format: JSON list of deal objects matching the Deal fields.
    """
    url = feed_url or os.environ.get("DEALS_FEED_URL", "")
    if url:
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            deals = [_deal_from_dict(d) for d in raw]
            if deals:
                return deals
        except Exception:
            pass  # fall back to seed data
    return list(SEED_DEALS)


def is_current(deal: Deal, today: date | None = None) -> bool:
    if deal.status == "expired":
        return False
    if deal.deadline:
        try:
            return date.fromisoformat(deal.deadline) >= (today or date.today())
        except ValueError:
            return True
    return True
