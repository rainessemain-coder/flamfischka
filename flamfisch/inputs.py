"""Ввод: виртуальное устройство uinput (X11 и Wayland) или xdotool (только X11)."""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from typing import Optional, Sequence

KEY_ALIASES = {
    "esc": "ESC", "escape": "ESC", "enter": "ENTER", "return": "ENTER", "space": "SPACE",
    "\\": "BACKSLASH", "backslash": "BACKSLASH", "tab": "TAB", "shift": "LEFTSHIFT",
    "ctrl": "LEFTCTRL", "alt": "LEFTALT", "backspace": "BACKSPACE",
    "up": "UP", "down": "DOWN", "left": "LEFT", "right": "RIGHT",
}

XDO_ALIASES = {
    "ESC": "Escape", "ENTER": "Return", "SPACE": "space", "BACKSLASH": "backslash", "TAB": "Tab",
    "LEFTSHIFT": "shift", "LEFTCTRL": "ctrl", "LEFTALT": "alt", "BACKSPACE": "BackSpace",
    "UP": "Up", "DOWN": "Down", "LEFT": "Left", "RIGHT": "Right",
}


def norm_key(name: str) -> str:
    n = str(name).strip()
    return KEY_ALIASES.get(n.lower(), n.upper())


class Input:
    name = "base"

    def move(self, x: int, y: int) -> None: ...
    def mouse_down(self, button: str = "left") -> None: ...
    def mouse_up(self, button: str = "left") -> None: ...
    def key_down(self, key: str) -> None: ...
    def key_up(self, key: str) -> None: ...

    def click(self, point: Optional[Sequence[int]] = None, button: str = "left", hold: float = 0.04) -> None:
        if point is not None:
            self.move(int(point[0]), int(point[1]))
            time.sleep(0.03)
        self.mouse_down(button)
        time.sleep(hold)
        self.mouse_up(button)

    def press(self, key: str, hold: float = 0.05) -> None:
        self.key_down(key)
        time.sleep(hold)
        self.key_up(key)

    def release_all(self) -> None:
        for b in ("left", "right"):
            try:
                self.mouse_up(b)
            except Exception:
                pass

    def close(self) -> None:
        self.release_all()


class UinputInput(Input):
    """Абсолютная «мышь» + клавиатура через /dev/uinput. Нужны права на /dev/uinput (см. README)."""
    name = "uinput"
    DEVICE_NAME = "flamfisch-virtual-input"

    def __init__(self, screen: Sequence[int] = (1920, 1080)):
        from evdev import AbsInfo, UInput, ecodes as e
        self.e = e
        w, h = int(screen[0]), int(screen[1])
        keys = [c for c in range(1, 249)] + [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE]
        cap = {
            e.EV_KEY: keys,
            e.EV_ABS: [
                (e.ABS_X, AbsInfo(value=0, min=0, max=w - 1, fuzz=0, flat=0, resolution=0)),
                (e.ABS_Y, AbsInfo(value=0, min=0, max=h - 1, fuzz=0, flat=0, resolution=0)),
            ],
        }
        self.ui = UInput(cap, name=self.DEVICE_NAME, version=0x3)
        time.sleep(0.5)  # дать композитору подхватить устройство

    def _btn(self, button: str) -> int:
        return {"left": self.e.BTN_LEFT, "right": self.e.BTN_RIGHT, "middle": self.e.BTN_MIDDLE}[button]

    def _key(self, key: str) -> int:
        code = getattr(self.e, "KEY_" + norm_key(key), None)
        if code is None:
            raise ValueError(f"неизвестная клавиша: {key}")
        return code

    def move(self, x, y):
        self.ui.write(self.e.EV_ABS, self.e.ABS_X, int(x))
        self.ui.write(self.e.EV_ABS, self.e.ABS_Y, int(y))
        self.ui.syn()

    def mouse_down(self, button="left"):
        self.ui.write(self.e.EV_KEY, self._btn(button), 1)
        self.ui.syn()

    def mouse_up(self, button="left"):
        self.ui.write(self.e.EV_KEY, self._btn(button), 0)
        self.ui.syn()

    def key_down(self, key):
        self.ui.write(self.e.EV_KEY, self._key(key), 1)
        self.ui.syn()

    def key_up(self, key):
        self.ui.write(self.e.EV_KEY, self._key(key), 0)
        self.ui.syn()

    def close(self):
        super().close()
        self.ui.close()


class XdotoolInput(Input):
    name = "xdotool"
    BTN = {"left": "1", "middle": "2", "right": "3"}

    def _run(self, *args: str) -> None:
        subprocess.run(["xdotool", *args], check=False)

    @staticmethod
    def _xkey(key: str) -> str:
        n = norm_key(key)
        if n in XDO_ALIASES:
            return XDO_ALIASES[n]
        return n.lower() if len(n) == 1 else n

    def move(self, x, y):
        self._run("mousemove", str(int(x)), str(int(y)))

    def mouse_down(self, button="left"):
        self._run("mousedown", self.BTN[button])

    def mouse_up(self, button="left"):
        self._run("mouseup", self.BTN[button])

    def key_down(self, key):
        self._run("keydown", self._xkey(key))

    def key_up(self, key):
        self._run("keyup", self._xkey(key))

    def activate_window(self, name: str) -> bool:
        r = subprocess.run(["xdotool", "search", "--name", name, "windowactivate", "--sync"],
                           capture_output=True)
        return r.returncode == 0


class FakeInput(Input):
    """Записывает события — для тестов."""
    name = "fake"

    def __init__(self):
        self.events: list[tuple] = []
        self.held: set[str] = set()

    def move(self, x, y):
        self.events.append(("move", int(x), int(y)))

    def mouse_down(self, button="left"):
        self.held.add(button)
        self.events.append(("down", button))

    def mouse_up(self, button="left"):
        self.held.discard(button)
        self.events.append(("up", button))

    def key_down(self, key):
        self.held.add("key:" + norm_key(key))
        self.events.append(("keydown", norm_key(key)))

    def key_up(self, key):
        self.held.discard("key:" + norm_key(key))
        self.events.append(("keyup", norm_key(key)))


def make_input(kind: str = "auto", screen: Sequence[int] = (1920, 1080)) -> Input:
    if kind == "uinput":
        return UinputInput(screen)
    if kind == "xdotool":
        return XdotoolInput()
    if kind == "sendinput" or sys.platform == "win32":
        from .win import WindowsInput
        return WindowsInput()
    try:
        return UinputInput(screen)
    except Exception:
        if shutil.which("xdotool"):
            return XdotoolInput()
        raise
