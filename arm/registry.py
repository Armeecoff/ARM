"""Реестр команд АРМ.

Каждая команда описывается декоратором и может быть вызвана:
  * в скриптовом режиме — сопоставлением текста (aliases / нечёткое совпадение);
  * в ИИ-режиме — как «функция» для Gemini / OpenAI-совместимого API.

Как добавить свою команду (три способа):
  1. config.json → "custom_commands" (запуск программы, URL, фраза);
  2. плагин в папке plugins/ (модуль с функцией register(registry));
  3. прямо в коде: @registry.command(...) в arm/commands/*.py
"""
from __future__ import annotations

import difflib
import inspect
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

# ─────────────────────────── транслит ───────────────────────────
_CYR2LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def slugify(name: str) -> str:
    """Имя функции для ИИ: только латиница/цифры/подчёркивания."""
    out = []
    for ch in name.lower().replace("ё", "е"):
        if ch in _CYR2LAT:
            out.append(_CYR2LAT[ch])
        elif ch.isascii() and ch.isalnum():
            out.append(ch)
        else:
            out.append("_")
    s = re.sub(r"_+", "_", "".join(out)).strip("_")
    if not s or not s[0].isalpha():
        s = "cmd_" + s
    return s[:64]


# ─────────────────────── нормализация текста ────────────────────
_PUNCT_RE = re.compile(r"[^\w\s%-]+")


def normalize(text: str) -> str:
    t = (text or "").lower().replace("ё", "е")
    t = _PUNCT_RE.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


# ───────────────────── числа (цифры и словами) ──────────────────
_NUM_WORDS: dict[str, float] = {
    "ноль": 0, "один": 1, "одна": 1, "одно": 1, "два": 2, "две": 2,
    "три": 3, "четыре": 4, "пять": 5, "шесть": 6, "семь": 7, "восемь": 8,
    "девять": 9, "десять": 10, "одиннадцать": 11, "двенадцать": 12,
    "тринадцать": 13, "четырнадцать": 14, "пятнадцать": 15,
    "шестнадцать": 16, "семнадцать": 17, "восемнадцать": 18,
    "девятнадцать": 19, "двадцать": 20, "тридцать": 30, "сорок": 40,
    "пятьдесят": 50, "шестьдесят": 60, "семьдесят": 70, "восемьдесят": 80,
    "девяносто": 90, "сто": 100, "полтора": 1.5, "полторы": 1.5,
}

_FILLERS = {"пожалуйста", "ну", "вот", "эй", "давай", "давайте"}


def find_number(text: str) -> Optional[float]:
    """Первое число в тексте: цифры или сумма числовых слов («двадцать пять» = 25)."""
    m = re.search(r"-?\d+(?:[.,]\d+)?", text)
    if m:
        return float(m.group(0).replace(",", "."))
    total, found = 0.0, False
    for w in normalize(text).split():
        if w in _NUM_WORDS:
            total += _NUM_WORDS[w]
            found = True
    return total if found else None


# ─────────────────────────── типы ───────────────────────────────
@dataclass
class ArgSpec:
    name: str
    type: str = "string"          # string | integer | number | boolean
    description: str = ""
    required: bool = False
    rest: bool = False            # забрать весь остаток фразы
    default: Any = None

    def json_schema(self) -> dict:
        t = {"string": "string", "integer": "integer",
             "number": "number", "boolean": "boolean"}.get(self.type, "string")
        return {"type": t, "description": self.description or self.name}


@dataclass
class Match:
    command: "Command"
    alias: str
    score: float
    text: str                      # исходный текст пользователя


@dataclass
class Command:
    name: str
    handler: Callable
    description: str = ""
    aliases: tuple = ()
    args: tuple = ()
    examples: tuple = ()
    always_local: bool = False     # выполняется локально даже в ИИ-режиме
    hidden: bool = False

    @property
    def slug(self) -> str:
        return slugify(self.name)

    @property
    def pass_text(self) -> bool:
        return "text" in inspect.signature(self.handler).parameters


