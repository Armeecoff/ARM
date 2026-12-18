"""Клиент OpenAI-совместимого API (OpenAI, OpenRouter, Ollama, LM Studio...)."""
from __future__ import annotations

from typing import Optional

from arm.ai.base import AIError, AIResult, BaseAIClient
from arm.http import HttpError, post_json


class OpenAICompatClient(BaseAIClient):
    def __init__(self, base_url: str, api_key: str, model: str,
                 system_prompt: str = "", functions: Optional[list] = None,
                 temperature: float = 0.6, max_tokens: int = 1024,
                 seed_history: Optional[list] = None):
        super().__init__(system_prompt, functions)
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.messages: list[dict] = []
        if system_prompt:
            self.messages.append({"role": "system", "content": system_prompt})
        for m in (seed_history or []):
            role = "assistant" if m.get("role") == "assistant" else "user"
            self.messages.append({"role": role, "content": m["text"]})

    # ── конвертация наших функций в OpenAI-tools ──
    def _tools(self) -> list[dict]:
        tools = []
        for f in self.functions:
            tools.append({
                "type": "function",
                "function": {
                    "name": f["name"],
                    "description": f.get("description", ""),
                    "parameters": f.get("parameters",
                                        {"type": "object", "properties": {}}),
                },
            })
        return tools

    # ── публичный API ──
    def complete(self, text: str) -> AIResult:
        self.messages.append({"role": "user", "content": text})
        return self._post()

    def push_function_result(self, name: str, args: dict, result: str) -> AIResult:
        # содержимое ассистента с tool_calls уже должно быть в messages
        self.messages.append({
            "role": "tool",
            "tool_call_id": getattr(self, "_pending_call_id", name),
            "name": name,
            "content": str(result),
        })
        return self._post()

    def reset(self) -> None:
        sys_msgs = [m for m in self.messages if m["role"] == "system"]
        self.messages = sys_msgs

    # ── внутреннее ──
    def _post(self) -> AIResult:
        payload: dict = {
            "model": self.model,
            "messages": self.messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if self.functions:
            payload["tools"] = self._tools()

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        try:
            data = post_json(self.url, payload, headers=headers, timeout=90)
        except HttpError as e:
            if e.status in (401, 403):
                raise AIError("Неверный API-ключ.") from None
            if e.status == 429:
                raise AIError("Лимит запросов исчерпан, попробуйте позже.") from None
            raise AIError(f"Ошибка API: {e}") from None
        except ConnectionError as e:
            raise AIError(str(e)) from None

        if "error" in data:
            raise AIError(str(data["error"]))

        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError):
            raise AIError("Пустой ответ от API.") from None

        tool_calls = msg.get("tool_calls") or []
        if tool_calls:
            # запоминаем реплику ассистента с tool_calls
            self.messages.append({"role": "assistant", "content": msg.get("content") or "",
                                  "tool_calls": tool_calls})
            tc = tool_calls[0]
            self._pending_call_id = tc.get("id", "")
            import json as _json
            try:
                args = _json.loads(tc["function"].get("arguments") or "{}")
            except _json.JSONDecodeError:
                args = {}
            return AIResult(text=msg.get("content") or "",
                            function_name=tc["function"].get("name"),
                            function_args=args)

        content = (msg.get("content") or "").strip()
        self.messages.append({"role": "assistant", "content": content})
        return AIResult(text=content)
