"""app/llm/groq_client.py - the resilience boundary. This wraps every LLM
call so a failure is a typed Err the caller can degrade on, never an
exception reaching the user - these tests exist specifically to prove
that promise under failure, not just confirm the happy path works.

The Groq SDK client is swapped out on the instance after construction
(GroqClient._client is a plain instance attribute) rather than patching
the import, since that's simpler and just as effective here.
"""
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.result import Err, Ok
from app.llm.groq_client import MAX_ATTEMPTS, GroqClient


def make_response(text: str):
    response = MagicMock()
    response.choices[0].message.content = text
    return response


@pytest.fixture
def client():
    return GroqClient(api_key="fake", model="fake-model")


async def test_success_on_first_attempt_returns_ok(client):
    client._client.chat.completions.create = AsyncMock(return_value=make_response("hello"))
    result = await client.complete([{"role": "user", "content": "hi"}])
    assert isinstance(result, Ok)
    assert result.value == "hello"
    assert client._client.chat.completions.create.call_count == 1


async def test_retries_once_then_succeeds(client):
    client._client.chat.completions.create = AsyncMock(
        side_effect=[Exception("transient network error"), make_response("recovered")]
    )
    result = await client.complete([{"role": "user", "content": "hi"}])
    assert isinstance(result, Ok)
    assert result.value == "recovered"
    assert client._client.chat.completions.create.call_count == 2


async def test_fails_both_attempts_returns_err_not_exception(client):
    client._client.chat.completions.create = AsyncMock(side_effect=Exception("down"))
    result = await client.complete([{"role": "user", "content": "hi"}])
    assert isinstance(result, Err)
    assert client._client.chat.completions.create.call_count == MAX_ATTEMPTS


async def test_empty_response_is_treated_as_failure_and_retried(client):
    client._client.chat.completions.create = AsyncMock(
        side_effect=[make_response(""), make_response("real reply")]
    )
    result = await client.complete([{"role": "user", "content": "hi"}])
    assert isinstance(result, Ok)
    assert result.value == "real reply"


async def test_always_empty_response_returns_err(client):
    client._client.chat.completions.create = AsyncMock(return_value=make_response(""))
    result = await client.complete([{"role": "user", "content": "hi"}])
    assert isinstance(result, Err)


async def test_slow_response_actually_times_out_via_wait_for(client, monkeypatch):
    """A genuine timeout, not just a raised exception shaped like one - the
    mock call is slower than the (patched, tiny) timeout, so this exercises
    the real asyncio.wait_for path in complete(), not a shortcut around it.
    """
    import asyncio

    async def slow(*args, **kwargs):
        await asyncio.sleep(1)
        return make_response("too late")

    client._client.chat.completions.create = AsyncMock(side_effect=slow)
    monkeypatch.setattr("app.llm.groq_client.REQUEST_TIMEOUT_SECONDS", 0.05)
    result = await client.complete([{"role": "user", "content": "hi"}])
    assert isinstance(result, Err)
    assert "timed out" in result.reason.lower()
