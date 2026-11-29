"""Упрощённая симуляция мини-игры Fisch для тестов (физика полоски + блуждающая рыба)."""
from __future__ import annotations

import random

import numpy as np

from flamfisch.capture import Capture
from flamfisch.inputs import FakeInput

BAR_HSV = {"low": [0, 0, 200], "high": [179, 40, 255]}
FISH_HSV = {"low": [0, 150, 120], "high": [10, 255, 255]}
REGION = [100, 500, 400, 30]


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += max(s, 0.001)


class ReelSim(Capture):
    name = "sim"

    def __init__(self, clock: Clock, inp: FakeInput, duration=20.0, seed=1, bar_w=80,
                 accel=1400.0, fish_speed=160.0, start_at=0.0,
                 bar_bgr=(235, 235, 235), fish_bgr=(30, 30, 210), bg_bgr=(40, 30, 20)):
        self.bar_bgr, self.fish_bgr, self.bg_bgr = bar_bgr, fish_bgr, bg_bgr
        self.clock, self.inp = clock, inp
        self.duration, self.start_at = duration, start_at
        self.rng = random.Random(seed)
        self.W, self.H = REGION[2], REGION[3]
        self.bar_w, self.accel, self.fish_speed = bar_w, accel, fish_speed
        self.x, self.v = 0.0, 0.0
        self.fish, self.target = self.W / 2, self.W / 2
        self.last = clock()
        self.frames = 0
        self.inside = 0

    def active(self):
        t = self.clock()
        return self.start_at <= t < self.start_at + self.duration

    def _step(self, dt):
        hold = "left" in self.inp.held
        sub = max(1, int(dt / 0.002))
        h = dt / sub
        for _ in range(sub):
            self.v += (self.accel if hold else -self.accel) * h
            self.v *= 0.995
            self.x += self.v * h
            if self.x < 0:
                self.x, self.v = 0, 0
            if self.x > self.W - self.bar_w:
                self.x, self.v = self.W - self.bar_w, 0
            if abs(self.fish - self.target) < 3 or self.rng.random() < 0.002:
                self.target = self.rng.uniform(5, self.W - 5)
            d = self.target - self.fish
            self.fish += max(-self.fish_speed * h, min(self.fish_speed * h, d))

    def grab(self, region=None):
        now = self.clock()
        self._step(now - self.last)
        self.last = now
        img = np.full((self.H, self.W, 3), self.bg_bgr, np.uint8)
        if self.active():
            x0 = int(self.x)
            img[:, x0:x0 + self.bar_w] = self.bar_bgr
            fx = int(self.fish)
            img[10:20, max(0, fx - 4):fx + 4] = self.fish_bgr
            self.frames += 1
            if self.x <= self.fish <= self.x + self.bar_w:
                self.inside += 1
        return img
