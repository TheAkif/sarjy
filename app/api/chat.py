"""The /chat and /history endpoints. Voice is handled entirely in the
browser (Web Speech STT feeds /chat, Web Speech TTS reads the reply);
this layer just does text in, text out, with per-user history replayed
into context for cross-session memory.
"""
import logging

from fastapi import APIRouter, Depends
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.core.result import Err
from app.db import conversation_store
from app.llm.base import LLMClient
from app.llm.groq_client import GroqClient
from app.schemas import ChatRequest, ChatResponse, HistoryResponse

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
    history = await run_in_threadpool(
        conversation_store.get_recent_messages, request.user_id, settings.history_limit
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *history,
        {"role": "user", "content": request.message},
    ]
    result = await llm.complete(messages)

    if isinstance(result, Err):
        logger.error("Chat request failed: %s", result.reason)
        reply = FALLBACK_REPLY
    else:
        reply = result.value

    # Persist what actually happened, including a fallback reply - the
    # history should reflect the real conversation, not a cleaned-up
    # version of it.
    await run_in_threadpool(conversation_store.append_message, request.user_id, "user", request.message)
    await run_in_threadpool(conversation_store.append_message, request.user_id, "assistant", reply)

    return ChatResponse(reply=reply)


@router.get("/history", response_model=HistoryResponse)
async def history(user_id: str) -> HistoryResponse:
    messages = await run_in_threadpool(
        conversation_store.get_recent_messages, user_id, settings.history_limit
    )
    return HistoryResponse(messages=messages)
