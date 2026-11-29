"""Панель управления на tkinter: Dashboard / Automation / Settings / Log (чёрно-красная)."""
from __future__ import annotations

import logging
import queue
import tkinter as tk
from tkinter import ttk

from .engine import Engine
from .hotkeys import HotkeyListener

BG, PANEL, FG, ACCENT, MUTED = "#0d0d0f", "#17171b", "#eaeaea", "#e0313b", "#8a8a93"


class QueueHandler(logging.Handler):
    def __init__(self, q: queue.Queue):
        super().__init__()
        self.q = q

    def emit(self, record):
        self.q.put(self.format(record))


class App:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.cfg = engine.cfg
        self.root = tk.Tk()
        self.root.title("flamfisch — Fisch macro")
        self.root.configure(bg=BG)
        self.root.geometry("760x560")
        self._style()
        self.log_q: queue.Queue = queue.Queue()
        h = QueueHandler(self.log_q)
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
        logging.getLogger("flamfisch").addHandler(h)
        self.vars: dict[str, tk.Variable] = {}
        self._build()
        hk = self.cfg.get("hotkeys")
        self.hotkeys = HotkeyListener({
            hk["start_stop"]: lambda: self.root.after(0, self.toggle),
            hk["pause"]: lambda: self.root.after(0, self.engine.toggle_pause),
            hk["quit"]: lambda: self.root.after(0, self.quit),
            hk.get("snapshot", "F9"): self.engine.snapshot,
        })
        self.hotkeys.start()
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self._tick()

    def _style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=FG, fieldbackground=PANEL)
        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(14, 6))
        s.map("TNotebook.Tab", background=[("selected", ACCENT)], foreground=[("selected", "white")])
        s.configure("TFrame", background=BG)
        s.configure("Panel.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=FG)
        s.configure("Panel.TLabel", background=PANEL)
        s.configure("Big.TLabel", font=("Sans", 14, "bold"))
        s.configure("TCheckbutton", background=PANEL, foreground=FG)
        s.map("TCheckbutton", indicatorcolor=[("selected", ACCENT)])
        s.configure("Accent.TButton", background=ACCENT, foreground="white", padding=8)
        s.configure("TButton", background=PANEL, foreground=FG, padding=6)

    # --- привязка к конфигу ---
    def _bool(self, key: str) -> tk.BooleanVar:
        v = tk.BooleanVar(value=bool(self.cfg.get(key)))
        v.trace_add("write", lambda *_: self.cfg.set(key, bool(v.get())))
        self.vars[key] = v
        return v

    def _num(self, key: str, cast=float) -> tk.StringVar:
        v = tk.StringVar(value=str(self.cfg.get(key)))

        def upd(*_):
            try:
                self.cfg.set(key, cast(v.get()))
            except ValueError:
                pass
        v.trace_add("write", upd)
        self.vars[key] = v
        return v

    def _str(self, key: str) -> tk.StringVar:
        v = tk.StringVar(value=str(self.cfg.get(key) or ""))
        v.trace_add("write", lambda *_: self.cfg.set(key, v.get()))
        self.vars[key] = v
        return v

    def _panel(self, parent, title):
        f = ttk.Frame(parent, style="Panel.TFrame", padding=10)
        ttk.Label(f, text=title, style="Panel.TLabel", font=("Sans", 11, "bold")).pack(anchor="w", pady=(0, 6))
        return f

    def _combo(self, parent, label, key, values):
        r = ttk.Frame(parent, style="Panel.TFrame")
        ttk.Label(r, text=label, style="Panel.TLabel").pack(side="left")
        ttk.Combobox(r, textvariable=self._str(key), values=values, width=11,
                     state="readonly").pack(side="right")
        r.pack(fill="x", pady=(6, 0))

    def _row(self, parent, label, var, width=8):
        r = ttk.Frame(parent, style="Panel.TFrame")
        ttk.Label(r, text=label, style="Panel.TLabel").pack(side="left")
        tk.Entry(r, textvariable=var, width=width, bg=BG, fg=FG, insertbackground=FG,
                 relief="flat").pack(side="right")
        r.pack(fill="x", pady=2)

    # --- вкладки ---
    def _build(self):
        top = ttk.Frame(self.root, padding=(12, 10))
        top.pack(fill="x")
        self.status_lbl = ttk.Label(top, text="Остановлен", style="Big.TLabel")
        self.status_lbl.pack(side="left")
        ttk.Button(top, text="Снимок (F9)", command=self.engine.snapshot).pack(side="right", padx=4)
        ttk.Button(top, text="Пауза", command=self.engine.toggle_pause).pack(side="right", padx=4)
        self.start_btn = ttk.Button(top, text="Старт", style="Accent.TButton", command=self.toggle)
        self.start_btn.pack(side="right")

        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        # Dashboard
        dash = ttk.Frame(nb, padding=8)
        nb.add(dash, text="Dashboard")
        qi = self._panel(dash, "Quick Info / рыбалка")
        for key, label in [("fishing.auto_cast", "Auto Cast"), ("fishing.perfect_cast", "Perfect Cast"),
                           ("fishing.auto_shake", "Auto Shake"), ("fishing.auto_reel", "Auto Reel"),
                           ("aquarium.enabled", "Auto Aquarium"), ("totems.enabled", "Auto Totems")]:
            ttk.Checkbutton(qi, text=label, variable=self._bool(key)).pack(anchor="w")
        self._combo(qi, "Распознавание удочки", "fishing.reel.detect", ["auto", "color"])
        self._combo(qi, "Режим Shake", "fishing.shake.mode", ["auto", "navigation", "click", "key"])
        qi.pack(side="left", fill="both", expand=True, padx=(0, 6))
        st = self._panel(dash, "Статистика")
        self.stats_lbl = ttk.Label(st, text="", style="Panel.TLabel", justify="left")
        self.stats_lbl.pack(anchor="w")
        st.pack(side="left", fill="both", expand=True)

        # Automation
        auto = ttk.Frame(nb, padding=8)
        nb.add(auto, text="Automation")
        tp = self._panel(auto, "Auto Totems (Sundial → ночь → Aurora)")
        ttk.Checkbutton(tp, text="Включено", variable=self.vars["totems.enabled"]).pack(anchor="w")
        mode = self._str("totems.mode")
        r = ttk.Frame(tp, style="Panel.TFrame")
        ttk.Label(r, text="Режим", style="Panel.TLabel").pack(side="left")
        ttk.Combobox(r, textvariable=mode, values=["daynight", "interval"], width=10,
                     state="readonly").pack(side="right")
        r.pack(fill="x", pady=2)
        self._row(tp, "Интервал (мин, режим interval)", self._num("totems.interval_min"))
        self._row(tp, "Sundial шт. (-1 = без лимита)", self._num("totems.sundial.count", int))
        self._row(tp, "Aurora шт. (-1 = без лимита)", self._num("totems.aurora.count", int))
        self._row(tp, "Ночь: яркость ниже", self._num("totems.night_below"))
        self._row(tp, "День: яркость выше", self._num("totems.day_above"))
        tp.pack(side="left", fill="both", expand=True, padx=(0, 6))
        ap = self._panel(auto, "Auto Aquarium (3 корма, раз в час)")
        ttk.Checkbutton(ap, text="Включено", variable=self.vars["aquarium.enabled"]).pack(anchor="w")
        ttk.Checkbutton(ap, text="Автосбор награды", variable=self._bool("aquarium.auto_claim")).pack(anchor="w")
        self._row(ap, "Интервал (мин)", self._num("aquarium.interval_min"))
        ttk.Label(ap, text="Шаги рутин задаются в config.yaml\n(aquarium.routine / rebuy_routine / claim_routine)",
                  style="Panel.TLabel", foreground=MUTED).pack(anchor="w", pady=(8, 0))
        ap.pack(side="left", fill="both", expand=True)

        # Settings
        sett = ttk.Frame(nb, padding=8)
        nb.add(sett, text="Settings")
        sp = self._panel(sett, "Настройки")
        self._row(sp, "Клавиша слота удочки", self._str("fishing.rod_slot_key"))
        self._row(sp, "Отпускать заброс при заполнении", self._num("fishing.cast.release_at"))
        self._row(sp, "Reel: резкость (gain)", self._num("fishing.reel.gain"))
        self._row(sp, "Reel: учёт скорости рыбы (ff)", self._num("fishing.reel.ff"))
        self._row(sp, "Задержка старта (с)", self._num("backend.start_delay"))
        self._row(sp, "Discord webhook", self._str("notify.discord_webhook"), width=40)
        hk = self.cfg.get("hotkeys")
        ttk.Label(sp, text=f"Горячие клавиши: {hk['start_stop']} старт/стоп, {hk['pause']} пауза, "
                           f"{hk['quit']} выход, {hk.get('snapshot', 'F9')} снимок для отладки",
                  style="Panel.TLabel", foreground=MUTED).pack(anchor="w", pady=6)
        ttk.Button(sp, text="Сохранить конфиг", command=self.save).pack(anchor="w")
        sp.pack(fill="both", expand=True)

        # Log
        lf = ttk.Frame(nb, padding=8)
        nb.add(lf, text="Log")
        self.log_txt = tk.Text(lf, bg=PANEL, fg=FG, relief="flat", height=20)
        self.log_txt.pack(fill="both", expand=True)

    # --- действия ---
    def toggle(self):
        self.engine.toggle()

    def save(self):
        self.cfg.save()
        logging.getLogger("flamfisch").info("конфиг сохранён: %s", self.cfg.path)

    def quit(self):
        self.hotkeys.stop()
        self.engine.close()
        self.root.destroy()

    def _tick(self):
        s = self.engine.ctx.stats
        paused = self.engine.ctx.pause_event.is_set()
        self.status_lbl.config(text=("⏸ " if paused else "") + s.status,
                               foreground=ACCENT if self.engine.running else FG)
        self.start_btn.config(text="Стоп" if self.engine.running else "Старт")
        up = int(s.uptime())
        self.stats_lbl.config(text=(
            f"Время: {up // 3600:d}:{up % 3600 // 60:02d}:{up % 60:02d}\n"
            f"Поймано: {s.catches}\nНеудачных циклов подряд: {s.failed_cycles}\n"
            f"Последний цикл: {s.last_cycle_s:.1f} c\n"
            f"Sundial: {s.totems_used['sundial']}  Aurora: {s.totems_used['aurora']}\n"
            f"Аквариум: {s.aquarium_runs} раз"))
        while not self.log_q.empty():
            self.log_txt.insert("end", self.log_q.get() + "\n")
            self.log_txt.see("end")
        self.root.after(250, self._tick)

    def run(self):
        self.root.mainloop()