class CommandRegistry:
    def __init__(self) -> None:
        self._cmds: dict[str, Command] = {}
        self._loaded = False

    # ── регистрация ──
    def command(self, name: str, *, aliases: tuple = (), description: str = "",
                args: tuple = (), examples: tuple = (),
                always_local: bool = False, hidden: bool = False):
        def deco(fn: Callable) -> Callable:
            self.register(Command(
                name=name, handler=fn, description=description,
                aliases=tuple(aliases), args=tuple(args),
                examples=tuple(examples), always_local=always_local,
                hidden=hidden,
            ))
            return fn
        return deco

    def register(self, cmd: Command) -> None:
        slug = cmd.slug
        if slug in self._cmds:
            raise ValueError(f"Команда '{cmd.name}' уже зарегистрирована ({slug})")
        self._cmds[slug] = cmd

    # ── доступ ──
    def all(self) -> list[Command]:
        return list(self._cmds.values())

    def visible(self) -> list[Command]:
        return [c for c in self._cmds.values() if not c.hidden]

    def find(self, name_or_alias: str) -> Optional[Command]:
        key = normalize(name_or_alias)
        for cmd in self._cmds.values():
            if normalize(cmd.name) == key or key in [normalize(a) for a in cmd.aliases]:
                return cmd
        return None

    # ── сопоставление текста ──
    def match(self, text: str) -> Optional[Match]:
        norm = normalize(text)
        if not norm:
            return None
        best: Optional[Match] = None

        for cmd in self._cmds.values():
            for alias in (cmd.name, *cmd.aliases):
                a = normalize(alias)
                if not a:
                    continue
                if norm == a:
                    score = 3.0
                elif norm.startswith(a + " "):
                    score = 2.0 + len(a) / 100.0
                elif re.search(rf"(?<!\w){re.escape(a)}(?!\w)", norm):
                    score = 1.5 + len(a) / 100.0
                else:
                    continue
                if best is None or score > best.score:
                    best = Match(cmd, alias, score, text)

        if best is not None and best.score >= 2.0:
            return best

        # склонения/формы слов: «погоде» → «погода», «паузу» → «пауза»
        words = [w for w in norm.split() if len(w) >= 4]
        all_words = norm.split()
        for cmd in self._cmds.values():
            for alias in (cmd.name, *cmd.aliases):
                a = normalize(alias)
                if len(a) < 4:
                    continue
                score = None
                if " " not in a:
                    for w in words:
                        if _stem_match(w, a):
                            score = 1.3 + len(a) / 100.0 + min(len(w), len(a)) / 100.0
                            break
                elif _stem_phrase(all_words, a.split()):
                    score = 1.3 + len(a) / 100.0
                if score is not None and " " in a:
                    # мультисловный алиас тем лучше, чем больше он покрывает фразу
                    score += 0.2 * (len(a) / max(len(norm), 1))
                if score is not None:
                    cand = Match(cmd, alias, score, text)
                    if best is None or cand.score > best.score:
                        best = cand

        if best is not None:
            return best

        # нечёткое совпадение по словам (опечатки: «поиграй» → «играй»)
        for cmd in self._cmds.values():
            for alias in (cmd.name, *cmd.aliases):
                a = normalize(alias)
                if len(a) < 4 or " " in a:
                    continue
                for w in words:
                    r = difflib.SequenceMatcher(None, w, a).ratio()
                    if r >= 0.8:
                        cand = Match(cmd, alias, 0.5 + r * 0.3, text)
                        if best is None or cand.score > best.score:
                            best = cand
        return best

    # ── аргументы ──
    def extract_args(self, cmd: Command, text: str, alias: str = "") -> dict:
        norm = normalize(text)
        rest = text  # работаем с исходным текстом (сохраняем регистр)

        # выбираем самый длинный алиас, который есть в тексте
        chosen = ""
        if alias and normalize(alias) in norm:
            chosen = alias
        else:
            for a2 in (cmd.name, *cmd.aliases):
                an = normalize(a2)
                if an and an in norm and len(an) > len(normalize(chosen or "")):
                    chosen = a2

        alias_removed = False
        if chosen:
            soft_t = text.lower().replace("ё", "е")
            soft_a = chosen.lower().replace("ё", "е")
            i = soft_t.find(soft_a)
            if i >= 0:
                rest = text[:i] + " " + text[i + len(soft_a):]
            else:  # запасной путь (пунктуация внутри алиаса)
                rest = norm.replace(normalize(chosen), " ", 1)
            alias_removed = True

        if not alias_removed:
            # алиаса дословно нет (совпало по основе) — убираем первое
            # слово, похожее на алиас: «погоде в москве» → «в москве»
            first = normalize(alias or cmd.name).split()
            first = first[0] if first else ""
            if first:
                for w in list(rest.split()):
                    if _stem_match(normalize(w), first):
                        rest = rest.replace(w, " ", 1)
                        alias_removed = True
                        break

        values: dict[str, Any] = {}
        rest_args = [a for a in cmd.args if a.rest]

        for arg in cmd.args:
            if arg.rest:
                continue
            if arg.type in ("integer", "number"):
                num = find_number(rest)
                if num is not None:
                    val = int(round(num)) if arg.type == "integer" else float(num)
                    values[arg.name] = val
                    rest = _remove_number_text(rest, num)
            elif arg.type == "boolean":
                low = rest.lower()
                values[arg.name] = any(w in low.split() for w in
                                       ("включи", "включить", "да", "true", "on"))
                rest = re.sub(r"\b(включи|включить|выключи|выключить|да|нет|true|false|on|off)\b",
                              " ", rest, flags=re.IGNORECASE)

        # остаток фразы → аргумент с rest=True (регистр исходной фразы сохраняем)
        if rest_args:
            words = [w for w in rest.split() if w.lower() not in _FILLERS]
            while words and words[0].lower() in ("что", "чтобы", "как", "а", "и", "же", "бы"):
                words.pop(0)
            values[rest_args[-1].name] = " ".join(words).strip(" ,.!?:;")

        # значения по умолчанию
        for arg in cmd.args:
            if arg.name not in values:
                if arg.required:
                    raise ValueError(f"Не передан обязательный аргумент «{arg.name}»")
                values[arg.name] = arg.default
        return values

    # ── исполнение ──
    def execute_match(self, m: Match) -> str:
        values = self.extract_args(m.command, m.text, alias=m.alias)
        return self._call(m.command, values, m.text)

    def execute(self, name_or_alias: str, args: Optional[dict] = None) -> str:
        cmd = self.find(name_or_alias)
        if cmd is None:
            # может, это slug функции (путь от ИИ)
            for c in self._cmds.values():
                if c.slug == name_or_alias:
                    cmd = c
                    break
        if cmd is None:
            raise ValueError(f"Неизвестная команда: {name_or_alias}")
        args = dict(args or {})
        values: dict[str, Any] = {}
        for arg in cmd.args:
            if arg.name in args and args[arg.name] is not None:
                values[arg.name] = _coerce(args[arg.name], arg.type)
            elif arg.required:
                raise ValueError(f"Не передан обязательный аргумент «{arg.name}»")
            else:
                values[arg.name] = arg.default
        extra = set(args) - {a.name for a in cmd.args}
        if extra:  # ИИ иногда прислывает лишнее — игнорируем молча
            pass
        return self._call(cmd, values, "")

    def _call(self, cmd: Command, values: dict, text: str) -> str:
        if cmd.pass_text:
            values = {**values, "text": text}
        result = cmd.handler(**values)
        if result is None:
            return "Готово."
        return str(result)

    # ── схема функций для ИИ ──
    def function_declarations(self) -> list[dict]:
        decls = []
        for cmd in self.visible():
            props = {a.name: a.json_schema() for a in cmd.args}
            required = [a.name for a in cmd.args if a.required]
            decl: dict[str, Any] = {
                "name": cmd.slug,
                "description": (cmd.description or cmd.name) + (
                    " Примеры: " + "; ".join(cmd.examples) if cmd.examples else ""),
                "parameters": {"type": "object", "properties": props},
            }
            if required:
                decl["parameters"]["required"] = required
            decls.append(decl)
        return decls

    def help_text(self) -> str:
        lines = ["Доступные команды АРМ:"]
        for cmd in sorted(self.visible(), key=lambda c: c.name):
            line = f"• {cmd.name}"
            if cmd.aliases:
                line += f" ({', '.join(cmd.aliases)})"
            if cmd.description:
                line += f" — {cmd.description}"
            lines.append(line)
        lines.append("Или скажите фразой: «загугли ...», «погода в Берлине», «режим ии».")
        return "\n".join(lines)


