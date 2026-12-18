"""Подключение всех встроенных команд."""
from __future__ import annotations

from arm.registry import CommandRegistry

_LOADED = False


def load_builtin_commands(registry: CommandRegistry) -> None:
    global _LOADED
    if _LOADED:
        return
    from arm.commands import home, media, service, system, web
    for mod in (service, system, media, web, home):
        mod.register(registry)
    _LOADED = True
