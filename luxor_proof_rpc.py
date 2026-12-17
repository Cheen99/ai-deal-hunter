#!/usr/bin/env python3
"""Luxor sandbox vetting proof over Connect JSON RPC (gRPC SDK cannot
traverse this sandbox's proxy TLS interception, so we speak the same
tenki.sandbox.v1 API as JSON over HTTPS, exactly like luxor_api.py rpc()).

Flow: CreateSession -> poll GetSession until ready -> data-plane
WriteFile deals.json + vet.py -> Run vet.py -> ReadFile vetted.json ->
write proof artifacts -> TerminateSession.
"""
import base64
import json
import os
import struct
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

ROOT = Path(__file__).resolve().parent
BASE = "https://api.luxor.ai"
SVC = "tenki.sandbox.v1.SandboxService"
DP_SVC = "tenki.sandbox.v1.SandboxSessionDataPlaneService"
WORKSPACE_ID = "01a27424-06d4-7122-8493-e276a388543f"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

log_lines: list[str] = []

def log(line: str) -> None:
    print(line, flush=True)
    log_lines.append(line)

def ctrl_rpc(method: str, payload: dict) -> dict:
    req = urllib.request.Request(
        f"{BASE}/{SVC}/{method}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": UA,
                 "Accept": "application/json"},
        method="POST")
    add_surrogate_to_request(req, "custom.luxor",
                             allowed_hosts=["api.luxor.ai", "app.luxor.ai"])
    with urllib.request.urlopen(req, timeout=60) as resp:
        return read_json_response(resp)

def dp_url(endpoint: str, method: str) -> str:
    ep = endpoint.strip()
    if ep.startswith("https://") or ep.startswith("http://"):
        base = ep.rstrip("/")
    else:
        base = f"https://{ep}"
    return f"{base}/{DP_SVC}/{method}"

def dp_call(endpoint: str, credential: str, method: str, payload: dict) -> dict:
    req = urllib.request.Request(
        dp_url(endpoint, method),
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": UA,
                 "Accept": "application/json",
                 "x-tenki-session-cert": credential.strip()},
        method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return read_json_response(resp)

def envelope(obj: dict) -> bytes:
    body = json.dumps(obj).encode()
    return b"\x00" + struct.pack(">I", len(body)) + body

