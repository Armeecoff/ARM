"""Системный трей АРМ (pystray) — отдельный модуль для консольного запуска.

В GUI-режиме трей создаётся внутри arm/gui.py; здесь — обёртка,
которую можно использовать и без окна (например, в headless-режиме).
"""
from __future__ import annotations

import threading
from typing import Callable, Optional

from arm.registry import CommandRegistry  # noqa: F401  (документация импорта)


def make_tray(on_show: Callable[[], None],
              on_quit: Callable[[], None],
              get_mode: Callable[[], str],
              set_mode: Callable[[str], None]):
    """Создать иконку в трее. Возвращает объект icon или None."""
    try:
        import pystray
        from PIL import Image, ImageDraw
    except Exception as e:
        print(f"[АРМ] pystray/Pillow не установлены: {e}")
        return None

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((4, 4, 60, 60), fill=(59, 130, 246, 255))
    d.ellipse((16, 16, 48, 48), fill=(30, 60, 120, 255))
    d.rectangle((28, 26, 36, 38), fill=(255, 255, 255, 230))

    def _show(icon, item):
        on_show()

    def _quit(icon, item):
        icon.stop()
        on_quit()

    def _mode(icon, item):
        set_mode("script" if get_mode() == "ai" else "ai")

    menu = pystray.Menu(
        pystray.MenuItem("Показать АРМ", _show, default=True),
        pystray.MenuItem("Режим ИИ", _mode, checked=lambda _: get_mode() == "ai"),
        pystray.MenuItem("Выход", _quit),
    )
    return pystray.Icon("arm", img, "АРМ", menu)


def run_tray(icon) -> Optional[threading.Thread]:
    """Запустить трей в фоновом потоке."""
    if icon is None:
        return None
    t = threading.Thread(target=icon.run, daemon=True, name="arm-tray")
    t.start()
    return t
