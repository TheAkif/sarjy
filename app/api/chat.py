"""The /chat and /history endpoints. Voice is handled entirely in the
browser (Web Speech STT feeds /chat, Web Speech TTS reads the reply);
this layer does text in, text out, with per-user history replayed into
context for cross-session memory, and every turn routed through the
booking engine so slot-filling, corrections, and off-script recovery all
happen transparently to the caller.
"""
import logging

from fastapi import APIRouter, Depends
from starlette.concurrency import run_in_threadpool

from app.booking.engine import handle_turn
from app.config import settings
from app.core.result import Err
from app.db import conversation_store
from app.llm.base import LLMClient
from app.llm.groq_client import GroqClient
from app.schemas import ChatRequest, ChatResponse, HistoryResponse

logger = logging.getLogger(__name__)

router = APIRouter()

SYSTEM_PROMPT = (
    "You are Sarjy, a friendly voice assistant that can also book meetings. "
    "Keep replies short, natural to speak aloud, and to the point. "
    "Your memory of this conversation is whatever appears above in the message "
    "history - it may not include everything that was ever said. If asked about "
    "something you don't see evidence of, say you're not sure or don't recall, "
    "rather than confidently stating it was never mentioned."
)

FALLBACK_REPLY = "Sorry, I'm having trouble thinking right now. Could you try that again?"


def get_llm_client() -> LLMClient:
    return GroqClient(api_key=settings.groq_api_key, model=settings.groq_model)


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, llm: LLMClient = Depends(get_llm_client)) -> ChatResponse:
    history = await run_in_threadpool(
        conversation_store.get_recent_messages, request.user_id, settings.history_limit
    )

    async def general_chat_reply(message: str) -> str:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *history,
            {"role": "user", "content": message},
        ]
        result = await llm.complete(messages)
        if isinstance(result, Err):
            logger.error("Chat request failed: %s", result.reason)
            return FALLBACK_REPLY
        return result.value

    reply = await handle_turn(request.user_id, request.message, general_chat_reply)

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
