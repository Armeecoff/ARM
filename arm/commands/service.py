"""Служебные команды: помощь, режим, стоп, память, время/дата."""
from __future__ import annotations

import re
from datetime import datetime

from arm import context
from arm.registry import ArgSpec, CommandRegistry

_MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля",
           "августа", "сентября", "октября", "ноября", "декабря"]


def register(registry: CommandRegistry) -> None:

    @registry.command(
        "помощь",
        aliases=("что умеешь", "команды", "список команд", "help"),
        description="Показать список команд",
        always_local=True,
        examples=["что умеешь"],
    )
    def help_cmd() -> str:
        return registry.help_text()

    @registry.command(
        "режим",
        aliases=("режим ии", "обычный режим", "переключись на ии",
                 "включи ии", "выключи ии", "без ии", "ии режим"),
        description="Переключить режим: обычный (скриптовый) или ИИ",
        always_local=True,
        examples=["переключись на режим ии", "обычный режим"],
    )
    def mode_cmd(text: str = "") -> str:
        a = context.get_assistant()
        t = (text or "").lower().replace("ё", "е")
        want_ai = bool(re.search(
            r"\b(ии|искусственн|gemini|gpt|умн|ai)\b", t)) and not re.search(
            r"выключ|отключ|без ии|обычн|скрипт|локальн", t)
        # «выключи ии» / «без ии» → обычный режим
        if re.search(r"(выключи|отключи|без|обычн|скрипт|локальн)", t):
            want_ai = False
        if re.search(r"(включи|переключ|включись|включить|нужен|хочу).*(ии|ai|gemini)", t) \
                or re.search(r"(ии|ai|gemini).*(режим|режиме)", t) and "обычн" not in t:
            want_ai = True
        if want_ai:
            if not a.ai:
                return ("ИИ-режим недоступен: не задан API-ключ "
                        "(config.json → ai.gemini.api_key или переменная GEMINI_API_KEY).")
            a.set_mode("ai")
            return "ИИ-режим включён. Теперь вопросы понимает Gemini."
        a.set_mode("script")
        return "Обычный режим: обрабатываю команды по скрипту, без ИИ."

    @registry.command(
        "стоп",
        aliases=("хватит", "тишина", "перестань", "остановись", "stop"),
        description="Остановить ответ помощника",
        always_local=True,
    )
    def stop_cmd() -> str:
        a = context.get_assistant()
        a.interrupt()
        return "Останавливаюсь."

    @registry.command(
        "запомни",
        aliases=("запиши в память", "запомни что", "запомни факт"),
        description="Запомнить факт о пользователе",
        args=(ArgSpec("fact", "string", "Что запомнить", rest=True),),
        examples=["запомни что я живу в Берлине"],
    )
    def remember_cmd(fact: str = "") -> str:
        fact = re.sub(r"^(что|чтобы|тот что|факт)\s+", "", fact or "").strip()
        if not fact:
            return "Что запомнить? Скажите: «запомни что ...»"
        a = context.get_assistant()
        a.memory.add_fact(fact)
        return f"Запомнил: {fact}."

    @registry.command(
        "что ты помнишь",
        aliases=("моя память", "вспомни", "какие факты"),
        description="Показать запомненные факты",
        examples=["что ты помнишь"],
    )
    def recall_cmd() -> str:
        a = context.get_assistant()
        facts = a.memory.facts()
        if not facts:
            return "Пока ничего не помню. Скажите: «запомни что ...»"
        return "Я помню:\n" + "\n".join(f"• {f}" for f in facts)

    @registry.command(
        "забудь",
        aliases=("очисти память", "удали факты"),
        description="Очистить долговременную память",
        args=(ArgSpec("fragment", "string", "Фрагмент факта или пусто — всё", rest=True),),
    )
    def forget_cmd(fragment: str = "") -> str:
        a = context.get_assistant()
        n = a.memory.forget(fragment)
        return f"Удалил записей: {n}."

    @registry.command(
        "который час",
        aliases=("сколько времени", "текущее время", "время", "часы"),
        description="Текущее время",
        always_local=True,
        examples=["который час"],
    )
    def time_cmd() -> str:
        return "Сейчас " + datetime.now().strftime("%H:%M") + "."

    @registry.command(
        "какое число",
        aliases=("сегодняшняя дата", "дата", "какой сегодня день"),
        description="Сегодняшняя дата",
        always_local=True,
    )
    def date_cmd() -> str:
        now = datetime.now()
        wd = ["понедельник", "вторник", "среда", "четверг",
              "пятница", "суббота", "воскресенье"][now.weekday()]
        return f"Сегодня {now.day} {_MONTHS[now.month - 1]}, {wd}."

    @registry.command(
        "очисти историю",
        aliases=("очистить диалог", "сбрось диалог"),
        description="Очистить историю диалога",
        always_local=True,
    )
    def clear_history_cmd() -> str:
        a = context.get_assistant()
        a.memory.clear_dialog()
        a.ai_reset()
        return "История диалога очищена."
