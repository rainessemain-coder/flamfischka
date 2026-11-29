"""Уведомления в Discord через вебхук (необязательно)."""
from __future__ import annotations

import json
import logging
import threading
import urllib.request

log = logging.getLogger("flamfisch")


class Notifier:
    def __init__(self, webhook: str = ""):
        self.webhook = (webhook or "").strip()

    def send(self, text: str) -> None:
        if not self.webhook:
            return
        threading.Thread(target=self._post, args=(text,), daemon=True).start()

    def _post(self, text: str) -> None:
        try:
            req = urllib.request.Request(
                self.webhook, data=json.dumps({"content": text}).encode(),
                headers={"Content-Type": "application/json", "User-Agent": "flamfisch"})
            urllib.request.urlopen(req, timeout=10).close()
        except Exception as exc:
            log.warning("discord webhook: %s", exc)
