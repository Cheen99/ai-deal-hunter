"""Offline tests for AI Deal Hunter core logic. Run: python tests/test_core.py"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.deals import SEED_DEALS, is_current, load_deals
from tools.matcher import (explain_exclusions, format_deal_list, make_checklist,
                           parse_profile, rank_deals)
from agent import handle_user_text

TODAY = date(2026, 12, 14)
failures = []


def check(name, cond):
    print(("PASS" if cond else "FAIL"), "-", name)
    if not cond:
        failures.append(name)


# --- dataset sanity ---
check("seed dataset has >=8 deals", len(SEED_DEALS) >= 8)
check("every deal has entry_url + steps + risk_reason",
      all(d.entry_url and d.steps and d.risk_reason for d in SEED_DEALS))
check("risk values valid", all(d.risk in ("low", "medium", "high") for d in SEED_DEALS))
check("load_deals falls back to seed without feed", len(load_deals()) == len(SEED_DEALS))
check("load_deals survives bad feed URL", len(load_deals("http://127.0.0.1:9/nope.json", timeout=1)) == len(SEED_DEALS))

# --- profile parsing ---
p = parse_profile("I use ChatGPT and Cursor, free only, low risk please")
check("parses tools", "chatgpt" in p.tools and "cursor" in p.tools)
check("parses free-only budget", p.budget_usd == 0.0)
check("parses low risk", p.max_risk == "low")

p2 = parse_profile("Gemini user, budget $5, medium risk")
check("parses $ budget", p2.budget_usd == 5.0)
check("parses gemini", "gemini" in p2.tools)

# --- ranking ---
ranked = rank_deals(p, SEED_DEALS, today=TODAY)
ids = [r.deal.id for r in ranked]
check("free+low-risk chatgpt profile excludes medium-risk deals",
      all(r.deal.risk == "low" for r in ranked))
check("free profile excludes paid deals", all(r.deal.cost_usd == 0 for r in ranked))

ranked2 = rank_deals(p2, SEED_DEALS, today=TODAY)
check("gemini $5 profile returns deals", len(ranked2) >= 2)
check("gemini profile only returns gemini/google deals",
      all(set(r.deal.tools) & {"gemini", "google"} for r in ranked2))
check("ranking is score-sorted", all(ranked2[i].score >= ranked2[i + 1].score
                                     for i in range(len(ranked2) - 1)))
check("every ranked deal explains itself", all(r.why for r in ranked2))

# expired filtering
check("deadline in past is not current",
      not is_current(SEED_DEALS[5], today=date(2027, 1, 1)))

# --- formatting + checklist ---
text = format_deal_list(ranked2)
check("deal list shows risk tags", "MEDIUM" in text or "LOW" in text)
check("deal list shows entry links", "http" in text)
check("empty ranking handled", "No current deals" in format_deal_list([]))

cl = make_checklist(ranked2[0].deal)
check("checklist has steps and reminder", "[ ] 1." in cl and "reminder" in cl.lower())

# --- end-to-end handler ---
reply, ids = handle_user_text("I use Gemini and ChatGPT, free only, medium risk", [])
check("handler returns ranked deals", len(ids) >= 1 and "AI deals" in reply)
reply2, _ = handle_user_text("checklist 1", ids)
check("handler returns checklist for pick 1", "Claim checklist" in reply2)
reply3, _ = handle_user_text("hello", [])
check("handler returns help on greeting", "AI Deal Hunter" in reply3)
# --- exclusion transparency ---
p_low = parse_profile("I code with Cursor and Kiro. Budget $5 max, low risk only")
r_low = rank_deals(p_low, SEED_DEALS, today=TODAY)
excl = explain_exclusions(p_low, SEED_DEALS, r_low, today=TODAY)
check("low-risk profile names filtered-out Kiro deal", "Kiro" in excl and "Filtered out" in excl)
check("exclusions explain the binding limit", "above your" in excl)
reply5, _ = handle_user_text("I code with Cursor and Kiro. Budget $5 max, low risk only", [])
check("handler reply includes filtered-out section", "Filtered out for you" in reply5)

reply4, _ = handle_user_text("checklist 99", ids)
check("handler guards bad checklist index", "between 1 and" in reply4)

print()
if failures:
    print(f"{len(failures)} FAILURES:", failures)
    sys.exit(1)
print("ALL TESTS PASSED")
