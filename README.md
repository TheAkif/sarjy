# Sarjy

Voice assistant for Sarj.ai: reliable, on-rails meeting booking over voice, with guardrails that keep it from going off the rails.

## Status

Day 1: planning complete, implementation starting. See [PRD.md](./PRD.md) for the full design: scope, architecture, the booking state machine, guardrails, and the day-by-day plan.

## What it does

- Voice in, voice out, with cross-session memory.
- Books real meetings on Google Calendar through an explicit multistep flow (title → date → time → duration → confirm), checking for conflicts before confirming.
- Handles off-script interruptions mid-booking: answers the detour, then returns to the exact step it left off.
- Guardrails resist prohibited topics, jailbreak/injection attempts, and tool-data hallucination, measured with a small adversarial test suite (before/after success rate).

## Stack

- **Backend:** FastAPI (Python), single `/chat` endpoint
- **Voice:** Browser Web Speech API (STT + TTS), typed-input fallback
- **LLM:** Groq, behind a provider-agnostic wrapper
- **Storage:** SQLite (conversation history + flow state)
- **External API:** Google Calendar (service account auth), for real event creation and conflict checking
- **Deploy:** Render / Railway, single deploy, FastAPI serves the static frontend

## Non-goals

Does not reschedule/cancel meetings, handle recurring meetings, check other attendees' availability, or support concurrent multi-user booking. See [PRD.md § 11](./PRD.md#11-non-goals-behavioral) for the reasoning.

More detail and rationale: [PRD.md](./PRD.md).
