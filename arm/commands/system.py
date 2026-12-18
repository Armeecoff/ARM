"""Системные команды: громкость (pycaw), окна (pygetwindow), запуск программ, скриншот."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from arm.registry import ArgSpec, CommandRegistry

IS_WIN = sys.platform == "win32"

# частые русские названия программ → как запускать
_APP_ALIASES = {
    "блокнот": "notepad.exe",
    "калькулятор": "calc.exe",
    "проводник": "explorer.exe",
    "диспетчер задач": "taskmgr.exe",
    "панель управления": "control.exe",
    "терминал": "wt.exe" if IS_WIN else "x-terminal-emulator",
    "консоль": "cmd.exe" if IS_WIN else None,
    "paint": "mspaint.exe",
    "самокат": None,
}


def _registry_app_path(name: str) -> str | None:
    """App Paths в реестре Windows (туда many программ регистрируют имя)."""
    if not IS_WIN:
        return None
    try:
        import winreg
    except ImportError:
        return None
    key_name = name if name.lower().endswith(".exe") else name + ".exe"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(
                        hive,
                        r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\\"
                        + key_name,
                        0, winreg.KEY_READ | view) as k:
                    val, _ = winreg.QueryValueEx(k, "")
                    if val and Path(val).exists():
                        return val
            except OSError:
                continue
    return None


def _find_app_file(name: str) -> str | None:
    """Искать файл/ярлык приложения: путь, PATH, реестр, Рабочий стол, Пуск."""
    if not name:
        return None
    # точный путь (относительный или абсолютный)
    for cand in (name, str(Path.cwd() / name)):
        if Path(cand).exists():
            return cand
    # PATH
    w = shutil.which(name)
    if w:
        return w
    # реестр App Paths (Windows)
    reg = _registry_app_path(name)
    if reg:
        return reg
    if not IS_WIN:
        return None
    # ярлыки: Рабочий стол, меню «Пуск», пользовательские программы
    stem = Path(name).stem.lower()
    wanted_ext = (".exe", ".lnk", ".bat", ".cmd", ".ps1")
    search_dirs = [
        Path.home() / "Desktop",
        Path.home() / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs",
        Path("C:/ProgramData/Microsoft/Windows/Start Menu/Programs"),
        Path.home() / "AppData/Local/Programs",
    ]
    for d in search_dirs:
        if not d.exists():
            continue
        try:
            for f in d.rglob("*"):
                if (f.suffix.lower() in wanted_ext
                        and f.stem.lower() == stem):
                    return str(f)
        except OSError:
            continue
    return None


def _launch_app(name: str) -> bool:
    """Запустить приложение. True — если удалось."""
    path = _find_app_file(name)
    if not path:
        return False
    try:
        if IS_WIN:
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path],
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen([path],
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL,
                             start_new_session=True)
        return True
    except Exception:
        try:
            subprocess.Popen([path],
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            return True
        except Exception:
            return False


def register(registry: CommandRegistry) -> None:

    # ───────────────────────── громкость ─────────────────────────
    def _volume_backend():
        """Возвращает (set_fn, get_fn, mute_fn) или None."""
        if IS_WIN:
            try:
                from ctypes import POINTER, cast
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import (AudioUtilities, IAudioEndpointVolume)

                devices = AudioUtilities.GetSpeakers()
                iface = devices.Activate(IAudioEndpointVolume._iid_,
                                         CLSCTX_ALL, None)
                vol = cast(iface, POINTER(IAudioEndpointVolume))

                def get():
                    return int(round(vol.GetMasterVolumeLevelScalar() * 100))

                def set_(v):
                    vol.SetMasterVolumeLevelScalar(max(0, min(100, v)) / 100.0, None)

                def mute(state):
                    vol.SetMute(1 if state else 0, None)
                return get, set_, mute
            except Exception:
                return None
        # Linux: amixer / pactl
        for tool, args in (("amixer", ["-D", "default"]),
                           ("pactl", [])):
            if shutil.which(tool):
                if tool == "amixer":
                    def get():
                        out = subprocess.run(
                            ["amixer", "get", "Master"],
                            capture_output=True, text=True).stdout
                        m = re.search(r"\[(\d+)%\]", out)
                        return int(m.group(1)) if m else 0

                    def set_(v):
                        subprocess.run(
                            ["amixer", "set", "Master", f"{max(0, min(100, v))}%"],
                            capture_output=True)

                    def mute(state):
                        subprocess.run(
                            ["amixer", "set", "Master", "mute" if state else "unmute"],
                            capture_output=True)
                    return get, set_, mute
        return None

    def _vol_msg():
        b = _volume_backend()
        if b is None:
            return None, "Громкость доступна только на Windows (pycaw) или Linux (amixer)."
        return b, None

    @registry.command(
        "громкость",
        aliases=("уровень звука", "поставь громкость"),
        description="Установить громкость 0–100",
        args=(ArgSpec("value", "integer", "Громкость в процентах 0-100"),),
        examples=["громкость 50", "громкость до 70"],
    )
    def volume_cmd(value: int = None) -> str:
        b, err = _vol_msg()
        if err:
            return err
        if value is None:
            return f"Текущая громкость: {b[0]}%."
        value = max(0, min(100, int(value)))
        b[1](value)
        return f"Громкость {value}%."

    @registry.command(
        "громкость вверх",
        aliases=("звук вверх", "прибавь звук", "громче", "увеличь громкость"),
        description="Прибавить громкость",
    )
    def volume_up_cmd() -> str:
        b, err = _vol_msg()
        if err:
            return err
        v = min(100, b[0] + 10)
        b[1](v)
        return f"Громкость {v}%."

    @registry.command(
        "громкость вниз",
        aliases=("звук вниз", "убавь звук", "тише", "уменьши громкость"),
        description="Убавить громкость",
    )
    def volume_down_cmd() -> str:
        b, err = _vol_msg()
        if err:
            return err
        v = max(0, b[0] - 10)
        b[1](v)
        return f"Громкость {v}%."

    @registry.command(
        "выключи звук",
        aliases=("отключи звук", "mute", "без звука", "заглуши"),
        description="Выключить звук",
    )
    def mute_cmd() -> str:
        b, err = _vol_msg()
        if err:
            return err
        b[2](True)
        return "Звук выключен."

    @registry.command(
        "включи звук",
        aliases=("unmute", "включи звук обратно"),
        description="Включить звук",
    )
    def unmute_cmd() -> str:
        b, err = _vol_msg()
        if err:
            return err
        b[2](False)
        return "Звук включён."

    # ───────────────────────── окна ─────────────────────────
    def _active_window():
        try:
            import pygetwindow as gw
            return gw.getActiveWindow()
        except Exception:
            return None

    @registry.command(
        "сверни окно",
        aliases=("свернуть", "минимизируй", "сверни активное окно"),
        description="Свернуть активное окно",
    )
    def min_win_cmd() -> str:
        w = _active_window()
        if w is None:
            return "Не удалось получить активное окно (нужен Windows)."
        w.minimize()
        return "Окно свёрнуто."

    @registry.command(
        "разверни окно",
        aliases=("развернуть", "восстанови окно", "максимизируй"),
        description="Развернуть активное окно",
    )
    def restore_win_cmd() -> str:
        w = _active_window()
        if w is None:
            return "Не удалось получить активное окно (нужен Windows)."
        w.restore()
        return "Окно развёрнуто."

    @registry.command(
        "закрой окно",
        aliases=("закрыть окно", "закрой активное окно"),
        description="Закрыть активное окно",
    )
    def close_win_cmd() -> str:
        w = _active_window()
        if w is None:
            return "Не удалось получить активное окно (нужен Windows)."
        w.close()
        return "Окно закрыто."

    @registry.command(
        "переключи окно",
        aliases=("другое окно", "следующее окно", "alt tab"),
        description="Переключиться на другое окно",
    )
    def switch_win_cmd() -> str:
        try:
            import pyautogui
            pyautogui.hotkey("alt", "tab")
            return "Переключаю окно."
        except Exception as e:
            return f"Не получилось: {e}"

    # ───────────────────────── запуск программ / сайтов ─────────
    @registry.command(
        "открой",
        aliases=("запусти", "открыть", "запустить"),
        description="Открыть программу, сайт или ссылку",
        args=(ArgSpec("target", "string", "Название программы, сайта или запрос", rest=True),),
        examples=["открой блокнот", "открой youtube.com", "открой github.com"],
    )
    def open_cmd(target: str = "") -> str:
        target = (target or "").strip()
        if not target:
            return "Что открыть? Например: «открой блокнот»."
        low = target.lower()

        sites = {
            "ютуб": "https://www.youtube.com", "youtube": "https://www.youtube.com",
            "гугл": "https://www.google.com", "google": "https://www.google.com",
            "вк": "https://vk.com", "вконтакте": "https://vk.com",
            "telegram": "https://web.telegram.org", "телеграм": "https://web.telegram.org",
            "github": "https://github.com", "гитхаб": "https://github.com",
            "почта": "https://mail.google.com", "gmail": "https://mail.google.com",
            "steam": "steam://open/games", "стим": "steam://open/games",
        }
        for key, url in sites.items():
            if key in low and len(low) <= len(key) + 10:
                webbrowser.open(url)
                return f"Открываю {key}."

        # это файл/путь — не путаем с сайтом (happ.exe ≠ домен .exe)
        file_exts = (".exe", ".bat", ".cmd", ".com", ".ps1", ".msc", ".lnk",
                     ".py", ".pdf", ".zip", ".rar", ".7z", ".docx", ".xlsx")
        is_file_like = (low.endswith(file_exts) or "/" in target
                        or "\\" in target
                        or Path(target).exists()
                        or (Path.cwd() / target).exists())

        # ссылка / сайт
        if not is_file_like and (re.search(
                r"^[a-zа-я0-9-]+(\.[a-zа-я]{2,})(/.*)?$", low)
                or "://" in low):
            url = target if "://" in target else "https://" + target
            webbrowser.open(url)
            return f"Открываю {url}"

        # программа: алиасы config.json (app_aliases) и встроенные
        aliases = {}
        try:
            from arm import context
            aliases = context.get_assistant().cfg.get("app_aliases") or {}
        except Exception:
            pass
        for k, v in aliases.items():
            if low == str(k).lower():
                target = str(v)
                break
        else:
            target = _APP_ALIASES.get(low, target)

        launched = _launch_app(target)
        if launched:
            return f"Запускаю {target}."

        looks_like_file = (
            is_file_like
            or target.lower().endswith((".exe", ".bat", ".cmd", ".ps1", ".com",
                                        ".msc", ".lnk"))
            or "/" in target or "\\" in target
            or Path(target).exists()
        )
        if looks_like_file:
            return (f"Не нашёл файл «{target}». Проверь имя или укажи путь "
                    f"в config.json → app_aliases: "
                    f'{{"{low}": "C:\\\\путь\\\\к\\\\{low}"}}')

        # не программa и не ссылка — ищем в интернете
        url = "https://www.google.com/search?q=" + \
              re.sub(r"\s+", "+", target)
        webbrowser.open(url)
        return f"Не нашёл программу «{target}» — ищу в интернете."

    # ───────────────────────── прочее ─────────────────────────
    @registry.command(
        "скриншот",
        aliases=("сделай скриншот", "снимок экрана", "фото экрана"),
        description="Сделать скриншот экрана",
    )
    def screenshot_cmd() -> str:
        try:
            import pyautogui
        except Exception as e:
            return f"Скриншот недоступен: {e}"
        folder = Path.home() / "Pictures"
        if not folder.exists():
            folder = Path.home() / "Desktop"
        path = folder / f"arm_{time.strftime('%Y%m%d_%H%M%S')}.png"
        pyautogui.screenshot().save(str(path))
        return f"Скриншот сохранён: {path}"

    @registry.command(
        "заблокируй компьютер",
        aliases=("блокировка экрана", "заблокируй"),
        description="Заблокировать компьютер",
    )
    def lock_cmd() -> str:
        try:
            if IS_WIN:
                subprocess.Popen("rundll32 user32.dll,LockWorkStation", shell=True)
            elif sys.platform == "darwin":
                subprocess.Popen(["pmset", "displaysleepnow"])
            else:
                subprocess.Popen(["loginctl", "lock-session"])
            return "Компьютер заблокирован."
        except Exception as e:
            return f"Не получилось: {e}"

    @registry.command(
        "выключи компьютер",
        aliases=("завершение работы", "shutdown"),
        description="Выключить компьютер",
    )
    def shutdown_cmd() -> str:
        try:
            if IS_WIN:
                subprocess.Popen("shutdown /s /t 30", shell=True)
                return "Выключение через 30 секунд (отмена: shutdown /a)."
            subprocess.Popen(["shutdown", "-h", "+1"])
            return "Выключение через минуту."
        except Exception as e:
            return f"Не получилось: {e}"

    @registry.command(
        "перезагрузи",
        aliases=("перезагрузка", "reboot"),
        description="Перезагрузить компьютер",
    )
    def reboot_cmd() -> str:
        try:
            if IS_WIN:
                subprocess.Popen("shutdown /r /t 30", shell=True)
                return "Перезагрузка через 30 секунд (отмена: shutdown /a)."
            subprocess.Popen(["reboot"])
            return "Перезагружаю."
        except Exception as e:
            return f"Не получилось: {e}"


def normalize_safe(s: str) -> str:
    return (s or "").lower()
