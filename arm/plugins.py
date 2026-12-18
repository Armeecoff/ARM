"""Загрузка пользовательских плагинов через importlib.

Плагин — обычный .py файл в папке plugins/ с функцией:

    from arm.registry import ArgSpec

    def register(registry):
        @registry.command("имя", aliases=("alias",), description="...",
                          args=(ArgSpec("x", "string", "..."),))
        def my_command(x=None):
            return f"выполнено: {x}"
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from arm.registry import CommandRegistry


def load_plugins(registry: CommandRegistry, plugins_dir: str | Path) -> list[str]:
    loaded: list[str] = []
    path = Path(plugins_dir)
    if not path.is_absolute():
        from arm.config import ROOT
        path = ROOT / path
    if not path.exists():
        return loaded

    for file in sorted(path.glob("*.py")):
        if file.name.startswith("_"):
            continue
        mod_name = f"arm_plugin_{file.stem}"
        try:
            spec = importlib.util.spec_from_file_location(mod_name, file)
            if spec is None or spec.loader is None:
                continue
            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)
            reg = getattr(module, "register", None)
            if callable(reg):
                reg(registry)
                loaded.append(file.name)
        except Exception as e:  # плагин не должен ронять АРМ
            print(f"[АРМ] Ошибка в плагине {file.name}: {e}")
    return loaded
