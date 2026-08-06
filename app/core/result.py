"""Typed result type so external calls (LLM, and later Calendar) report
success/failure explicitly instead of raising exceptions or returning
ambiguous values. One shared type keeps the failure-handling boundary
consistent as more tool calls get added.
"""
from dataclasses import dataclass
from typing import Generic, TypeVar, Union

T = TypeVar("T")


@dataclass(frozen=True)
class Ok(Generic[T]):
    value: T


@dataclass(frozen=True)
class Err:
    reason: str


Result = Union[Ok[T], Err]
