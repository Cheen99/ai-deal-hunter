# AI Deal Hunter 🕵️

A Fetch.ai agent that hunts down **current deals, free trials and promo credits for mainstream AI tools** — and tells you which ones are actually worth claiming.

Tell it which AI tools you use, your budget and your risk tolerance. It searches a curated, twice-daily-verified dataset of live offers (ChatGPT, Claude, Gemini, Cursor, Kiro, GLM and more), cross-checks official terms against community reports, **risk-tags every deal** (🟢 LOW / 🟡 MEDIUM / 🔴 HIGH with a one-line reason), ranks them for *your* profile, and generates a step-by-step **claim checklist** with entry link, deadline and cancel-renewal reminder.

Built for the **Merry Shipmas 2026 Fetch.ai challenge** (NERDCONF × Fetch.ai). It implements the Agent Chat Protocol (ACP 0.3.0) so it can be discovered and used directly inside **ASI:One** chat.

## Why this is real tool execution (not a chat wrapper)

1. **Profile parsing** — extracts tools, budget and risk tolerance from free-form chat text.
2. **Deal search & verification** — queries a dataset curated from a twice-daily monitor of two community sources, each record carrying offer, entry link, claim steps, deadline, risk level + reason, source type (official vs community) and last-verified date. Expired and stale records are filtered out.
3. **Live refresh** — set `DEALS_FEED_URL` to a JSON feed and the agent pulls fresh data at request time, falling back to the seed dataset on any failure. No code change needed to update offers.
4. **Matching & ranking** — filters by tool match, budget ceiling and risk tolerance, then scores by value-for-money, freshness and source reliability, explaining why each deal fits you.
5. **Checklist generation** — per-deal claim steps with deadline and the exact point to cancel auto-renewal (the #1 way people lose money on "free" trials).

## Architecture

```
ASI:One chat ──ACP──▶ agent.py (uAgents, AgentChatProtocol 0.3.0)
                        │  ack → handle → reply; per-sender session state
                        ▼
                      tools/matcher.py
                        parse_profile → rank_deals → format / make_checklist
                        ▼
                      tools/deals.py
                        SEED_DEALS (curated fallback; live feed refreshed twice daily)
                        └─ live refresh from DEALS_FEED_URL (JSON), seed fallback
```

- `agent.py` — uAgents agent + ACP chat protocol handlers.
- `tools/deals.py` — deal dataset, feed loader, freshness checks.
- `deals.json` — the live feed (export of the curated dataset). In production, `DEALS_FEED_URL` points at this file's raw GitHub URL, so the deployed agent always answers from the latest twice-daily verification without a redeploy. Refresh flow: curate `tools/deals.py` → `python tools/export_feed.py` → commit `deals.json`.
- `tools/matcher.py` — profile parsing, ranking, risk tags, checklists.
- `tests/test_core.py` — 25 offline tests (matching, risk filtering, checklist, handler).
- `tests/test_acp_roundtrip.py` — end-to-end ACP test with a local client agent.
- `sample_feed.json` — example live-feed payload.

## Run locally

Requires Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# offline tests
python tests/test_core.py

# start the agent (mailbox on by default)
python agent.py
```

Environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `AGENT_SEED` | dev seed | Agent identity seed — **set your own before registering** |
| `AGENT_PORT` | `8001` | Local port |
| `USE_MAILBOX` | `true` | Agentverse mailbox (needed for ASI:One reachability) |
| `DEALS_FEED_URL` | — | Optional JSON feed URL for live deal updates |
| `NEBIUS_API_KEY` | — | Nebius Token Factory key (server-side only); unset = rule-based parsing |
| `NEBIUS_BASE_URL` | `https://api.tokenfactory.nebius.com/v1` | Token Factory endpoint |
| `NEBIUS_MODEL_ID` | `Qwen/Qwen3-30B-A3B-Instruct-2507` | Active catalog model id — confirm in the Token Factory console before deploying |

## Nebius Token Factory (Power-Up)

Nebius sits on the real user-facing hot path, not in a background script:

1. **Profile parsing** — the user's chat text is sent to an open model on Token Factory (`POST /v1/chat/completions`, JSON mode) and extracted into `{tools, budget_usd, max_risk}`, which feeds the matcher.
2. **Personalized summary** — a second call writes a one-line "why this fits you / what to watch" for the top-ranked deal.
3. **Live runtime badge** — replies that used Nebius end with `⚡ Nebius · <model> · <latency>ms · <tok/s>`, computed from that call's measured latency and reported `usage.completion_tokens`.

If `NEBIUS_API_KEY` is unset or a call fails/times out (12s cap), the agent falls back to deterministic rule-based parsing and shows no badge — the core deal-matching tool execution is unaffected. See `tools/nebius.py` and `tests/test_nebius.py`.

## Register on Agentverse & test in ASI:One

1. Create an account at [agentverse.ai](https://agentverse.ai) and sign in.
2. Set a private `AGENT_SEED` (any long random phrase; keep it secret — it *is* the agent's identity).
3. Run `python agent.py` with `USE_MAILBOX=true`. The agent registers itself and prints its address (`agent1q...`) and an inspector link.
4. Open the inspector link (or Agentverse → your agents) and confirm the agent shows **Active** with the chat protocol manifest published.
5. Fill in the agent profile on Agentverse: name **AI Deal Hunter**, a one-line description ("Finds and risk-tags current AI deals, free trials and promo credits for the tools you use"), and keywords: `AI deals, free trials, ChatGPT, Gemini, Claude, discounts, promo credits`.
6. Keep the agent running (or deploy it to a host) — ASI:One can only reach it while it's online via the mailbox.
7. Open [ASI:One](https://asi1.ai) chat and ask e.g. *"Find me free AI deals — I use ChatGPT and Gemini, free only, medium risk"*. ASI:One should route to AI Deal Hunter; try the demo conversations in `demo_script.md`.
8. For the Merry Shipmas submission: submit the public GitHub repo URL + the agent address + a short demo video (see `demo_script.md`) before **2026-12-20 15:59 (Asia/Shanghai)**.

## Luxor Sandbox deep-vet (Power-Up)

The agent's vetting tool runs for real inside a **Luxor Sandbox** VM:

- `tools/vet.py` — standalone vetting logic (deadline proximity, staleness, instability and source-reliability flags per deal). The identical file runs locally and inside the sandbox.
- `luxor_proof.py` — creates a sandbox session via the `luxor_ai` SDK, uploads `deals.json` + `vet.py`, executes the vetting inside the VM, and writes proof artifacts (`proof/luxor-run-<timestamp>.json/.log`, session id + `uname`/`whoami` output + sandbox-produced results). `--serve` additionally exposes a live preview URL from the sandbox.
- `tools/export_feed.py` merges the latest sandbox vetting (`proof/vetted.json`) into `deals.json`, so the deployed agent's checklists show real provenance: `🛡️ Sandbox-vetted <date> · Luxor session <id>…` plus any vetting flags.

Run it (key stays on the driver side, never in the sandbox or repo):

```bash
pip install luxor-ai
LUXOR_API_KEY=lx_... python luxor_proof.py
python tools/export_feed.py   # merge vetting into the live feed
```

Claiming the event credits: sign up via https://luxor.ai/events/merry-shipmas, then create the API key in the dashboard. Credit grants appear on the workspace billing page — verify the balance there before running the proof (the event offer splits into a signup portion and a card portion). Note: promo-credit workspaces have restricted sandbox egress (GitHub raw + package registries allowed), which this design respects — vetting runs on uploaded data, not live scraping.

## Data & freshness

The seed dataset is curated from a twice-daily monitor (Linux Do「福利羊毛」+ V2EX) with per-deal verification dates. Risk tags encode real failure modes seen in the wild: benefit revocation, account-targeted eligibility, risk-control cooldowns, auto-renewal traps, and "community report, not an official promise" cases. To keep data fresh in production, publish updated records as JSON (see `sample_feed.json`) and point `DEALS_FEED_URL` at it.

## License

MIT
