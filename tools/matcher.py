"""Matching, ranking, risk-tagging and checklist generation.

Pure functions over the deal dataset — this is the agent's real tool
execution: it filters by the user's tools/budget/risk tolerance, ranks
by value-for-money and freshness, and explains every pick.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from tools.deals import Deal, RISK_ORDER, is_current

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
