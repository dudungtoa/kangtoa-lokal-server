import time
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

DEFAULT_SERVER_NAME = "KangToa_KLS_SingleInstance_v1"


class SingleInstanceGuard(QObject):
    """Memastikan hanya ada 1 instance KLS yang berjalan per PC.

    Jika instance kedua dijalankan, ia mengirim perintah ke instance pertama
    untuk memunculkan jendela Mode Normal lalu segera keluar.
    """

    activation_requested = Signal(str)

    def __init__(self, server_name: str = DEFAULT_SERVER_NAME, parent=None):
        super().__init__(parent)
        self.server_name = server_name
        self._server = None
        self._is_primary = False

    @property
    def is_primary(self) -> bool:
        return self._is_primary

    def _try_notify_running(self, message: str = "SHOW_NORMAL", timeout_ms: int = 500) -> bool:
        sock = QLocalSocket()
        sock.connectToServer(self.server_name)
        if not sock.waitForConnected(timeout_ms):
            return False
        try:
            sock.write((message + "\n").encode("utf-8"))
            sock.flush()
            sock.waitForBytesWritten(timeout_ms)
            # Tunggu ACK singkat dari server agar Named Pipe Windows tidak terputus sebelum terbaca
            sock.waitForReadyRead(timeout_ms)
        finally:
            sock.disconnectFromServer()
            sock.close()
        return True

    def acquire(self, wait_for_release_sec: float = 0.0, message: str = "SHOW_NORMAL") -> bool:
        """Mencoba menjadi instance utama.

        - Jika `wait_for_release_sec > 0` (misal saat relaunch sebagai Admin atau
          restart setelah update), tunggu instance lama keluar terlebih dahulu
          tanpa memicu notifikasi duplikat.
        - Mengembalikan True jika proses ini menjadi instance utama.
        - Mengembalikan False jika instance lain sudah aktif (dan sudah diberitahu).
        """
        if wait_for_release_sec > 0:
            deadline = time.monotonic() + wait_for_release_sec
            while time.monotonic() < deadline:
                if self._listen():
                    return True
                time.sleep(0.15)
            # Setelah batas tunggu habis, cek apakah masih ada instance aktif
            if self._try_notify_running(message):
                return False
            QLocalServer.removeServer(self.server_name)
            return self._listen()

        if self._try_notify_running(message):
            return False

        if self._listen():
            return True

        # Bersihkan socket sisa crash (khususnya Unix) lalu coba sekali lagi
        QLocalServer.removeServer(self.server_name)
        if self._listen():
            return True

        # Race condition: instance lain baru saja mulai listen bersamaan
        if self._try_notify_running(message):
            return False
        return False

    def _listen(self) -> bool:
        server = QLocalServer(self)
        try:
            server.setSocketOptions(QLocalServer.WorldAccessOption)
        except Exception:
            pass
        if not server.listen(self.server_name):
            server.deleteLater()
            return False
        server.newConnection.connect(self._on_new_connection)
        self._server = server
        self._is_primary = True
        return True

    def _on_new_connection(self):
        if not self._server:
            return
        while self._server.hasPendingConnections():
            client = self._server.nextPendingConnection()
            if client is None:
                continue
            client.readyRead.connect(lambda c=client: self._read_client(c))
            client.disconnected.connect(lambda c=client: self._on_client_disconnected(c))
            if client.bytesAvailable() > 0:
                self._read_client(client)

    def _on_client_disconnected(self, client: QLocalSocket):
        if not getattr(client, "_handled", False) and client.bytesAvailable() > 0:
            self._read_client(client)
        client.deleteLater()

    def _read_client(self, client: QLocalSocket):
        if getattr(client, "_handled", False):
            return
        raw = bytes(client.readAll()).decode("utf-8", errors="ignore").strip()
        if raw:
            client._handled = True
            try:
                client.write(b"OK\n")
                client.flush()
            except Exception:
                pass
            self.activation_requested.emit(raw)
            client.disconnectFromServer()

    def release(self):
        if self._server:
            try:
                self._server.close()
            except Exception:
                pass
            self._server.deleteLater()
            self._server = None
        self._is_primary = False
