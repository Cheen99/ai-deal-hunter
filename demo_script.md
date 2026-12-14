# AI Deal Hunter — Demo Script

Three conversations to run in ASI:One (or against the local agent) for the
demo video. Each shows real tool execution: profile parsing → filtered,
ranked, risk-tagged search → actionable checklist.

---

## Demo 1 — "Free deals for the tools I already use"

**User:**
> I use Gemini and ChatGPT, free only, medium risk. What can I claim right now?

**Agent (executes: parse profile → filter budget=0, risk≤medium, tool match → rank by value/freshness):**
> Here are the best-matching current AI deals:
>
> 1. **Google AI Pro (student)** (Google) — free/discounted AI Pro via SheerID student verification
>    Why: matches your gemini usage; free to claim; official source, verified 2026-12-14; deadline 2026-12-31
>    Risk: 🟡 MEDIUM — forged-document routes are dead; real-document manual review still works; granted tier varies
>    Entry: https://one.google.com/ai-student
>    Reminder: redeem by 2026-12-31; do not interrupt the subscription
>
> 2. **ChatGPT Business** (OpenAI) — plugin-marketplace credits ~$220, $0 Team seats eligible
>    Why: matches your chatgpt usage; free to claim; community source, verified 2026-12-13
>    Risk: 🟡 MEDIUM — seat states vary; credits expire ~30 days after grant
>    ...
>
> Want the claim steps for one of these? Reply e.g. "checklist 1".

**Shows:** natural-language profile extraction, budget+risk filtering, ranked explanations, risk tags with reasons, deadlines.

---

## Demo 2 — "Give me the exact steps"

**User:**
> checklist 1

**Agent (executes: session-state lookup → checklist generation):**
> Claim checklist — Google AI Pro (student)
>
> Entry: https://one.google.com/ai-student
> Deadline: 2026-12-31 (do not miss it)
> Risk: 🟡 MEDIUM — ...
>
> [ ] 1. Open the student offer page
> [ ] 2. Verify with a real student ID + class schedule (manual review ~5 days)
> [ ] 3. Redeem before the deadline and keep the subscription uninterrupted
> [ ] Set your reminder: redeem by 2026-12-31
> [ ] Screenshot the confirmation (amount + expiry) for your records
>
> Data last verified 2026-12-14 (official source). Terms can change — re-check the entry page before paying anything.

**Shows:** multi-turn session memory, actionable output, anti-trap reminder design.

---

## Demo 3 — "I'm risk-averse and I code with Cursor/Kiro"

**User:**
> I code with Cursor and Kiro. Budget $5 max, low risk only — I don't want my accounts banned.

**Agent (executes: strict risk filter → only LOW deals survive; explains exclusions implicitly by absence):**
> Here are the best-matching current AI deals:
>
> 1. **ZCode (GLM)** (Zhipu) — 100M GLM-5.4 tokens in limited claim sessions
>    Why: matches your cursor usage; free to claim; community source, verified 2026-12-14
>    Risk: 🟢 LOW — free but extremely limited stock; sessions sell out in minutes
>    ...
>
> *(Kiro's December 10k-credit offer is filtered out: it's MEDIUM risk — a community report, not an official promise, with inconsistent arrivals. The agent protects the user from exactly the kind of offer that burns people.)*

**Shows:** risk tolerance actually changes results; the agent refuses to push shaky offers at cautious users.

---

## Video outline (60–90s)

1. (0:00) ASI:One chat: type Demo 1 prompt → agent replies with ranked, risk-tagged deals.
2. (0:25) "checklist 1" → step-by-step claim checklist with deadline + reminder.
3. (0:45) Demo 3 prompt → low-risk filter visibly changes the list; narrate why Kiro 10k was excluded.
4. (1:05) Close: "AI Deal Hunter — deals verified twice a day, risk-tagged, with claim steps. Built on Fetch.ai uAgents + ACP."
