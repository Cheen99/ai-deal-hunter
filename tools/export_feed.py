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
    out = Path(__file__).resolve().parent.parent / "deals.json"
    data = [asdict(d) for d in SEED_DEALS]
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(f"wrote {len(data)} deals to {out}")


if __name__ == "__main__":
    main()
