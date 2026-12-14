"""Generate the Agentverse Hosted deployment bundle in hosted/.

Hosted Agents run in Agentverse's cloud (always on, no laptop/VM to
babysit during judging). The hosted code editor uses flat modules, so
this script copies the package files and rewrites imports:

  tools/deals.py   -> hosted/deals.py
  tools/matcher.py -> hosted/matcher.py   (from tools.deals -> from deals)
  tools/nebius.py  -> hosted/nebius.py    (from tools.matcher -> from matcher)
  agent.py         -> hosted/agent.py     (flat imports; bare Agent())

The GitHub repo stays the source of truth; hosted/ is a deployment
artifact. Re-run after any code change, then paste the files into the
Agentverse Build tab (see hosted/DEPLOY.md).
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "hosted"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)

    (OUT / "deals.py").write_text(_read(ROOT / "tools" / "deals.py"),
                                  encoding="utf-8")

    matcher = _read(ROOT / "tools" / "matcher.py")
    matcher = matcher.replace("from tools.deals import", "from deals import")
    (OUT / "matcher.py").write_text(matcher, encoding="utf-8")

    nebius = _read(ROOT / "tools" / "nebius.py")
    nebius = nebius.replace("from tools.matcher import", "from matcher import")
    (OUT / "nebius.py").write_text(nebius, encoding="utf-8")

    agent = _read(ROOT / "agent.py")
    agent = agent.replace("from tools.deals import", "from deals import")
    agent = agent.replace("from tools.matcher import", "from matcher import")
    agent = agent.replace("from tools.nebius import", "from nebius import")
    # Hosted runtime pre-creates/manages the agent identity: seed, port
    # and mailbox config are ignored there. Use a bare Agent().
    agent = re.sub(
        r"agent = Agent\(\n(?:.*\n)*?\)\n",
        "agent = Agent()\n",
        agent, count=1,
    )
    agent = agent.replace(
        '"""AI Deal Hunter — a Fetch.ai uAgents agent speaking the Agent Chat',
        '"""AI Deal Hunter (Agentverse Hosted build) — a Fetch.ai uAgents '
        'agent speaking the Agent Chat',
    )
    (OUT / "agent.py").write_text(agent, encoding="utf-8")
    print(f"hosted bundle written to {OUT}: "
          + ", ".join(sorted(p.name for p in OUT.glob('*.py'))))


if __name__ == "__main__":
    main()
