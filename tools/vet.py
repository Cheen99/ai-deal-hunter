"""Deal vetting logic — runs locally and inside a Luxor Sandbox.

Standalone (stdlib only, dict-based) so the exact same code can be
uploaded into a Luxor Sandbox VM and executed there as the agent's
deep-vet tool. Vetting cross-checks each deal record for:
  - deadline proximity (expires within 7 days / already passed)
  - staleness (last_verified older than 7 days)
  - instability flags carried by the record itself
  - source reliability (official vs community)

Output: per-deal vetting dicts the agent can surface to users
("sandbox-vetted <date>") and that feed export merges into deals.json.
"""
from __future__ import annotations

import json
import sys
from datetime import date


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def vet_deal(deal: dict, today: date) -> dict:
    flags: list[str] = []
    deadline = _parse_date(deal.get("deadline"))
    days_to_deadline = None
    if deadline is not None:
        days_to_deadline = (deadline - today).days
        if days_to_deadline < 0:
            flags.append("deadline passed")
        elif days_to_deadline <= 7:
            flags.append(f"deadline in {days_to_deadline}d — claim soon")
    verified = _parse_date(deal.get("last_verified"))
    stale_days = None
    if verified is not None:
        stale_days = (today - verified).days
        if stale_days > 7:
            flags.append(f"not re-verified for {stale_days}d")
    if deal.get("status") == "unstable":
        flags.append("unstable: eligibility/evidence shifting")
    if deal.get("source_type") == "community":
        flags.append("community-reported, not an official promise")
    if deal.get("risk") == "high":
        flags.append("high risk — read the catch before claiming")
    verdict = "ok"
    if "deadline passed" in flags:
        verdict = "expired"
    elif flags:
        verdict = "caution"
    return {
        "id": deal.get("id", ""),
        "verdict": verdict,
        "flags": flags,
        "days_to_deadline": days_to_deadline,
        "stale_days": stale_days,
        "vetted_at": today.isoformat(),
    }


def vet_deals(deals: list[dict], today: date | None = None) -> list[dict]:
    today = today or date.today()
    return [vet_deal(d, today) for d in deals]


def main() -> None:
    """CLI: python vet.py deals.json [out.json] — used inside the sandbox."""
    src = sys.argv[1] if len(sys.argv) > 1 else "deals.json"
    with open(src, encoding="utf-8") as f:
        deals = json.load(f)
    vetted = vet_deals(deals)
    payload = json.dumps(vetted, ensure_ascii=False, indent=2)
    if len(sys.argv) > 2:
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            f.write(payload + "\n")
    print(payload)


if __name__ == "__main__":
    main()
