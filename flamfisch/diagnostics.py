"""Диагностика: снимок экрана с разметкой всего, что видит макрос (F9 / `debug snapshot`)."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from . import vision
from .capture import Capture, ImageCapture
from .config import Config
from .inputs import FakeInput
from .runtime import Ctx

log = logging.getLogger("flamfisch")

GREEN, RED, YELLOW, CYAN = (0, 255, 0), (0, 0, 255), (0, 255, 255), (255, 255, 0)


def _rect(img, region, color, label):
    x, y, w, h = (int(v) for v in region)
    cv2.rectangle(img, (x, y), (x + w - 1, y + h - 1), color, 2)
    cv2.putText(img, label, (x, max(14, y - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)


def analyze(cfg: Config, frame: np.ndarray) -> tuple[np.ndarray, list[str]]:
    """Разметить полный кадр экрана. Возвращает (картинка, строки отчёта)."""
    from .fishing import Fisher  # избегаем циклического импорта

    vis = frame.copy()
    lines = [f"кадр: {frame.shape[1]}x{frame.shape[0]}"]
    ctx = Ctx(cfg, ImageCapture(frame), FakeInput())
    fisher = Fisher(ctx)
    f = cfg.get("fishing")

    c = f["cast"]
    if c.get("power_region"):
        _rect(vis, c["power_region"], YELLOW, "power")
        if c.get("power_color"):
            frac = vision.fill_fraction(vision.crop(frame, c["power_region"]), c["power_color"], c["orientation"])
            lines.append(f"заброс: заполнение {frac:.2f}")
    else:
        lines.append("заброс: зона не откалибрована (будет держать fallback_hold секунд)")

    s = f["shake"]
    lines.append(f"shake: режим {fisher.shake_mode()}")
    if s.get("region"):
        _rect(vis, s["region"], CYAN, "shake")
    if fisher.shake_mode() == "click":
        hit = fisher._find_shake()
        lines.append(f"shake: кнопка {'найдена ' + str(hit) if hit else 'не найдена'}")
        if hit:
            cv2.circle(vis, hit, 14, GREEN, 3)

    r = f["reel"]
    if r.get("region"):
        reg = r["region"]
        _rect(vis, reg, GREEN, f"reel ({r.get('detect', 'auto')})")
        bar, fish, looks = fisher.detect_reel(vision.crop(frame, reg))
        lines.append(f"мини-игра: ползунок={bar} рыба={None if fish is None else round(fish)} "
                     f"похоже_на_мини-игру={looks} видна_для_макроса={fisher.reel_visible()}")
        x0, y0, _, h = (int(v) for v in reg)
        if bar:
            cv2.rectangle(vis, (x0 + bar[0], y0), (x0 + bar[1] - 1, y0 + h - 1), YELLOW, 2)
        if fish is not None:
            cv2.line(vis, (x0 + int(fish), y0 - 8), (x0 + int(fish), y0 + h + 8), RED, 2)
    else:
        lines.append("мини-игра: зона не откалибрована — вытягивание работать НЕ будет")

    t = cfg.get("totems")
    if t.get("sky_region"):
        _rect(vis, t["sky_region"], (255, 0, 255), "sky")
        b = vision.mean_brightness(vision.crop(frame, t["sky_region"]))
        lines.append(f"небо: яркость {b:.0f} (ночь < {t['night_below']}, день > {t['day_above']})")

    for name, p in (cfg.get("points") or {}).items():
        if p and (p[0] or p[1]):
            cv2.circle(vis, (int(p[0]), int(p[1])), 6, (255, 128, 0), 2)
            cv2.putText(vis, name, (int(p[0]) + 8, int(p[1])), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                        (255, 128, 0), 1, cv2.LINE_AA)
    return vis, lines


def snapshot(cfg: Config, cap: Capture, out_dir: str = "debug_frames",
             frame: Optional[np.ndarray] = None) -> Path:
    out = Path(out_dir)
    out.mkdir(exist_ok=True)
    frame = cap.grab(None) if frame is None else frame
    vis, lines = analyze(cfg, frame)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    path = out / f"snapshot_{stamp}.png"
    cv2.imwrite(str(path), vis)
    cv2.imwrite(str(out / f"snapshot_{stamp}_raw.png"), frame)
    (out / f"snapshot_{stamp}.txt").write_text("\n".join(lines), encoding="utf-8")
    for ln in lines:
        log.info("[снимок] %s", ln)
    log.info("[снимок] сохранён: %s", path.resolve())
    return path
