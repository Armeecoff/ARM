"""Активация по ключевому слову: openWakeWord («АРМ» / hey_jarvis).

Если openWakeWord или микрофон недоступны — возвращает None,
и АРМ переключается на режим нажатия Enter (push-to-talk).
"""
from __future__ import annotations

import queue
import threading
from typing import Callable, Optional


class WakeWord:
    def __init__(self, cfg: dict):
        self.cfg = cfg.get("wake", {})
        self.enabled = bool(self.cfg.get("enabled", True))
        self.models = list(self.cfg.get("models") or ["hey_jarvis"])
        self.threshold = float(self.cfg.get("threshold", 0.5))
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._available: Optional[bool] = None

    def check_available(self) -> bool:
        if self._available is not None:
            return self._available
        if not self.enabled:
            self._available = False
            return False
        try:
            __import__("sounddevice")
            __import__("openwakeword.model")
            self._available = True
        except Exception as e:
            print(f"[АРМ] Ключевое слово недоступно: {e}.")
            print("      Установите: python -m pip install openwakeword "
                  "(см. подсказку выше с точным путём Python).")
            print("      Без него работает кнопка «Голос» и Enter в консоли.")
            self._available = False
        return self._available

    def start(self, on_wake: Callable[[], None]) -> bool:
        """Фоновый слушатель. on_wake() вызывается при срабатывании."""
        if not self.check_available():
            return False
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, args=(on_wake,), daemon=True, name="arm-wake")
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop.set()

    # ── основной цикл ──
    def _loop(self, on_wake: Callable[[], None]) -> None:
        import numpy as np
        import sounddevice as sd
        from openwakeword.model import Model

        try:
            model = Model(wakeword_models=self.models)
        except Exception as e:
            print(f"[АРМ] Не удалось загрузить модели ключевых слов: {e}")
            return

        q: queue.Queue = queue.Queue()

        def callback(indata, frames, time_info, status):
            q.put(bytes(indata))

        cooldown_until = 0.0
        import time
        print(f"[АРМ] Слушаю ключевое слово: {', '.join(self.models)} …")
        try:
            with sd.InputStream(samplerate=16000, blocksize=1600, dtype="int16",
                                channels=1, callback=callback):
                while not self._stop.is_set():
                    try:
                        raw = q.get(timeout=0.3)
                    except queue.Empty:
                        continue
                    audio = np.frombuffer(raw, dtype=np.int16)
                    try:
                        scores = model.predict(audio)
                    except Exception:
                        continue
                    best = max(scores.values()) if scores else 0.0
                    now = time.time()
                    if best >= self.threshold and now >= cooldown_until:
                        cooldown_until = now + 3.0  # антидребезг
                        try:
                            on_wake()
                        except Exception as e:
                            print(f"[АРМ] Ошибка пробуждения: {e}")
        except Exception as e:
            print(f"[АРМ] Ошибка слушателя: {e}")
