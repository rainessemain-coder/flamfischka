"""Чистые функции компьютерного зрения (без доступа к экрану — легко тестировать)."""
from __future__ import annotations

from typing import Optional, Sequence

import cv2
import numpy as np


def crop(img: np.ndarray, region: Sequence[int]) -> np.ndarray:
    x, y, w, h = (int(v) for v in region)
    return img[y:y + h, x:x + w]


def hsv_mask(bgr: np.ndarray, color: dict) -> np.ndarray:
    """Маска пикселей в диапазоне HSV. Поддерживает переход оттенка через 0 (low.h > high.h)."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    lo = np.array(color["low"], dtype=np.uint8)
    hi = np.array(color["high"], dtype=np.uint8)
    if lo[0] <= hi[0]:
        return cv2.inRange(hsv, lo, hi)
    m1 = cv2.inRange(hsv, lo, np.array([179, hi[1], hi[2]], dtype=np.uint8))
    m2 = cv2.inRange(hsv, np.array([0, lo[1], lo[2]], dtype=np.uint8), hi)
    return cv2.bitwise_or(m1, m2)


def color_from_patch(bgr_patch: np.ndarray, tol: Sequence[int] = (8, 60, 60)) -> dict:
    """Диапазон HSV вокруг медианного цвета участка (для калибровки по клику)."""
    hsv = cv2.cvtColor(bgr_patch, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    med = np.median(hsv, axis=0).astype(int)
    h, s, v = med
    th, ts, tv = tol
    low = [int((h - th) % 180), max(0, s - ts), max(0, v - tv)]
    high = [int((h + th) % 180), min(255, s + ts), min(255, v + tv)]
    # для почти бесцветных пикселей оттенок не важен
    if s < 40:
        low[0], high[0] = 0, 179
    return {"low": low, "high": high}


def runs(flags: np.ndarray) -> list[tuple[int, int]]:
    """Непрерывные отрезки True: список (start, end_exclusive)."""
    out: list[tuple[int, int]] = []
    start = None
    for i, f in enumerate(flags):
        if f and start is None:
            start = i
        elif not f and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(flags)))
    return out


def find_bar_span(region_img: np.ndarray, color: dict, min_col_frac: float = 0.35,
                  min_width: int = 4) -> Optional[tuple[int, int]]:
    """Самый широкий горизонтальный отрезок колонок, где цвет полоски игрока занимает >= min_col_frac высоты."""
    mask = hsv_mask(region_img, color) > 0
    if mask.size == 0:
        return None
    col_frac = mask.mean(axis=0)
    spans = [r for r in runs(col_frac >= min_col_frac) if r[1] - r[0] >= min_width]
    if not spans:
        return None
    return max(spans, key=lambda r: r[1] - r[0])


def find_fish_x(region_img: np.ndarray, color: dict, min_pixels: int = 12) -> Optional[float]:
    """X-координата (в пикселях региона) центра иконки рыбы по цвету."""
    mask = hsv_mask(region_img, color)
    n, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 1:
        return None
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[best, cv2.CC_STAT_AREA] < min_pixels:
        return None
    return float(centroids[best][0])


def fill_fraction(region_img: np.ndarray, color: dict, orientation: str = "vertical",
                  line_frac: float = 0.3) -> float:
    """Доля заполнения полоски (0..1). vertical = заполняется снизу вверх."""
    mask = hsv_mask(region_img, color) > 0
    if mask.size == 0:
        return 0.0
    if orientation == "vertical":
        filled = mask.mean(axis=1) >= line_frac
    else:
        filled = mask.mean(axis=0) >= line_frac
    return float(filled.mean())


def match_template(img: np.ndarray, template: np.ndarray,
                   threshold: float = 0.75) -> Optional[tuple[int, int, float]]:
    """Центр лучшего совпадения шаблона (x, y, score) или None."""
    if img.shape[0] < template.shape[0] or img.shape[1] < template.shape[1]:
        return None
    res = cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(res)
    if score < threshold:
        return None
    th, tw = template.shape[:2]
    return loc[0] + tw // 2, loc[1] + th // 2, float(score)


def find_color_blob(img: np.ndarray, color: dict, min_pixels: int = 150) -> Optional[tuple[int, int]]:
    """Центр самого крупного пятна заданного цвета (для кнопки Shake без шаблона)."""
    mask = hsv_mask(img, color)
    n, _, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 1:
        return None
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[best, cv2.CC_STAT_AREA] < min_pixels:
        return None
    cx, cy = centroids[best]
    return int(cx), int(cy)


def mean_brightness(img: np.ndarray) -> float:
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    return float(hsv[..., 2].mean())


def _largest_blob_x(mask: np.ndarray, min_pixels: int) -> Optional[float]:
    n, _, stats, centroids = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if n <= 1:
        return None
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if stats[best, cv2.CC_STAT_AREA] < min_pixels:
        return None
    return float(centroids[best][0])


def find_reel_auto(region_img: np.ndarray, threshold: int = 40, min_col_frac: float = 0.6,
                   min_bar_frac: float = 0.08, max_bar_frac: float = 0.85, fish_min_pixels: int = 8,
                   track_bgr: Optional[Sequence[int]] = None
                   ) -> tuple[Optional[tuple[int, int]], Optional[float], bool]:
    """Распознавание мини-игры БЕЗ знания цвета ползунка (удочки с уникальными цветами).

    Ползунок — самая широкая полоса колонок, отличающихся от фона дорожки по всей высоте.
    Рыба — отдельное пятно вне ползунка, а если она внутри — пятно, отличающееся от цвета ползунка.
    Возвращает (bar_span | None, fish_x | None, looks_like_reel).
    """
    h, w = region_img.shape[:2]
    f = region_img.astype(np.int16)
    bg = np.median(f, axis=1, keepdims=True)  # фон по строкам: работает, пока ползунок < 50% ширины
    if track_bgr is not None:
        track = np.array(track_bgr, dtype=np.int16).reshape(1, 1, 3)
        # медиана «съехала» на цвет ползунка (он шире половины) — берём откалиброванный цвет дорожки
        if np.abs(bg - track).max(axis=2).mean() > threshold:
            bg = np.broadcast_to(track, bg.shape)
    fg = np.abs(f - bg).max(axis=2) > threshold
    col_frac = fg.mean(axis=0)

    bar = None
    cands = [r for r in runs(col_frac >= min_col_frac)
             if min_bar_frac * w <= r[1] - r[0] <= max_bar_frac * w]
    if cands:
        bar = max(cands, key=lambda r: r[1] - r[0])

    # похоже ли на мини-игру: есть чистый фон и ползунок
    clean_bg = float((col_frac < 0.1).mean())
    looks_like_reel = bar is not None and clean_bg >= 0.1

    fish = None
    outside = fg.copy()
    if bar is not None:
        outside[:, max(0, bar[0] - 1):min(w, bar[1] + 1)] = False
    fish = _largest_blob_x(outside, fish_min_pixels)
    if fish is None and bar is not None:
        sub = f[:, bar[0]:bar[1]]
        bar_color = np.median(sub, axis=1, keepdims=True)
        inside = np.abs(sub - bar_color).max(axis=2) > threshold
        x = _largest_blob_x(inside, fish_min_pixels)
        if x is not None:
            fish = bar[0] + x
    return bar, fish, looks_like_reel


def find_bar_span_multi(region_img: np.ndarray, colors, min_col_frac: float = 0.35):
    """Как find_bar_span, но для списка цветов (несколько удочек): берём самый широкий результат."""
    if isinstance(colors, dict):
        colors = [colors]
    best = None
    for c in colors or []:
        span = find_bar_span(region_img, c, min_col_frac)
        if span and (best is None or span[1] - span[0] > best[1] - best[0]):
            best = span
    return best


def find_fish_x_multi(region_img: np.ndarray, colors, min_pixels: int = 12):
    if isinstance(colors, dict):
        colors = [colors]
    for c in colors or []:
        x = find_fish_x(region_img, c, min_pixels)
        if x is not None:
            return x
    return None
