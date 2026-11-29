"""Калибровка: выделяете зоны мышью на скриншоте игры (аналог «Select Zone» в ExoPanda).

Управление в окне:
  зона       — тянете прямоугольник мышью, Enter/Space = подтвердить, c = пропустить
  цвет       — клик по пикселю нужного цвета (берётся участок 5x5), любая клавиша = пропустить
  точка      — клик по месту, любая клавиша = пропустить
"""
from __future__ import annotations

import time
from typing import Optional

import cv2
import numpy as np

from . import vision
from .capture import Capture, make_capture
from .config import Config

WIN = "flamfisch calibrate"


def _show_scaled(img: np.ndarray, max_w: int = 1600) -> tuple[np.ndarray, float]:
    scale = min(1.0, max_w / img.shape[1])
    if scale < 1.0:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return img, scale


def pick_region(img: np.ndarray, title: str) -> Optional[list[int]]:
    shown, s = _show_scaled(img)
    print(f"\n[зона] {title}\n  выделите мышью и нажмите Enter (c — пропустить)")
    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
    cv2.setWindowTitle(WIN, f"ЗОНА: {title}")
    x, y, w, h = cv2.selectROI(WIN, shown, showCrosshair=True, fromCenter=False)
    if w == 0 or h == 0:
        return None
    return [int(x / s), int(y / s), int(w / s), int(h / s)]


def pick_point(img: np.ndarray, title: str) -> Optional[tuple[int, int]]:
    shown, s = _show_scaled(img)
    print(f"\n[точка/цвет] {title}\n  кликните мышью (любая клавиша — пропустить)")
    clicked: list[tuple[int, int]] = []

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            clicked.append((int(x / s), int(y / s)))

    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
    cv2.setWindowTitle(WIN, f"КЛИК: {title}")
    cv2.setMouseCallback(WIN, on_mouse)
    cv2.imshow(WIN, shown)
    while not clicked:
        if cv2.waitKey(30) != -1:
            break
    cv2.setMouseCallback(WIN, lambda *a: None)
    return clicked[0] if clicked else None


def pick_color(img: np.ndarray, title: str, tol=(8, 60, 60)) -> Optional[dict]:
    p = pick_point(img, title)
    if p is None:
        return None
    x, y = p
    patch = img[max(0, y - 2):y + 3, max(0, x - 2):x + 3]
    color = vision.color_from_patch(patch, tol)
    print(f"  цвет HSV: {color}")
    return color


def save_template(cfg: Config, img: np.ndarray, region: list[int], rel: str) -> None:
    path = cfg.resolve(rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), vision.crop(img, region))
    print(f"  шаблон сохранён: {path}")


def countdown_grab(cap: Capture, what: str, seconds: int = 5) -> np.ndarray:
    input(f"\n>>> Сделайте так, чтобы на экране было видно: {what}\n    Нажмите Enter здесь, "
          f"затем за {seconds} с переключитесь в игру...")
    for i in range(seconds, 0, -1):
        print(f"  {i}...", end=" ", flush=True)
        time.sleep(1)
    print("снимок!")
    return cap.grab(None)


def get_frame(cap: Capture, what: str, image: Optional[str]) -> np.ndarray:
    if image:
        return cv2.imread(image)
    return countdown_grab(cap, what)


SECTIONS = ("cast", "shake", "reel", "sky", "points")


def _show_reel_detection(cfg: Config, img: np.ndarray) -> None:
    """Сразу показать, что распознаётся в мини-игре, чтобы не гадать."""
    from .diagnostics import analyze
    vis, lines = analyze(cfg, img)
    for ln in lines:
        if ln.startswith("мини-игра"):
            print("  " + ln)
    x, y, w, h = cfg.get("fishing.reel.region")
    pad = 40
    crop = vis[max(0, y - pad):y + h + pad, max(0, x - pad):x + w + pad]
    crop = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
    cv2.setWindowTitle(WIN, "Жёлтая рамка = ползунок, красная линия = рыба. Любая клавиша - дальше")
    cv2.imshow(WIN, crop)
    cv2.waitKey(0)


