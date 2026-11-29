"""Отладка распознавания на живом экране: печатает, что видит макрос, и сохраняет кадры с разметкой."""
from __future__ import annotations

import time
from pathlib import Path

import cv2

from . import diagnostics, vision
from .capture import make_capture
from .config import Config
from .fishing import Fisher, make_controller
from .inputs import FakeInput
from .runtime import Ctx


def run(cfg: Config, what: str, seconds: float = 15.0, out_dir: str = "debug_frames") -> None:
    cap = make_capture(cfg.get("backend.capture"))
    if what == "snapshot":
        print(f"Снимок через 3 с — переключитесь в игру...")
        time.sleep(3)
        print(diagnostics.snapshot(cfg, cap, out_dir))
        return
    out = Path(out_dir)
    out.mkdir(exist_ok=True)
    ctx = Ctx(cfg, cap, FakeInput())
    fisher = Fisher(ctx)
    ctl = make_controller(cfg.get("fishing.reel"))
    end = time.time() + seconds
    n = 0
    print(f"debug {what}: {seconds:.0f} c, кадры -> {out}/")
    while time.time() < end:
        if what == "reel":
            r = cfg.get("fishing.reel")
            if not r.get("region"):
                raise SystemExit("зона мини-игры не откалибрована: calibrate reel")
            img = cap.grab(r["region"])
            bar, fish, looks = fisher.detect_reel(img)
            hold = ctl.update(time.monotonic(), fish, bar, float(r["region"][2]))
            print(f"ползунок={bar} рыба={None if fish is None else round(fish)} "
                  f"мини-игра={looks} -> {'ДЕРЖАТЬ' if hold else 'отпустить'}")
            vis = img.copy()
            if bar:
                cv2.rectangle(vis, (bar[0], 0), (bar[1] - 1, vis.shape[0] - 1), (0, 255, 255), 2)
            if fish is not None:
                cv2.line(vis, (int(fish), 0), (int(fish), vis.shape[0] - 1), (0, 0, 255), 2)
        elif what == "cast":
            c = cfg.get("fishing.cast")
            img = cap.grab(c["power_region"])
            print(f"заполнение: {vision.fill_fraction(img, c['power_color'], c['orientation']):.2f}")
            vis = img
        elif what == "shake":
            print(f"режим: {fisher.shake_mode()}, кнопка: {fisher._find_shake()}")
            vis = cap.grab(cfg.get("fishing.shake.region"))
        elif what == "sky":
            img = cap.grab(cfg.get("totems.sky_region"))
            print(f"яркость неба: {vision.mean_brightness(img):.0f} "
                  f"(ночь < {cfg.get('totems.night_below')}, день > {cfg.get('totems.day_above')})")
            vis = img
            time.sleep(0.9)
        else:
            raise SystemExit(f"неизвестно: {what}")
        if n % 10 == 0:
            cv2.imwrite(str(out / f"{what}_{n:04d}.png"), vis)
        n += 1
        time.sleep(0.03)
