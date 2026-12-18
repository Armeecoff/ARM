"""Пример плагина АРМ.

Скопируйте файл, переименуйте и напишите свои команды.
Плагин подключается автоматически при запуске (importlib).

Доступные декораторы аргументов (arm.registry.ArgSpec):
    ArgSpec("имя", "string"|"integer"|"number"|"boolean",
            "описание", required=False, rest=False, default=None)
rest=True — аргумент забирает весь остаток фразы («запиши купить хлеб» → «купить хлеб»).
"""
from __future__ import annotations

from arm.registry import ArgSpec


def register(registry):
    @registry.command(
        "приветствие",
        aliases=("скажи привет", "поприветствуй"),
        description="Пример: поздороваться по имени",
        args=(ArgSpec("name", "string", "Имя", rest=True, default="друг"),),
        examples=["приветствие Саша"],
    )
    def hello(name: str = None) -> str:
        return f"Привет, {name or 'друг'}! Я АРМ."

    @registry.command(
        "калькулятор",
        aliases=("посчитай", "вычисли"),
        description="Пример: сложить два числа",
        args=(
            ArgSpec("a", "number", "Первое число", required=True),
            ArgSpec("b", "number", "Второе число", required=True),
        ),
        examples=["калькулятор 12 30"],
    )
    def calc(a=None, b=None) -> str:
        def fmt(x):
            return int(x) if float(x).is_integer() else x
        return f"{fmt(a)} + {fmt(b)} = {fmt(a + b)}"
