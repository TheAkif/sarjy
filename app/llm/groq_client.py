"""Groq implementation of LLMClient. Times out, retries once, and reports
failure as a typed Err rather than raising - the caller decides what to
tell the user instead of an unhandled exception reaching them.
"""
import asyncio
import logging

from groq import AsyncGroq

from app.core.result import Err, Ok, Result
from app.llm.base import LLMClient

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 10
MAX_ATTEMPTS = 2  # one try + one retry


class GroqClient(LLMClient):
    def __init__(self, api_key: str, model: str):
        self._client = AsyncGroq(api_key=api_key)
        self._model = model

    async def complete(self, messages: list[dict[str, str]]) -> Result[str]:
        reason = "no attempts made"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                response = await asyncio.wait_for(
                    self._client.chat.completions.create(
                        model=self._model,
                        messages=messages,
                    ),
                    timeout=REQUEST_TIMEOUT_SECONDS,
                )
                text = (response.choices[0].message.content or "").strip()
                if text:
                    return Ok(text)
                reason = "empty response from LLM"
            except asyncio.TimeoutError:
                reason = "LLM request timed out"
            except Exception as exc:  # Groq SDK errors, network errors, etc.
                reason = str(exc)

            logger.warning("Groq attempt %d/%d failed: %s", attempt, MAX_ATTEMPTS, reason)

        return Err(reason)
