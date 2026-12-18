"""GUI АРМ: окно с анимированным помощником (QPainter), журнал, трей (pystray)."""
from __future__ import annotations

import math
import threading

from PySide6.QtCore import QPointF, QObject, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QPainter, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QPushButton, QTextEdit,
                               QVBoxLayout, QWidget)

STATE_COLORS = {
    "idle":      QColor(59, 130, 246),
    "listening": QColor(34, 197, 94),
    "thinking":  QColor(245, 158, 11),
    "working":   QColor(245, 158, 11),
    "speaking":  QColor(168, 85, 247),
}
STATE_LABELS = {
    "idle": "Жду команду",
    "listening": "Слушаю…",
    "thinking": "Думаю…",
    "working": "Выполняю…",
    "speaking": "Говорю…",
}


class EventBridge(QObject):
    event = Signal(str, str)   # kind, payload
    wake = Signal()            # сработало ключевое слово
    done = Signal()            # фоновая задача завершена


class OrbWidget(QWidget):
    """Анимированный «орб» АРМ: пульсация в покое, вращение в работе."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = "idle"
        self.phase = 0.0
        self.setMinimumSize(220, 220)
        self.setMaximumSize(320, 320)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(33)

    def set_state(self, state: str) -> None:
        if state in STATE_COLORS:
            self.state = state

    def _tick(self) -> None:
        try:
            self.phase = (self.phase + (4 if self.state != "idle" else 1.5)) % 360
            self.update()
        except RuntimeError:
            # C++-объект виджета уже уничтожен (завершение работы) — глушим таймер
            self._timer.stop()

    def paintEvent(self, event) -> None:
        try:
            self._paint_orb()
        except RuntimeError:
            pass  # виджет уничтожен во время отрисовки

    def _paint_orb(self) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        base = min(w, h) / 2 - 14
        color = STATE_COLORS.get(self.state, STATE_COLORS["idle"])
        t = math.radians(self.phase)

        # внешнее свечение
        grad = QRadialGradient(cx, cy, base)
        grad.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), 60))
        grad.setColorAt(0.7, QColor(color.red(), color.green(), color.blue(), 25))
        grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(QBrush(grad))
        p.setPen(Qt.NoPen)
        p.drawEllipse(int(cx - base), int(cy - base), int(base * 2), int(base * 2))

        # пульсирующее ядро
        pulse = 0.85 + 0.1 * math.sin(t * (3 if self.state != "idle" else 1.2))
        r = base * 0.62 * pulse
        core = QRadialGradient(cx - r * 0.3, cy - r * 0.3, r * 1.6)
        core.setColorAt(0, color.lighter(150))
        core.setColorAt(1, color.darker(140))
        p.setBrush(QBrush(core))
        p.setPen(QPen(QColor(255, 255, 255, 40), 1.5))
        p.drawEllipse(QPointF(cx, cy), r, r)

        # вращающаяся дуга, когда АРМ активна
        if self.state != "idle":
            pen = QPen(QColor(255, 255, 255, 220), 4, Qt.SolidLine, Qt.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            span = 90 if self.state in ("listening", "speaking") else 120
            start = -self.phase * 2 if self.state != "thinking" else self.phase * 3
            p.drawArc(int(cx - r - 8), int(cy - r - 8),
                      int((r + 8) * 2), int((r + 8) * 2),
                      int(start * 16), -span * 16)

        # подпись
        p.setPen(QColor(255, 255, 255, 235))
        font = QFont()
        font.setPixelSize(int(r * 0.45))
        font.setBold(True)
        p.setFont(font)
        p.drawText(self.rect(), Qt.AlignCenter, "АРМ")
        p.end()


class MainWindow(QMainWindow):
    def __init__(self, assistant, bridge: EventBridge):
        super().__init__()
        self.assistant = assistant
        self.bridge = bridge
        self.tray = None
        self._busy = False

        self.setWindowTitle("АРМ — голосовой помощник")
        self.setMinimumSize(460, 620)
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #10141c; color: #e5e9f0;
                                   font-size: 14px; }
            QTextEdit { background: #171d29; border: 1px solid #2a3346;
                        border-radius: 8px; padding: 8px; }
            QLineEdit { background: #171d29; border: 1px solid #2a3346;
                        border-radius: 8px; padding: 10px; selection-background-color: #3b82f6; }
            QPushButton { background: #22304a; border: none; border-radius: 8px;
                          padding: 10px 14px; color: #e5e9f0; font-weight: 600; }
            QPushButton:hover { background: #2c3e60; }
            QPushButton:pressed { background: #3b82f6; }
            QLabel#title { font-size: 18px; font-weight: 700; }
            QLabel#status { color: #93a1b8; }
        """)

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 14)

        head = QHBoxLayout()
        title = QLabel("АРМ")
        title.setObjectName("title")
        head.addWidget(title)
        head.addStretch()
        self.mode_btn = QPushButton()
        self.mode_btn.clicked.connect(self.toggle_mode)
        head.addWidget(self.mode_btn)
        root.addLayout(head)

        self.orb = OrbWidget()
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self.orb)
        row.addStretch()
        root.addLayout(row)

        self.status = QLabel("Жду команду")
        self.status.setObjectName("status")
        self.status.setAlignment(Qt.AlignCenter)
        root.addWidget(self.status)

        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(160)
        root.addWidget(self.log, stretch=1)

        input_row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Напишите или скажите команду…")
        self.input.returnPressed.connect(self.submit)
        input_row.addWidget(self.input, stretch=1)

        self.mic_btn = QPushButton("Голос")
        self.mic_btn.clicked.connect(self.start_voice)
        input_row.addWidget(self.mic_btn)

        self.send_btn = QPushButton("▶")
        self.send_btn.clicked.connect(self.submit)
        input_row.addWidget(self.send_btn)
        root.addLayout(input_row)

        self.setCentralWidget(central)

        bridge.event.connect(self.on_event)
        bridge.wake.connect(self.start_voice)
        bridge.done.connect(self._done)

        self._refresh_mode()
        self._append("АРМ", "Готова. Скажите «помощь» или напишите команду.")
        if assistant.plugins:
            self._append("АРМ", "Загружены плагины: " + ", ".join(assistant.plugins))
        self._init_tray()

    # ── события от АРМ ──
    def on_event(self, kind: str, payload: str) -> None:
        try:
            if kind == "state":
                self.orb.set_state(payload)
                self.status.setText(STATE_LABELS.get(payload, payload))
            elif kind == "user":
                self._append("Вы", payload)
            elif kind == "assistant":
                self._append("АРМ", payload)
            elif kind == "log":
                self._append("·", payload)
        except RuntimeError:
            pass  # окно уже уничтожено

    def _append(self, who: str, text: str) -> None:
        self.log.append(f"<b style='color:#7aa2f7'>{who}:</b> {text}")

    # ── действия ──
    def submit(self) -> None:
        text = self.input.text().strip()
        if not text or self._busy:
            return
        self.input.clear()
        self._run_async(lambda: self.assistant.say(self.assistant.process(text)))

    def start_voice(self) -> None:
        if self._busy:
            return
        self._run_async(self.assistant.handle_voice)

    def toggle_mode(self) -> None:
        if self.assistant.mode == "ai":
            self.assistant.set_mode("script")
        else:
            self.assistant.set_mode("ai")
        self._refresh_mode()

    def _refresh_mode(self) -> None:
        if self.assistant.mode == "ai":
            self.mode_btn.setText("Режим: ИИ")
            if self.assistant.ai is None:
                self.mode_btn.setText("Режим: ИИ (нет ключа)")
        else:
            self.mode_btn.setText("Режим: обычный")

    def _run_async(self, fn) -> None:
        if self._busy:
            return
        self._busy = True
        self.mic_btn.setEnabled(False)

        def worker():
            try:
                fn()
            except Exception as e:
                self.bridge.event.emit("log", f"Ошибка: {e}")
            finally:
                self.bridge.event.emit("state", "idle")
                self.bridge.done.emit()  # вернуть кнопки в главный поток

        threading.Thread(target=worker, daemon=True).start()

    def _done(self) -> None:
        self._busy = False
        self.mic_btn.setEnabled(True)
        self.orb.set_state("idle")
        self.status.setText("Жду команду")
        self._refresh_mode()

    # ── трей ──
    def _init_tray(self) -> None:
        try:
            import pystray
            from PIL import Image, ImageDraw
        except Exception as e:
            print(f"[АРМ] Трей недоступен: {e}")
            return
        try:
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.ellipse((4, 4, 60, 60), fill=(59, 130, 246, 255))
            d.ellipse((16, 16, 48, 48), fill=(30, 60, 120, 255))
            d.rectangle((28, 26, 36, 38), fill=(255, 255, 255, 230))

            def on_show(icon, item):
                self.show()
                self.raise_()
                self.activateWindow()

            def on_quit(icon, item):
                icon.stop()
                self.close_app()

            def on_mode(icon, item):
                self.toggle_mode()

            menu = pystray.Menu(
                pystray.MenuItem("Показать АРМ", on_show, default=True),
                pystray.MenuItem("Режим ИИ", on_mode,
                                 checked=lambda _: self.assistant.mode == "ai"),
                pystray.MenuItem("Выход", on_quit),
            )
            self.tray = pystray.Icon("arm", img, "АРМ", menu)
            threading.Thread(target=self.tray.run, daemon=True).start()
        except Exception as e:
            print(f"[АРМ] Не удалось создать трей: {e}")
            self.tray = None

    def closeEvent(self, event) -> None:
        if self.tray is not None:
            event.ignore()
            self.hide()
        else:
            self.close_app()

    def close_app(self) -> None:
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:
                pass
        self.assistant.close()
        QApplication.quit()


def run_gui(assistant, use_wake: bool = True) -> None:
    # полные трейсбеки при исключениях в слотах Qt (иначе видно лишь начало)
    import sys
    import traceback as _tb

    def _excepthook(t, v, tb):
        _tb.print_exception(t, v, tb)
        sys.stderr.flush()

    sys.excepthook = _excepthook

    app = QApplication.instance() or QApplication([])
    app.setApplicationName("АРМ")

    bridge = EventBridge()
    assistant.on_event(lambda k, p: bridge.event.emit(k, str(p)))

    win = MainWindow(assistant, bridge)
    win.show()

    # активация по ключевому слову (если доступна)
    if use_wake:
        ok = assistant.start_wake(lambda: bridge.wake.emit())
        if not ok:
            print("[АРМ] Ключевое слово выключено/недоступно — "
                  "используйте кнопку «Голос» или Enter в поле ввода.")

    app.exec()
    assistant.close()
