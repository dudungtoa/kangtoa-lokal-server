import time
import requests
from PySide6.QtCore import QThread, Signal

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
    "Origin": "https://speed.cloudflare.com",
    "Referer": "https://speed.cloudflare.com/",
}


class SpeedTestWorker(QThread):
    phase_changed = Signal(str)
    network_info_ready = Signal(dict)
    progress_updated = Signal(str, float, float)
    test_completed = Signal(dict)
    test_failed = Signal(str)

    def __init__(self):
        super().__init__()
        self._cancelled = False
        self.session = requests.Session()
        self.session.headers.update(BROWSER_HEADERS)

    def cancel(self):
        self._cancelled = True

    def _get_network_info(self) -> dict:
        try:
            r = self.session.get("https://ipwho.is/", timeout=5)
            data = r.json()
            if data.get("success"):
                conn = data.get("connection", {})
                return {
                    "isp": conn.get("isp") or conn.get("org") or "ISP Lokal",
                    "ip": data.get("ip", "-"),
                    "server": f"{data.get('city', 'Indonesia')}, {data.get('country_code', 'ID')}",
                }
        except Exception:
            pass

        try:
            r = self.session.get(
                "http://ip-api.com/json/?fields=status,isp,query,city,countryCode",
                timeout=5,
            )
            data = r.json()
            if data.get("status") == "success":
                return {
                    "isp": data.get("isp", "ISP Lokal"),
                    "ip": data.get("query", "-"),
                    "server": f"{data.get('city', 'Indonesia')}, {data.get('countryCode', 'ID')}",
                }
        except Exception:
            pass

        return {"isp": "Jaringan Aktif", "ip": "-", "server": "Server Lokal (ID)"}

    def _measure_ping(self) -> int:
        targets = [
            "https://speed.cloudflare.com/__down?bytes=0",
            "https://www.google.com/generate_204",
        ]
        for url in targets:
            samples = []
            for _ in range(3):
                if self._cancelled:
                    return 0
                try:
                    t0 = time.perf_counter()
                    resp = self.session.get(url, timeout=4)
                    if resp.status_code < 400:
                        ms = int((time.perf_counter() - t0) * 1000)
                        samples.append(max(1, ms))
                except Exception:
                    pass
            if samples:
                return min(samples)
        return 0

    def _run_download(self) -> float:
        mirrors = [
            "https://speed.cloudflare.com/__down?bytes=25000000",
            "https://ash-speed.hetzner.com/100MB.bin",
            "https://proof.ovh.net/files/10Mb.dat",
        ]
        max_duration = 8.0
        last_error = None

        for url in mirrors:
            if self._cancelled:
                return 0.0
            try:
                total_bytes = 0
                t_start = time.perf_counter()
                last_emit = t_start

                with self.session.get(url, stream=True, timeout=10) as resp:
                    resp.raise_for_status()
                    for chunk in resp.iter_content(chunk_size=65536):
                        if self._cancelled:
                            return 0.0
                        if not chunk:
                            continue
                        total_bytes += len(chunk)
                        now = time.perf_counter()
                        elapsed = now - t_start
                        if elapsed >= max_duration:
                            break
                        if now - last_emit >= 0.15 and elapsed > 0.2:
                            mbps = (total_bytes * 8) / (elapsed * 1_000_000)
                            progress = min(1.0, elapsed / max_duration)
                            self.progress_updated.emit("download", round(mbps, 2), progress)
                            last_emit = now

                total_elapsed = max(0.1, time.perf_counter() - t_start)
                final_mbps = (total_bytes * 8) / (total_elapsed * 1_000_000)
                self.progress_updated.emit("download", round(final_mbps, 2), 1.0)
                return round(final_mbps, 2)
            except Exception as e:
                last_error = e
                continue

        raise RuntimeError(f"Semua server unduhan tidak merespons ({last_error})")

    def _run_upload(self) -> float:
        mirrors = [
            "https://speed.cloudflare.com/__up",
            "https://postman-echo.com/post",
        ]
        payload = b"0" * 524288  # 512 KB per paket
        max_duration = 8.0
        last_error = None

        for url in mirrors:
            if self._cancelled:
                return 0.0
            try:
                total_bytes = 0
                t_start = time.perf_counter()

                while not self._cancelled:
                    elapsed = time.perf_counter() - t_start
                    if elapsed >= max_duration:
                        break
                    resp = self.session.post(url, data=payload, timeout=10)
                    resp.raise_for_status()
                    total_bytes += len(payload)
                    now = time.perf_counter()
                    elapsed = now - t_start
                    mbps = (total_bytes * 8) / (elapsed * 1_000_000)
                    progress = min(1.0, elapsed / max_duration)
                    self.progress_updated.emit("upload", round(mbps, 2), progress)

                total_elapsed = max(0.1, time.perf_counter() - t_start)
                final_mbps = (total_bytes * 8) / (total_elapsed * 1_000_000)
                self.progress_updated.emit("upload", round(final_mbps, 2), 1.0)
                return round(final_mbps, 2)
            except Exception as e:
                last_error = e
                continue

        raise RuntimeError(f"Semua server unggahan tidak merespons ({last_error})")

    def _build_verdict(self, dl: float, ul: float) -> str:
        if dl >= 30 and ul >= 10:
            return "Koneksi internet Anda cepat. Sangat lancar untuk operasional kantor, sinkronisasi cloud, dan cetak jarak jauh."
        if dl >= 10:
            return "Koneksi internet Anda cukup stabil untuk pekerjaan kantor standar dan transfer data ringan."
        return "Koneksi internet tergolong lambat. Hindari unggahan file besar sementara waktu."

    def run(self):
        try:
            self.phase_changed.emit("Mendeteksi server dan ISP...")
            net_info = self._get_network_info()
            self.network_info_ready.emit(net_info)
            if self._cancelled:
                return

            ping_ms = self._measure_ping()
            if self._cancelled:
                return

            self.phase_changed.emit("Menguji Unduhan (Download)...")
            dl_mbps = self._run_download()
            if self._cancelled:
                return

            self.phase_changed.emit("Menguji Unggahan (Upload)...")
            ul_mbps = self._run_upload()
            if self._cancelled:
                return

            result = {
                "download_mbps": dl_mbps,
                "upload_mbps": ul_mbps,
                "ping_ms": ping_ms,
                "isp": net_info["isp"],
                "ip": net_info["ip"],
                "server": net_info["server"],
                "verdict": self._build_verdict(dl_mbps, ul_mbps),
            }
            self.test_completed.emit(result)
        except Exception as e:
            if not self._cancelled:
                self.test_failed.emit(f"Pengujian gagal: {e}")