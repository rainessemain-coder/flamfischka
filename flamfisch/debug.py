"""Отладка распознавания на живом экране: печатает, что видит макрос, и сохраняет кадры с разметкой."""
from __future__ import annotations

import time
from pathlib import Path

import cv2

from . import vision
from .capture import make_capture
from .config import Config
from .fishing import make_controller


def run(cfg: Config, what: str, seconds: float = 15.0, out_dir: str = "debug_frames") -> None:
    cap = make_capture(cfg.get("backend.capture"))
    out = Path(out_dir)
    out.mkdir(exist_ok=True)
    end = time.time() + seconds
    n = 0
    ctl = make_controller(cfg.get("fishing.reel"))
    print(f"debug {what}: {seconds:.0f} c, кадры -> {out}/")
    while time.time() < end:
        if what == "reel":
            r = cfg.get("fishing.reel")
            img = cap.grab(r["region"])
            bar = vision.find_bar_span(img, r["bar_color"], r["min_bar_col_frac"]) if r.get("bar_color") else None
            fish = vision.find_fish_x(img, r["fish_color"], r["fish_min_pixels"]) if r.get("fish_color") else None
            hold = ctl.update(time.monotonic(), fish, bar, float(r["region"][2]))
            print(f"bar={bar} fish={fish} -> {'HOLD' if hold else 'release'}")
            vis = img.copy()
            if bar:
                cv2.rectangle(vis, (bar[0], 0), (bar[1] - 1, vis.shape[0] - 1), (0, 255, 0), 2)
            if fish is not None:
                cv2.line(vis, (int(fish), 0), (int(fish), vis.shape[0] - 1), (0, 0, 255), 2)
        elif what == "cast":
            c = cfg.get("fishing.cast")
            img = cap.grab(c["power_region"])
            frac = vision.fill_fraction(img, c["power_color"], c["orientation"])
            print(f"заполнение: {frac:.2f}")
            vis = img
        elif what == "shake":
            s = cfg.get("fishing.shake")
            img = cap.grab(s.get("region"))
            tpl_path = cfg.resolve(s["template"])
            tpl = cv2.imread(str(tpl_path))
            hit = vision.match_template(img, tpl, 0.0) if tpl is not None else None
            print(f"shake: {hit} (порог {s['threshold']})")
            vis = img.copy()
            if hit and hit[2] >= s["threshold"]:
                cv2.circle(vis, (hit[0], hit[1]), 12, (0, 255, 0), 3)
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
