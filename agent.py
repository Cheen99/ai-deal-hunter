"""AI Deal Hunter — a Fetch.ai uAgents agent speaking the Agent Chat
Protocol (ACP 0.3.0), discoverable in ASI:One.

What it does (real tool execution, not a chat wrapper):
  1. Parses the user's tools / budget / risk tolerance from chat text.
  2. Searches a curated, twice-daily-verified dataset of mainstream-AI
     deals (free trials, promo credits, targeted discounts), optionally
     refreshed live from DEALS_FEED_URL.
  3. Filters out expired / over-budget / over-risk deals, ranks the rest
     by value, freshness and source reliability, and explains each pick.
  4. Risk-tags every deal (LOW/MEDIUM/HIGH + reason) cross-checking
     official terms vs community reports.
  5. Generates a step-by-step claim checklist (entry link, steps,
     deadline, cancel-renewal reminder) for a chosen deal.

Run locally:  python agent.py
Register:     see README.md (Agentverse mailbox + ASI:One testing).
"""
from __future__ import annotations

import os
import re

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

from tools.deals import load_deals
from tools.matcher import (
    UserProfile,
    explain_exclusions,
    format_deal_list,
    make_checklist,
    parse_profile,
    rank_deals,
)
from tools.nebius import badge_line, parse_profile_llm, summarize_top_pick

AGENT_NAME = os.environ.get("AGENT_NAME", "ai-deal-hunter")
AGENT_SEED = os.environ.get("AGENT_SEED", "ai-deal-hunter-dev-seed-change-me")
AGENT_PORT = int(os.environ.get("AGENT_PORT", "8001"))
USE_MAILBOX = os.environ.get("USE_MAILBOX", "true").lower() == "true"

agent = Agent(
    name=AGENT_NAME,
    seed=AGENT_SEED,
    port=AGENT_PORT,
    mailbox=USE_MAILBOX,
    publish_agent_details=True,
)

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
    "After I list deals, reply \"checklist 1\" for step-by-step claim instructions."
)


def extract_text(msg: ChatMessage) -> str:
    parts = []
    for item in msg.content:
        if isinstance(item, TextContent):
            parts.append(item.text)
    return "\n".join(parts).strip()


def handle_user_text(text: str, last_ranked_ids: list[str],
                     profile: UserProfile | None = None) -> tuple[str, list[str]]:
    """Core conversation logic (pure; unit-testable without the network).

    Returns (reply_text, new_last_ranked_ids). When `profile` is given
    (e.g. parsed by Nebius on the hot path) it replaces rule parsing.
    """
    deals = load_deals()
    by_id = {d.id: d for d in deals}

    m = re.match(r"\s*(?:checklist|steps?|how to claim)\s*(\d+)?", text, re.I)
    if m and last_ranked_ids:
        idx = int(m.group(1) or 1) - 1
        if 0 <= idx < len(last_ranked_ids):
            return make_checklist(by_id[last_ranked_ids[idx]]), last_ranked_ids
        return (f"Pick a number between 1 and {len(last_ranked_ids)} from the list above.",
                last_ranked_ids)

    if re.search(r"\b(help|hi|hello|hey|start)\b", text, re.I) and len(text) < 40:
        return HELP_TEXT, last_ranked_ids

    if profile is None:
        profile = parse_profile(text)
    if not profile.tools and profile.budget_usd is None:
        return HELP_TEXT, last_ranked_ids

    ranked = rank_deals(profile, deals)
    reply = format_deal_list(ranked)
    if ranked:
        reply += explain_exclusions(profile, deals, ranked)
    if ranked:
        reply += ("\n\nWant the claim steps for one of these? "
                  "Reply e.g. \"checklist 1\".")
    else:
        # Name the binding constraint so the user can relax exactly that.
        from dataclasses import replace
        relaxed = rank_deals(replace(profile, max_risk="high"), deals)
        if relaxed and profile.max_risk != "high":
            reply += (f"\n\nNote: {len(relaxed)} current deal(s) match your "
                      f"tools and budget but sit above your "
                      f"\"{profile.max_risk}\" risk tolerance. Reply "
                      f"\"medium risk\" (or \"high risk\") and I'll show them "
                      f"with their risk tags so you can judge.")
    return reply, [r.deal.id for r in ranked]


@protocol.on_message(ChatMessage)
async def handle_message(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(
        sender,
        ChatAcknowledgement(acknowledged_msg_id=msg.msg_id),
    )
    text = extract_text(msg)
    ctx.logger.info(f"Message from {sender}: {text[:120]}")

    state_key = f"last_ranked:{sender}"
    last_ids = ctx.storage.get(state_key) or []

    # Nebius hot path: parse the profile with an open model on Token
    # Factory; any failure falls back to rule parsing (no badge shown).
    # Checklist/help turns skip the model entirely.
    is_checklist = bool(re.match(
        r"\s*(?:checklist|steps?|how to claim)\s*\d*", text, re.I))
    profile, telemetry = (None, None) if is_checklist else await parse_profile_llm(text)
    reply, new_ids = handle_user_text(text, list(last_ids), profile=profile)

    if telemetry is not None and new_ids and not is_checklist:
        deals_by_id = {d.id: d for d in load_deals()}
        top = deals_by_id.get(new_ids[0])
        if top is not None and profile is not None:
            summary, _ = await summarize_top_pick(
                profile, top.offer, top.risk_reason)
            if summary:
                reply += f"\n\n💡 {summary}"
        reply += f"\n\n{badge_line(telemetry)}"

    ctx.storage.set(state_key, new_ids)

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
