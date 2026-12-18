#!/usr/bin/env python3
"""АРМ — голосовой помощник. Точка входа.

Режимы:
  * обычный (script) — команды распознаются по скрипту, без ИИ;
  * ИИ (ai)          — Gemini / OpenAI-совместимый API понимает речь
                       и вызывает те же локальные команды через function calling.

Примеры:
  python main.py                     # GUI (или консоль, если нет PySide6)
  python main.py --text              # консоль: печатаете команды текстом
  python main.py --command "громкость 50"
  python main.py --mode ai --text    # сразу в ИИ-режиме
  python main.py --no-wake           # без активации по ключевому слову
"""
from __future__ import annotations

import argparse
import sys


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="arm", description="АРМ — голосовой помощник (скрипт / ИИ)")
    p.add_argument("--text", action="store_true",
                   help="консольный режим (без GUI, ввод текстом)")
    p.add_argument("--command", metavar="ФРАЗА",
                   help="выполнить одну команду и выйти (для отладки)")
    p.add_argument("--mode", choices=["script", "ai"],
                   help="режим работы (по умолчанию — из config.json/памяти)")
    p.add_argument("--gui", action="store_true",
                   help="запустить GUI принудительно")
    p.add_argument("--no-wake", action="store_true",
                   help="отключить активацию по ключевому слову")
    p.add_argument("--config", metavar="ПУТЬ",
                   help="путь к config.json (по умолчанию — config.json)")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    from arm.config import load_config
    from arm.assistant import Assistant

    cfg = load_config(args.config)
    if args.mode:
        cfg["mode"] = args.mode

    try:
        assistant = Assistant(cfg)
    except Exception as e:
        print(f"[АРМ] Не удалось запустить: {e}", file=sys.stderr)
        return 1

    # одна команда и выход
    if args.command:
        reply = assistant.process(args.command)
        assistant.say(reply)
        assistant.close()
        return 0

    # текстовый режим
    if args.text:
        try:
            assistant.run_text_loop()
        finally:
            assistant.close()
        return 0

    # GUI (по умолчанию)
    try:
        from arm.gui import run_gui
    except ImportError as e:
        print(f"[АРМ] GUI недоступен ({e}).")
        print("      Для GUI и голоса установите зависимости:")
        print("      pip install -r requirements.txt")
        print("      Перехожу в консоль.")
        try:
            assistant.run_text_loop()
        finally:
            assistant.close()
        return 0
    run_gui(assistant, use_wake=not args.no_wake)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
