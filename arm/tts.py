"""Синтез речи: Piper TTS (натурный голос) с откатами на pyttsx3 / espeak / текст.

Приоритет движков (config → tts.engine):
  piper   — лучший русский голос (нужен файл модели .onnx в voices/)
  pyttsx3 — офлайн-движок Windows/SAPI
  espeak  — Linux-эспик
  none    — только печать текста
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Optional

from arm.config import ROOT


class Speaker:
    def __init__(self, cfg: dict):
        self.cfg = cfg.get("tts", {})
        self.engine = (self.cfg.get("engine") or "piper").lower()
        self._piper = None
        self._piper_error: Optional[str] = None
        self._playing = False

    # ── публичный API ──
    def say(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        print(f"АРМ: {text}")
        if self.engine == "none":
            return
        try:
            if self.engine == "piper" and self._say_piper(text):
                return
            if self._say_pyttsx3(text):
                return
            if self._say_espeak(text):
                return
        except Exception as e:
            print(f"[АРМ] Ошибка озвучки: {e}")

    def stop(self) -> None:
        """Прервать текущую озвучку (команда «стоп»)."""
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass

    # ── Piper ──
    def _voice_path(self) -> Optional[Path]:
        p = self.cfg.get("voice_path", "")
        if not p:
            return None
        path = Path(p)
        if not path.is_absolute():
            path = ROOT / path
        return path if path.exists() else None

    def _say_piper(self, text: str) -> bool:
        voice = self._voice_path()
        if voice is None:
            return False

        # 1) Python-API piper-tts
        if self._piper is None and not self._piper_error:
            try:
                from piper import PiperVoice  # type: ignore
                self._piper = PiperVoice.load(str(voice))
            except Exception:
                try:
                    from piper import Piper  # type: ignore (старый API)
                    self._piper = Piper.load(str(voice))
                except Exception as e:
                    self._piper_error = str(e)
        if self._piper is not None:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                out = Path(f.name)
            try:
                try:
                    import io
                    wav_buf = io.BytesIO()
                    self._piper.synthesize_wav(text, wav_buf) \
                        if hasattr(self._piper, "synthesize_wav") else None
                    if wav_buf.tell():
                        out.write_bytes(wav_buf.getvalue())
                    else:
                        with open(out, "wb") as fh:
                            self._piper.synthesize(text, fh)
                except TypeError:
                    with open(out, "wb") as fh:
                        self._piper.synthesize(text, fh)
                self._play_wav(out)
                return True
            except Exception as e:
                print(f"[АРМ] Ошибка Piper (python): {e}")
            finally:
                out.unlink(missing_ok=True)

        # 2) CLI piper
        if shutil.which("piper"):
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                out = Path(f.name)
            try:
                proc = subprocess.run(
                    ["piper", "--model", str(voice), "--output_file", str(out)],
                    input=text.encode("utf-8"), capture_output=True, timeout=120)
                if proc.returncode == 0 and out.exists() and out.stat().st_size > 44:
                    self._play_wav(out)
                    return True
            except Exception as e:
                print(f"[АРМ] Ошибка Piper (CLI): {e}")
            finally:
                out.unlink(missing_ok=True)
        return False

    # ── прочие движки ──
    def _say_pyttsx3(self, text: str) -> bool:
        try:
            import pyttsx3
            engine = pyttsx3.init()
            engine.setProperty("rate", 175)
            engine.say(text)
            engine.runAndWait()
            return True
        except Exception:
            return False

    def _say_espeak(self, text: str) -> bool:
        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        if not exe:
            return False
        try:
            proc = subprocess.run([exe, "-v", "ru", text],
                                  capture_output=True, timeout=60)
            return proc.returncode == 0
        except Exception:
            return False

    # ── воспроизведение wav ──
    def _play_wav(self, path: Path) -> None:
        self._playing = True
        try:
            # 1) sounddevice (нужен numpy)
            try:
                import numpy as np
                import sounddevice as sd
                with wave.open(str(path), "rb") as wf:
                    data = wf.readframes(wf.getnframes())
                    arr = np.frombuffer(data, dtype=np.int16)
                    if wf.getsampwidth() == 2 and wf.getnchannels() > 1:
                        arr = arr.reshape(-1, wf.getnchannels()).mean(axis=1).astype(np.int16)
                    sd.play(arr, samplerate=wf.getframerate())
                    sd.wait()
                return
            except Exception:
                pass
            # 2) системные плееры
            for cmd in (["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)],
                        ["aplay", "-q", str(path)],
                        ["afplay", str(path)],
                        ["powershell", "-c",
                         f"(New-Object Media.SoundPlayer '{path}').PlaySync()"]):
                if shutil.which(cmd[0]):
                    subprocess.run(cmd, capture_output=True, timeout=120)
                    return
        finally:
            self._playing = False
