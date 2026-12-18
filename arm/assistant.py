"""Ядро АРМ: два режима (скриптовый / ИИ), обработка команд, озвучка, микрофон."""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Callable, Optional

from arm import context
from arm.ai import AIError, BaseAIClient, GeminiClient, OpenAICompatClient
from arm.commands import load_builtin_commands
from arm.config import data_dir
from arm.custom import load_custom_commands
from arm.memory import Memory
from arm.plugins import load_plugins
from arm.registry import registry as global_registry
from arm.stt import Transcriber
from arm.tts import Speaker
from arm.wake import WakeWord

EventCallback = Callable[[str, object], None]  # (kind, payload)

SYSTEM_PROMPT = """Ты — АРМ, голосовой помощник пользователя. Ты работаешь на его компьютере и выполняешь действия через предоставленные функции.

Правила:
- Отвечай всегда по-русски, коротко (1–3 предложения), живым голосом: без markdown, без эмодзи, без списков и заголовков — ответ произносится вслух.
- Если пользователь просит действие (громкость, музыка, окна, поиск, погода, умный дом, запуск программы) — вызови нужную функцию, не отвечай текстом вместо действия.
- Когда получил результат функции — коротко сообщи итог пользователю.
- Не выдумывай результаты функций; если функция вернула ошибку, честно скажи об этом.
- Помни факты из долговременной памяти и учитывай их в ответах.
- Если просят «помощь» или список команд — перечисли основные возможности кратко.

Текущие дата и время: {now}.
Факты из долговременной памяти: {facts}."""


