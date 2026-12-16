import os
import re
import subprocess
import time
from PySide6.QtCore import QThread, Signal


class PingWorker(QThread):
    ping_updated = Signal(int, str, str)  # latency_ms, status_label, color_hex

    def __init__(self, target="1.1.1.1", fallback="8.8.8.8", interval=3):
        super().__init__()
        self.target = target
        self.fallback = fallback
        self.interval = interval
        self._running = True

    def stop(self):
        self._running = False
        self.wait(2000)

    def _ping_host(self, host: str) -> int:
        try:
            flags = 0x08000000 if os.name == "nt" else 0
            cmd = ["ping", "-n", "1", "-w", "2000", host] if os.name == "nt" else ["ping", "-c", "1", "-W", "2", host]
            res = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags, timeout=4)
            if res.returncode == 0:
                match = re.search(r"(?:time|waktu)[=<]\s*(\d+)\s*(?:ms|md)", res.stdout, re.IGNORECASE)
                if match:
                    return max(1, int(match.group(1)))
                return 1
        except Exception:
            pass
        return -1

    def run(self):
        while self._running:
            latency = self._ping_host(self.target)
            if latency < 0:
                latency = self._ping_host(self.fallback)

            if latency < 0:
                self.ping_updated.emit(-1, "NO INTERNET", "#EF4444")
            elif latency < 60:
                self.ping_updated.emit(latency, "LANCAR", "#22C55E")
            elif latency <= 150:
                self.ping_updated.emit(latency, "PADAT", "#EAB308")
            else:
                self.ping_updated.emit(latency, "LAMBAT", "#EF4444")

            for _ in range(self.interval * 10):
                if not self._running:
                    break
                time.sleep(0.1)