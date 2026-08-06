"""The single /chat endpoint: text in, text out. Voice is handled entirely
in the browser (Web Speech STT feeds this, Web Speech TTS reads the reply).
"""
import logging

from fastapi import APIRouter, Depends

from app.config import settings
from app.core.result import Err
from app.llm.base import LLMClient
from app.llm.groq_client import GroqClient
from app.schemas import ChatRequest, ChatResponse

logger = logging.getLogger(__name__)

router = APIRouter()

SYSTEM_PROMPT = (
    "You are Sarjy, a friendly voice assistant. Keep replies short, "
    "natural to speak aloud, and to the point."
)

FALLBACK_REPLY = "Sorry, I'm having trouble thinking right now. Could you try that again?"


def get_llm_client() -> LLMClient:
    return GroqClient(api_key=settings.groq_api_key, model=settings.groq_model)


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, llm: LLMClient = Depends(get_llm_client)) -> ChatResponse:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": request.message},
    ]
    result = await llm.complete(messages)

    if isinstance(result, Err):
        logger.error("Chat request failed: %s", result.reason)
        return ChatResponse(reply=FALLBACK_REPLY)

    return ChatResponse(reply=result.value)
