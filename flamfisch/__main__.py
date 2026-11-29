"""CLI: python -m flamfisch {gui,run,calibrate,debug,check}"""
from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
import time

from .config import Config


def cmd_check(cfg: Config) -> None:
    if sys.platform == "win32":
        from .win import screen_info
        info = screen_info()
        print(f"Windows. Основной монитор: {info['primary'][0]}x{info['primary'][1]} (физ. пиксели), "
              f"весь рабочий стол: {info['virtual']}")
        try:
            from .inputs import make_input
            print(f"  ввод: {make_input('auto').name}")
        except Exception as exc:
            print(f"  ввод: ОШИБКА {exc}")
    else:
        _check_linux()
    _check_common(cfg)


def _check_linux() -> None:
    from .capture import session_type
    print(f"Сессия: {session_type()}  рабочий стол: {os.environ.get('XDG_CURRENT_DESKTOP', '?')}")
    for tool in ("grim", "xdotool", "flatpak"):
        print(f"  {tool:8s}: {'есть' if shutil.which(tool) else 'нет'}")
    print(f"  /dev/uinput доступен на запись: {os.access('/dev/uinput', os.W_OK)}")
    try:
        import evdev
        kbd = [p for p in evdev.list_devices() if os.access(p, os.R_OK)]
        print(f"  evdev: ок, читаемых устройств ввода: {len(kbd)}")
    except ImportError:
        print("  evdev: не установлен")


def _check_common(cfg: Config) -> None:
    try:
        from .capture import make_capture
        cap = make_capture(cfg.get("backend.capture"))
        t = time.time()
        img = cap.grab([0, 0, 200, 200])
        print(f"  захват ({cap.name}): {img.shape}, {1000 * (time.time() - t):.0f} мс")
    except Exception as exc:
        print(f"  захват: ОШИБКА {exc}")
    missing = [k for k in ("fishing.cast.power_region", "fishing.reel.region", "fishing.reel.bar_color",
                           "fishing.reel.fish_color") if not cfg.get(k)]
    print("Калибровка: " + ("готово" if not missing else "не хватает " + ", ".join(missing)))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="flamfisch", description="Авторыбалка Fisch для Sober (Linux)")
    ap.add_argument("-c", "--config", default="config.yaml")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("gui", help="панель управления (по умолчанию)")
    sub.add_parser("run", help="без окна, управление горячими клавишами")
    cal = sub.add_parser("calibrate", help="выделить зоны на экране")
    cal.add_argument("sections", nargs="*", default=["cast", "shake", "reel", "sky", "points"])
    cal.add_argument("--image", help="калибровать по сохранённому скриншоту")
    dbg = sub.add_parser("debug", help="показать, что видит макрос")
    dbg.add_argument("what", choices=["reel", "cast", "shake", "sky"])
    dbg.add_argument("--seconds", type=float, default=15)
    sub.add_parser("check", help="проверить окружение")
    args = ap.parse_args(argv)

    from .win import set_dpi_aware
    set_dpi_aware()  # до любого захвата экрана: физические пиксели при любом масштабе Windows
    if getattr(sys, "frozen", False):  # собранный .exe: работать из его папки
        os.chdir(os.path.dirname(sys.executable))
    if not os.path.exists(args.config) and os.path.exists("config.example.yaml"):
        shutil.copy("config.example.yaml", args.config)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    cfg = Config.load(args.config)
    cmd = args.cmd or "gui"

    if cmd == "check":
        cmd_check(cfg)
    elif cmd == "calibrate":
        from . import calibrate
        calibrate.run(cfg, tuple(args.sections), args.image)
    elif cmd == "debug":
        from . import debug
        debug.run(cfg, args.what, args.seconds)
    elif cmd == "run":
        from .engine import Engine
        from .hotkeys import HotkeyListener
        eng = Engine(cfg)
        hk = cfg.get("hotkeys")
        done = []
        HotkeyListener({hk["start_stop"]: eng.toggle, hk["pause"]: eng.toggle_pause,
                        hk["quit"]: lambda: done.append(1)}).start()
        print(f"{hk['start_stop']} — старт/стоп, {hk['pause']} — пауза, {hk['quit']} или Ctrl+C — выход")
        try:
            while not done:
                time.sleep(0.2)
        except KeyboardInterrupt:
            pass
        eng.close()
    else:
        try:
            from .gui import App
        except ImportError as exc:
            sys.exit(f"tkinter недоступен ({exc}). Установите python3-tk или используйте `run`.")
        from .engine import Engine
        App(Engine(cfg)).run()


if __name__ == "__main__":
    main()
