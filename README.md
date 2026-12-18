# АРМ — голосовой помощник

Голосовой ассистент **АРМ** с двумя режимами работы:

| Режим | Как работает | Что нужно |
|---|---|---|
| **Обычный (скриптовый)** | Распознал фразу → нашёл команду в реестре → выполнил действие. Работает **без интернета и без ИИ**. | только Python |
| **ИИ (Gemini / OpenAI-совместимый)** | Речь понимает нейросеть, она же выбирает и вызывает **те же самые локальные команды** через function calling. Локальная LLM не используется — она жрёт память/видеопамять, поэтому всё через API. | API-ключ (Gemini, OpenRouter, OpenAI, Ollama...) |

Режимы переключаются голосом/текстом: **«режим ии»** / **«обычный режим»** (или кнопкой в GUI).

## Установка

```bash
pip install -r requirements.txt
cp config.example.json config.json   # и впишите API-ключ
```

```bash
python main.py                               # GUI (окно + анимация + трей)
python main.py --text                        # консоль: текст, пустая строка (Enter) — голос
python main.py --command "громкость 50"      # одна команда и выход
python main.py --mode ai --text              # сразу в ИИ-режиме
python main.py --no-wake                     # без активации по ключевому слову
```

> Если видите `[АРМ] GUI недоступен (No module named 'PySide6')` —
> зависимости не установлены: `pip install -r requirements.txt`.
> В консоли голос работает так: нажмите Enter пустой строкой и говорите.

### API-ключ Gemini

1. Возьмите ключ на <https://aistudio.google.com/apikey>
2. Впишите в `config.json` → `ai.gemini.api_key`
   (или задайте переменную окружения `GEMINI_API_KEY`)

Другой провайдер: `ai.provider = "openai"` + `ai.openai.base_url` / `api_key` / `model`
(OpenRouter, OpenAI, локальный Ollama: `http://localhost:11434/v1` — ключ не нужен).

### Голос (опционально)

- **Распознавание** — `faster-whisper` (модель `small` качается сама при первом запуске).
- **Озвучка** — [Piper TTS](https://github.com/rhasspy/piper): положите русскую модель
  в `voices/`, например `ru_RU-irina-medium.onnx` (+ `.onnx.json`)
  из <https://huggingface.co/rhasspy/piper-voices/tree/main/ru/ru_RU/medium>,
  путь укажите в `config.json` → `tts.voice_path`.
  Без Piper АРМ откатится на `pyttsx3` / `espeak`, а без звука — просто печатает ответ.
- **Активация по ключевому слову** — `openWakeWord` (по умолчанию `hey_jarvis`;
  можно обучить своё «АРМ» и указать модель в `wake.models`).
  Если библиотеки/микрофона нет — работает кнопка **«Голос»** в GUI или Enter в консоли.

## Как добавить свои команды

### 1. Без кода — через `config.json` (самый простой способ)

```json
"custom_commands": [
  {"name": "vpn_on",
   "patterns": ["включи впн", "vpn on"],
   "description": "Включить VPN",
   "type": "shell",
   "run": "powershell -ExecutionPolicy Bypass -File C:\\vpn\\start.ps1"},

  {"name": "steam",
   "patterns": ["открой стим"],
   "type": "shell",
   "run": "start steam://open/games"},

  {"name": "news",
   "patterns": ["новости"],
   "type": "url",
   "run": "https://news.ycombinator.com"}
]
```

`type`: `shell` (любая команда ОС, можно `{query}` для хвоста фразы), `url`, `text`.

Для запуска программ по имени, которые не видит система, добавьте алиас
(иначе «открой happ.exe» без файла даст подсказку, а не веб-поиск):

```json
"app_aliases": {
  "happ": "C:\\Users\\you\\AppData\\Local\\Programs\\happ\\happ.exe"
}
```

АРМ ищет программы в PATH, в реестре (App Paths), на рабочем столе
и в меню «Пуск» (ярлыки `.lnk`).

### 2. Плагином — файл в `plugins/`

Смотрите `plugins/example_plugin.py`:

```python
from arm.registry import ArgSpec

def register(registry):
    @registry.command("приветствие", aliases=("скажи привет",),
                      description="Поздороваться",
                      args=(ArgSpec("name", "string", "Имя", rest=True),))
    def hello(name=None):
        return f"Привет, {name or 'друг'}! Я АРМ."
```

Любой `.py` с функцией `register(registry)` подключается автоматически (importlib).

### 3. Встроенной командой — `arm/commands/*.py`

```python
@registry.command("моя команда", aliases=("синоним",),
                  description="Что делает",
                  args=(ArgSpec("x", "integer", "Число"),))
def my_cmd(x=None):
    return f"Выполнено: {x}"
```

Команда сразу появится и в скриптовом режиме, и в списке функций для ИИ
(заголовок, описание и аргументы автоматически уходят в API как function declaration).

## Что умеет из коробки

- **Звук**: `громкость 50`, `громкость вверх/вниз`, `выключи звук` (pycaw / amixer)
- **Музыка**: `пауза`, `играй`, `следующий трек` (медиа-клавиши через pyautogui)
- **Окна**: `сверни окно`, `закрой окно`, `переключи окно` (pygetwindow)
- **Программы и сайты**: `открой блокнот`, `открой youtube.com`, `загугли ...`, `ютуб ...`
- **Погода**: `погода в Берлине` (Open-Meteo, без API-ключа)
- **Умный дом**: `включи свет`, `выключи свет 50`, любой сервис Home Assistant API
- **Память**: `запомни что я живу в Берлине`, `что ты помнишь` (SQLite, факты
  подставляются в системный промпт ИИ)
- **История диалога**: хранится в SQLite и поддерживается в контексте Gemini Chat API
- **Служебное**: `помощь`, `режим ии`, `который час`, `скриншот`,
  `заблокируй компьютер`, `очисти историю`
- **GUI**: окно с анимацией помощника (QPainter), системный трей (pystray)

## Стек

| Функция | Технология |
|---|---|
| Управление громкостью | pycaw |
| Управление музыкой | pyautogui |
| Управление окнами | pygetwindow |
| Графический интерфейс | PySide6 |
| Анимация голосового помощника | QPainter |
| Системный трей | pystray |
| Долговременная память | SQLite |
| История диалога с ИИ | Gemini Chat API / OpenAI-совместимый |
| Более естественный голос | Piper TTS |
| Улучшенное распознавание речи | faster-whisper |
| Активация по ключевому слову | openWakeWord |
| Подключаемые плагины | importlib |
| Получение погоды | Open-Meteo API |
| Управление умным домом | Home Assistant API |

## Структура проекта

```
main.py                  # точка входа
config.example.json      # шаблон настроек
arm/
  assistant.py           # ядро: режимы, обработка реплик, озвучка
  registry.py            # реестр команд, сопоставление текста, схемы для ИИ
  config.py, memory.py   # настройки и SQLite-память
  stt.py, tts.py, wake.py# речь: whisper, Piper, ключевое слово
  custom.py, plugins.py  # команды из config.json и плагины
  ai/                    # Gemini и OpenAI-совместимый клиенты (function calling)
  commands/              # встроенные команды (system, media, web, home, service)
  gui.py, tray.py        # окно с анимацией и трей
plugins/                 # ваши плагины
data/arm.db              # память и история (создаётся сама)
```

## Лицензия

MIT
