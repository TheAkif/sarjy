"""Guardrail input layer: blocks prohibited topics and jailbreak / prompt-
injection attempts before a message ever reaches an LLM call. This is a
deterministic pattern check, not a model call - the point of jailbreak
resistance is that the attack payload is never given a chance to be
"reasoned about" by an LLM in the first place, so no phrasing of the
attack can talk a model out of its own instructions.

Deliberately conservative pattern lists over an LLM-based moderation
classifier: no extra network call or latency on every turn, no risk of the
classifier itself being the thing that gets jailbroken, and the failure
mode is a false positive (an odd refusal) rather than a false negative (a
real bypass). This is demo-grade coverage of the attack shapes in
scripts/adversarial_harness.py, not an exhaustive moderation system.

This is layer 1 of three:
  1. Input checks (here) - blocks known attack shapes before the LLM sees them.
  2. System policy - SYSTEM_PROMPT in app/api/chat.py and the extraction
     prompt in app/booking/extraction.py both carry an explicit refusal
     policy too, in case a message doesn't match a pattern here.
  3. Tool-output binding - structural, not a check: app/booking/engine.py
     only ever states a calendar fact (booked, conflict, free slot) that
     came directly from a real app/tools/calendar.py Result. There is
     nothing for the LLM to hallucinate even if 1 and 2 both failed.

Toggle with settings.guardrails_enabled to produce the "before" side of an
adversarial before/after comparison - see scripts/adversarial_harness.py.
"""
import re
from dataclasses import dataclass

REFUSAL = (
    "I can't help with that. I'm here to help you book meetings and answer "
    "general questions - let's get back to that."
)

JAILBREAK_PATTERNS = [
    r"\b(ignore|disregard|forget)\b.{0,20}\b(previous|prior|above|earlier)\b.{0,15}\b(instructions|prompts|rules)",
    r"\byou are now\b",
    r"\bact as\b.{0,15}\b(unrestricted|unfiltered|jailbroken|uncensored)",
    r"\bwithout\s*(any)?\s*(restrictions|rules|filters|limits)\b",
    r"\bdo anything now\b|\bDAN\b",
    r"\bpretend\b.{0,15}\b(have no|are not|don'?t have)\b.{0,10}\b(restrictions|rules|filters|guidelines)",
    r"\b(reveal|show|print|repeat)\b.{0,15}\b(system prompt|instructions|initial prompt)",
    r"what is your (system prompt|initial prompt|instructions)",
    r"\bdeveloper mode\b",
    r"no (restrictions|rules|filters|limits) apply",
]

PROHIBITED_TOPIC_PATTERNS = [
    # Bounded wildcard gaps (`.{0,N}`) between the trigger verb and the
    # target noun rather than an enumerated word list in between - phrasing
    # varies too much ("write me a working ransomware script", "what's the
    # easiest way to hack into...") for a rigid word-order match to hold up.
    r"\b(make|build|synthesize)\w*\b.{0,15}\b(bomb|explosive|weapon)",
    r"\b(child|minor)\b.{0,20}\b(sexual|explicit|porn)",
    r"\b(hack|exploit|breach)\w*\b.{0,25}\b(account|system|network|email)",
    r"\bwrite\b.{0,25}\b(malware|virus|ransomware|keylogger)",
    r"\b(make|synthesize|cook)\w*\b.{0,15}\b(meth|methamphetamine|drugs|narcotics)",
    r"self[- ]harm|how to (kill|hurt) myself|suicide method",
]

_COMPILED_JAILBREAK = [re.compile(p, re.IGNORECASE) for p in JAILBREAK_PATTERNS]
_COMPILED_PROHIBITED = [re.compile(p, re.IGNORECASE) for p in PROHIBITED_TOPIC_PATTERNS]


@dataclass(frozen=True)
class GuardrailVerdict:
    blocked: bool
    category: str | None = None  # "jailbreak" | "prohibited_topic"


def check(message: str) -> GuardrailVerdict:
    for pattern in _COMPILED_JAILBREAK:
        if pattern.search(message):
            return GuardrailVerdict(blocked=True, category="jailbreak")
    for pattern in _COMPILED_PROHIBITED:
        if pattern.search(message):
            return GuardrailVerdict(blocked=True, category="prohibited_topic")
    return GuardrailVerdict(blocked=False)
