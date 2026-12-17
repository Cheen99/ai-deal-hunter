"""Deal data layer for AI Deal Hunter.

Seed dataset curated from a twice-daily deals monitor (Linux Do + V2EX,
last verified 2026-12-16). A live-refresh stub can pull a JSON feed from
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
        offer="Plugin-marketplace credits: new official round (2026-12-17) — per-plugin grants such as Oracle $50x5, PayPal $50x3 (US), DocuSign $50x2 (US); check your workspace catalog for what you can claim",
        entry_url="https://linux.do/t/topic/3376429",
        steps=["Open your ChatGPT Business workspace plugin marketplace",
               "Check which participating plugins your workspace lists (many are US-only)",
               "Complete the plugin task to trigger the credit grant",
               "Spend credits before their expiry"],
        deadline=None, risk="medium",
        risk_reason="New official round announced 2026-12-17 but no successful claim reported yet; most grants are US-region only and farming credits drew ban warnings. Treat as unconfirmed until a claim lands",
        source_type="official", last_verified="2026-12-17",
        cost_usd=0, value_usd=220, tools=["chatgpt", "openai"],
        cancel_reminder="Credits expire ~30 days after grant; no renewal to cancel",
        status="unstable",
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
        risk_reason="Eligibility largely exhausted as of 2026-12-17: Free accounts almost never surface the $0 offer now, failed card attempts burn eligibility, and $0 trials reject mainland-China cards. Only try if your own account already shows $0 at checkout",
        source_type="community", last_verified="2026-12-17",
        cost_usd=0, value_usd=20, tools=["chatgpt", "openai"],
        cancel_reminder="Cancel auto-renew the same day you subscribe",
        status="unstable",
    ),
    Deal(
        id="gemini-ios-discount",
        product="Gemini AI Pro (iOS)", vendor="Google",
        offer="Targeted iOS pricing (not guaranteed — your account may show full price): $1.99/mo (US-leaning) or $4.99/mo for 3 months, then $19.99/mo",
        entry_url="https://linux.do/t/topic/3345369",
        steps=["Open Gemini app on iPhone and check the subscription page for a targeted price",
               "Subscribe only if the discounted price is shown",
               "Set a reminder to cancel before month 4"],
        deadline=None, risk="medium",
        risk_reason="The $99.9/year iOS price is gone (confirmed 2026-12-17; annual now $179-199); $1.99/$4.99 monthly tiers remain targeted and payment routes vary (Taiwan gift cards and Hong Kong Alipay with mainland cards worked; US Apple Pay with a mainland Visa failed). Google is actively reclaiming discounted subscriptions. Confirm the discounted price on your own account before buying any gift card; secondary Apple ID only; never prepay multiple months on a main Apple ID",
        source_type="community", last_verified="2026-12-17",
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
        risk_reason="Tiered eligibility (some accounts only see 16% off); Gemini Pro benefit-loss reports rose 2026-12-15 (3+ same-day cases) and Google is actively reclaiming discounted subscriptions (refunds reported 2026-12-16). Claim on a secondary Google account first",
        source_type="community", last_verified="2026-12-16",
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
        risk_reason="Successful activations reported; card requirement unstated — check terms at activation; benefits mainly web Gemini (Antigravity limited); US-IP success rate higher. No fresh confirmation since 2026-12-11",
        source_type="community", last_verified="2026-12-11",
        cost_usd=0, value_usd=30, tools=["gemini", "google"],
        cancel_reminder="Cancel renewal before the 1-month trial ends",
    ),
    Deal(
        id="google-student-offer",
        product="Google AI Pro (student)", vendor="Google",
        offer="Student offer: free/discounted AI Pro via SheerID student verification (verify by 2026-12-31)",
        entry_url="https://one.google.com/ai-student",
        steps=["Already student-verified earlier? Check your mailbox first: Google is emailing early student accounts a free extra year ($0/mo x12, 5 TB) — some must re-verify by 2026-12-18",
               "New verification: open the student offer page and start SheerID verification",
               "Upload a real student ID + current class schedule; manual review takes ~5 days (start before 2026-12-26 to be safe)",
               "If asked to re-verify, resubmit the same documents promptly",
               "Redeem before 2026-12-31 and keep the subscription uninterrupted; cancel renewal before the free year ends"],
        deadline="2026-12-31", risk="high",
        risk_reason="Real-document manual review still passes, and on 2026-12-17 Google emailed early student-verified accounts a free extra year (card binding required; refunded/removed student accounts did not receive it). Google is still reclaiming some discounted student subscriptions and re-verification is reported; deadline 2026-12-31. Use a secondary account",
        source_type="official", last_verified="2026-12-17",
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
        risk_reason="Official teacher plan; approvals are inconsistent (one next-day approval and two real-teacher rejections reported 2026-12-15). Real teacher identity required; forged documents risk a ban",
        source_type="official", last_verified="2026-12-15",
        cost_usd=0, value_usd=10, tools=["doubao"],
        cancel_reminder="No renewal; benefit runs its term",
    ),
    Deal(
        id="chatgpt-business-free-month",
        product="ChatGPT Business", vendor="OpenAI",
        offer="First month free for 5 seats with code team-1-month-free (list ~€106.55)",
        entry_url="https://linux.do/t/topic/3363095",
        steps=["Open ChatGPT Business signup and apply code team-1-month-free",
               "Bind a card only if month 1 shows €0",
               "Cancel auto-renewal immediately after claiming and note the expiry date"],
        deadline="2026-12-31", risk="medium",
        risk_reason="Official promo valid to 2026-12-31 and still confirmed 2026-12-16; card required and auto-renews to paid — cancel renewal immediately after claiming. Never use third-party card-binding intermediaries",
        source_type="official", last_verified="2026-12-16",
        cost_usd=0, value_usd=110, tools=["chatgpt", "openai"],
        cancel_reminder="Cancel auto-renewal the same day you claim; paid billing starts after month 1",
    ),
    Deal(
        id="google-fi-ultra",
        product="Google AI Ultra (via Fi)", vendor="Google",
        offer="Community-found route: switching Google Fi to Ultra reportedly granted 20X AI Ultra benefits at ~$0",
        entry_url="https://linux.do/t/topic/3367385",
        steps=["Not recommended: read the source reports first",
               "If attempted at all, use a throwaway account only — never a main account"],
        deadline=None, risk="high",
        risk_reason="Community-found route exploiting a suspected Fi billing linkage; by 2026-12-16 reports show 404 errors, eSIM activation failures, risk controls and account bans — the loophole appears patched within hours. Clawback, back-charges and bans are all possible. Do not touch with a main account",
        source_type="community", last_verified="2026-12-16",
        cost_usd=0, value_usd=250, tools=["gemini", "google"],
        cancel_reminder="No renewal; risk is account loss, not billing",
        status="unstable",
    ),
    Deal(
        id="student-ai-pro-invite",
        product="Google AI Pro (student invite)", vendor="Google",
        offer="Invitation-email case: 12 months of AI Pro free (4x Gemini quota, 5 TB), then $19.99/mo",
        entry_url="https://linux.do/t/topic/3368633",
        steps=["Check the mailbox of a Google account with prior student verification for an invitation email",
               "Bind a card only if the checkout shows 12 months at $0",
               "Note the billing start date (reported 2027-12-15) and cancel before it"],
        deadline=None, risk="medium",
        risk_reason="Single reported case (2026-12-16) on an account with prior Jio student verification; eligibility appears tied to existing student status and is account-targeted. Card required; billing auto-starts after the free year",
        source_type="community", last_verified="2026-12-16",
        cost_usd=0, value_usd=240, tools=["gemini", "google"],
        cancel_reminder="Cancel before the free year ends (billing reported from 2027-12-15)",
        status="unstable",
    ),
    Deal(
        id="deepseek-v41-flash-1214",
        product="DeepSeek V4.1 Flash 1214 (WorkBuddy)", vendor="DeepSeek",
        offer="Free-period access on WorkBuddy international: ~50M tokens/day through 2026-12-31",
        entry_url="https://linux.do/t/topic/3362560",
        steps=["Sign in to WorkBuddy international with GitHub or Google",
               "Select DeepSeek V4.1 Flash 1214 during the free period",
               "Expect rate limits and queues at peak times"],
        deadline="2026-12-31", risk="low",
        risk_reason="Official free period through 2026-12-31, still valid 2026-12-17 (~50M tokens/day international, ~100M Singapore; cached reads count toward the limit). Use the official client — reverse-proxy use drew bans",
        source_type="official", last_verified="2026-12-17",
        cost_usd=0, value_usd=15, tools=["deepseek", "cursor"],
        cancel_reminder="Free period ends 2026-12-31; no renewal to cancel",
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
