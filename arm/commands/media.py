"""Медиа-команды: управление музыкой (pyautogui, медиа-клавиши)."""
from __future__ import annotations

from arm.registry import CommandRegistry


def _press(*keys: str) -> str:
    try:
        import pyautogui
    except Exception as e:
        return f"Управление музыкой недоступно: {e}"
    try:
        pyautogui.press(list(keys))
        return "Готово."
    except Exception as e:
        return f"Не получилось: {e}"


def register(registry: CommandRegistry) -> None:

    @registry.command(
        "пауза",
        aliases=("играй", "продолжи", "воспроизведи", "пауза музыка",
                 "поставь на паузу", "play"),
        description="Пауза / воспроизведение музыки",
        examples=["пауза", "играй"],
    )
    def play_pause_cmd() -> str:
        return _press("playpause")

    @registry.command(
        "следующий трек",
        aliases=("дальше", "следующая песня", "следующий трек",
                 "nexttrack", "вперёд"),
        description="Следующий трек",
    )
    def next_cmd() -> str:
        return _press("nexttrack")

    @registry.command(
        "предыдущий трек",
        aliases=("назад", "предыдущая песня", "прошлый трек",
                 "prevtrack", "перемотай назад"),
        description="Предыдущий трек",
    )
    def prev_cmd() -> str:
        return _press("prevtrack")

    @registry.command(
        "останови музыку",
        aliases=("выключи музыку", "стоп музыка", "выключи плеер"),
        description="Остановить воспроизведение",
    )
    def stop_music_cmd() -> str:
        return _press("stop")
