import hashlib
import json
import mimetypes
import os
import platform
import re
import socket
import ssl
import struct
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import requests
from requests.adapters import HTTPAdapter
import urllib3
from PySide6.QtCore import QObject, Signal

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

LOCALSEND_PORT = 53317
MULTICAST_GROUP = "224.0.0.167"
CHUNK_SIZE = 65536
DEFAULT_SAVE_DIR = os.path.join(os.path.expanduser("~"), "Downloads", "KLS-Received")
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def default_device_alias() -> str:
    return f"KLS-{socket.gethostname()}"[:32]


def sanitize_device_alias(alias: str) -> str:
    cleaned = " ".join((alias or "").strip().split())[:32]
    return cleaned if cleaned else default_device_alias()


def get_local_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except Exception:
        pass
    finally:
        sock.close()

    try:
        return socket.gethostbyname(socket.gethostname()) or "127.0.0.1"
    except Exception:
        return "127.0.0.1"


def get_device_fingerprint() -> str:
    raw = f"{platform.node()}-{uuid.getnode()}-KLS"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()


def _get_broadcast_targets(local_ip: str) -> list:
    targets = ["255.255.255.255"]
    parts = local_ip.split(".")
    if len(parts) == 4 and not local_ip.startswith("127."):
        bcast = f"{parts[0]}.{parts[1]}.{parts[2]}.255"
        if bcast not in targets:
            targets.append(bcast)
    return targets


def _build_ssl_context() -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    try:
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    except Exception:
        pass
    if hasattr(ssl, "OP_LEGACY_SERVER_CONNECT"):
        ctx.options |= ssl.OP_LEGACY_SERVER_CONNECT
    try:
        ctx.set_ciphers("DEFAULT:@SECLEVEL=1")
    except Exception:
        pass
    return ctx


class _LocalSendHTTPSAdapter(HTTPAdapter):
    def __init__(self, ssl_context: ssl.SSLContext, **kwargs):
        self._ssl_context = ssl_context
        super().__init__(**kwargs)

    def init_poolmanager(self, connections, maxsize, block=False, **pool_kwargs):
        pool_kwargs["ssl_context"] = self._ssl_context
        pool_kwargs["assert_hostname"] = False
        super().init_poolmanager(connections, maxsize, block=block, **pool_kwargs)

    def proxy_manager_for(self, proxy, **proxy_kwargs):
        proxy_kwargs["ssl_context"] = self._ssl_context
        proxy_kwargs["assert_hostname"] = False
        return super().proxy_manager_for(proxy, **proxy_kwargs)


def _create_http_session() -> requests.Session:
    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        "Connection": "close",
        "User-Agent": "KLS-LocalSend/2.1",
    })
    sess.mount("https://", _LocalSendHTTPSAdapter(_build_ssl_context()))
    return sess


def sanitize_relative_path(rel_path: str, base_dir: str) -> str:
    normalized = (rel_path or "file.bin").replace("\\", "/").lstrip("/")
    raw_parts = [p for p in normalized.split("/") if p not in ("", ".", "..")]
    clean_parts = []
    for part in raw_parts:
        safe = re.sub(r'[<>:"|?*\x00-\x1f]+', "_", part).strip(" .")
        clean_parts.append(safe or "item")
    if not clean_parts:
        clean_parts = ["file.bin"]

    base_abs = os.path.abspath(base_dir)
    target = os.path.abspath(os.path.join(base_abs, *clean_parts))
    if os.path.commonpath([base_abs, target]) != base_abs:
        target = os.path.join(base_abs, clean_parts[-1])

    parent_dir = os.path.dirname(target)
    os.makedirs(parent_dir, exist_ok=True)

    if not os.path.exists(target):
        return target

    stem, ext = os.path.splitext(os.path.basename(target))
    counter = 1
    while True:
        candidate = os.path.join(parent_dir, f"{stem} ({counter}){ext}")
        if not os.path.exists(candidate):
            return candidate
        counter += 1


