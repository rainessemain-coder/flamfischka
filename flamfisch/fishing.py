"""Основной цикл рыбалки: заброс -> shake -> мини-игра вытягивания."""
from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from . import vision
from .routines import load_template
from .runtime import Ctx


class CycleResult(Enum):
    CAUGHT = "caught"          # мини-игра пройдена до конца
    NO_BITE = "no_bite"        # не дождались shake/мини-игры
    SKIPPED = "skipped"        # всё выключено


@dataclass
class ReelController:
    """Каскадный регулятор «держать/отпустить»: держим полоску игрока над рыбой.

    В Fisch зажатие разгоняет полоску вправо, отпускание — влево (с инерцией).
    Из ошибки положения считаем желаемую скорость полоски (gain * ошибка + ff * скорость рыбы)
    и держим кнопку, пока полоска медленнее желаемого. Всё нормировано на ширину региона,
    поэтому коэффициенты не зависят от разрешения.
    """
    gain: float = 4.0       # 1/с: насколько резко догоняем рыбу
    ff: float = 1.0         # прямая связь по скорости рыбы
    smoothing: float = 0.5  # сглаживание оценок скорости (0..1)
    deadzone: float = 0.005

    def __post_init__(self):
        self.reset()

    def reset(self):
        self._prev_t: Optional[float] = None
        self._prev_center: Optional[float] = None
        self._prev_fish: Optional[float] = None
        self.bar_vel = 0.0
        self.fish_vel = 0.0
        self.holding = False

    def update(self, t: float, fish_x: Optional[float], bar: Optional[tuple[float, float]],
               width: float) -> bool:
        if bar is None:
            return self.holding
        center = (bar[0] + bar[1]) / 2.0 / width
        half = (bar[1] - bar[0]) / 2.0 / width
        fish = fish_x / width if fish_x is not None else (self._prev_fish if self._prev_fish is not None else center)
        if self._prev_t is not None:
            dt = max(1e-3, t - self._prev_t)
            a = self.smoothing
            self.bar_vel = (1 - a) * self.bar_vel + a * (center - self._prev_center) / dt
            self.fish_vel = (1 - a) * self.fish_vel + a * (fish - self._prev_fish) / dt
        self._prev_t, self._prev_center, self._prev_fish = t, center, fish

        # края: рыба у стенки — прижимаемся к ней
        if fish >= 1.0 - half * 0.5:
            self.holding = True
            return True
        if fish <= half * 0.5:
            self.holding = False
            return False

        v_des = self.gain * (fish - center) + self.ff * self.fish_vel
        u = v_des - self.bar_vel
        if abs(u) > self.deadzone:
            self.holding = u > 0
        return self.holding


def make_controller(reel_cfg: dict) -> ReelController:
    return ReelController(float(reel_cfg["gain"]), float(reel_cfg["ff"]),
                          float(reel_cfg["smoothing"]), float(reel_cfg["deadzone"]))