def run(cfg: Config, sections: tuple[str, ...] = SECTIONS, image: Optional[str] = None) -> None:
    cap = make_capture(cfg.get("backend.capture")) if not image else None

    if "cast" in sections:
        img = get_frame(cap, "полоска силы заброса (зажмите кнопку заброса и держите)", image)
        r = pick_region(img, "полоска силы заброса")
        if r:
            cfg.set("fishing.cast.power_region", r)
            cfg.set("fishing.cast.orientation", "vertical" if r[3] >= r[2] else "horizontal")
            c = pick_color(img, "ЗАПОЛНЕННАЯ часть полоски силы")
            if c:
                cfg.set("fishing.cast.power_color", c)
        p = pick_point(img, "куда нажимать для заброса (например центр экрана)")
        if p:
            cfg.set("fishing.cast.point", list(p))

    if "shake" in sections:
        img = get_frame(cap, "кнопка Shake", image)
        r = pick_region(img, "ОБЛАСТЬ, где может появляться кнопка Shake (большая)")
        if r:
            cfg.set("fishing.shake.region", r)
        t = pick_region(img, "САМА кнопка Shake (плотно, для шаблона)")
        if t:
            save_template(cfg, img, t, cfg.get("fishing.shake.template"))

    if "reel" in sections:
        img = get_frame(cap, "мини-игра вытягивания (полоса с рыбой)", image)
        r = pick_region(img, "полоса мини-игры: ТОЛЬКО дорожка, по всей ширине, без рамки и текста")
        if r:
            cfg.set("fishing.reel.region", r)
            cfg.set("fishing.reel.detect", "auto")
            p = pick_point(img, "ПУСТОЕ место дорожки (не ползунок и не рыба)")
            if p:
                b, g, rr = (int(v) for v in img[p[1], p[0]])
                cfg.set("fishing.reel.track_bgr", [b, g, rr])
            m = pick_region(img, "НЕПОДВИЖНАЯ часть интерфейса мини-игры (рамка/надпись) — c, если нет")
            if m:
                pad = 20
                cfg.set("fishing.reel.marker_region", [max(0, m[0] - pad), max(0, m[1] - pad),
                                                       m[2] + 2 * pad, m[3] + 2 * pad])
                cfg.set("fishing.reel.marker_template", "templates/reel_marker.png")
                save_template(cfg, img, m, "templates/reel_marker.png")
            _show_reel_detection(cfg, img)

    if "rodcolor" in sections:
        # режим по цветам: добавить цвет ещё одной удочки к списку
        img = get_frame(cap, "мини-игра с НОВОЙ удочкой", image)
        bar = pick_color(img, "ползунок этой удочки")
        if bar:
            colors = cfg.get("fishing.reel.bar_color") or []
            colors = [colors] if isinstance(colors, dict) else list(colors)
            colors.append(bar)
            cfg.set("fishing.reel.bar_color", colors)
            fish = pick_color(img, "иконка рыбы", tol=(10, 50, 50))
            if fish:
                fc = cfg.get("fishing.reel.fish_color") or []
                fc = [fc] if isinstance(fc, dict) else list(fc)
                fc.append(fish)
                cfg.set("fishing.reel.fish_color", fc)
            cfg.set("fishing.reel.detect", "color")
            print(f"  цветов удочек в списке: {len(colors)} (режим detect: color)")

    if "sky" in sections:
        img = get_frame(cap, "небо (для определения дня/ночи)", image)
        r = pick_region(img, "участок неба без интерфейса")
        if r:
            cfg.set("totems.sky_region", r)
            b = vision.mean_brightness(vision.crop(img, r))
            print(f"  яркость сейчас: {b:.0f}. Ночью обычно < 70, днём > 100 — "
                  f"проверьте командой `debug sky` и поправьте night_below/day_above")

    if "points" in sections:
        names = list(cfg.get("points", {}).keys()) or []
        extra = input("\nИмена точек для рутин через запятую (Enter — оставить "
                      f"{names or 'пусто'}): ").strip()
        if extra:
            names = [n.strip() for n in extra.split(",") if n.strip()]
        for name in names:
            img = get_frame(cap, f"место для точки '{name}'", image)
            p = pick_point(img, f"точка '{name}'")
            if p:
                cfg.data.setdefault("points", {})[name] = list(p)

    cv2.destroyAllWindows()
    cfg.save()
    print(f"\nКонфиг сохранён: {cfg.path}")