def collect_files_for_send(paths: list) -> list:
    items = []
    for p in paths:
        if not p or not os.path.exists(p):
            continue
        if os.path.isfile(p):
            fname = os.path.basename(p)
            mime = mimetypes.guess_type(fname)[0] or "application/octet-stream"
            items.append({
                "id": str(uuid.uuid4()),
                "abs_path": os.path.abspath(p),
                "file_name": fname,
                "size": os.path.getsize(p),
                "file_type": mime,
            })
        elif os.path.isdir(p):
            root_abs = os.path.abspath(p)
            root_name = os.path.basename(root_abs.rstrip("\\/")) or "folder"
            for dirpath, _, filenames in os.walk(root_abs):
                for fn in filenames:
                    full = os.path.join(dirpath, fn)
                    rel = os.path.relpath(full, root_abs).replace("\\", "/")
                    mime = mimetypes.guess_type(fn)[0] or "application/octet-stream"
                    items.append({
                        "id": str(uuid.uuid4()),
                        "abs_path": full,
                        "file_name": f"{root_name}/{rel}",
                        "size": os.path.getsize(full),
                        "file_type": mime,
                    })
    return items


def ensure_localsend_firewall(port: int = LOCALSEND_PORT) -> tuple:
    if os.name != "nt":
        return True, "Konfigurasi Firewall hanya dijalankan di Windows."
    rules = [
        ("KLS LocalSend TCP", "TCP"),
        ("KLS LocalSend UDP", "UDP"),
    ]
    ok_count = 0
    for name, proto in rules:
        subprocess.run(
            ["netsh", "advfirewall", "firewall", "delete", "rule", f"name={name}"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
        )
        res = subprocess.run(
            [
                "netsh", "advfirewall", "firewall", "add", "rule",
                f"name={name}", "dir=in", "action=allow",
                f"protocol={proto}", f"localport={port}", "profile=private",
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            creationflags=CREATE_NO_WINDOW,
        )
        if res.returncode == 0:
            ok_count += 1
    if ok_count == 2:
        return True, f"Izin Firewall TCP/UDP port {port} (profil Private) aktif."
    return False, "Jalankan KLS sebagai Administrator untuk membuka izin Firewall LocalSend."


class _ProgressReader:
    def __init__(self, file_obj, total_size: int, on_progress, cancel_check):
        self._file = file_obj
        self._total = total_size
        self._read_bytes = 0
        self._on_progress = on_progress
        self._cancel_check = cancel_check
        self._last_emit = 0.0

    def __len__(self):
        return self._total

    def read(self, size=-1):
        if self._cancel_check():
            raise RuntimeError("Pengiriman dibatalkan pengguna.")
        chunk = self._file.read(size if size and size > 0 else CHUNK_SIZE)
        if chunk:
            self._read_bytes += len(chunk)
            now = time.time()
            if now - self._last_emit >= 0.12 or self._read_bytes >= self._total:
                self._on_progress(self._read_bytes, self._total)
                self._last_emit = now
        return chunk


def _build_handler(service):
    class LocalSendHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            super().setup()
            try:
                self.connection.settimeout(120)
            except Exception:
                pass

        def log_message(self, format, *args):
            return

        def handle_expect_100(self):
            self.send_response_only(100)
            self.end_headers()
            return True

        def _send_json(self, code: int, payload: dict):
            body = json.dumps(payload).encode("utf-8")
            self.close_connection = True
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _read_chunked_bytes(self) -> bytes:
            chunks = []
            while True:
                size_line = self.rfile.readline(65536)
                if not size_line:
                    break
                hex_part = size_line.split(b";", 1)[0].strip()
                if not hex_part:
                    continue
                chunk_len = int(hex_part, 16)
                if chunk_len == 0:
                    while True:
                        trailer = self.rfile.readline(65536)
                        if not trailer or trailer in (b"\r\n", b"\n"):
                            break
                    break
                chunks.append(self.rfile.read(chunk_len))
                self.rfile.readline(16)
            return b"".join(chunks)

        def _read_chunked_to_file(self, out_f, session, expected_size: int, on_progress) -> tuple:
            received = 0
            while True:
                if session.get("cancelled"):
                    return received, True
                size_line = self.rfile.readline(65536)
                if not size_line:
                    break
                hex_part = size_line.split(b";", 1)[0].strip()
                if not hex_part:
                    continue
                chunk_len = int(hex_part, 16)
                if chunk_len == 0:
                    while True:
                        trailer = self.rfile.readline(65536)
                        if not trailer or trailer in (b"\r\n", b"\n"):
                            break
                    break
                remaining = chunk_len
                while remaining > 0:
                    if session.get("cancelled"):
                        return received, True
                    data = self.rfile.read(min(CHUNK_SIZE, remaining))
                    if not data:
                        return received, False
                    out_f.write(data)
                    received += len(data)
                    remaining -= len(data)
                    on_progress(received, expected_size)
                self.rfile.readline(16)
            return received, False

        def _read_json(self) -> dict:
            te_hdr = (self.headers.get("Transfer-Encoding") or "").lower()
            if "chunked" in te_hdr:
                raw = self._read_chunked_bytes()
            else:
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length <= 0:
                    return {}
                raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8", errors="ignore"))

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path in ("/api/localsend/v2/info", "/api/localsend/v1/info"):
                self._send_json(200, service.device_info(announce=False, include_announce=False))
                return
            self._send_json(404, {"message": "Endpoint tidak ditemukan."})

        def do_POST(self):
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)
            client_ip = self.client_address[0]

            try:
                if path in ("/api/localsend/v2/register", "/api/localsend/v1/register"):
                    try:
                        data = self._read_json()
                        service.register_peer(data, client_ip)
                    except Exception as e:
                        service.log_message.emit(f"[REGISTER] Error JSON dari {client_ip}: {e}")
                    self._send_json(200, service.device_info(announce=False, include_announce=False))
                    return

                if path in ("/api/localsend/v2/prepare-upload", "/api/localsend/v1/prepare-upload"):
                    try:
                        data = self._read_json()
                    except Exception as e:
                        service.log_message.emit(f"[PREPARE] Payload JSON tidak valid dari {client_ip}: {e}")
                        self._send_json(400, {"message": "Payload JSON tidak valid."})
                        return

                    sender_info = data.get("info") or {}
                    files = data.get("files") or {}
                    if not files:
                        service.log_message.emit(f"[PREPARE] Daftar file kosong dari {client_ip}.")
                        self._send_json(400, {"message": "Daftar file kosong."})
                        return

                    service.register_peer(sender_info, client_ip)
                    sender_alias = str(sender_info.get("alias") or client_ip)
                    session_id = str(uuid.uuid4())
                    total_size = sum(int(f.get("size", 0) or 0) for f in files.values())

                    if not service.quick_save:
                        evt = threading.Event()
                        decision = {"accepted": False}
                        service._set_pending(session_id, evt, decision)
                        service.incoming_request.emit({
                            "session_id": session_id,
                            "sender_alias": sender_alias,
                            "sender_ip": client_ip,
                            "file_count": len(files),
                            "total_size": total_size,
                            "files": [str(f.get("fileName", "file")) for f in files.values()],
                        })
                        evt.wait(timeout=60)
                        service._clear_pending(session_id)
                        if not decision["accepted"]:
                            service.log_message.emit(f"Transfer dari {sender_alias} ditolak atau melewati batas waktu.")
                            self._send_json(403, {"message": "Ditolak penerima."})
                            return

                    token_map = {fid: str(uuid.uuid4()) for fid in files.keys()}
                    service._create_session(session_id, sender_alias, files, token_map)
                    service.transfer_progress.emit("receive", 0.0, f"Menerima {len(files)} file dari {sender_alias}...")
                    service.log_message.emit(f"Menerima {len(files)} file dari {sender_alias} (menunggu stream upload)...")
                    self._send_json(200, {"sessionId": session_id, "files": token_map})
                    return

                if path in ("/api/localsend/v2/upload", "/api/localsend/v1/upload"):
                    session_id = query.get("sessionId", [""])[0]
                    file_id = query.get("fileId", [""])[0]
                    token = query.get("token", [""])[0]
                    cl_hdr = self.headers.get("Content-Length")
                    te_hdr = self.headers.get("Transfer-Encoding") or ""
                    exp_hdr = self.headers.get("Expect") or ""
                    is_chunked = "chunked" in te_hdr.lower()

                    service.log_message.emit(
                        f"[UPLOAD] Masuk dari {client_ip} | fileId={file_id[:8]} | "
                        f"CL={cl_hdr or '-'} | TE={te_hdr or '-'} | Expect={exp_hdr or '-'}"
                    )

                    session = service._get_session(session_id)
                    if not session or session.get("cancelled"):
                        msg = f"[UPLOAD] Ditolak HTTP 403 dari {client_ip}: sesi tidak aktif."
                        service.log_message.emit(msg)
                        service.receive_failed.emit("Gagal menerima file: sesi tidak aktif.")
                        self._send_json(403, {"message": "Sesi tidak aktif."})
                        return
                    if session["tokens"].get(file_id) != token:
                        msg = f"[UPLOAD] Ditolak HTTP 403 dari {client_ip}: token file tidak valid."
                        service.log_message.emit(msg)
                        service.receive_failed.emit("Gagal menerima file: token tidak valid.")
                        self._send_json(403, {"message": "Token file tidak valid."})
                        return
                    file_meta = session["files"].get(file_id)
                    if not file_meta:
                        msg = f"[UPLOAD] Ditolak HTTP 404 dari {client_ip}: metadata file tidak ditemukan."
                        service.log_message.emit(msg)
                        service.receive_failed.emit("Gagal menerima file: metadata tidak ditemukan.")
                        self._send_json(404, {"message": "Metadata file tidak ditemukan."})
                        return

                    expected_size = int(file_meta.get("size", 0) or 0)
                    content_length = None
                    if not is_chunked:
                        if cl_hdr is None:
                            msg = f"[UPLOAD] Ditolak HTTP 411 dari {client_ip}: tanpa Content-Length dan bukan chunked."
                            service.log_message.emit(msg)
                            service.receive_failed.emit("Gagal menerima file: header ukuran hilang (HTTP 411).")
                            self._send_json(411, {"message": "Content-Length wajib ada."})
                            return
                        try:
                            content_length = int(cl_hdr)
                        except ValueError:
                            msg = f"[UPLOAD] Ditolak HTTP 400 dari {client_ip}: Content-Length='{cl_hdr}' tidak valid."
                            service.log_message.emit(msg)
                            service.receive_failed.emit("Gagal menerima file: Content-Length tidak valid.")
                            self._send_json(400, {"message": "Content-Length tidak valid."})
                            return

                    file_name = str(file_meta.get("fileName", "file.bin"))
                    dest_path = sanitize_relative_path(file_name, service.save_dir)
                    display_name = os.path.basename(dest_path)
                    target_total = expected_size if expected_size > 0 else (content_length or 0)

                    service.transfer_progress.emit("receive", 0.0, f"Menerima {display_name}...")

                    received = 0
                    cancelled = False
                    last_emit = 0.0

                    def _emit_recv(bytes_now: int, total_ref: int):
                        nonlocal last_emit
                        now = time.time()
                        if now - last_emit >= 0.12 or (total_ref > 0 and bytes_now >= total_ref):
                            pct = 1.0 if total_ref <= 0 else min(1.0, bytes_now / total_ref)
                            service.transfer_progress.emit("receive", pct, f"Menerima {display_name}...")
                            last_emit = now

                    try:
                        with open(dest_path, "wb") as out_f:
                            if is_chunked:
                                received, cancelled = self._read_chunked_to_file(
                                    out_f, session, target_total, _emit_recv
                                )
                            else:
                                remaining = content_length
                                while remaining > 0:
                                    if session.get("cancelled"):
                                        cancelled = True
                                        break
                                    chunk = self.rfile.read(min(CHUNK_SIZE, remaining))
                                    if not chunk:
                                        break
                                    out_f.write(chunk)
                                    received += len(chunk)
                                    remaining -= len(chunk)
                                    _emit_recv(received, target_total)
                    except Exception as e:
                        if os.path.exists(dest_path):
                            try:
                                os.remove(dest_path)
                            except OSError:
                                pass
                        msg = f"[UPLOAD] Gagal menyimpan {display_name}: {type(e).__name__}: {e}"
                        service.log_message.emit(msg)
                        service.receive_failed.emit(f"Gagal menyimpan {display_name}: {e}")
                        self._send_json(500, {"message": str(e)})
                        return

                    incomplete_fixed = (not is_chunked) and (content_length or 0) > 0 and received < content_length
                    incomplete_chunked = is_chunked and expected_size > 0 and received < expected_size
                    if cancelled or incomplete_fixed or incomplete_chunked:
                        if os.path.exists(dest_path):
                            try:
                                os.remove(dest_path)
                            except OSError:
                                pass
                        ref_size = content_length if not is_chunked else expected_size
                        msg = (
                            f"[UPLOAD] Transfer terputus ({received}/{ref_size} byte) "
                            f"untuk {display_name} (chunked={is_chunked}, batal={cancelled})."
                        )
                        service.log_message.emit(msg)
                        service.receive_failed.emit(
                            f"Transfer {display_name} terputus ({received}/{ref_size} byte)."
                        )
                        self._send_json(409, {"message": "Transfer terputus atau dibatalkan."})
                        return

                    sender_alias = session["sender_alias"]
                    service.transfer_progress.emit("receive", 1.0, f"Diterima dari {sender_alias}: {display_name}")
                    service.file_received.emit(sender_alias, dest_path)
                    service.log_message.emit(
                        f"File diterima dari {sender_alias} ({received} byte, chunked={is_chunked}): {dest_path}"
                    )
                    self._send_json(200, {"ok": True})
                    return

                if path in ("/api/localsend/v2/cancel", "/api/localsend/v1/cancel"):
                    session_id = query.get("sessionId", [""])[0]
                    service._cancel_session(session_id)
                    service.log_message.emit(f"[CANCEL] Sesi dibatalkan oleh {client_ip}.")
                    self._send_json(200, {"ok": True})
                    return

                self._send_json(404, {"message": "Endpoint tidak ditemukan."})
            except Exception as e:
                service.log_message.emit(
                    f"[HTTP ERROR] {path} dari {client_ip}: {type(e).__name__}: {e}"
                )
                try:
                    self._send_json(500, {"message": str(e)})
                except Exception:
                    pass

    return LocalSendHandler


class LocalSendService(QObject):
    devices_updated = Signal(list)
    transfer_progress = Signal(str, float, str)
    incoming_request = Signal(dict)
    file_received = Signal(str, str)
    receive_failed = Signal(str)
    transfer_finished = Signal(bool, str)
    log_message = Signal(str)

    def __init__(
        self,
        alias: str = "",
        port: int = LOCALSEND_PORT,
        save_dir: str = DEFAULT_SAVE_DIR,
        quick_save: bool = False,
    ):
        super().__init__()
        self.alias = sanitize_device_alias(alias)
        self.port = port
        self.save_dir = save_dir
        self.quick_save = quick_save
        self.protocol = "http"
        self.fingerprint = get_device_fingerprint()

        self._lock = threading.Lock()
        self._running = False
        self._sending = False
        self._cancel_send_flag = False
        self._peers = {}
        self._sessions = {}
        self._pending = {}
        self._last_snapshot = None

        self._server = None
        self._http_thread = None
        self._udp_listen_thread = None
        self._udp_announce_thread = None

    def device_info(self, announce: bool = False, include_announce: bool = True) -> dict:
        info = {
            "alias": self.alias,
            "version": "2.1",
            "deviceModel": f"{platform.system()} {platform.release()}",
            "deviceType": "desktop",
            "fingerprint": self.fingerprint,
            "port": self.port,
            "protocol": self.protocol,
            "download": False,
        }
        if include_announce:
            info["announcement"] = announce
            info["announce"] = announce
        return info

    def set_alias(self, alias: str) -> str:
        self.alias = sanitize_device_alias(alias)
        if self._running:
            self.scan_now()
        return self.alias

    def set_quick_save(self, enabled: bool):
        self.quick_save = bool(enabled)

    def set_save_dir(self, path: str):
        if path:
            self.save_dir = path
            os.makedirs(self.save_dir, exist_ok=True)

    def respond_incoming(self, session_id: str, accepted: bool):
        with self._lock:
            entry = self._pending.get(session_id)
            if entry:
                evt, decision = entry
                decision["accepted"] = bool(accepted)
                evt.set()

    def _set_pending(self, session_id: str, evt: threading.Event, decision: dict):
        with self._lock:
            self._pending[session_id] = (evt, decision)

    def _clear_pending(self, session_id: str):
        with self._lock:
            self._pending.pop(session_id, None)

    def _create_session(self, session_id: str, sender_alias: str, files: dict, tokens: dict):
        now = time.time()
        with self._lock:
            stale = [sid for sid, s in self._sessions.items() if now - s.get("ts", 0) > 7200]
            for sid in stale:
                del self._sessions[sid]
            self._sessions[session_id] = {
                "sender_alias": sender_alias,
                "files": files,
                "tokens": tokens,
                "cancelled": False,
                "ts": now,
            }

    def _get_session(self, session_id: str):
        with self._lock:
            return self._sessions.get(session_id)

    def _cancel_session(self, session_id: str):
        with self._lock:
            if session_id in self._sessions:
                self._sessions[session_id]["cancelled"] = True
            entry = self._pending.get(session_id)
            if entry:
                evt, decision = entry
                decision["accepted"] = False
                evt.set()

    def register_peer(self, data: dict, sender_ip: str):
        fp = str(data.get("fingerprint") or "").strip()
        if not fp or fp == self.fingerprint:
            return
        peer_port = int(data.get("port") or LOCALSEND_PORT)
        peer_proto = str(data.get("protocol") or "http").lower()
        if peer_proto not in ("http", "https"):
            peer_proto = "http"

        with self._lock:
            self._peers[fp] = {
                "fingerprint": fp,
                "alias": str(data.get("alias") or sender_ip),
                "ip": sender_ip,
                "port": peer_port,
                "protocol": peer_proto,
                "device_model": str(data.get("deviceModel") or "Perangkat"),
                "device_type": str(data.get("deviceType") or "mobile"),
                "last_seen": time.time(),
            }
        self._emit_peers_if_changed()

    def _emit_peers_if_changed(self):
        now = time.time()
        with self._lock:
            expired = [fp for fp, info in self._peers.items() if now - info["last_seen"] > 30]
            for fp in expired:
                del self._peers[fp]
            snapshot = sorted(
                [
                    {
                        "fingerprint": p["fingerprint"],
                        "alias": p["alias"],
                        "ip": p["ip"],
                        "port": p["port"],
                        "protocol": p["protocol"],
                        "device_model": p["device_model"],
                        "device_type": p["device_type"],
                    }
                    for p in self._peers.values()
                ],
                key=lambda x: (x["alias"].lower(), x["ip"]),
            )
            if snapshot == self._last_snapshot:
                return
            self._last_snapshot = snapshot
        self.devices_updated.emit(snapshot)

    def start(self) -> bool:
        if self._running:
            return True
        os.makedirs(self.save_dir, exist_ok=True)
        try:
            handler_cls = _build_handler(self)
            self._server = ThreadingHTTPServer(("0.0.0.0", self.port), handler_cls)
        except OSError as e:
            self.log_message.emit(
                f"Port {self.port} sedang terpakai ({e}). Tutup aplikasi LocalSend lain bila aktif."
            )
            return False

        self._running = True
        self._http_thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._http_thread.start()

        self._udp_listen_thread = threading.Thread(target=self._udp_listen_loop, daemon=True)
        self._udp_listen_thread.start()

        self._udp_announce_thread = threading.Thread(target=self._udp_announce_loop, daemon=True)
        self._udp_announce_thread.start()

        self.log_message.emit(
            f"LocalSend aktif: {self.alias} ({get_local_ip()}:{self.port}, folder: {self.save_dir})"
        )
        return True

    def stop(self):
        self._running = False
        self._cancel_send_flag = True
        if self._server:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None

        with self._lock:
            for evt, decision in self._pending.values():
                decision["accepted"] = False
                evt.set()
            self._pending.clear()

        self.log_message.emit("Layanan LocalSend dihentikan.")

    def _reply_register_http(self, ip: str, port: int, preferred_proto: str):
        protos = [preferred_proto]
        if preferred_proto == "http":
            protos.append("https")
        payload = self.device_info(announce=False, include_announce=False)
        with _create_http_session() as sess:
            for proto in protos:
                try:
                    url = f"{proto}://{ip}:{port}/api/localsend/v2/register"
                    resp = sess.post(url, json=payload, timeout=4, verify=False)
                    if resp.status_code == 200:
                        try:
                            data = resp.json()
                            data["protocol"] = proto
                            self.register_peer(data, ip)
                        except Exception:
                            pass
                        return
                except Exception as e:
                    self.log_message.emit(
                        f"[REGISTER] Gagal balas {proto.upper()} ke {ip}:{port}: {type(e).__name__}: {e}"
                    )

    def _udp_listen_loop(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(1.0)
        try:
            sock.bind(("", self.port))
            local_ip = get_local_ip()
            try:
                mreq = struct.pack("4s4s", socket.inet_aton(MULTICAST_GROUP), socket.inet_aton(local_ip))
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
            except Exception:
                mreq = struct.pack("4s4s", socket.inet_aton(MULTICAST_GROUP), socket.inet_aton("0.0.0.0"))
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        except Exception as e:
            self.log_message.emit(f"Peringatan UDP multicast LocalSend: {e}")
            sock.close()
            return

        try:
            while self._running:
                try:
                    raw, addr = sock.recvfrom(8192)
                    data = json.loads(raw.decode("utf-8", errors="ignore"))
                    fp = str(data.get("fingerprint") or "")
                    if fp and fp != self.fingerprint:
                        self.register_peer(data, addr[0])
                        if data.get("announcement") or data.get("announce"):
                            peer_port = int(data.get("port") or LOCALSEND_PORT)
                            peer_proto = str(data.get("protocol") or "http").lower()
                            threading.Thread(
                                target=self._reply_register_http,
                                args=(addr[0], peer_port, peer_proto),
                                daemon=True,
                            ).start()
                except socket.timeout:
                    pass
                except Exception:
                    pass
                self._emit_peers_if_changed()
        finally:
            sock.close()

    def _send_announcement(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        payload = json.dumps(self.device_info(announce=True, include_announce=True)).encode("utf-8")
        try:
            sock.sendto(payload, (MULTICAST_GROUP, self.port))
        except Exception:
            pass
        for bcast in _get_broadcast_targets(get_local_ip()):
            try:
                sock.sendto(payload, (bcast, self.port))
            except Exception:
                pass
        sock.close()

    def _udp_announce_loop(self):
        while self._running:
            self._send_announcement()
            for _ in range(50):
                if not self._running:
                    break
                time.sleep(0.1)

    def scan_now(self):
        threading.Thread(target=self._send_announcement, daemon=True).start()

    def cancel_send(self):
        self._cancel_send_flag = True

    def send_paths_async(self, target_device: dict, paths: list):
        with self._lock:
            if self._sending:
                self.transfer_finished.emit(False, "Pengiriman lain masih berlangsung.")
                return
            self._sending = True
            self._cancel_send_flag = False

        threading.Thread(
            target=self._send_worker,
            args=(target_device, paths),
            daemon=True,
        ).start()

    def _send_worker(self, target_device: dict, paths: list):
        session_id = ""
        target_ip = str(target_device.get("ip") or "").strip()
        target_port = int(target_device.get("port") or LOCALSEND_PORT)
        preferred_proto = str(target_device.get("protocol") or "http").lower()
        target_alias = str(target_device.get("alias") or target_ip)
        active_proto = preferred_proto

        try:
            items = collect_files_for_send(paths)
            if not items:
                self.transfer_finished.emit(False, "Tidak ada file valid yang dipilih.")
                return

            files_meta = {
                it["id"]: {
                    "id": it["id"],
                    "fileName": it["file_name"],
                    "size": it["size"],
                    "fileType": it["file_type"],
                    "sha256": None,
                    "preview": None,
                }
                for it in items
            }
            prepare_body = {
                "info": self.device_info(announce=False, include_announce=False),
                "files": files_meta,
            }

            self.transfer_progress.emit("send", 0.0, f"Menunggu persetujuan {target_alias}...")
            self.log_message.emit(
                f"[SEND] Menghubungi {target_alias} ({preferred_proto.upper()}://{target_ip}:{target_port}) "
                f"untuk {len(items)} file..."
            )

            protos = [preferred_proto]
            if preferred_proto == "http":
                protos.append("https")

            with _create_http_session() as sess:
                resp = None
                primary_err = None
                for idx, proto in enumerate(protos):
                    url = f"{proto}://{target_ip}:{target_port}/api/localsend/v2/prepare-upload"
                    try:
                        resp = sess.post(
                            url,
                            json=prepare_body,
                            timeout=65,
                            verify=False,
                            allow_redirects=False,
                        )
                        active_proto = proto
                        break
                    except Exception as e:
                        err_detail = f"{type(e).__name__}: {e}"
                        self.log_message.emit(
                            f"[SEND] {proto.upper()} prepare-upload ke {target_alias} gagal: {err_detail}"
                        )
                        if idx == 0:
                            primary_err = err_detail

                if resp is None:
                    self.transfer_finished.emit(
                        False,
                        f"Gagal menghubungi {target_alias} ({preferred_proto.upper()}): {primary_err}",
                    )
                    return

                if resp.status_code == 403:
                    self.transfer_finished.emit(False, f"{target_alias} menolak transfer file.")
                    return
                if resp.status_code != 200:
                    body_preview = (resp.text or "").strip()[:160]
                    self.log_message.emit(
                        f"[SEND] Respons prepare-upload HTTP {resp.status_code}: {body_preview}"
                    )
                    self.transfer_finished.emit(
                        False,
                        f"Respons tidak terduga dari {target_alias} (HTTP {resp.status_code}).",
                    )
                    return

                res_json = resp.json()
                session_id = str(res_json.get("sessionId") or "")
                token_map = res_json.get("files") or {}

                total_all = max(1, sum(it["size"] for it in items))
                sent_before = 0

                for idx, it in enumerate(items, start=1):
                    if self._cancel_send_flag:
                        raise RuntimeError("Pengiriman dibatalkan pengguna.")
                    token = token_map.get(it["id"])
                    if not token:
                        continue

                    upload_url = (
                        f"{active_proto}://{target_ip}:{target_port}/api/localsend/v2/upload"
                        f"?sessionId={session_id}&fileId={it['id']}&token={token}"
                    )
                    label = f"Mengirim ({idx}/{len(items)}): {os.path.basename(it['file_name'])}"
                    headers = {
                        "Content-Type": it["file_type"],
                        "Content-Length": str(it["size"]),
                        "Connection": "close",
                    }

                    if it["size"] == 0:
                        up_resp = sess.post(
                            upload_url,
                            data=b"",
                            headers=headers,
                            timeout=30,
                            verify=False,
                            allow_redirects=False,
                        )
                        self.transfer_progress.emit("send", min(1.0, sent_before / total_all), label)
                    else:
                        def _on_prog(read_now, _total_file):
                            overall = min(1.0, (sent_before + read_now) / total_all)
                            self.transfer_progress.emit("send", overall, label)

                        with open(it["abs_path"], "rb") as f_in:
                            reader = _ProgressReader(
                                f_in,
                                it["size"],
                                _on_prog,
                                lambda: self._cancel_send_flag,
                            )
                            up_resp = sess.post(
                                upload_url,
                                data=reader,
                                headers=headers,
                                timeout=180,
                                verify=False,
                                allow_redirects=False,
                            )

                    if up_resp.status_code != 200:
                        err_body = (up_resp.text or "").strip()[:160]
                        raise RuntimeError(
                            f"Upload gagal untuk {it['file_name']} (HTTP {up_resp.status_code}): {err_body}"
                        )
                    sent_before += it["size"]

            self.transfer_progress.emit("send", 1.0, "Pengiriman selesai.")
            self.transfer_finished.emit(True, f"{len(items)} file terkirim ke {target_alias}.")
        except Exception as e:
            err_msg = f"{type(e).__name__}: {e}"
            self.log_message.emit(f"[SEND] Error ke {target_alias}: {err_msg}")
            if session_id:
                try:
                    with _create_http_session() as cancel_sess:
                        cancel_url = (
                            f"{active_proto}://{target_ip}:{target_port}/api/localsend/v2/cancel"
                            f"?sessionId={session_id}"
                        )
                        cancel_sess.post(cancel_url, timeout=3, verify=False, allow_redirects=False)
                except Exception:
                    pass
            self.transfer_finished.emit(False, str(e))
        finally:
            with self._lock:
                self._sending = False


if __name__ == "__main__":
    svc = LocalSendService()
    svc.log_message.connect(print)
    svc.devices_updated.connect(lambda devs: print(f"Perangkat terdeteksi: {len(devs)} -> {devs}"))
    if svc.start():
        print("Memindai perangkat LocalSend selama 8 detik...")
        time.sleep(8)
        svc.stop()