class Fisher:
    def __init__(self, ctx: Ctx):
        self.ctx = ctx
        self._holding = False

    # --- настройки ---
    @property
    def f(self) -> dict:
        return self.ctx.cfg.get("fishing")

    # --- действия ---
    def equip_rod(self) -> None:
        key = self.f.get("rod_slot_key")
        if key:
            self.ctx.inp.press(str(key))
            self.ctx.sleep(0.4)

    def cast(self) -> None:
        ctx, c = self.ctx, self.f["cast"]
        ctx.status("Заброс")
        point = ctx.point(c.get("point"))
        if point:
            ctx.inp.move(*point)
            ctx.sleep(0.05)
        ctx.inp.mouse_down("left")
        try:
            region, color = c.get("power_region"), c.get("power_color")
            if self.f.get("perfect_cast") and region and color:
                start = ctx.clock()
                best = 0.0
                while ctx.clock() - start < float(c["max_hold"]):
                    ctx.check()
                    frac = vision.fill_fraction(ctx.cap.grab(region), color, c.get("orientation", "vertical"))
                    if frac >= float(c["release_at"]):
                        break
                    # полоска пошла вниз после почти полного заполнения — отпускаем
                    if best >= 0.8 and frac < best - 0.05:
                        break
                    best = max(best, frac)
                    ctx.sleep(0.005)
            else:
                ctx.sleep(float(c["fallback_hold"]))
        finally:
            ctx.inp.mouse_up("left")
        ctx.sleep(float(c.get("settle", 0.6)))

    def detect_reel(self, img) -> tuple[Optional[tuple[int, int]], Optional[float], bool]:
        """(ползунок, x рыбы, похоже_на_мини-игру) — по цвету или автоматически (любой цвет удочки)."""
        r = self.f["reel"]
        if r.get("detect", "auto") == "color" and r.get("bar_color"):
            bar = vision.find_bar_span_multi(img, r["bar_color"], r["min_bar_col_frac"])
            fish = vision.find_fish_x_multi(img, r.get("fish_color"), int(r["fish_min_pixels"])) \
                if r.get("fish_color") else None
            return bar, fish, bar is not None
        return vision.find_reel_auto(
            img, int(r["auto_threshold"]), float(r["auto_min_col_frac"]), float(r["auto_min_bar_frac"]),
            float(r["auto_max_bar_frac"]), int(r["fish_min_pixels"]), r.get("track_bgr"))

    def reel_visible(self) -> bool:
        r = self.f["reel"]
        if not r.get("region"):
            return False
        marker = r.get("marker_template")
        if marker and self.ctx.cfg.resolve(marker).exists():
            img = self.ctx.cap.grab(r.get("marker_region") or r["region"])
            return vision.match_template(img, load_template(self.ctx, marker),
                                         float(r["marker_threshold"])) is not None
        return self.detect_reel(self.ctx.cap.grab(r["region"]))[2]

    def _find_shake(self) -> Optional[tuple[int, int]]:
        s = self.f["shake"]
        region = s.get("region")
        img = self.ctx.cap.grab(region)
        hit = None
        tpl_path = s.get("template")
        if tpl_path and self.ctx.cfg.resolve(tpl_path).exists():
            m = vision.match_template(img, load_template(self.ctx, tpl_path), float(s["threshold"]))
            hit = (m[0], m[1]) if m else None
        elif s.get("color"):
            hit = vision.find_color_blob(img, s["color"], int(s["min_pixels"]))
        if hit is None:
            return None
        ox, oy = (region[0], region[1]) if region else (0, 0)
        return ox + hit[0], oy + hit[1]

    def shake_mode(self) -> str:
        s = self.f["shake"]
        mode = s.get("mode", "auto")
        if mode != "auto":
            return mode
        tpl = s.get("template")
        if (tpl and self.ctx.cfg.resolve(tpl).exists()) or s.get("color"):
            return "click"
        return "navigation"

    def shake_phase(self) -> bool:
        """Жмём shake, пока не появится мини-игра. True — мини-игра началась.

        Режимы: click — найти кнопку на экране и кликнуть; key — жать клавишу;
        navigation — включить навигацию по интерфейсу Roblox («\») и жать Enter (не нужна калибровка).
        """
        ctx, s = self.ctx, self.f["shake"]
        ctx.status("Ожидание поклёвки / Shake")
        mode = self.shake_mode() if self.f.get("auto_shake") else "off"
        ctx.log.debug("shake: режим %s", mode)
        nav_on = False
        end = ctx.clock() + float(s["timeout"])
        try:
            while ctx.clock() < end:
                ctx.check()
                if self.reel_visible():
                    ctx.log.debug("мини-игра появилась")
                    return True
                if mode == "key":
                    ctx.inp.press(s.get("key", "enter"))
                elif mode == "navigation":
                    if not nav_on:
                        ctx.inp.press(s.get("nav_key", "backslash"))
                        nav_on = True
                        ctx.sleep(0.1)
                    ctx.inp.press(s.get("key", "enter"))
                elif mode == "click":
                    hit = self._find_shake()
                    if hit:
                        ctx.inp.click(hit)
                ctx.sleep(float(s["interval"]))
            return False
        finally:
            if nav_on:
                ctx.inp.press(s.get("nav_key", "backslash"))  # выключить навигацию

    def _set_hold(self, hold: bool) -> None:
        if hold == self._holding:
            return
        h = self.f["reel"]["hold"]
        if h.get("type") == "key" and h.get("key"):
            (self.ctx.inp.key_down if hold else self.ctx.inp.key_up)(h["key"])
        else:
            (self.ctx.inp.mouse_down if hold else self.ctx.inp.mouse_up)(h.get("button", "left"))
        self._holding = hold

    def reel_phase(self) -> bool:
        """Мини-игра. True — дошли до конца (полоска исчезла после игры)."""
        ctx, r = self.ctx, self.f["reel"]
        ctx.status("Вытягивание")
        ctl = make_controller(r)
        hold_point = ctx.point(r["hold"].get("point"))
        if hold_point and r["hold"].get("type", "mouse") == "mouse":
            ctx.inp.move(*hold_point)
        region = r["region"]
        width = float(region[2])
        frame_dt = 1.0 / max(1, int(r["fps"]))
        start = ctx.clock()
        last_seen = start
        try:
            while ctx.clock() - start < float(r["timeout"]):
                ctx.check()
                t = ctx.clock()
                img = ctx.cap.grab(region)
                bar, fish, _ = self.detect_reel(img)
                if bar is None:
                    self._set_hold(False)
                    if t - last_seen > float(r["end_grace"]):
                        ctx.log.debug("мини-игра закончилась за %.1f c", t - start)
                        return True
                else:
                    last_seen = t
                    if self.f.get("auto_reel"):
                        self._set_hold(ctl.update(t, fish, bar, width))
                spent = ctx.clock() - t
                if spent < frame_dt:
                    ctx.sleep(frame_dt - spent)
            ctx.log.warning("мини-игра: таймаут")
            return False
        finally:
            self._set_hold(False)

    def cycle(self) -> CycleResult:
        ctx, f = self.ctx, self.f
        t0 = time.monotonic()
        if f.get("equip_every_cycle"):
            self.equip_rod()
        if f.get("auto_cast"):
            self.cast()
        if not (f.get("auto_shake") or f.get("auto_reel")):
            return CycleResult.SKIPPED
        if not self.shake_phase():
            return CycleResult.NO_BITE
        ok = self.reel_phase()
        ctx.stats.last_cycle_s = time.monotonic() - t0
        ctx.sleep(float(f["post_catch_delay"]))
        return CycleResult.CAUGHT if ok else CycleResult.NO_BITE
