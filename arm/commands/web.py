"""Веб-команды: поиск в Google, YouTube, погода (Open-Meteo API)."""
from __future__ import annotations

import re
import urllib.parse
import webbrowser

from arm import context
from arm.http import get_json
from arm.registry import ArgSpec, CommandRegistry

# коды погоды WMO → описание
_WMO = {
    0: "ясно", 1: "малооблачно", 2: "переменная облачность", 3: "пасмурно",
    45: "туман", 48: "изморозь",
    51: "морось", 53: "морось", 55: "сильная морось",
    61: "дождь", 63: "дождь", 65: "сильный дождь",
    71: "снег", 73: "снег", 75: "сильный снег", 77: "снежные зёрна",
    80: "ливень", 81: "ливень", 82: "сильный ливень",
    85: "снегопад", 86: "сильный снегопад",
    95: "гроза", 96: "гроза с градом", 99: "сильная гроза",
}


def _geocode(city: str) -> dict | None:
    """Подобрать город: именительный, потом варианты падежных окончаний."""
    if not city:
        return None
    candidates = [city]
    low = city.lower()
    # «Берлине» → «Берлин», «Москве» → «Москв», «Праге» → «Праг»
    for end in ("е", "и", "у", "ю", "ы", "ой", "ей", "ем", "ам", "ях"):
        if len(low) > len(end) and low.endswith(end):
            candidates.append(city[:len(city) - len(end)])
            break
    seen = set()
    for cand in candidates:
        cand = cand.strip()
        if not cand or cand.lower() in seen:
            continue
        seen.add(cand.lower())
        try:
            geo = get_json(
                "https://geocoding-api.open-meteo.com/v1/search?count=1&language=ru&name="
                + urllib.parse.quote(cand))
        except ConnectionError:
            raise
        except Exception:
            return None
        results = geo.get("results") or []
        if results:
            return results[0]
    return None


def register(registry: CommandRegistry) -> None:

    @registry.command(
        "загугли",
        aliases=("найди", "погугли", "поиск", "поищи в интернете"),
        description="Найти информацию в Google",
        args=(ArgSpec("query", "string", "Поисковый запрос", rest=True),),
        examples=["загугли как сварить кофе", "найди погоду завтра"],
    )
    def google_cmd(query: str = "") -> str:
        query = (query or "").strip()
        if not query:
            return "Что найти? Скажите: «загугли ...»"
        url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(query)
        webbrowser.open(url)
        return f"Ищу в Google: {query}"

    @registry.command(
        "ютуб",
        aliases=("youtube", "открой ютуб", "видео на ютубе"),
        description="Найти видео на YouTube",
        args=(ArgSpec("query", "string", "Что искать", rest=True),),
        examples=["ютуб битва программистов"],
    )
    def youtube_cmd(query: str = "") -> str:
        query = (query or "").strip()
        if query:
            url = ("https://www.youtube.com/results?search_query=" +
                   urllib.parse.quote_plus(query))
        else:
            url = "https://www.youtube.com"
        webbrowser.open(url)
        return f"Открываю YouTube: {query or 'главная'}"

    @registry.command(
        "погода",
        aliases=("прогноз погоды", "какая погода", "погода за окном"),
        description="Прогноз погоды (Open-Meteo)",
        args=(ArgSpec("city", "string", "Город", rest=True),),
        examples=["погода в Берлине", "погода завтра в Москве"],
    )
    def weather_cmd(city: str = "") -> str:
        a = context.get_assistant()
        city = (city or "").strip()
        # «какая погода завтра в Берлине» → убираем лишние слова
        while True:
            new = re.sub(
                r"^(в|во|на|для|у|из|городе|город|завтра|сегодня|сейчас|"
                r"какая|какой|какое|какие|сколько|сейчас|а)\s+",
                "", city, flags=re.IGNORECASE).strip()
            if new == city:
                break
            city = new
        if not city:
            city = a.cfg.get("weather", {}).get("default_city", "")

        try:
            loc = _geocode(city)
        except ConnectionError:
            return "Нет интернета — не могу получить прогноз погоды."
        if loc is None:
            return (f"Не нашёл город «{city}». "
                    "Скажите город в именительном падеже, например «погода Берлин».")
        lat, lon = loc["latitude"], loc["longitude"]
        name = loc.get("name", city)
        country = loc.get("country", "")

        url = (
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m"
            "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max"
            "&timezone=auto&forecast_days=2"
        )
        data = get_json(url)
        cur = data.get("current", {})
        daily = data.get("daily", {})
        code = cur.get("weather_code", -1)
        desc = _WMO.get(int(code) if code is not None else -1, "неизвестно")
        t = cur.get("temperature_2m")
        feels = cur.get("apparent_temperature")
        wind = cur.get("wind_speed_10m")
        tomorrow_max = (daily.get("temperature_2m_max") or [None])[-1]
        tomorrow_min = (daily.get("temperature_2m_min") or [None])[-1]

        msg = (f"В {name}{', ' + country if country else ''}: {desc}, "
               f"{round(t)}°C, ощущается как {round(feels)}°C, "
               f"ветер {round(wind)} м/с.")
        if tomorrow_max is not None:
            msg += (f" Завтра от {round(tomorrow_min)} до {round(tomorrow_max)}°C.")
        return msg
