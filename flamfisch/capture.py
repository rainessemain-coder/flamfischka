"""Захват экрана: mss (X11 / XWayland), grim (Wayland на wlroots: Hyprland, Sway и т.п.)."""
from __future__ import annotations

import os
import sys
import shutil
import subprocess
from typing import Optional, Sequence

import cv2
import numpy as np


class Capture:
    name = "base"

    def grab(self, region: Optional[Sequence[int]] = None) -> np.ndarray:
        """BGR-кадр региона [x, y, w, h] (или всего экрана)."""
        raise NotImplementedError

    def close(self) -> None:
        pass


class MssCapture(Capture):
    name = "mss"

    def __init__(self) -> None:
        import mss  # noqa: WPS433
        self._mss = mss.mss()
        # координаты в конфиге — от левого верхнего угла всего рабочего стола (все мониторы)
        self.origin = (self._mss.monitors[0]["left"], self._mss.monitors[0]["top"])

    def grab(self, region=None):
        if region is None:
            mon = self._mss.monitors[0]
        else:
            x, y, w, h = (int(v) for v in region)
            mon = {"left": self.origin[0] + x, "top": self.origin[1] + y, "width": w, "height": h}
        shot = self._mss.grab(mon)
        return np.ascontiguousarray(np.asarray(shot)[:, :, :3])

    def close(self):
        self._mss.close()


class GrimCapture(Capture):
    name = "grim"

    def grab(self, region=None):
        cmd = ["grim", "-t", "ppm"]
        if region is not None:
            x, y, w, h = (int(v) for v in region)
            cmd += ["-g", f"{x},{y} {w}x{h}"]
        cmd.append("-")
        data = subprocess.run(cmd, check=True, capture_output=True).stdout
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise RuntimeError("grim вернул пустой кадр")
        return img


class ImageCapture(Capture):
    """Кадры из файла/массива — для тестов и отладки калибровки."""
    name = "image"

    def __init__(self, img: np.ndarray | str):
        self.img = cv2.imread(img) if isinstance(img, str) else img

    def grab(self, region=None):
        if region is None:
            return self.img.copy()
        x, y, w, h = (int(v) for v in region)
        return self.img[y:y + h, x:x + w].copy()


def session_type() -> str:
    return os.environ.get("XDG_SESSION_TYPE", "").lower() or (
        "wayland" if os.environ.get("WAYLAND_DISPLAY") else "x11" if os.environ.get("DISPLAY") else "unknown")


def make_capture(kind: str = "auto") -> Capture:
    if kind == "mss":
        return MssCapture()
    if kind == "grim":
        return GrimCapture()
    # auto
    if sys.platform == "win32":
        return MssCapture()
    if session_type() == "wayland" and shutil.which("grim"):
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
        if not any(d in desktop for d in ("gnome", "kde")):
            return GrimCapture()
    return MssCapture()
