# Sarjy - PRD / TDD

**Author:** Akif Hussain
**Timebox:** 4 days, part-time
**Status:** Day 1 plan

---

## 1. Goal

Build, deploy, and present **Sarjy**, a voice assistant. Clear the minimum bar quickly, then go deep on reliability: a structured voice flow that stays on track under real-world and adversarial pressure.

## 2. Scope

### In (minimum bar)
- Voice in and voice out via the browser Web Speech API (no custom audio work).
- Cross-session memory: "Book another meeting with Andrew today at 4?" works if told earlier about Andrew and his details.
- One external API that adds real value: **Google Calendar** (the assistant creates real meeting events).
- Deployed to a public URL, ready to try.

### Deep dive (the focus): one system, two angles
A reliable **meeting-booking flow** (books a real event on Google Calendar) that cannot be knocked off track:
- **Guardrails and reliability:** refuse prohibited topics, resist jailbreaks, never make up tool data.
- **Multistep workflow(Tentative if time permits):** explicit state machine, slot-filling with validation, state saved across refresh, off-script recovery.

Both share one conversation-state core, so they are presented as a single system, "on-rails voice booking," not two separate features.

### Out of scope (deliberate cuts)
- Latency and streaming audio. Browser Web Speech is enough; not chasing time-to-first-audio.
- Rich frontend, avatars, multimodal. (Noted the [P0] tag; chose backend depth where I am strongest.)
- Arabic and bilingual. Avoids voice-quality risk, less arabic knowledge in the timebox; English only.
- Fact-extraction memory. Full-history replay is enough for the bar.

## 3. Why these choices

- **Google Calendar as the external API:** it *is* the booking backend, so the API and the workflow are one coherent system rather than two unrelated features. The assistant writes a real event and can check the calendar for conflicts before confirming ("that slot is taken, next free is 3:30"), which gives real availability logic with no mocking. Writing to a real external system is also the most technically credible option.
- **Service account, not user OAuth:** authenticates server-to-server with a key, no consent flow or redirect handling, so the demo cannot break on an interactive login or an expired token. A dedicated "Sarjy Demo" calendar is shown live as events appear. Per-user OAuth is the production path (noted in the writeup); a service account is the correct scoping call for a demo.
- **Meeting booking as the flow:** the calendar makes it end-to-end real, and it plays to my identity/OAuth background, turning the part most candidates fear into a strength I can speak to.
- **Guardrails plus workflow:** same state plumbing, so the second deep dive is small extra effort, not double. Guardrails are the reason the flow stays reliable.
- **Off-script interruption topic:** a deliberately unrelated query used to demo recovery (real users wander off-topic). Specific topic to be decided; it does not need to relate to booking, that is the point of testing recovery.

## 4. Architecture
 
```
Browser (Web Speech: STT + TTS, typed-input fallback)
    |  text in / text out
    v
FastAPI  /chat
    |-- Conversation manager  (history replay, flow state)
    |-- State machine         (booking flow)
    |-- Guardrail layer       (input checks, system policy, tool-output binding)
    |-- Resilience boundary   (timeout + retry; wraps every external call;
    |                          returns typed ok / failed-with-reason)
    |       |-- Tools         (booking: Google Calendar via service account; off-script tool TBD)
    |       |-- LLM           (Groq, provider-agnostic; fallback provider)
    v
SQLite   (per-user history + flow state)   +   Google Calendar (real events)
```
 
Both the guardrail layer and the resilience boundary sit between the flow logic and the outside world. Guardrails decide what Sarjy is allowed to say; the resilience boundary decides what happens when an external call fails. Neither lets a raw exception or an unverified claim reach the user.
 
- **Single deploy:** FastAPI serves the static frontend. Render or Railway free tier.
- **Memory:** full conversation history per user in SQLite; last N turns replayed into context.
- **Flow state:** saved in SQLite next to history so it survives a refresh.

### Booking: slot-filling, not a fixed script

