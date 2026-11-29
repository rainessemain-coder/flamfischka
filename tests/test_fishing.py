import numpy as np
import pytest

from flamfisch.config import Config
from flamfisch.fishing import CycleResult, Fisher
from flamfisch.inputs import FakeInput
from flamfisch.runtime import Ctx

from sim import BAR_HSV, FISH_HSV, REGION, Clock, ReelSim


def make(sim_kwargs=None, cfg_over=None):
    clock = Clock()
    inp = FakeInput()
    sim = ReelSim(clock, inp, **(sim_kwargs or {}))
    data = {"fishing": {"auto_cast": False, "post_catch_delay": 0,
                        "reel": {"region": REGION, "bar_color": BAR_HSV, "fish_color": FISH_HSV},
                        "shake": {"mode": "key", "timeout": 5}}}
    cfg = Config(data)
    if cfg_over:
        for k, v in cfg_over.items():
            cfg.set(k, v)
    ctx = Ctx(cfg, sim, inp, clock=clock, sleeper=clock.sleep)
    return ctx, sim, inp


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_reel_keeps_fish_in_bar(seed):
    ctx, sim, inp = make({"seed": seed, "duration": 25})
    assert Fisher(ctx).reel_phase() is True
    ratio = sim.inside / sim.frames
    assert ratio > 0.8, ratio
    assert "left" not in inp.held  # кнопка отпущена в конце


def test_full_cycle_with_shake_key():
    ctx, sim, inp = make({"start_at": 2.0, "duration": 10})
    res = Fisher(ctx).cycle()
    assert res is CycleResult.CAUGHT
    assert ("keydown", "ENTER") in inp.events  # жали shake клавишей до появления мини-игры


def test_no_bite_timeout():
    ctx, sim, inp = make({"start_at": 999})
    assert Fisher(ctx).cycle() is CycleResult.NO_BITE


class PowerBar:
    """Полоска силы заброса: растёт, пока зажата кнопка."""
    name = "power"

    def __init__(self, clock, inp):
        self.clock, self.inp = clock, inp
        self.t0 = None
        self.released_at = None

    def grab(self, region=None):
        img = np.zeros((100, 20, 3), np.uint8)
        if "left" in self.inp.held:
            if self.t0 is None:
                self.t0 = self.clock()
            frac = min(1.0, (self.clock() - self.t0) / 1.0)
            n = int(frac * 100)
            if n:
                img[100 - n:, :] = (0, 200, 0)
            self.last_frac = frac
        return img

    def close(self):
        pass


def test_perfect_cast_releases_near_full():
    clock = Clock()
    inp = FakeInput()
    bar = PowerBar(clock, inp)
    green = {"low": [50, 150, 150], "high": [70, 255, 255]}
    cfg = Config({"fishing": {"cast": {"power_region": [0, 0, 20, 100], "power_color": green,
                                       "settle": 0}}})
    ctx = Ctx(cfg, bar, inp, clock=clock, sleeper=clock.sleep)
    Fisher(ctx).cast()
    assert 0.94 <= bar.last_frac <= 1.0
    assert "left" not in inp.held


def test_reel_fast_fish_near_physical_limit():
    # «идеальный» регулятор с точным состоянием даёт ~0.67 на этой сложности
    r = []
    for seed in (1, 2, 3):
        ctx, sim, _ = make({"seed": seed, "duration": 20, "fish_speed": 260})
        Fisher(ctx).reel_phase()
        r.append(sim.inside / sim.frames)
    assert sum(r) / len(r) > 0.55, r
