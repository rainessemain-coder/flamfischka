"""Удочки с уникальными цветами ползунка: распознавание без знания цвета."""
import numpy as np
import pytest

from flamfisch import vision
from flamfisch.fishing import Fisher

from test_fishing import make

ROD_COLORS = {
    "white": (235, 235, 235), "red": (40, 40, 220), "green": (60, 200, 60),
    "purple": (200, 50, 160), "gold": (40, 190, 230), "dark_blue": (140, 60, 20),
}
FISH = (90, 90, 90)


def frame(bar_bgr, bar=(50, 130), fish_x=200, w=400, h=30, bg=(40, 30, 20), gradient=False):
    img = np.full((h, w, 3), bg, np.uint8)
    if gradient:  # полупрозрачная дорожка: фон меняется по высоте
        for y in range(h):
            img[y] = np.clip(np.array(bg) + y * 2, 0, 255)
    img[:, bar[0]:bar[1]] = bar_bgr
    img[10:20, fish_x - 4:fish_x + 4] = FISH
    return img


@pytest.mark.parametrize("name", list(ROD_COLORS))
@pytest.mark.parametrize("fish_x", [250, 90])  # снаружи и внутри ползунка
def test_auto_any_rod_color(name, fish_x):
    bar, fish, ok = vision.find_reel_auto(frame(ROD_COLORS[name], fish_x=fish_x))
    assert ok and bar == (50, 130), (name, bar)
    assert fish is not None and abs(fish - (fish_x - 0.5)) < 2, (name, fish)


def test_auto_gradient_track():
    bar, fish, ok = vision.find_reel_auto(frame(ROD_COLORS["red"], gradient=True))
    assert ok and bar == (50, 130) and abs(fish - 199.5) < 2


def test_auto_wide_bar_needs_track_color():
    img = frame(ROD_COLORS["green"], bar=(20, 300), fish_x=350)
    bar, fish, ok = vision.find_reel_auto(img, track_bgr=(40, 30, 20))
    assert bar == (20, 300) and abs(fish - 349.5) < 2


def test_auto_no_minigame():
    empty = np.full((30, 400, 3), (40, 30, 20), np.uint8)
    assert vision.find_reel_auto(empty)[2] is False
    noise = np.random.default_rng(0).integers(0, 255, (30, 400, 3), dtype=np.uint8)
    assert vision.find_reel_auto(noise)[2] is False


@pytest.mark.parametrize("name", ["red", "gold", "dark_blue"])
def test_reel_sim_auto_with_colored_rod(name):
    ctx, sim, inp = make({"seed": 2, "duration": 20, "bar_bgr": ROD_COLORS[name], "fish_bgr": FISH})
    ctx.cfg.set("fishing.reel.detect", "auto")
    assert Fisher(ctx).reel_phase() is True
    assert sim.inside / sim.frames > 0.8


def test_color_mode_list_of_rods():
    ctx, sim, inp = make({"seed": 1, "duration": 15, "bar_bgr": ROD_COLORS["green"], "fish_bgr": FISH})
    ctx.cfg.set("fishing.reel.detect", "color")
    ctx.cfg.set("fishing.reel.bar_color", [
        {"low": [0, 0, 200], "high": [179, 40, 255]},       # белая удочка
        {"low": [50, 120, 120], "high": [70, 255, 255]},    # зелёная удочка
    ])
    ctx.cfg.set("fishing.reel.fish_color", {"low": [0, 0, 60], "high": [179, 30, 120]})
    assert Fisher(ctx).reel_phase() is True
    assert sim.inside / sim.frames > 0.8


def test_shake_navigation_mode():
    ctx, sim, inp = make({"start_at": 1.0, "duration": 5})
    ctx.cfg.set("fishing.shake.mode", "auto")   # шаблона нет -> navigation
    ctx.cfg.set("fishing.shake.template", "templates/does_not_exist.png")
    f = Fisher(ctx)
    assert f.shake_mode() == "navigation"
    assert f.shake_phase() is True
    downs = [e[1] for e in inp.events if e[0] == "keydown"]
    assert downs[0] == "BACKSLASH" and "ENTER" in downs and downs[-1] == "BACKSLASH"


def test_diagnostics_analyze():
    from flamfisch.config import Config
    from flamfisch.diagnostics import analyze
    full = np.zeros((300, 600, 3), np.uint8)
    full[100:130, 100:500] = frame(ROD_COLORS["purple"])
    cfg = Config({"fishing": {"reel": {"region": [100, 100, 400, 30]}}})
    vis, lines = analyze(cfg, full)
    assert vis.shape == full.shape
    assert any("ползунок=(50, 130)" in ln for ln in lines), lines
