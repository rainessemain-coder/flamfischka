"""Общий контекст выполнения: конфиг, захват, ввод, флаги остановки, лог, статистика."""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from .capture import Capture
from .config import Config
from .inputs import Input


class Stopped(Exception):
    """Остановка по горячей клавише/кнопке."""


@dataclass
class Stats:
    started_at: float = 0.0
    catches: int = 0
    lost: int = 0
    failed_cycles: int = 0
    totems_used: dict = field(default_factory=lambda: {"sundial": 0, "aurora": 0})
    aquarium_runs: int = 0
    last_cycle_s: float = 0.0
    status: str = "Остановлен"

    def uptime(self) -> float:
        return time.time() - self.started_at if self.started_at else 0.0


class Ctx:
    def __init__(self, cfg: Config, cap: Capture, inp: Input,
                 log: Optional[logging.Logger] = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleeper: Callable[[float], None] = time.sleep):
        self.cfg = cfg
        self.cap = cap
        self.inp = inp
        self.log = log or logging.getLogger("flamfisch")
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.stats = Stats()
        self.clock = clock
        self._sleep = sleeper

    def check(self) -> None:
        if self.stop_event.is_set():
            raise Stopped()
        while self.pause_event.is_set():
            self.inp.release_all()
            self._sleep(0.1)
            if self.stop_event.is_set():
                raise Stopped()

    def sleep(self, seconds: float) -> None:
        end = self.clock() + max(0.0, seconds)
        while True:
            self.check()
            left = end - self.clock()
            if left <= 0:
                return
            self._sleep(min(0.05, left))

    def status(self, text: str) -> None:
        self.stats.status = text
        self.log.debug("status: %s", text)

    def point(self, ref) -> Optional[tuple[int, int]]:
        """Точка: [x, y] или имя из points."""
        if ref is None:
            return None
        if isinstance(ref, str):
            p = self.cfg.get("points", {}).get(ref)
            if p is None:
                raise KeyError(f"точка '{ref}' не откалибрована (points.{ref})")
            return int(p[0]), int(p[1])
        return int(ref[0]), int(ref[1])
