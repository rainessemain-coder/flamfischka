"""Конфигурация: значения по умолчанию + YAML-файл пользователя."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

DEFAULTS: dict[str, Any] = {
    "backend": {
        "capture": "auto",      # auto | mss | grim
        "input": "auto",        # auto | sendinput (Windows) | uinput | xdotool
        "screen": [1920, 1080],  # логический размер рабочего стола (для uinput)
        "window_name": None,     # окно игры: по умолчанию "Roblox" (Windows) / "Sober" (Linux)
        "start_delay": 3.0,      # секунды до старта, чтобы переключиться в игру
    },
    "hotkeys": {"start_stop": "F6", "pause": "F7", "quit": "F8", "snapshot": "F9"},
    "fishing": {
        "auto_cast": True,
        "perfect_cast": True,
        "auto_shake": True,
        "auto_reel": True,
        "rod_slot_key": "1",
        "equip_every_cycle": False,
        "post_catch_delay": 1.2,
        "max_failed_cycles": 5,
        "cast": {
            "point": None,            # [x, y] куда нажимать для заброса (None = текущая позиция)
            "power_region": None,     # [x, y, w, h] полоска силы заброса
            "power_color": None,      # {low: [h,s,v], high: [h,s,v]} цвет заполнения
            "orientation": "vertical",  # vertical (снизу вверх) | horizontal (слева направо)
            "release_at": 0.95,
            "max_hold": 2.5,
            "fallback_hold": 0.7,     # сколько держать, если perfect_cast выключен / нет калибровки
            "settle": 0.6,
        },
        "shake": {
            "mode": "auto",           # auto | click (кнопка на экране) | navigation ("\\" + Enter) | key
            "region": None,
            "template": "templates/shake.png",
            "threshold": 0.72,
            "color": None,            # альтернатива шаблону: цвет кнопки
            "min_pixels": 150,
            "key": "enter",
            "nav_key": "backslash",
            "interval": 0.12,
            "timeout": 30.0,
        },
        "reel": {
            "region": None,           # [x, y, w, h] полоса мини-игры
            "detect": "auto",         # auto — любой цвет удочки; color — по цветам ниже
            "bar_color": None,        # цвет ползунка или СПИСОК цветов (несколько удочек)
            "fish_color": None,       # цвет рыбы или список
            "track_bgr": None,        # цвет пустой дорожки [b, g, r] (помогает при широком ползунке)
            "auto_threshold": 40,     # насколько пиксель должен отличаться от фона
            "auto_min_col_frac": 0.6,
            "auto_min_bar_frac": 0.08,
            "auto_max_bar_frac": 0.85,
            "marker_template": None,  # неподвижная часть интерфейса мини-игры (надёжное «мини-игра есть»)
            "marker_region": None,
            "marker_threshold": 0.8,
            "hold": {"type": "mouse", "button": "left", "point": None, "key": None},
            "gain": 4.0,              # резкость догона рыбы (больше = агрессивнее)
            "ff": 1.0,                # учёт скорости рыбы
            "smoothing": 0.5,
            "deadzone": 0.005,
            "min_bar_col_frac": 0.35,
            "fish_min_pixels": 8,
            "end_grace": 1.2,         # сек без полосы = мини-игра закончилась
            "timeout": 90.0,
            "fps": 60,
        },
    },
    "totems": {
        "enabled": False,
        "mode": "daynight",          # daynight | interval
        "interval_min": 20,
        "sundial": {"enabled": True, "count": -1, "routine": []},
        "aurora": {"enabled": True, "count": -1, "routine": []},
        "after_sundial_wait": 45.0,  # сколько ждать наступления ночи после Sundial
        "sky_region": None,
        "night_below": 70,           # яркость (0-255): ниже = ночь
        "day_above": 100,            # выше = день (между — гистерезис)
        "check_every": 20.0,
    },
    "aquarium": {
        "enabled": False,
        "interval_min": 60,
        "routine": [],               # покормить все три корма
        "rebuy_routine": [],         # докупить корм
        "auto_claim": False,
        "claim_routine": [],
    },
    "points": {},                    # именованные точки для рутин: {name: [x, y]}
    "notify": {"discord_webhook": "", "summary_every_min": 30},
    "state_file": "state.json",
}


def deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


class Config:
    def __init__(self, data: dict | None = None, path: str | os.PathLike | None = None):
        self.path = Path(path) if path else None
        self.data = deep_merge(DEFAULTS, data or {})

    @classmethod
    def load(cls, path: str | os.PathLike) -> "Config":
        p = Path(path)
        if not p.exists():
            return cls(None, p)
        text = p.read_text(encoding="utf-8")
        if p.suffix == ".json" or yaml is None:
            data = json.loads(text) if text.strip() else {}
        else:
            data = yaml.safe_load(text) or {}
        return cls(data, p)

    def save(self, path: str | os.PathLike | None = None) -> None:
        p = Path(path) if path else self.path
        if p is None:
            raise ValueError("no path to save config")
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.suffix == ".json" or yaml is None:
            p.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            p.write_text(yaml.safe_dump(self.data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        self.path = p

    def get(self, dotted: str, default: Any = None) -> Any:
        cur: Any = self.data
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def set(self, dotted: str, value: Any) -> None:
        parts = dotted.split(".")
        cur = self.data
        for part in parts[:-1]:
            cur = cur.setdefault(part, {})
        cur[parts[-1]] = value

    def resolve(self, rel: str) -> Path:
        """Путь относительно файла конфига."""
        p = Path(rel)
        if p.is_absolute() or self.path is None:
            return p
        return self.path.parent / p
