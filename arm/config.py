"""Загрузка конфигурации: config.json поверх значений по умолчанию."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"

DEFAULTS: dict[str, Any] = {
    "mode": "script",
    "language": "ru",
    "ai": {
        "provider": "gemini",
        "gemini": {"api_key": "", "model": "gemini-2.5-flash"},
        "openai": {"base_url": "https://openrouter.ai/api/v1",
                   "api_key": "", "model": "google/gemini-2.0-flash-001"},
        "temperature": 0.6,
        "max_history": 20,
    },
    "stt": {
        "engine": "faster-whisper",
        "model": "small",
        "language": "ru",
        "device": "auto",
        "energy_threshold": 250,
        "silence_timeout": 1.2,
        "max_recording": 20,
    },
    "tts": {"engine": "piper", "voice_path": "voices/ru_RU-irina-medium.onnx",
            "sample_rate": 22050},
    "wake": {"enabled": True, "models": ["hey_jarvis"], "threshold": 0.5},
    "weather": {"default_city": "Frankfurt"},
    "home_assistant": {"url": "", "token": "", "light_entity": "light.living_room"},
    "plugins_dir": "plugins",
    "app_aliases": {},
    "custom_commands": [],
    "data_dir": "data",
}


def _merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: Path | str | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULTS)
    cfg_path = Path(path) if path else CONFIG_PATH
    if cfg_path.exists():
        try:
            with open(cfg_path, encoding="utf-8") as f:
                cfg = _merge(cfg, json.load(f))
        except (json.JSONDecodeError, OSError) as e:
            print(f"[АРМ] Не удалось прочитать {cfg_path}: {e}")

    # API-ключи из окружения имеют приоритет
    if os.environ.get("GEMINI_API_KEY"):
        cfg["ai"]["gemini"]["api_key"] = os.environ["GEMINI_API_KEY"]
    if os.environ.get("OPENAI_API_KEY"):
        cfg["ai"]["openai"]["api_key"] = os.environ["OPENAI_API_KEY"]

    if cfg["mode"] not in ("script", "ai"):
        cfg["mode"] = "script"
    return cfg


def data_dir(cfg: dict) -> Path:
    p = Path(cfg.get("data_dir", "data"))
    if not p.is_absolute():
        p = ROOT / p
    p.mkdir(parents=True, exist_ok=True)
    return p
