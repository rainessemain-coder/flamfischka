import numpy as np

from flamfisch.config import Config
from flamfisch.inputs import FakeInput
from flamfisch.runtime import Ctx
from flamfisch.scheduler import AquariumManager, DayNight, PersistentState, TotemManager

from sim import Clock


class Sky:
    name = "sky"

    def __init__(self, v=200):
        self.v = v

    def grab(self, region=None):
        return np.full((10, 10, 3), self.v, np.uint8)

    def close(self):
        pass


def make(tmp_path, cfg_data, sky=None, wall=None):
    clock = Clock()
    inp = FakeInput()
    cfg = Config(cfg_data, tmp_path / "config.yaml")
    ctx = Ctx(cfg, sky or Sky(), inp, clock=clock, sleeper=clock.sleep)
    state = PersistentState(tmp_path / "state.json")
    return ctx, inp, state


TOTEMS = {"totems": {"enabled": True, "check_every": 0, "sky_region": [0, 0, 10, 10],
                     "after_sundial_wait": 30,
                     "sundial": {"routine": [{"key": "3"}], "count": 2},
                     "aurora": {"routine": [{"key": "4"}], "count": -1}}}


def keys(inp):
    return [e[1] for e in inp.events if e[0] == "keydown"]


def test_daynight_hysteresis():
    d = DayNight(70, 100)
    assert d.update(150) is False
    assert d.update(85) is False   # между порогами — без изменений
    assert d.update(50) is True
    assert d.update(85) is True
    assert d.update(120) is False


def test_day_uses_sundial_then_aurora(tmp_path):
    sky = Sky(200)
    ctx, inp, state = make(tmp_path, TOTEMS, sky)
    tm = TotemManager(ctx, state)
    orig = ctx.sleep

    def sleep_and_night(s):  # после Sundial наступает ночь
        sky.v = 30
        orig(s)
    ctx.sleep = sleep_and_night
    assert tm.tick() is True
    assert keys(inp) == ["3", "4"]
    assert ctx.cfg.get("totems.sundial.count") == 1
    # та же ночь — повторно Aurora не ставим
    inp.events.clear()
    assert tm.tick() is False
    assert keys(inp) == []


def test_night_uses_aurora_once_then_resets_on_day(tmp_path):
    sky = Sky(30)
    ctx, inp, state = make(tmp_path, TOTEMS, sky)
    tm = TotemManager(ctx, state)
    assert tm.plan(tm.sky_night()) == "aurora"
    tm.tick()
    assert keys(inp) == ["4"]
    assert tm.plan(tm.sky_night()) is None
    sky.v = 200
    assert tm.plan(tm.sky_night()) == "sundial"


def test_no_sundial_left(tmp_path):
    data = {"totems": dict(TOTEMS["totems"], sundial={"routine": [{"key": "3"}], "count": 0})}
    ctx, inp, state = make(tmp_path, data, Sky(200))
    tm = TotemManager(ctx, state)
    assert tm.plan(tm.sky_night()) is None


def test_aquarium_hourly_and_persistent(tmp_path):
    now = [10_000.0]
    data = {"aquarium": {"enabled": True, "routine": [{"key": "5"}], "rebuy_routine": [{"key": "6"}]}}
    ctx, inp, state = make(tmp_path, data)
    aq = AquariumManager(ctx, state, wall=lambda: now[0])
    assert aq.tick() is True
    assert keys(inp) == ["5", "6"]
    assert aq.tick() is False
    # перезапуск: таймер сохранился в файле
    aq2 = AquariumManager(ctx, PersistentState(tmp_path / "state.json"), wall=lambda: now[0] + 1800)
    assert aq2.due() is False
    aq2.wall = lambda: now[0] + 3601
    assert aq2.due() is True
