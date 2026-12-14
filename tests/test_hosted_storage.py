"""Offline tests for the hosted agent's storage semantics.

Simulates Agentverse Hosted Agents: in-memory state is reset between
invocations (the module is reloaded), so only the fake storage survives.
Run: python tests/test_hosted_storage.py
"""
import asyncio
import importlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent_hosted as ah

failures = []


def check(name, cond):
    print(("PASS" if cond else "FAIL"), "-", name)
    if not cond:
        failures.append(name)


class FakeStorage:
    """ctx.storage stand-in: JSON-round-trips values like Agent Storage."""

    def __init__(self):
        self._data = {}

    def get(self, key):
        raw = self._data.get(key)
        return json.loads(raw) if raw is not None else None

    def set(self, key, value):
        self._data[key] = json.dumps(value)


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _boom(*args, **kwargs):
    raise RuntimeError("network down (simulated)")


SENDER = "agent1qtest-sender"
QUERY = "I use Gemini and ChatGPT, free only, medium risk"

# --- (c) feed fetch failure falls back to embedded data ---
storage = FakeStorage()
orig_get = ah.requests.get
ah.requests.get = _boom
try:
    deals = ah.get_deals(storage, feed_url="https://example.invalid/deals.json")
finally:
    ah.requests.get = orig_get
check("feed failure falls back to embedded dataset", len(deals) == 10)
check("failed fetch writes no cache", storage.get(ah.FEED_CACHE_KEY) is None)

# --- feed cache: fresh cache served without a fetch; stale refetches ---
payload = json.loads(ah.EMBEDDED_DEALS_JSON)
payload[0] = dict(payload[0], offer="CACHED-MARKER offer")
storage.set(ah.FEED_CACHE_KEY, {"fetched_at": 1000.0, "deals": payload})
ah.requests.get = _boom
try:
    deals = ah.get_deals(storage, now=1000.0 + 3600)  # 1h old: fresh
finally:
    ah.requests.get = orig_get
check("fresh cache (<6h) served without fetching",
      deals[0].offer == "CACHED-MARKER offer")

fresh_payload = json.loads(ah.EMBEDDED_DEALS_JSON)
fresh_payload[0] = dict(fresh_payload[0], offer="REFETCHED-MARKER offer")
ah.requests.get = lambda *a, **k: _FakeResponse(fresh_payload)
try:
    deals = ah.get_deals(storage, now=1000.0 + 7 * 3600)  # 7h old: stale
finally:
    ah.requests.get = orig_get
check("stale cache (>6h) refetches feed",
      deals[0].offer == "REFETCHED-MARKER offer")
check("refetch updates cache timestamp",
      storage.get(ah.FEED_CACHE_KEY)["fetched_at"] == 1000.0 + 7 * 3600)

# --- (a) first message returns ranked deals and stores the session ---
storage = FakeStorage()
ah.requests.get = _boom  # offline: embedded data
try:
    reply1 = ah.handle_user_text(QUERY, storage, SENDER)
finally:
    ah.requests.get = orig_get
check("first reply lists ranked deals", "1." in reply1 and "Risk:" in reply1)
session = storage.get(ah._session_key(SENDER)) or {}
check("session stored in storage", len(session.get("ranked_ids") or []) >= 1)
check("session is JSON-serializable",
      json.loads(json.dumps(session)) == session)
top_id = session["ranked_ids"][0]
top_product = {d.id: d for d in ah._embedded_deals()}[top_id].product

# --- (b) fresh invocation (module reloaded) answers checklist from storage ---
ah2 = importlib.reload(ah)
ah2.requests.get = _boom
try:
    reply2 = ah2.handle_user_text("checklist 1", storage, SENDER)
finally:
    ah2.requests.get = orig_get
check("checklist works after in-memory reset",
      reply2.startswith("Claim checklist") and top_product in reply2)
check("checklist has steps + reminder",
      "[ ] 1." in reply2 and "Set your reminder" in reply2)

# checklist with no prior session falls through to help/profile handling
reply3 = ah2.handle_user_text("checklist 1", FakeStorage(), "agent1qnobody")
check("checklist without session does not crash",
      isinstance(reply3, str) and "Claim checklist" not in reply3)

# --- (d) Nebius absent-key fallback: rule parsing, no badge ---
os.environ.pop("NEBIUS_API_KEY", None)
profile, telemetry = asyncio.run(ah2._nebius_parse_profile(QUERY))
check("Nebius without key returns (None, None)",
      profile is None and telemetry is None)
ah2.requests.get = _boom
try:
    reply4 = ah2.handle_user_text(QUERY, FakeStorage(), SENDER)
finally:
    ah2.requests.get = orig_get
check("rule fallback still answers with deals", "Risk:" in reply4)
check("no Nebius badge without a real call", "⚡ Nebius" not in reply4)

# Nebius call failure (key set, network down) also falls back silently
os.environ["NEBIUS_API_KEY"] = "test-key-not-real"
orig_post = ah2.requests.post
ah2.requests.post = _boom
try:
    profile, telemetry = asyncio.run(ah2._nebius_parse_profile(QUERY))
finally:
    ah2.requests.post = orig_post
    os.environ.pop("NEBIUS_API_KEY", None)
check("Nebius failure falls back to (None, None)",
      profile is None and telemetry is None)

print()
if failures:
    print(f"{len(failures)} FAILURE(S): {failures}")
    sys.exit(1)
print("ALL HOSTED-STORAGE TESTS PASSED")
