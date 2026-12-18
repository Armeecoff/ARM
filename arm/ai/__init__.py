"""АРМ-ИИ: клиенты (Gemini и OpenAI-совместимый API)."""
from arm.ai.base import AIError, AIResult, BaseAIClient
from arm.ai.gemini import GeminiClient
from arm.ai.openai_compat import OpenAICompatClient

__all__ = ["AIError", "AIResult", "BaseAIClient", "GeminiClient",
           "OpenAICompatClient"]
