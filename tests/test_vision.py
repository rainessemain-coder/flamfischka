import numpy as np
import cv2

from flamfisch import vision

BAR = {"low": [0, 0, 200], "high": [179, 40, 255]}
RED = {"low": [0, 150, 120], "high": [10, 255, 255]}


def blank(w=300, h=30):
    return np.full((h, w, 3), (40, 30, 20), np.uint8)


def test_bar_span_and_fish():
    img = blank()
    img[:, 50:130] = (235, 235, 235)
    img[10:20, 196:204] = (30, 30, 210)
    assert vision.find_bar_span(img, BAR) == (50, 130)
    assert abs(vision.find_fish_x(img, RED, 10) - 199.5) < 1


def test_bar_missing():
    assert vision.find_bar_span(blank(), BAR) is None
    assert vision.find_fish_x(blank(), RED) is None


def test_fish_over_bar_keeps_bar():
    img = blank()
    img[:, 50:130] = (235, 235, 235)
    img[10:20, 86:94] = (30, 30, 210)
    assert vision.find_bar_span(img, BAR) == (50, 130)


def test_fill_fraction_vertical():
    img = np.zeros((100, 20, 3), np.uint8)
    img[60:, :] = (0, 200, 0)  # заполнено снизу на 40%
    green = vision.color_from_patch(img[90:95, 5:10])
    assert abs(vision.fill_fraction(img, green, "vertical") - 0.4) < 0.02


def test_hue_wraparound():
    img = np.zeros((10, 10, 3), np.uint8)
    hsv = np.full((10, 10, 3), (178, 200, 200), np.uint8)
    img = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    c = vision.color_from_patch(img)
    assert c["low"][0] > c["high"][0]
    assert vision.hsv_mask(img, c).all()


def test_template_match():
    rng = np.random.default_rng(0)
    img = rng.integers(0, 255, (200, 300, 3), dtype=np.uint8)
    tpl = img[50:80, 100:160].copy()
    x, y, score = vision.match_template(img, tpl, 0.9)
    assert (x, y) == (130, 65) and score > 0.99


def test_color_blob():
    img = blank(200, 200)
    img[100:140, 40:90] = (30, 30, 210)
    assert vision.find_color_blob(img, RED, 100) == (64, 119)