class Assistant:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.events: list[EventCallback] = []
        self._stop_speaking = threading.Event()

        # память и режим
        self.memory = Memory(data_dir(cfg) / "arm.db")
        saved_mode = self.memory.get_state("mode")
        self.mode: str = saved_mode if saved_mode in ("script", "ai") \
            else cfg.get("mode", "script")

        # команды: встроенные + из config.json + плагины
        self.registry = global_registry
        load_builtin_commands(self.registry)
        load_custom_commands(self.registry, cfg.get("custom_commands"))
        self.plugins = load_plugins(self.registry, cfg.get("plugins_dir", "plugins"))

        # речь
        self.speaker = Speaker(cfg)
        self.transcriber = Transcriber(cfg)
        self.wake = WakeWord(cfg)

        # ИИ (создаём сразу, если есть ключ — но режим может быть скриптовым)
        self.ai: Optional[BaseAIClient] = self._make_ai()

        context.set_assistant(self)

    # ─────────────────── события (для GUI/консоли) ───────────────────
    def on_event(self, cb: EventCallback) -> None:
        self.events.append(cb)

    def _emit(self, kind: str, payload) -> None:
        for cb in list(self.events):
            try:
                cb(kind, payload)
            except Exception:
                pass

    # ─────────────────── режимы ───────────────────
    def set_mode(self, mode: str) -> None:
        if mode not in ("script", "ai"):
            return
        if mode == "ai" and self.ai is None:
            self._emit("log", "ИИ недоступен: нет API-ключа.")
            return
        self.mode = mode
        self.memory.set_state("mode", mode)
        self._emit("state", mode)
        self._emit("log", "Режим: " + ("ИИ (Gemini)" if mode == "ai"
                                       else "обычный (по скрипту)"))

    def _make_ai(self) -> Optional[BaseAIClient]:
        ai_cfg = self.cfg.get("ai", {})
        provider = (ai_cfg.get("provider") or "gemini").lower()
        functions = self.registry.function_declarations()
        seed = self._normalize_seed(
            self.memory.dialog(int(ai_cfg.get("max_history", 20))))
        temp = float(ai_cfg.get("temperature", 0.6))
        try:
            if provider == "gemini":
                key = (ai_cfg.get("gemini", {}).get("api_key") or "").strip()
                if not key:
                    return None
                return GeminiClient(
                    api_key=key,
                    model=ai_cfg.get("gemini", {}).get("model", "gemini-2.5-flash"),
                    system_prompt="", functions=functions,
                    temperature=temp, seed_history=seed)
            key = (ai_cfg.get("openai", {}).get("api_key") or "").strip()
            base = ai_cfg.get("openai", {}).get("base_url") or ""
            if not key and "localhost" not in base and "127.0.0.1" not in base:
                return None
            return OpenAICompatClient(
                base_url=base, api_key=key,
                model=ai_cfg.get("openai", {}).get("model", ""),
                system_prompt="", functions=functions,
                temperature=temp, seed_history=seed)
        except Exception as e:
            print(f"[АРМ] Не удалось создать ИИ-клиент: {e}")
            return None

    @staticmethod
    def _normalize_seed(rows: list[dict]) -> list[dict]:
        """История для API: начинается с user, без двух одинаковых ролей подряд."""
        seed: list[dict] = []
        for m in rows:
            role = "assistant" if m.get("role") == "assistant" else "user"
            if seed and seed[-1]["role"] == role:
                seed[-1]["text"] += " " + m.get("text", "")
            else:
                seed.append({"role": role, "text": m.get("text", "")})
        while seed and seed[0]["role"] != "user":
            seed.pop(0)
        return seed

    def ai_reset(self) -> None:
        if self.ai:
            self.ai.reset()

    # ─────────────────── обработка реплики ───────────────────
    def process(self, text: str) -> str:
        text = (text or "").strip()
        if not text:
            return ""
        self._emit("user", text)
        self.memory.add_dialog("user", text)

        m = self.registry.match(text)
        local_first = (self.mode != "ai" or self.ai is None
                       or (m is not None and m.command.always_local))

        reply = ""
        if local_first:
            reply = self._script_process(text, m)
        else:
            try:
                self._emit("state", "thinking")
                reply = self._ai_process(text)
            except AIError as e:
                self._emit("log", f"ИИ недоступен ({e}) — перевёл на скриптовую обработку.")
                reply = self._script_process(text, self.registry.match(text))

        reply = reply or "Готово."
        self.memory.add_dialog("assistant", reply)
        self._emit("assistant", reply)
        return reply

    def _script_process(self, text: str, m=None) -> str:
        m = m if m is not None else self.registry.match(text)
        if m is None:
            if self.mode == "ai":
                return "Не понял команду."
            return ("Не понял команду. Скажите «помощь», чтобы увидеть список, "
                    "или переключитесь в режим ИИ: «режим ии».")
        try:
            self._emit("state", "working")
            return self.registry.execute_match(m)
        except Exception as e:
            return f"Ошибка выполнения: {e}"

    def _ai_process(self, text: str) -> str:
        if self.ai is None:
            return self._script_process(text)
        # обновляем системный промпт (время и память — актуальные)
        self.ai.system_prompt = SYSTEM_PROMPT.format(
            now=datetime.now().strftime("%d.%m.%Y %H:%M"),
            facts="; ".join(self.memory.facts()) or "нет",
        )
        res = self.ai.complete(text)
        for _ in range(5):  # защита от зацикливания функций
            if not res.function_name:
                break
            out = self._run_function(res.function_name, res.function_args)
            res = self.ai.push_function_result(res.function_name,
                                               res.function_args, out)
        return res.text.strip()

    def _run_function(self, name: str, args: dict) -> str:
        self._emit("log", f"⚙ {name}({', '.join(f'{k}={v}' for k, v in args.items())})")
        try:
            return self.registry.execute(name, args)
        except Exception as e:
            return f"Ошибка выполнения: {e}"

    # ─────────────────── озвучка ───────────────────
    def say(self, text: str) -> None:
        if not text:
            return
        self._emit("state", "speaking")
        self._stop_speaking.clear()
        self.speaker.say(text)
        self._emit("state", "idle")

    def interrupt(self) -> None:
        self._stop_speaking.set()
        self.speaker.stop()
        self._emit("state", "idle")

    # ─────────────────── голос ───────────────────
    def listen_once(self) -> str:
        """Одна запись с микрофона → распознавание."""
        self._emit("state", "listening")
        try:
            text = self.transcriber.listen()
        finally:
            self._emit("state", "idle")
        return text or ""

    def handle_voice(self) -> None:
        """Записать → распознать → обработать → озвучить."""
        text = self.listen_once()
        if not text:
            self._emit("log", "Речь не распознана.")
            return
        self.say(self.process(text))

    def start_wake(self, on_wake: Callable[[], None]) -> bool:
        return self.wake.start(on_wake)

    # ─────────────────── текстовый режим ───────────────────
    def run_text_loop(self) -> None:
        mode_name = "ИИ" if self.mode == "ai" else "обычный"
        print(f"АРМ запущена (режим: {mode_name}).")
        print("Пишите команду текстом. Пустая строка (Enter) — голосовой ввод.")
        print("Команда «помощь» — список команд, «выход» — выйти.")
        voice_ok = self.transcriber.available()
        if not voice_ok:
            print("[Голос] Микрофон/распознавание не настроены: "
                  "pip install -r requirements.txt")
        if self.ai is None and self.mode == "ai":
            print("[АРМ] API-ключ не задан — работаю в скриптовом режиме.")
            self.mode = "script"
        while True:
            try:
                line = input("Вы: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nАРМ: до встречи!")
                break
            if not line:
                # пустая строка → голосовой ввод
                if voice_ok:
                    self._console_voice()
                else:
                    print("[Голос] Установите зависимости: "
                          "pip install -r requirements.txt")
                continue
            if line.lower() in ("выход", "exit", "quit", "q"):
                print("АРМ: до встречи!")
                break
            reply = self.process(line)
            self.say(reply)

    def _console_voice(self) -> None:
        """Одна голосовая реплика в консольном режиме (Enter → говорите)."""
        print("Слушаю… говорите")
        text = self.listen_once()
        if not text:
            print("[АРМ] Речь не распознана или микрофон недоступен.")
            return
        print(f"Вы (голос): {text}")
        self.say(self.process(text))

    def close(self) -> None:
        self.wake.stop()
        self.memory.close()
