"""Luxor Sandbox deep-vet run — the agent's vetting tool, executed for
real inside a Luxor Sandbox VM (Merry Shipmas Luxor Power-Up proof).

What it does:
  1. Creates a Luxor Sandbox session (Ubuntu VM) via the luxor_ai SDK.
  2. Records session id + `uname -a && whoami && hostname` output.
  3. Uploads deals.json + tools/vet.py into the sandbox and runs the
     vetting there (the same code the agent ships).
  4. Downloads the sandbox-produced vetted.json, writes proof
     artifacts to proof/luxor-run-<timestamp>.{json,log}.
  5. Optionally (--serve) exposes a live preview URL serving the
     vetted results page from inside the sandbox (sticky session).

Usage:
  LUXOR_API_KEY=lx_... python luxor_proof.py [--serve]

The API key stays on the driver side only — it is never uploaded into
the sandbox or committed. Requires: pip install luxor-ai
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true",
                        help="expose a live preview URL from the sandbox")
    parser.add_argument("--keep", action="store_true",
                        help="leave the session running (sticky) after the run")
    args = parser.parse_args()

    if not os.environ.get("LUXOR_API_KEY"):
        print("LUXOR_API_KEY is not set — claim the workspace credits and "
              "create a key first (see README, Luxor section).")
        return 2

    from luxor_ai import Sandbox  # pip install luxor-ai

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    proof_dir = ROOT / "proof"
    proof_dir.mkdir(exist_ok=True)
    log_lines: list[str] = []

    def log(line: str) -> None:
        print(line)
        log_lines.append(line)

    sb = Sandbox.create(name=f"ai-deal-hunter-vet-{stamp}",
                        cpu_cores=2, memory_mb=4096, disk_size_gb=20)
    try:
        log(f"session_id={sb.session_id}")
        who = sb.exec("bash", "-c", "uname -a && whoami && hostname",
                      timeout=60)
        log(f"whoami_exit={who.exit_code}")
        log(who.stdout_text.strip())

        sb.fs.upload(str(ROOT / "deals.json"), "deals.json")
        sb.fs.upload(str(ROOT / "tools" / "vet.py"), "vet.py")
        log("uploaded deals.json + vet.py")

        run = sb.exec("python3", "vet.py", "deals.json", "vetted.json",
                      timeout=120)
        log(f"vet_exit={run.exit_code}")
        if run.exit_code != 0:
            log(run.stderr_text.strip())
            return 1

        vetted_raw = sb.fs.read_text("vetted.json")
        vetted = json.loads(vetted_raw)
        for v in vetted:
            v["vet_session"] = sb.session_id
        log(f"vetted {len(vetted)} deals inside sandbox")

        out_json = proof_dir / f"luxor-run-{stamp}.json"
        out_json.write_text(json.dumps(vetted, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        (proof_dir / "vetted.json").write_text(
            json.dumps(vetted, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8")
        log(f"proof written: {out_json.name} (+ proof/vetted.json)")

        if args.serve:
            sb.exec("bash", "-c",
                    "nohup python3 -m http.server 8000 >/dev/null 2>&1 &",
                    timeout=30)
            url = sb.expose_port(8000, ttl=24 * 3600)
            log(f"live_preview_url={url}")
    finally:
        if not args.keep:
            sb.terminate()
            log("session terminated")
        else:
            log("session left running (sticky) — terminate it from the "
                "Luxor dashboard when judging ends")

    (proof_dir / f"luxor-run-{stamp}.log").write_text(
        "\n".join(log_lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
