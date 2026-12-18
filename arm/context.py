"""Глобальная ссылка на текущий экземпляр АРМ (для команд и плагинов)."""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from arm.assistant import Assistant

_current: Optional["Assistant"] = None


def set_assistant(a: "Assistant") -> None:
    global _current
    _current = a


def get_assistant() -> "Assistant":
    if _current is None:
        raise RuntimeError("АРМ ещё не инициализирован")
    return _current