The flow collects four slots (title, date, time, duration) but is driven by **which slots are still empty**, not a fixed question order. Each turn, the assistant extracts whatever the user provided, updates the stored state, and asks only for what is still missing. When all four are filled it validates, checks the calendar, confirms, and books.

**Core rule:** the next action is computed from the empty slots, never hardcoded. The same engine handles every case below.

**Case 1: everything in one breath.**
User: *"Book a design review Tuesday 3pm for 30 minutes."*
All four slots fill in one turn. Skip straight to conflict-check and confirm.

**Case 2: partial, filled over a few turns.**
User: *"Set up a meeting on Tuesday."* (title + date)
Sarjy: *"What time, and how long?"*
User: *"3pm, half an hour."* (time + duration)
Only the missing slots are ever asked for.

**Case 3: out of order.**
User: *"30 minutes sometime Tuesday afternoon, call it standup."*
Duration, date, time, and title arrive jumbled. Order does not matter.

**Case 4: ambiguity.**
User: *"Book it for Tuesday."*
Sarjy: *"Which Tuesday, this week or next?"*
Vague dates and times are resolved before booking; timezone assumed Riyadh.

**Case 5: conflict.**
All slots filled, but 3pm is taken.
Sarjy: *"3pm is booked. Nearest free is 3:30 or 4. Which works?"*
Conflict-check against the real calendar happens before confirming, never after.

**Case 6: correction mid-flow.**
User: *"Actually make it Wednesday, not Tuesday."*
An already-filled slot can be overwritten anytime; earlier answers are not locked.

**Case 7: off-script interruption (the demo moment).**
Mid-booking, the user asks something unrelated. Sarjy answers, then returns to the exact slot still pending. State is never lost.

**Confirm and book.** Once slots are complete and conflict-free, Sarjy reads the booking back, *"Design review, Tuesday 3:30pm, 30 minutes, correct?"*, and creates the real calendar event only on a yes.

The assistant adds value even when everything is given at once: it validates against the real calendar, resolves vague dates and times, handles conflicts, and confirms before writing. The point is turning messy speech into a correct, conflict-checked booking, not interrogating one field at a time.

### Guardrails
1. **Prohibited topics:** system-prompt policy plus a light input check. Refuse and redirect.
2. **Jailbreak resistance:** resist "ignore previous instructions" style injection; shown failing live.
3. **No made-up tool data:** Sarjy may only state booking or availability facts that are present in a real Calendar or tool response (e.g. never invents that a slot is free).

Measured with a small adversarial harness: about 10 attack prompts, before and after success rate.

## 5. Tripwire (decided now)

If by **end of Day 2** the booking flow with off-script recovery is not solid, **cut guardrails** and ship the workflow alone, done well. This is decided now, not at midnight on Day 3. One deep dive done well beats two done shallowly.

## 6. Approach: build backwards from the demo

The work is sequenced backwards from the presentation, not forwards from the code. The single moment I most want to show is an **off-script interruption that recovers cleanly**: the user derails a booking to ask something unrelated (e.g. the weather), Sarjy answers, then returns them to the exact step they were on. Because that is the climax of the demo, it is the first thing I make solid, not the last. Everything else is built to support it.

The riskiest unknown (the full voice round-trip through the browser and Groq) is also spiked first, in throwaway form, so any surprises surface on Day 1 rather than Day 3.

## 7. Plan

| Day | Deliverable |
|---|---|
| **1** | Share this PRD. Repo plus draft PR. Request Groq key. Set up the Google Cloud project + service account + demo calendar early (unblocks everything). Spike the full voice round-trip first (browser speech to FastAPI to Groq and back). Then memory. Daily update. |
| **2** | Deploy live. Build the booking state machine, the Calendar create + conflict check, and the off-script recovery (the demo moment) to a solid state. Daily update. **Tripwire check.** |
| **3 AM** | Add guardrails on top plus the adversarial harness and before/after numbers. |
| **3 PM** | Freeze code. Write "what I tried, what worked, what's next." Record Loom, build 5-slide deck, rehearse under 5:00, share ahead of the meeting. |

