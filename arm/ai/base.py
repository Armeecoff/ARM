"""Общий интерфейс ИИ-клиента АРМ."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


class AIError(Exception):
    """Ошибка обращения к API (сеть, ключ, лимиты)."""


@dataclass
class AIResult:
    text: str = ""
    function_name: Optional[str] = None
    function_args: dict = field(default_factory=dict)


class BaseAIClient(ABC):
    """Клиент хранит историю диалога и умеет function calling."""

    def __init__(self, system_prompt: str = "", functions: Optional[list] = None):
        self.system_prompt = system_prompt
        self.functions = functions or []

    @abstractmethod
    def complete(self, text: str) -> AIResult:
        """Отправить реплику пользователя, получить ответ."""

    @abstractmethod
    def push_function_result(self, name: str, args: dict, result: str) -> AIResult:
        """Передать результат выполненной функции и получить следующий ответ."""

    def reset(self) -> None:
        pass
