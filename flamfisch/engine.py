"""Движок: поток, который крутит рыбалку и пассивные задачи."""
from __future__ import annotations

import logging
import sys
import threading
import time
from typing import Optional

from .capture import make_capture
from .config import Config
from .fishing import CycleResult, Fisher
from .inputs import make_input
from .notify import Notifier
from .runtime import Ctx, Stopped
from .scheduler import AquariumManager, PersistentState, TotemManager

log = logging.getLogger("flamfisch")


class Engine:
    def __init__(self, cfg: Config, ctx: Optional[Ctx] = None):
        self.cfg = cfg
        if ctx is None:
            cap = make_capture(cfg.get("backend.capture"))
            inp = make_input(cfg.get("backend.input"), cfg.get("backend.screen"))
            ctx = Ctx(cfg, cap, inp, log)
        self.ctx = ctx
        self.state = PersistentState(cfg.resolve(cfg.get("state_file")))
        self.fisher = Fisher(ctx)
        self.totems = TotemManager(ctx, self.state)
        self.aquarium = AquariumManager(ctx, self.state)
        self.notifier = Notifier(cfg.get("notify.discord_webhook", ""))
        self._thread: Optional[threading.Thread] = None
        log.info("захват: %s, ввод: %s", ctx.cap.name, ctx.inp.name)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self.ctx.stop_event.clear()
        self.ctx.pause_event.clear()
        self._thread = threading.Thread(target=self._run, name="flamfisch-engine", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.ctx.stop_event.set()
        if self._thread:
            self._thread.join(timeout=3)
        self.ctx.inp.release_all()

    def toggle(self) -> None:
        self.stop() if self.running else self.start()

    def toggle_pause(self) -> None:
        if self.ctx.pause_event.is_set():
            self.ctx.pause_event.clear()
        else:
            self.ctx.pause_event.set()

    def snapshot(self):
        """F9: снимок экрана с разметкой того, что видит макрос."""
        from .diagnostics import snapshot
        try:
            return snapshot(self.cfg, self.ctx.cap)
        except Exception:
            log.exception("не удалось сделать снимок")

    def close(self) -> None:
        self.stop()
        self.ctx.inp.close()
        self.ctx.cap.close()

    def quick_info(self) -> dict:
        f = self.cfg.get("fishing")
        return {
            "Auto Cast": f["auto_cast"], "Perfect Cast": f["perfect_cast"],
            "Auto Shake": f["auto_shake"], "Auto Reel": f["auto_reel"],
            "Auto Aquarium": self.cfg.get("aquarium.enabled"),
            "Auto Totems": self.cfg.get("totems.enabled"),
        }

    # --- поток ---
    def _run(self) -> None:
        ctx = self.ctx
        stats = ctx.stats
        stats.started_at = time.time()
        last_summary = time.time()
        try:
            delay = float(self.cfg.get("backend.start_delay", 3))
            ctx.status(f"Старт через {delay:.0f} c — переключитесь в игру")
            if hasattr(ctx.inp, "activate_window"):
                default = "Roblox" if sys.platform == "win32" else "Sober"
                ctx.inp.activate_window(self.cfg.get("backend.window_name") or default)
            ctx.sleep(delay)
            self.fisher.equip_rod()
            while True:
                ctx.check()
                # пассивные задачи — между забросами
                did = self.totems.tick()
                did = self.aquarium.tick() or did
                if did:
                    self.fisher.equip_rod()

                res = self.fisher.cycle()
                if res is CycleResult.CAUGHT:
                    stats.catches += 1
                    stats.failed_cycles = 0
                    log.info("поймано: %d (цикл %.1f c)", stats.catches, stats.last_cycle_s)
                elif res is CycleResult.NO_BITE:
                    stats.failed_cycles += 1
                    log.info("нет поклёвки/мини-игры (%d подряд)", stats.failed_cycles)
                    if stats.failed_cycles % int(self.cfg.get("fishing.max_failed_cycles", 5)) == 0:
                        log.warning("много неудач подряд — перевооружаю удочку")
                        self.notifier.send(f"⚠️ {stats.failed_cycles} неудачных циклов подряд")
                        ctx.inp.press(str(self.cfg.get("fishing.rod_slot_key", "1")))
                        ctx.sleep(0.5)
                        self.fisher.equip_rod()
                else:
                    ctx.sleep(0.5)

                every = float(self.cfg.get("notify.summary_every_min", 30)) * 60
                if every > 0 and time.time() - last_summary >= every:
                    last_summary = time.time()
                    self.notifier.send(self.summary())
        except Stopped:
            pass
        except Exception as exc:  # pragma: no cover - для живого запуска
            log.exception("ошибка движка")
            self.notifier.send(f"❌ Макрос остановлен из-за ошибки: {exc}")
        finally:
            ctx.inp.release_all()
            ctx.status("Остановлен")

    def summary(self) -> str:
        s = self.ctx.stats
        h = s.uptime() / 3600
        return (f"🎣 flamfisch: поймано {s.catches} за {h:.1f} ч, "
                f"Sundial {s.totems_used['sundial']}, Aurora {s.totems_used['aurora']}, "
                f"аквариум {s.aquarium_runs} раз")