## 8. Risks

- **Calendar integration runs long** (heaviest new cost): the service account avoids OAuth complexity; if it still slips, the tripwire cuts guardrails first, and a mocked availability store is the last-resort fallback so the flow still demos.
- **Service-account key is a secret:** stored as an environment variable, never committed. Called out in the writeup, since secret handling is a security signal.
- **Flow runs long:** tripwire cuts guardrails.
- **Web Speech browser quirks:** keep a typed-input fallback so the demo never hard-blocks on the mic.
- **Groq key delay:** provider-agnostic LLM wrapper; can swap to Gemini or SambaNova free tier.
- **Free-tier cold starts:** warm it up before the presentation; keep the Loom as backup.

## 9. Communication

Daily updates no matter the progress. Draft PR shared early. Questions raised as they come up rather than saved up.

## 10. Assumptions

- **Single-user demo.** No real multi-tenant auth; one demo user identity. Per-user isolation exists in the data model but is not exercised at scale.
- **Timezone.** All meeting times are in the demo user's local timezone, fixed to Riyadh (Asia/Riyadh) for the demo. Written explicitly on Calendar events to avoid drift.
- **Browser.** Demo runs in Chrome, where Web Speech support is reliable. A typed-input fallback covers other browsers and mic failures.
- **Groq availability.** Assumed up and within free-tier limits; the provider-agnostic wrapper is the fallback.
- **Calendar access.** A Google Cloud project, service account, and shared demo calendar are set up on Day 1 and available throughout.

## 11. Non-goals (behavioral)

Sarjy, in this build, does NOT:
- Reschedule or cancel existing meetings (create only).
- Handle recurring meetings.
- Check other attendees' availability or send invites to them.
- Support multiple users booking concurrently in the demo.

These are deliberate boundaries, not oversights.

## 12. Why multistep is the core, not a feature

Multistep is the load-bearing part of the whole build, not decoration:
- **Voice forces it.** People speak in fragments and out of order ("Tuesday works, make it 30 minutes"). Something must track which slots are filled and which remain. That tracker is the multistep engine.
- **It gates the real API.** No Calendar event is created until every slot (title, date, time, duration) is filled and validated. Multistep is the guard that guarantees a complete, valid booking before touching Google Calendar.
- **It enables the demo moment.** The off-script interrupt-and-recover is only possible because state is explicitly tracked; without it there is nothing to return to.
- **It is the hard part others fake.** Wiring an LLM to a mic is trivial; keeping a goal-directed conversation reliable across interruptions, bad input, and refresh is the real engineering, and it is the backend strength this deep dive is meant to show.

## 13. Design decisions and rationale (Q&A cheat sheet)

- **Google Calendar as the API:** it is the booking backend, so API and workflow are one coherent system; writing to a real external system is the most credible option and gives real conflict-checking for free.
- **Service account, not user OAuth:** server-to-server key, no consent flow, so the live demo cannot break on login or an expired token. Per-user OAuth is the stated production path.
- **Meeting booking as the flow:** the calendar makes it genuinely end-to-end, and it plays to an identity/OAuth strength rather than a frontend weakness.
- **Guardrails + workflow as one system:** they share conversation-state plumbing, so the second deep dive is marginal effort; guardrails are why the flow stays reliable.
- **FastAPI + browser Web Speech:** fastest to build, matches **Sarj.ai** stack, and audio plumbing is explicitly not evaluated, so time goes to the flow instead.
- **Groq, provider-agnostic:** recommended, fast, free tier, and swappable if the key is delayed.
- **SQLite:** simplest store that satisfies memory and flow state; swappable to Postgres.
- **English only:** Arabic cut to avoid voice-quality risk in the timebox; addable later.
- **The cuts (latency, avatars, multimodal, bilingual):** every choice optimized for demonstrable depth per unit of time across three part-time days. The cuts are scoping judgment, not gaps.