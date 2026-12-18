"""Распознавание речи: faster-whisper + запись с микрофона (sounddevice).

Если библиотеки не установлены или микрофона нет — возвращается None,
и АРМ работает в текстовом режиме.
"""
from __future__ import annotations

import queue
import threading
import time
from typing import Optional

try:
    import numpy as np
except ImportError:  # без numpy распознавание речи недоступно
    np = None


class Transcriber:
    def __init__(self, cfg: dict):
        self.cfg = cfg.get("stt", {})
        self._model = None
        self._model_error: Optional[str] = None
        self._lock = threading.Lock()

    def available(self) -> bool:
        """Можно ли голосово вводить команды (микрофон + распознавание)."""
        if np is None:
            return False
        for mod in ("sounddevice", "faster_whisper"):
            try:
                __import__(mod)
            except Exception:
                return False
        return True

    # ── модель ──
    def _load_model(self):
        with self._lock:
            if self._model is not None or self._model_error:
                return self._model
            try:
                from faster_whisper import WhisperModel
                device = self.cfg.get("device", "auto")
                compute = "int8" if device != "cuda" else "float16"
                self._model = WhisperModel(self.cfg.get("model", "small"),
                                           device=device, compute_type=compute)
            except Exception as e:
                self._model_error = str(e)
                print(f"[АРМ] faster-whisper недоступен: {e}")
            return self._model

    # ── запись с микрофона ──
    def record(self, wait_timeout: float = 10.0) -> Optional[np.ndarray]:
        """Ждём начала речи, записываем до тишины. Возвращает PCM int16 16 кГц."""
        try:
            import sounddevice as sd
        except Exception as e:
            print(f"[АРМ] Микрофон недоступен: {e}")
            return None

        sr = 16000
        threshold = float(self.cfg.get("energy_threshold", 250))
        silence_timeout = float(self.cfg.get("silence_timeout", 1.2))
        max_len = float(self.cfg.get("max_recording", 20))
        q: queue.Queue = queue.Queue()

        def callback(indata, frames, time_info, status):
            q.put(bytes(indata))

        chunks: list[np.ndarray] = []
        started_at: Optional[float] = None
        last_loud = 0.0
        total = 0.0
        t0 = time.time()

        try:
            with sd.InputStream(samplerate=sr, blocksize=3000, dtype="int16",
                                channels=1, callback=callback):
                while total < max_len:
                    try:
                        raw = q.get(timeout=0.2)
                    except queue.Empty:
                        if started_at is None and time.time() - t0 > wait_timeout:
                            return None
                        continue
                    arr = np.frombuffer(raw, dtype=np.int16)
                    rms = float(np.sqrt(np.mean(np.square(arr.astype(np.float32)))))

                    if started_at is None:
                        if rms >= threshold:
                            started_at = time.time()
                            last_loud = started_at
                            chunks.append(arr)
                            total += len(arr) / sr
                        elif time.time() - t0 > wait_timeout:
                            return None
                        continue

                    chunks.append(arr)
                    total += len(arr) / sr
                    now = time.time()
                    if rms >= threshold:
                        last_loud = now
                    elif now - last_loud >= silence_timeout:
                        break
        except Exception as e:
            print(f"[АРМ] Ошибка микрофона: {e}")
            return None

        if not chunks:
            return None
        return np.concatenate(chunks)

    # ── распознавание ──
    def transcribe(self, audio: Optional[np.ndarray]) -> str:
        if audio is None or len(audio) == 0:
            return ""
        model = self._load_model()
        if model is None:
            return ""
        try:
            segments, _info = model.transcribe(
                audio,
                language=self.cfg.get("language", "ru"),
                beam_size=5,
                vad_filter=True,
            )
            return " ".join(s.text.strip() for s in segments).strip()
        except Exception as e:
            print(f"[АРМ] Ошибка распознавания: {e}")
            return ""

    def listen(self) -> str:
        """Записать и распознать. Пустая строка = речи не было."""
        return self.transcribe(self.record())
