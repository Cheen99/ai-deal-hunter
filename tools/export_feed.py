"""Export the seed dataset to deals.json (the live feed the agent polls).

Workflow: curate tools/deals.py (twice-daily monitor), run this script,
commit deals.json. The deployed agent reads DEALS_FEED_URL (the raw
GitHub URL of deals.json) on every message, so data stays fresh
without redeploying the agent.
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.deals import SEED_DEALS  # noqa: E402


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out = root / "deals.json"
    data = [asdict(d) for d in SEED_DEALS]
    # Merge the latest Luxor Sandbox vetting run, when present, so the
    # deployed agent surfaces real sandbox-vetting provenance per deal.
    vetted_path = root / "proof" / "vetted.json"
    if vetted_path.exists():
        vetted = {v["id"]: v for v in json.loads(
            vetted_path.read_text(encoding="utf-8"))}
        for d in data:
            v = vetted.get(d["id"])
            if v:
                d["vetted_at"] = v.get("vetted_at", "")
                d["vet_session"] = v.get("vet_session", "")
                d["vet_notes"] = "; ".join(v.get("flags") or [])
        print(f"merged sandbox vetting for {len(vetted)} deals")
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(f"wrote {len(data)} deals to {out}")


if __name__ == "__main__":
    main()