def _coerce(v: Any, typ: str) -> Any:
    if typ == "integer":
        return int(round(float(v)))
    if typ == "number":
        return float(v)
    if typ == "boolean":
        if isinstance(v, str):
            return v.strip().lower() in ("true", "1", "да", "on", "включить")
        return bool(v)
    return str(v)


def _remove_number_text(text: str, num: float) -> str:
    """Убрать уже извлечённое число из остатка фразы (оригинальный текст)."""
    m = re.search(r"-?\d+(?:[.,]\d+)?", text)
    if m:
        return re.sub(r"\s+", " ", text[:m.start()] + " " + text[m.end():]).strip()
    if num and float(num).is_integer():
        target = int(num)
        for w, v in sorted(_NUM_WORDS.items(), key=lambda kv: -len(kv[0])):
            if v == target:
                m = re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.IGNORECASE)
                if m:
                    return re.sub(r"\s+", " ",
                                  text[:m.start()] + " " + text[m.end():]).strip()
    return text


def _stem_match(word: str, alias: str) -> bool:
    """Совпадение основ: «погоде» ~ «погода», «паузу» ~ «пауза»."""
    n = min(len(word), len(alias))
    if n < 4:
        return False
    if word.startswith(alias) or alias.startswith(word):
        return True
    i = 0
    while i < n and word[i] == alias[i]:
        i += 1
    return i >= 5  # общий префикс минимум 5 символов


def _stem_phrase(text_words: list, alias_words: list) -> bool:
    """Все слова алиаса встречаются в тексте по порядку (по основе)."""
    i = 0
    for aw in alias_words:
        if len(aw) < 4:
            # служебные короткие слова («в», «на») — требуем точного совпадения
            while i < len(text_words) and text_words[i] != aw:
                i += 1
            if i >= len(text_words):
                return False
            i += 1
            continue
        found = False
        while i < len(text_words):
            if _stem_match(text_words[i], aw):
                found = True
                i += 1
                break
            i += 1
        if not found:
            return False
    return True


# глобальный реестр
registry = CommandRegistry()
