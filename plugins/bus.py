"""Pembagi event ke plugin. Tiap plugin punya thread sendiri sehingga game tidak pernah menunggu."""
import importlib
import json
import queue
import threading
import time
import traceback
from pathlib import Path


class _Worker(threading.Thread):
    def __init__(self, name, plugin):
        super().__init__(daemon=True, name=f"plugin-{name}")
        self.plugin_name = name
        self.plugin = plugin
        self.q = queue.Queue(maxsize=64)
        self._warned_full = False
        self.start()

    def push(self, event, data):
        try:
            self.q.put_nowait((event, data))
        except queue.Full:
            if not self._warned_full:
                print(f">>> [PLUGINS] antrean plugin '{self.plugin_name}' penuh, event dibuang")
                self._warned_full = True

    def run(self):
        while True:
            event, data = self.q.get()
            try:
                self.plugin.handle(event, data)
            except Exception:
                print(f">>> [PLUGINS] plugin '{self.plugin_name}' error pada event '{event}':")
                traceback.print_exc()


class Bus:
    def __init__(self, base_dir: Path):
        self.base = Path(base_dir)
        self.workers = []
        cfg_path = Path(__file__).with_name("plugins.json")
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception as e:
            print(f">>> [PLUGINS] gagal baca plugins.json: {e}")
            cfg = {"enabled": []}
        for name in cfg.get("enabled", []):
            try:
                mod = importlib.import_module(f"plugins.{name}")
                plugin = mod.create(self.base)
                self.workers.append(_Worker(name, plugin))
                print(f">>> [PLUGINS] aktif: {name}")
            except Exception:
                print(f">>> [PLUGINS] gagal memuat '{name}' (dilewati):")
                traceback.print_exc()

    def emit(self, event, data):
        data = dict(data)
        data.setdefault("ts", time.time())
        for w in self.workers:
            w.push(event, data)
