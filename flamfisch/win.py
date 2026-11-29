"""Windows: SendInput (мышь/клавиатура скан-кодами), DPI-awareness, горячие клавиши, активация окна.

Модуль импортируется на любой ОС; WinAPI трогается только при создании объектов.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from typing import Callable, Optional

from .inputs import Input, norm_key

IS_WINDOWS = sys.platform == "win32"

VK_SPECIAL = {
    "ENTER": 0x0D, "SPACE": 0x20, "ESC": 0x1B, "BACKSLASH": 0xDC, "TAB": 0x09,
    "LEFTSHIFT": 0xA0, "LEFTCTRL": 0xA2, "LEFTALT": 0xA4, "BACKSPACE": 0x08,
    "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28,
    "MINUS": 0xBD, "EQUAL": 0xBB, "GRAVE": 0xC0,
}
EXTENDED_VK = {0x25, 0x26, 0x27, 0x28}


def vk_code(key: str) -> int:
    """Виртуальный код клавиши Windows по имени ('1', 'e', 'F6', 'enter'...)."""
    n = norm_key(key)
    if n in VK_SPECIAL:
        return VK_SPECIAL[n]
    if len(n) == 1 and (n.isdigit() or "A" <= n <= "Z"):
        return ord(n)
    if n.startswith("F") and n[1:].isdigit() and 1 <= int(n[1:]) <= 24:
        return 0x70 + int(n[1:]) - 1
    raise ValueError(f"неизвестная клавиша: {key}")


def normalize_abs(x: int, y: int, vw: int, vh: int) -> tuple[int, int]:
    """Координаты относительно виртуального рабочего стола -> 0..65535 для MOUSEEVENTF_ABSOLUTE."""
    nx = round(x * 65535 / max(1, vw - 1))
    ny = round(y * 65535 / max(1, vh - 1))
    return max(0, min(65535, nx)), max(0, min(65535, ny))


def set_dpi_aware() -> None:
    """Работать в физических пикселях, чтобы масштаб 125%/150% не сбивал координаты."""
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def screen_info() -> dict:
    u = ctypes.windll.user32
    return {"virtual": [u.GetSystemMetrics(76), u.GetSystemMetrics(77),
                        u.GetSystemMetrics(78), u.GetSystemMetrics(79)],
            "primary": [u.GetSystemMetrics(0), u.GetSystemMetrics(1)]}


# структуры WinAPI с типами фиксированной ширины (как в Windows): размер верен на любой ОС
ULONG_PTR = ctypes.c_size_t

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("mouseData", ctypes.c_uint32),
                ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("dwExtraInfo", ULONG_PTR)]

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16), ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32), ("dwExtraInfo", ULONG_PTR)]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_uint32), ("wParamL", ctypes.c_uint16), ("wParamH", ctypes.c_uint16)]

class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_uint32), ("u", _INPUTUNION)]


INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE, MOUSEEVENTF_VIRTUALDESK = 0x0001, 0x8000, 0x4000
MOUSE_FLAGS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_SCANCODE = 0x0001, 0x0002, 0x0008


class WindowsInput(Input):
    """SendInput: Roblox принимает такие события (так же работают AHK-макросы)."""
    name = "sendinput"

    def __init__(self):
        if not IS_WINDOWS:
            raise RuntimeError("WindowsInput работает только на Windows")
        self.user32 = ctypes.windll.user32
        self.user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
        self.user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)

    def _send(self, *inputs: INPUT) -> None:
        arr = (INPUT * len(inputs))(*inputs)
        self.user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

    def _mouse(self, flags: int, dx: int = 0, dy: int = 0) -> INPUT:
        return INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx, dy, 0, flags, 0, 0))

    def move(self, x, y):
        vw, vh = self.user32.GetSystemMetrics(78), self.user32.GetSystemMetrics(79)
        nx, ny = normalize_abs(int(x), int(y), vw, vh)
        flags = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK
        self._send(self._mouse(flags, nx, ny))
        # Roblox иногда не замечает «телепорт» курсора — шевелим на 1 px
        self._send(self._mouse(MOUSEEVENTF_MOVE, 1, 0))
        self._send(self._mouse(MOUSEEVENTF_MOVE, -1, 0))

    def mouse_down(self, button="left"):
        self._send(self._mouse(MOUSE_FLAGS[button][0]))

    def mouse_up(self, button="left"):
        self._send(self._mouse(MOUSE_FLAGS[button][1]))

    def _key(self, key: str, up: bool) -> None:
        vk = vk_code(key)
        scan = self.user32.MapVirtualKeyW(vk, 0)
        flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if up else 0)
        if vk in EXTENDED_VK:
            flags |= KEYEVENTF_EXTENDEDKEY
        self._send(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(0, scan, flags, 0, 0)))

    def key_down(self, key):
        self._key(key, False)

    def key_up(self, key):
        self._key(key, True)

    def activate_window(self, title: str = "Roblox") -> bool:
        hwnd = self.user32.FindWindowW(None, title)
        if not hwnd:
            return False
        self.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        return bool(self.user32.SetForegroundWindow(hwnd))


class WindowsHotkeys:
    """Опрос GetAsyncKeyState — работает, даже когда активно окно Roblox."""

    def __init__(self, bindings: dict[str, Callable[[], None]]):
        self.bindings = {vk_code(k): cb for k, cb in bindings.items() if k}
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> bool:
        if not IS_WINDOWS:
            return False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def _loop(self):
        get = ctypes.windll.user32.GetAsyncKeyState
        down = {vk: False for vk in self.bindings}
        while not self._stop.is_set():
            for vk, cb in self.bindings.items():
                pressed = bool(get(vk) & 0x8000)
                if pressed and not down[vk]:
                    try:
                        cb()
                    except Exception:
                        pass
                down[vk] = pressed
            time.sleep(0.03)

    def stop(self):
        self._stop.set()
