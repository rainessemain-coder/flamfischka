"""Глобальные горячие клавиши через evdev (работает и на Wayland; нужна группа input)."""
from __future__ import annotations

import logging
import select
import sys
import threading
from typing import Callable

log = logging.getLogger("flamfisch")


class HotkeyListener:
    def __init__(self, bindings: dict[str, Callable[[], None]], ignore_name: str = "flamfisch"):
        """bindings: {"F6": callback, ...}"""
        self.bindings = {k.upper(): v for k, v in bindings.items() if k}
        self.ignore_name = ignore_name
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        if sys.platform == "win32":
            from .win import WindowsHotkeys
            self._win = WindowsHotkeys(self.bindings)
            ok = self._win.start()
            log.info("горячие клавиши: %s", ", ".join(self.bindings))
            return ok
        try:
            import evdev
        except ImportError:
            log.warning("evdev не установлен — горячие клавиши недоступны")
            return False
        devices = []
        for path in evdev.list_devices():
            try:
                d = evdev.InputDevice(path)
            except OSError:
                continue
            caps = d.capabilities().get(evdev.ecodes.EV_KEY, [])
            if self.ignore_name in d.name or evdev.ecodes.KEY_A not in caps:
                d.close()
                continue
            devices.append(d)
        if not devices:
            log.warning("нет доступа к клавиатурам (/dev/input). Добавьте себя в группу input — см. README")
            return False
        codes = {}
        for name, cb in self.bindings.items():
            code = getattr(evdev.ecodes, "KEY_" + name, None)
            if code is not None:
                codes[code] = cb
        self._thread = threading.Thread(target=self._loop, args=(devices, codes), daemon=True)
        self._thread.start()
        log.info("горячие клавиши: %s", ", ".join(self.bindings))
        return True

    def _loop(self, devices, codes):
        import evdev
        fds = {d.fd: d for d in devices}
        while not self._stop.is_set():
            r, _, _ = select.select(list(fds), [], [], 0.25)
            for fd in r:
                try:
                    for ev in fds[fd].read():
                        if ev.type == evdev.ecodes.EV_KEY and ev.value == 1 and ev.code in codes:
                            try:
                                codes[ev.code]()
                            except Exception:
                                log.exception("ошибка обработчика горячей клавиши")
                except OSError:
                    pass

    def stop(self):
        self._stop.set()
        if getattr(self, "_win", None):
            self._win.stop()
