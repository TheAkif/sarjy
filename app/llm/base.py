"""Provider-agnostic LLM interface, so the backing model can be swapped
(e.g. Groq -> Gemini/SambaNova) without touching call sites.
"""
from abc import ABC, abstractmethod

from app.core.result import Result


class LLMClient(ABC):
    @abstractmethod
    async def complete(self, messages: list[dict[str, str]]) -> Result[str]:
        """Return the assistant's reply, or Err with a human-readable reason."""
        raise NotImplementedError
