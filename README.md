# Sarjy

Voice assistant for Sarj.ai: reliable, on-rails meeting booking over voice, with guardrails that keep it from going off the rails.

## Status

Day 1: Layer 0 is up: FastAPI + browser Web Speech frontend, full voice round-trip through Groq working end-to-end. See [PRD.md](./PRD.md) for the full design: scope, architecture, the booking state machine, guardrails, and the day-by-day plan.

## Getting started

```bash
python -m venv .venv
.venv/Scripts/activate        # .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
cp .env.example .env          # then fill in GROQ_API_KEY
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000` in Chrome, tap **Talk**, and speak. (Use `127.0.0.1`, not `localhost` — on machines running Docker Desktop or WSL2, `localhost:8000` can resolve to whatever those already have bound on `::1`/`::`, not this app.) If the mic isn't available (or you see a `network` error from Chrome's speech recognition, common on corporate/proxied networks), the text box underneath hits the same `/chat` endpoint.

## Deploying

Render or Railway: connect the repo, build command `pip install -r requirements.txt`, start command from `Procfile` (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`). Set the same env vars as `.env.example` on the host, using `GOOGLE_SERVICE_ACCOUNT_JSON` (paste the full key file content) instead of `GOOGLE_SERVICE_ACCOUNT_FILE` - most hosts have nowhere to put an actual file.

Note: SQLite storage is ephemeral on free-tier hosting (no persistent disk), so a cold start after idle time resets conversation history and any in-progress booking. Warm the service before presenting.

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
