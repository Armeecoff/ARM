"""Команды из config.json → "custom_commands": shell / url / text.

Пример (не нужно писать Python):
  {"name": "vpn_on",
   "patterns": ["включи впн", "vpn on"],
   "description": "Включить VPN",
   "type": "shell",
   "run": "powershell -File C:\\vpn\\start.ps1"}
"""
from __future__ import annotations

import subprocess
import webbrowser

from arm.registry import ArgSpec, Command, CommandRegistry


def load_custom_commands(registry: CommandRegistry, items: list) -> None:
    for i, item in enumerate(items or []):
        name = (item.get("name") or "").strip()
        patterns = [p for p in (item.get("patterns") or []) if p]
        if not name or not patterns:
            continue
        typ = (item.get("type") or "shell").lower()
        run = item.get("run") or ""
        desc = item.get("description") or f"Кастомная команда {name}"

        def make(typ=typ, run=run, name=name):
            def handler(query: str = None, text: str = "") -> str:
                if typ == "url":
                    url = run.replace("{query}", query or "")
                    webbrowser.open(url)
                    return f"Открываю {url}"
                if typ == "text":
                    return run
                # shell
                cmd = run.replace("{query}", query or text or "")
                try:
                    proc = subprocess.run(
                        cmd, shell=True, capture_output=True, text=True, timeout=60)
                except subprocess.TimeoutExpired:
                    return "Команда выполнялась слишком долго."
                out = (proc.stdout or "").strip()
                err = (proc.stderr or "").strip()
                if proc.returncode != 0:
                    return f"Команда завершилась с ошибкой: {err or out or proc.returncode}"
                return out or "Готово."
            return handler

        # «загуглить X»-стиль: patterns + опциональный аргумент {query}
        has_query = "{query}" in run
        args = (ArgSpec("query", "string", "Текст после команды", rest=True),) \
            if has_query else ()
        cmd = Command(
            name=name,
            handler=make(),
            description=desc,
            aliases=tuple(patterns),
            args=args,
            examples=tuple(patterns[:3]),
        )
        try:
            registry.register(cmd)
        except ValueError as e:
            print(f"[АРМ] Кастомная команда «{name}» пропущена: {e}")
