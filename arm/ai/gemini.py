"""Клиент Google Gemini (REST API v1beta, с function calling)."""
from __future__ import annotations

from typing import Optional

from arm.ai.base import AIError, AIResult, BaseAIClient
from arm.http import HttpError, post_json

API_BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiClient(BaseAIClient):
    def __init__(self, api_key: str, model: str = "gemini-2.5-flash",
                 system_prompt: str = "", functions: Optional[list] = None,
                 temperature: float = 0.6, max_tokens: int = 1024,
                 seed_history: Optional[list] = None):
        super().__init__(system_prompt, functions)
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        # история в формате Gemini: {"role": "user"|"model", "parts": [...]}
        self.history: list[dict] = []
        if seed_history:
            for m in seed_history:
                role = "model" if m.get("role") == "assistant" else "user"
                self.history.append({"role": role, "parts": [{"text": m["text"]}]})

    # ── публичный API ──
    def complete(self, text: str) -> AIResult:
        self.history.append({"role": "user", "parts": [{"text": text}]})
        return self._post()

    def push_function_result(self, name: str, args: dict, result: str) -> AIResult:
        self.history.append({
            "role": "user",
            "parts": [{
                "functionResponse": {
                    "name": name,
                    "response": {"result": result},
                }
            }],
        })
        return self._post()

    def reset(self) -> None:
        self.history.clear()

    # ── внутреннее ──
    def _post(self) -> AIResult:
        body: dict = {
            "contents": self.history,
            "generationConfig": {
                "temperature": self.temperature,
                "maxOutputTokens": self.max_tokens,
            },
        }
        if self.system_prompt:
            body["systemInstruction"] = {"parts": [{"text": self.system_prompt}]}
        if self.functions:
            body["tools"] = [{"functionDeclarations": self.functions}]

        url = f"{API_BASE}/models/{self.model}:generateContent"
        try:
            data = post_json(url, body,
                             headers={"x-goog-api-key": self.api_key},
                             timeout=90)
        except HttpError as e:
            if e.status == 400 and "API key" in e.body:
                raise AIError("Неверный API-ключ Gemini.") from None
            if e.status == 429:
                raise AIError("Лимит запросов Gemini исчерпан, попробуйте позже.") from None
            raise AIError(f"Ошибка Gemini API: {e}") from None
        except ConnectionError as e:
            raise AIError(str(e)) from None

        if "error" in data:
            raise AIError(f"Gemini: {data['error'].get('message', 'ошибка')}")

        candidates = data.get("candidates") or []
        if not candidates:
            raise AIError("Gemini вернул пустой ответ.")
        cand = candidates[0]
        parts = (cand.get("content") or {}).get("parts") or []

        # запоминаем реплику модели в истории
        if parts:
            self.history.append({"role": "model", "parts": parts})

        text = "".join(p.get("text", "") for p in parts if "text" in p)
        for p in parts:
            fc = p.get("functionCall")
            if fc:
                return AIResult(text=text,
                                function_name=fc.get("name"),
                                function_args=dict(fc.get("args") or {}))
        return AIResult(text=text.strip())
