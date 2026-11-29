"""Рутины — последовательности шагов (клавиши, клики, ожидания) для тотемов, аквариума и т.д.

Формат шага (один ключ-действие на шаг):
  {key: "2"}                         нажать клавишу
  {hold_key: "w", seconds: 1.0}      зажать клавишу
  {click: "aquarium_feed"}           клик по именованной точке (или [x, y])
  {click: [960, 540], button: right}
  {hold_click: [x, y], seconds: 1.0} зажать кнопку мыши
  {move: "name"}                     переместить курсор
  {wait: 1.5}                        пауза
  {wait_template: "templates/x.png", region: [x,y,w,h], timeout: 10, threshold: 0.8}
  {click_template: "templates/x.png", region: [...], timeout: 10}
  {repeat: 3, steps: [...]}          повторить вложенные шаги
"""
from __future__ import annotations

from typing import Any

import cv2

from . import vision
from .runtime import Ctx

_template_cache: dict[str, Any] = {}


def load_template(ctx: Ctx, rel: str):
    path = str(ctx.cfg.resolve(rel))
    if path not in _template_cache:
        img = cv2.imread(path, cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(f"шаблон не найден: {path}")
        _template_cache[path] = img
    return _template_cache[path]


def wait_for_template(ctx: Ctx, rel: str, region, timeout: float, threshold: float = 0.8):
    tpl = load_template(ctx, rel)
    end = ctx.clock() + timeout
    while ctx.clock() < end:
        ctx.check()
        img = ctx.cap.grab(region)
        hit = vision.match_template(img, tpl, threshold)
        if hit:
            ox, oy = (region[0], region[1]) if region else (0, 0)
            return ox + hit[0], oy + hit[1]
        ctx.sleep(0.1)
    return None


def run_routine(ctx: Ctx, steps: list[dict], name: str = "routine") -> bool:
    """Выполнить шаги. Возвращает False, если какое-то ожидание шаблона не дождалось."""
    for i, step in enumerate(steps or []):
        ctx.check()
        ok = run_step(ctx, step)
        if ok is False:
            ctx.log.warning("%s: шаг %d (%s) не выполнен", name, i + 1, step)
            return False
    return True


def run_step(ctx: Ctx, step: dict) -> bool:
    inp = ctx.inp
    if "key" in step:
        inp.press(step["key"], step.get("hold", 0.05))
    elif "hold_key" in step:
        inp.key_down(step["hold_key"])
        try:
            ctx.sleep(float(step.get("seconds", 0.5)))
        finally:
            inp.key_up(step["hold_key"])
    elif "click" in step:
        inp.click(ctx.point(step["click"]), step.get("button", "left"))
    elif "hold_click" in step:
        p = ctx.point(step["hold_click"])
        if p:
            inp.move(*p)
        btn = step.get("button", "left")
        inp.mouse_down(btn)
        try:
            ctx.sleep(float(step.get("seconds", 0.5)))
        finally:
            inp.mouse_up(btn)
    elif "move" in step:
        inp.move(*ctx.point(step["move"]))
    elif "wait" in step:
        ctx.sleep(float(step["wait"]))
    elif "wait_template" in step:
        return wait_for_template(ctx, step["wait_template"], step.get("region"),
                                 float(step.get("timeout", 10)), float(step.get("threshold", 0.8))) is not None
    elif "click_template" in step:
        hit = wait_for_template(ctx, step["click_template"], step.get("region"),
                                float(step.get("timeout", 10)), float(step.get("threshold", 0.8)))
        if hit is None:
            return False
        inp.click(hit, step.get("button", "left"))
    elif "repeat" in step:
        for _ in range(int(step["repeat"])):
            if not run_routine(ctx, step.get("steps", []), "repeat"):
                return False
    else:
        raise ValueError(f"неизвестный шаг рутины: {step}")
    ctx.sleep(float(step.get("after", 0.15)))
    return True
