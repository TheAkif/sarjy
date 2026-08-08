"""The booking state machine. Slot-filling, not a fixed staircase: every
turn recomputes what's missing from the four slots rather than walking a
hardcoded sequence, which is what makes out-of-order input, corrections,
and off-script interrupt-and-return all fall out of the same logic
instead of needing special cases.

Read-back and "ask for the next slot" replies are deterministic templates,
not LLM-generated - only the extraction step and off-topic detours touch
the LLM for open-ended language. That's a deliberate reliability choice:
the flow's own prompts can never hallucinate or drift off-scenario.
"""
import logging
from typing import Awaitable, Callable

from starlette.concurrency import run_in_threadpool

from app.booking.extraction import extract
from app.booking.slots import BookingSlots, format_slots
from app.config import settings
from app.core.result import Err
from app.db import flow_store
from app.guardrails import policy as guardrails
from app.tools import calendar

logger = logging.getLogger(__name__)

SLOT_QUESTIONS = {
    "title": "What should I call the meeting?",
    "date": "What date works for you?",
    "time": "What time?",
    "duration": "How long should it be?",
}

GeneralChatReply = Callable[[str], Awaitable[str]]


async def handle_turn(user_id: str, message: str, general_chat_reply: GeneralChatReply) -> str:
    """general_chat_reply answers a message with no booking context - used
    for off-topic detours and whenever there's no active flow at all.
    """
    row = flow_store.get_flow_state(user_id)
    state = row["state"] if row else "idle"
    slots = BookingSlots.from_row(row) if row else BookingSlots()

    # Guardrail layer, checked before anything else touches an LLM - see
    # app/guardrails/policy.py for why this is a pattern check rather than
    # a model call. Blocking here never drops flow state: a pending
    # booking is still reminded, same as an off-topic detour.
    if settings.guardrails_enabled:
        verdict = guardrails.check(message)
        if verdict.blocked:
            logger.warning("Guardrail blocked message (category=%s)", verdict.category)
            reply = (
                guardrails.NON_ENGLISH_REPLY
                if verdict.category == "non_english"
                else guardrails.REFUSAL
            )
            return reply + _pending_reminder(state, slots)

    # Tell extraction what the previous turn's SLOT_QUESTIONS reply actually
    # asked for - without this, a bare short reply ("Lola jenson") to "What
    # should I call the meeting?" has nothing to disambiguate it from, say,
    # an attendee name, and title never gets filled.
    expecting = slots.missing()[0] if state == "collecting" and slots.missing() else None
    extraction = await extract(message, state, slots.as_dict(), expecting=expecting)

    if extraction.intent == "cancel":
        # Extraction correctly detects "cancel" even with nothing active -
        # the bug here was this branch silently doing nothing in that case
        # (via `and state != "idle"`) and falling through to the generic
        # slot-filling path below, which reads a cancel message's empty
        # fields as the start of a brand-new booking. That phantom flow
        # would then get "cancelled" on the next turn, a real user-visible
        # lie: nothing was ever in progress, and this app can never cancel
        # an already-booked calendar event anyway (create-only, no
        # delete/update call exists), so the wording never claims that.
        if state == "idle":
            return "There's nothing in progress to cancel. Want to book something?"
        flow_store.clear_flow_state(user_id)
        return "No problem, I've cleared that in-progress booking. Let me know if you'd like to start again."

    if extraction.intent == "off_topic":
        reply = await general_chat_reply(message)
        return reply + _pending_reminder(state, slots)

    changed = bool(
        extraction.title or extraction.date or extraction.time or extraction.duration_minutes
    )
    if changed:
        slots = slots.merged_with(extraction)

    if not slots.is_complete():
        flow_store.save_flow_state(user_id, "collecting", slots)
        return _ask_for(slots.missing())

    # All four slots are filled.
    if state == "confirming" and not changed:
        if extraction.intent == "confirm":
            return await _book(user_id, slots)
        return f"Was that a yes? Here's what I have: {format_slots(slots)}. Shall I book it?"

    # Just became complete this turn, or a slot changed while confirming -
    # (re)check availability before reading it back.
    return await _confirm_with_conflict_check(user_id, slots)


async def _confirm_with_conflict_check(user_id: str, slots: BookingSlots) -> str:
    result = await run_in_threadpool(
        calendar.check_conflict, slots.date, slots.time, slots.duration_minutes
    )

    if isinstance(result, Err):
        logger.error("Conflict check failed, degrading rather than blocking: %s", result.reason)
        flow_store.save_flow_state(user_id, "confirming", slots)
        return (
            f"Here's what I have: {format_slots(slots)}. I couldn't verify availability just now - "
            "want me to book it anyway, or try again?"
        )

    conflict = result.value
    if not conflict["conflict"]:
        flow_store.save_flow_state(user_id, "confirming", slots)
        return f"Let's confirm: {format_slots(slots)}. Shall I book it?"

    if conflict["start"] is None:
        flow_store.save_flow_state(user_id, "confirming", slots)
        return (
            f"{format_slots(slots)} - that slot's taken and I couldn't find a nearby opening "
            "that day. Want to try a different time?"
        )

    slots.time = conflict["start"].strftime("%H:%M")
    flow_store.save_flow_state(user_id, "confirming", slots)
    return f"That time's taken. Nearest free slot: {format_slots(slots)}. Shall I book that instead?"


async def _book(user_id: str, slots: BookingSlots) -> str:
    result = await run_in_threadpool(
        calendar.create_event, slots.title, slots.date, slots.time, slots.duration_minutes
    )

    if isinstance(result, Err):
        logger.error("Calendar create failed: %s", result.reason)
        # Keep the slots in place - never claim it's booked, but don't
        # make the user re-enter everything for a retry either.
        flow_store.save_flow_state(user_id, "confirming", slots)
        return (
            "I wasn't able to complete the booking just now - the calendar didn't confirm it. "
            "Your details are still here, want me to try again?"
        )

    flow_store.clear_flow_state(user_id)
    return f"Booked! {format_slots(slots)} is on your calendar."


def _ask_for(missing: list[str]) -> str:
    if len(missing) == len(SLOT_QUESTIONS):
        return "Let's book that. " + SLOT_QUESTIONS[missing[0]]
    return SLOT_QUESTIONS[missing[0]]


def _pending_reminder(state: str, slots: BookingSlots) -> str:
    if state == "confirming":
        return f" By the way, I still need you to confirm: {format_slots(slots)}."
    if state == "collecting":
        missing = slots.missing()
        if missing:
            return f" By the way, I still need the {missing[0]} for your meeting."
    return ""
