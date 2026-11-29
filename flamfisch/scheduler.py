"""Пассивные задачи между забросами: тотемы (Sundial/Aurora) и аквариум."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable, Optional

from . import vision
from .routines import run_routine
from .runtime import Ctx


class PersistentState:
    """Таймеры переживают перезапуск макроса (иначе часовой кулдаун корма сбивался бы)."""

    def __init__(self, path: Path):
        self.path = path
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        try:
            self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        except OSError:
            pass


class DayNight:
    """Определение дня/ночи по яркости участка неба, с гистерезисом."""

    def __init__(self, night_below: float, day_above: float):
        self.night_below = night_below
        self.day_above = day_above
        self.is_night: Optional[bool] = None

    def update(self, brightness: float) -> Optional[bool]:
        if brightness < self.night_below:
            self.is_night = True
        elif brightness > self.day_above:
            self.is_night = False
        return self.is_night


class TotemManager:
    """Стратегия как в гайде: днём Sundial -> ночь -> Aurora; ночью Aurora один раз за ночь."""

    def __init__(self, ctx: Ctx, state: PersistentState,
                 wall: Callable[[], float] = time.time):
        self.ctx = ctx
        self.state = state
        self.wall = wall
        t = ctx.cfg.get("totems")
        self.daynight = DayNight(float(t["night_below"]), float(t["day_above"]))
        self.aurora_this_night = False
        self._last_check = -1e9

    @property
    def t(self) -> dict:
        return self.ctx.cfg.get("totems")

    def _available(self, name: str) -> bool:
        cfg = self.t[name]
        return bool(cfg.get("enabled")) and bool(cfg.get("routine")) and int(cfg.get("count", -1)) != 0

    def _consume(self, name: str) -> None:
        cfg = self.t[name]
        if int(cfg.get("count", -1)) > 0:
            cfg["count"] = int(cfg["count"]) - 1
        self.ctx.stats.totems_used[name] += 1

    def sky_night(self) -> Optional[bool]:
        region = self.t.get("sky_region")
        if not region:
            return None
        return self.daynight.update(vision.mean_brightness(self.ctx.cap.grab(region)))

    def use(self, name: str) -> bool:
        self.ctx.status(f"Тотем: {name}")
        self.ctx.log.info("используем тотем %s", name)
        ok = run_routine(self.ctx, self.t[name]["routine"], name)
        if ok:
            self._consume(name)
        return ok

    def plan(self, is_night: Optional[bool]) -> Optional[str]:
        """Что делать сейчас: 'aurora' | 'sundial' | 'interval' | None (чистая логика, тестируется)."""
        if self.t.get("mode") == "interval" or is_night is None:
            last = float(self.state.get("totem_last", 0))
            if self.wall() - last >= float(self.t["interval_min"]) * 60:
                return "interval"
            return None
        if is_night:
            if not self.aurora_this_night and self._available("aurora"):
                return "aurora"
            return None
        self.aurora_this_night = False
        if self._available("sundial") and self._available("aurora"):
            return "sundial"
        return None

    def tick(self) -> bool:
        """Вызывается между забросами. True — что-то сделали (нужно заново взять удочку)."""
        if not self.t.get("enabled"):
            return False
        now = self.ctx.clock()
        if now - self._last_check < float(self.t["check_every"]):
            return False
        self._last_check = now
        action = self.plan(self.sky_night())
        if action is None:
            return False
        if action == "aurora":
            if self.use("aurora"):
                self.aurora_this_night = True
            return True
        if action == "sundial":
            if not self.use("sundial"):
                return True
            # ждём ночь, затем Aurora
            end = self.ctx.clock() + float(self.t["after_sundial_wait"])
            while self.ctx.clock() < end:
                if self.sky_night():
                    break
                self.ctx.sleep(1.0)
            if self.use("aurora"):
                self.aurora_this_night = True
            return True
        # interval: без определения неба — Sundial (если есть) + Aurora по таймеру
        if self._available("sundial"):
            self.use("sundial")
            self.ctx.sleep(float(self.t["after_sundial_wait"]))
        if self._available("aurora"):
            self.use("aurora")
        self.state.set("totem_last", self.wall())
        return True


class AquariumManager:
    """Раз в час: покормить все три корма, докупить, (опционально) забрать награду."""

    def __init__(self, ctx: Ctx, state: PersistentState, wall: Callable[[], float] = time.time):
        self.ctx = ctx
        self.state = state
        self.wall = wall

    @property
    def a(self) -> dict:
        return self.ctx.cfg.get("aquarium")

    def due(self) -> bool:
        if not self.a.get("enabled") or not self.a.get("routine"):
            return False
        last = float(self.state.get("aquarium_last", 0))
        return self.wall() - last >= float(self.a["interval_min"]) * 60

    def tick(self) -> bool:
        if not self.due():
            return False
        ctx = self.ctx
        ctx.status("Аквариум: кормление")
        ok = run_routine(ctx, self.a["routine"], "aquarium.feed")
        if self.a.get("rebuy_routine"):
            ctx.status("Аквариум: докупка корма")
            run_routine(ctx, self.a["rebuy_routine"], "aquarium.rebuy")
        if self.a.get("auto_claim") and self.a.get("claim_routine"):
            ctx.status("Аквариум: сбор награды")
            run_routine(ctx, self.a["claim_routine"], "aquarium.claim")
        if ok:
            self.state.set("aquarium_last", self.wall())
            ctx.stats.aquarium_runs += 1
        else:
            # повторить через 5 минут, а не через час
            self.state.set("aquarium_last", self.wall() - float(self.a["interval_min"]) * 60 + 300)
        return True