def dp_run(endpoint: str, credential: str, session_id: str,
           cmd: list[str], timeout_ms: int = 120000) -> dict:
    payload = envelope({"frame": {"start": {
        "sessionId": session_id, "cmd": cmd, "timeoutMs": timeout_ms}}})
    payload += envelope({"frame": {"stdinClose": {}}})
    req = urllib.request.Request(
        dp_url(endpoint, "Run"),
        data=payload,
        headers={"Content-Type": "application/connect+json",
                 "User-Agent": UA, "Accept": "application/connect+json",
                 "x-tenki-session-cert": credential.strip()},
        method="POST")
    out, err, exit_code = b"", b"", None
    with urllib.request.urlopen(req, timeout=timeout_ms // 1000 + 30) as resp:
        data = resp.read()
    i = 0
    while i + 5 <= len(data):
        flags = data[i]
        ln = struct.unpack(">I", data[i + 1:i + 5])[0]
        body = data[i + 5:i + 5 + ln]
        i += 5 + ln
        if flags & 0x02:  # end-stream trailer
            try:
                trailer = json.loads(body or b"{}")
            except Exception:
                trailer = {}
            if trailer.get("error"):
                raise RuntimeError(f"Run end-stream error: {trailer['error']}")
            continue
        frame = json.loads(body).get("frame", {})
        if "stdout" in frame:
            out += base64.b64decode(frame["stdout"])
        if "stderr" in frame:
            err += base64.b64decode(frame["stderr"])
        if "exit" in frame:
            exit_code = frame["exit"].get("exitCode", 0)
    return {"exit_code": exit_code,
            "stdout": out.decode("utf-8", "replace"),
            "stderr": err.decode("utf-8", "replace")}

def main() -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    proof_dir = ROOT / "proof"
    proof_dir.mkdir(exist_ok=True)

    resp = ctrl_rpc("CreateSession", {
        "name": f"ai-deal-hunter-vet-{stamp}",
        "ownerType": "SERVICE", "ownerId": "self",
        "workspaceId": WORKSPACE_ID,
        "cpuCores": 2, "memoryMb": 4096, "diskSizeGb": 20,
        "allowInbound": True, "allowOutbound": True,
        "waitReady": True,
    })
    session = resp.get("session", {})
    sid = session.get("id")
    endpoint = resp.get("dataPlaneEndpoint", "")
    credential = (resp.get("credential") or {}).get("credential", "")
    log(f"session_id={sid} state={session.get('state')} endpoint={endpoint}")
    if not sid:
        log(f"CreateSession response: {json.dumps(resp)[:800]}")
        return 1

    try:
        # Poll until ready + endpoint known
        for _ in range(60):
            st = str(session.get("state", "")).upper()
            if endpoint and ("READY" in st or "RUNNING" in st):
                break
            time.sleep(3)
            got = ctrl_rpc("GetSession", {"sessionId": sid})
            session = got.get("session", session)
            endpoint = got.get("dataPlaneEndpoint", endpoint) or endpoint
            cred = (got.get("credential") or {}).get("credential", "")
            credential = cred or credential
            log(f"poll state={session.get('state')} endpoint={endpoint}")
        if not endpoint:
            log("no data-plane endpoint after polling")
            return 1
        if not credential:
            c = ctrl_rpc("CreateSessionCredential", {"sessionId": sid})
            credential = (c.get("credential") or {}).get("credential", "") or c.get("credential", "")
            log(f"minted data-plane credential: {'yes' if credential else 'no'}")

        who = dp_run(endpoint, credential, sid,
                     ["bash", "-c", "uname -a && whoami && hostname"], 60000)
        log(f"whoami_exit={who['exit_code']}")
        log(who["stdout"].strip())
        if who["stderr"].strip():
            log("stderr: " + who["stderr"].strip()[:400])

        for local, remote in [("deals.json", "deals.json"),
                              ("tools/vet.py", "vet.py")]:
            content = (ROOT / local).read_bytes()
            dp_call(endpoint, credential, "WriteFile", {"request": {
                "sessionId": sid, "path": remote,
                "content": base64.b64encode(content).decode()}})
            log(f"uploaded {local} ({len(content)} bytes)")

        run = dp_run(endpoint, credential, sid,
                     ["python3", "vet.py", "deals.json", "vetted.json"], 180000)
        log(f"vet_exit={run['exit_code']}")
        log(run["stdout"].strip()[:800])
        if run["stderr"].strip():
            log("vet stderr: " + run["stderr"].strip()[:400])

        got = dp_call(endpoint, credential, "ReadFile", {"request": {
            "sessionId": sid, "path": "vetted.json"}})
        raw = got.get("content") or (got.get("response") or {}).get("content", "")
        vetted = json.loads(base64.b64decode(raw))
        (proof_dir / f"luxor-run-{stamp}.json").write_text(json.dumps({
            "session_id": sid, "endpoint": endpoint,
            "run_at": stamp, "vetted": vetted}, indent=2))
        (proof_dir / "vetted.json").write_text(json.dumps(vetted, indent=2))
        n = len(vetted) if isinstance(vetted, list) else len(vetted.get("deals", []))
        log(f"vetted.json downloaded: {n} entries")
        log("PROOF OK")
        return 0
    finally:
        try:
            ctrl_rpc("TerminateSession", {"sessionId": sid})
            log("session terminated")
        except Exception as e:
            log(f"terminate failed: {e}")
        (proof_dir / f"luxor-run-{stamp}.log").write_text("\n".join(log_lines))

if __name__ == "__main__":
    sys.exit(main())
