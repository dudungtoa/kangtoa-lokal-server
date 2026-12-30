import ctypes
import json
import os
import re
import socket
import subprocess
import time
from PySide6.QtCore import QThread, Signal

DISCOVERY_PORT = 53319
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

VIRTUAL_PRINTER_KEYWORDS = (
    "microsoft print to pdf",
    "microsoft xps",
    "fax",
    "onenote",
    "adobe pdf",
    "foxit",
    "cutepdf",
    "nitro",
    "primopdf",
    "dopdf",
    "bullzip",
    "anydesk",
    "teamviewer",
    "webex",
    "snagit",
    "root print queue",
)

VIRTUAL_PORT_PREFIXES = (
    "portprompt:",
    "file:",
    "fax:",
    "nul:",
    "xps",
    "\\\\",
)


def is_windows() -> bool:
    return os.name == "nt"


def is_admin() -> bool:
    if not is_windows():
        return os.geteuid() == 0 if hasattr(os, "geteuid") else False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _ps_quote(value: str) -> str:
    return value.replace("'", "''")


def sanitize_share_name(printer_name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_-]+", "_", printer_name).strip("_")
    return clean[:32] if clean else "KLS_Printer"


def _run_cmd(cmd: list, timeout: int = 20) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=CREATE_NO_WINDOW,
        timeout=timeout,
    )


def _run_timed(cmd: list, timeout: int = 20) -> tuple:
    t0 = time.perf_counter()
    res = _run_cmd(cmd, timeout=timeout)
    return res, round(time.perf_counter() - t0, 2)


def _reg_dword_equals(key_path: str, value_name: str, expected: int) -> bool:
    try:
        res = _run_cmd(["reg", "query", key_path, "/v", value_name], timeout=6)
        if res.returncode != 0:
            return False
        match = re.search(r"REG_DWORD\s+(0x[0-9a-fA-F]+|\d+)", res.stdout, re.IGNORECASE)
        if not match:
            return False
        return int(match.group(1), 0) == expected
    except Exception:
        return False


def _firewall_rule_exists(rule_name: str, required_token: str = "") -> bool:
    try:
        res = _run_cmd(
            ["netsh", "advfirewall", "firewall", "show", "rule", f"name={rule_name}"],
            timeout=6,
        )
        if res.returncode != 0:
            return False
        if required_token and required_token not in res.stdout:
            return False
        return True
    except Exception:
        return False


def _get_spooler_state() -> str:
    try:
        res = _run_cmd(["sc.exe", "query", "spooler"], timeout=6)
        if res.returncode != 0:
            return "UNKNOWN"
        match = re.search(r"STATE\s*:\s*\d+\s+(\w+)", res.stdout, re.IGNORECASE)
        return match.group(1).upper() if match else "UNKNOWN"
    except Exception:
        return "UNKNOWN"


def get_spooler_status() -> str:
    """Mengecek status layanan Print Spooler (RUNNING, START_PENDING, STOP_PENDING, dll.) tanpa me-restart."""
    if not is_windows():
        return "UNKNOWN"
    return _get_spooler_state()


def get_windows_boot_id() -> str:
    """Membaca timestamp boot terakhir Windows (ISO-8601) secara ringan & non-fatal."""
    if not is_windows():
        return ""
    try:
        ps_cmd = "(Get-CimInstance -ClassName Win32_OperatingSystem -ErrorAction Stop).LastBootUpTime.ToString('o')"
        res = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd], timeout=8)
        if res.returncode == 0 and res.stdout:
            return res.stdout.strip().splitlines()[0].strip()
    except Exception:
        pass
    return ""


def reconcile_setup_status(
    last_status: str,
    last_boot_id: str,
    current_boot_id: str,
    spooler_status: str,
) -> tuple:
    """Rekonsiliasi status setup setelah boot Windows.

    Jika sebelumnya 'pending_restart', boot_id sekarang berbeda (PC sudah di-restart),
    dan Spooler berstatus RUNNING, otomatis naikkan menjadi ('active', True).
    """
    st = str(last_status or "").strip().lower()
    prev_boot = str(last_boot_id or "").strip()
    cur_boot = str(current_boot_id or "").strip()
    sp = str(spooler_status or "").strip().upper()
    if st == "pending_restart" and prev_boot and cur_boot and cur_boot != prev_boot and sp == "RUNNING":
        return "active", True
    return st, False


def _restart_spooler(emit) -> None:
    t0 = time.perf_counter()
    emit(82, "Menghentikan layanan Print Spooler...", "Menghentikan Print Spooler...")
    try:
        _run_cmd(["sc.exe", "stop", "spooler"], timeout=10)
    except Exception as e:
        emit(85, "Menunggu Print Spooler berhenti...", f"Peringatan stop spooler: {e}")

    deadline = time.perf_counter() + 8.0
    while time.perf_counter() < deadline:
        if _get_spooler_state() == "STOPPED":
            break
        time.sleep(0.5)

    emit(90, "Menjalankan ulang Print Spooler...", "Menjalankan ulang Print Spooler...")
    try:
        _run_cmd(["sc.exe", "start", "spooler"], timeout=10)
    except Exception as e:
        emit(92, "Memeriksa status Print Spooler...", f"Peringatan start spooler: {e}")

    state = _get_spooler_state()
    deadline = time.perf_counter() + 12.0
    while state != "RUNNING" and time.perf_counter() < deadline:
        time.sleep(0.5)
        state = _get_spooler_state()

    elapsed = round(time.perf_counter() - t0, 2)
    if state == "RUNNING":
        emit(96, "Print Spooler aktif kembali.", f"Print Spooler aktif ({elapsed} dtk).")
    else:
        emit(
            96,
            f"Status Print Spooler: {state}.",
            f"Peringatan: status Print Spooler masih {state} setelah {elapsed} dtk.",
        )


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
        ip = socket.gethostbyname(socket.gethostname())
        return ip or "127.0.0.1"
    except Exception:
        return "127.0.0.1"


def _get_broadcast_targets(local_ip: str) -> list:
    targets = ["255.255.255.255"]
    parts = local_ip.split(".")
    if len(parts) == 4 and not local_ip.startswith("127."):
        subnet_bcast = f"{parts[0]}.{parts[1]}.{parts[2]}.255"
        if subnet_bcast not in targets:
            targets.append(subnet_bcast)
    return targets


def is_physical_printer(name: str, port_name: str) -> bool:
    name_low = (name or "").strip().lower()
    port_low = (port_name or "").strip().lower()
    if not name_low or name_low.startswith("\\\\"):
        return False
    if any(kw in name_low for kw in VIRTUAL_PRINTER_KEYWORDS):
        return False
    if any(port_low.startswith(prefix) for prefix in VIRTUAL_PORT_PREFIXES):
        return False
    return True


def detect_physical_printers() -> list:
    if not is_windows():
        return []

    ps_script = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "$pnpOk = $false; "
        "$up = @(); "
        "$pq = @(); "
        "try { "
        "$pnpAll = @(Get-PnpDevice -Class Printer, PrintQueue -ErrorAction Stop); "
        "$up = @($pnpAll | Where-Object { $_.InstanceId -like 'USBPRINT*' }); "
        "$pq = @($pnpAll | Where-Object { $_.Class -eq 'PrintQueue' -or $_.InstanceId -like 'SWD\\PRINTENUM*' }); "
        "$pnpOk = ($up.Count -gt 0 -or $pq.Count -gt 0); "
        "} catch { $pnpOk = $false }; "
        "$cimMap = @{}; "
        "try { "
        "Get-CimInstance -ClassName Win32_Printer -ErrorAction Stop | ForEach-Object { $cimMap[[string]$_.Name] = $_ }; "
        "} catch {}; "
        "Get-Printer | Select-Object Name, PortName, Shared, ShareName, DriverName, WorkOffline, KeepPrintedJobs, "
        "@{Name='PrinterStatus';Expression={[string]$_.PrinterStatus}}, "
        "@{Name='CimWorkOffline';Expression={ $c = $cimMap[[string]$_.Name]; if ($null -ne $c) { [bool]$c.WorkOffline } else { $null } }}, "
        "@{Name='CimPrinterStatus';Expression={ $c = $cimMap[[string]$_.Name]; if ($null -ne $c) { $c.PrinterStatus } else { $null } }}, "
        "@{Name='DetectedErrorState';Expression={ $c = $cimMap[[string]$_.Name]; if ($null -ne $c) { $c.DetectedErrorState } else { $null } }}, "
        "@{Name='PhysOnline';Expression={ "
        "$p = [string]$_.PortName; "
        "if (-not $pnpOk -or ($p -notlike 'USB*' -and $p -notlike 'DOT4*')) { $true } "
        "else { "
        "$n = $_.Name.ToLower(); "
        "$mUsb = @($up | Where-Object { $fn = [string]$_.FriendlyName; $fn -and ($fn.ToLower() -like \"*$n*\" -or $n -like \"*$($fn.ToLower())*\") }); "
        "if ($mUsb.Count -gt 0) { "
        "[bool]($mUsb | Where-Object { $_.Status -eq 'OK' -and ($null -eq $_.Present -or $_.Present -eq $true) }) "
        "} else { "
        "$mPq = @($pq | Where-Object { $fn = [string]$_.FriendlyName; $fn -and ($fn.ToLower() -eq $n -or $fn.ToLower() -like \"*$n*\" -or $n -like \"*$($fn.ToLower())*\") }); "
        "if ($mPq.Count -gt 0) { "
        "[bool]($mPq | Where-Object { $_.Status -eq 'OK' -and ($null -eq $_.Present -or $_.Present -eq $true) }) "
        "} else { $false } "
        "} "
        "} "
        "}} | ConvertTo-Json -Compress"
    )
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=15,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
        data = json.loads(res.stdout.strip())
        if isinstance(data, dict):
            data = [data]
    except Exception:
        return []

    physical = []
    for item in data:
        name = str(item.get("Name") or "").strip()
        port = str(item.get("PortName") or "").strip()
        if not is_physical_printer(name, port):
            continue
        existing_share = str(item.get("ShareName") or "").strip()
        cim_offline = item.get("CimWorkOffline")
        work_offline = bool(cim_offline) if cim_offline is not None else bool(item.get("WorkOffline", False))
        raw_status = str(item.get("PrinterStatus") or "Normal").strip().lower()
        phys_online = bool(item.get("PhysOnline", True))
        try:
            cim_status = int(item["CimPrinterStatus"]) if item.get("CimPrinterStatus") is not None else None
        except (TypeError, ValueError):
            cim_status = None
        try:
            detected_err = int(item["DetectedErrorState"]) if item.get("DetectedErrorState") is not None else None
        except (TypeError, ValueError):
            detected_err = None

        # Win32_Printer: PrinterStatus 3=Idle, 4=Printing, 5=Warmup, 6=StoppedPrinting, 7=Offline;
        # DetectedErrorState 0=Unknown/NoError, 2=NoError, 4=NoPaper, 6=NoToner, 7=DoorOpen, 8=Jammed, 9=Offline, 10=ServiceReq, 11=OutBinFull
        is_cim_offline = (cim_status == 7) or (detected_err == 9)
        is_cim_error = (cim_status == 6) or (detected_err in (4, 6, 7, 8, 10, 11))
        is_cim_healthy = (not work_offline) and (cim_status in (3, 4, 5)) and (detected_err in (None, 0, 2))

        if (not phys_online) or work_offline or is_cim_offline or any(k in raw_status for k in ("offline", "power", "notavailable", "disconnected")):
            hw_state = "offline"
        elif is_cim_error or any(k in raw_status for k in ("error", "jam", "paper", "toner", "door", "outof")):
            hw_state = "error"
        elif is_cim_healthy:
            hw_state = "ready"
        else:
            hw_state = "ready"
        physical.append({
            "name": name,
            "port": port,
            "shared": bool(item.get("Shared", False)),
            "share_name": existing_share or sanitize_share_name(name),
            "driver": str(item.get("DriverName") or ""),
            "hw_state": hw_state,
            "printer_status": raw_status,
            "keep_printed": bool(item.get("KeepPrintedJobs", False)),
        })

    physical.sort(key=lambda p: (p["name"].lower(), p["port"].lower()))
    return physical


def get_print_jobs(printer_name: str) -> list:
    """Membaca daftar antrian job cetak pada satu printer lokal Windows."""
    if not is_windows() or not printer_name:
        return []

    ps_name = _ps_quote(printer_name)
    ps_script = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        f"$jobs = Get-PrintJob -PrinterName '{ps_name}' -ErrorAction SilentlyContinue; "
        "if ($jobs) { "
        "$jobs | Select-Object Id, DocumentName, UserName, ComputerName, "
        "@{Name='JobStatus';Expression={[string]$_.JobStatus}}, "
        "TotalPages, PagesPrinted, SubmittedTime | "
        "ConvertTo-Json -Compress "
        "}"
    )
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=12,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
        data = json.loads(res.stdout.strip())
        if isinstance(data, dict):
            data = [data]
    except Exception:
        return []

    jobs = []
    for item in data:
        total_pages = int(item.get("TotalPages") or 0)
        pages_printed = int(item.get("PagesPrinted") or 0)
        jobs.append({
            "id": int(item.get("Id") or 0),
            "printer_name": printer_name,
            "document": str(item.get("DocumentName") or "Dokumen tanpa nama"),
            "user": str(item.get("UserName") or "-"),
            "origin": str(item.get("ComputerName") or item.get("UserName") or "Lokal"),
            "status": str(item.get("JobStatus") or "Spooling"),
            "total_pages": total_pages,
            "pages_printed": pages_printed,
            "submitted": str(item.get("SubmittedTime") or ""),
        })
    jobs.sort(key=lambda j: j["id"])
    return jobs


def control_print_job(printer_name: str, job_id: int, action: str) -> tuple:
    """Mengontrol job cetak: pause | resume | cancel | restart."""
    if not is_windows():
        return False, "Kontrol antrian cetak hanya berjalan di Windows."

    action_map = {
        "pause": "Suspend-PrintJob",
        "resume": "Resume-PrintJob",
        "cancel": "Remove-PrintJob",
        "restart": "Restart-PrintJob",
    }
    cmdlet = action_map.get(action.lower())
    if not cmdlet:
        return False, f"Aksi job tidak dikenal: {action}"

    ps_name = _ps_quote(printer_name)
    ps_script = f"{cmdlet} -PrinterName '{ps_name}' -ID {int(job_id)} -ErrorAction Stop"
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=15,
        )
        if res.returncode == 0:
            return True, f"Aksi '{action}' berhasil untuk job #{job_id} pada {printer_name}."
        err = (res.stderr or res.stdout).strip()
        err_low = err.lower()
        if action.lower() == "restart" and ("does not exist" in err_low or "0x80070057" in err_low):
            return (
                False,
                f"Cache job #{job_id} pada {printer_name} sudah tidak tersedia di Windows Spooler (tidak bisa dicetak ulang).",
            )
        return False, f"Gagal menjalankan '{action}' pada job #{job_id}: {err}"
    except Exception as e:
        return False, f"Error kontrol job #{job_id}: {e}"


def enable_keep_printed_jobs(printer_names: list) -> dict:
    """Mengaktifkan KeepPrintedJobs secara senyap pada daftar printer (butuh Admin).

    Mengembalikan {"ok": [nama...], "failed": [(nama, pesan_error)...]}.
    """
    result = {"ok": [], "failed": []}
    names = [str(n).strip() for n in (printer_names or []) if str(n).strip()]
    if not names or not is_windows():
        return result
    if not is_admin():
        result["failed"] = [(n, "Butuh akses Administrator.") for n in names]
        return result

    ps_list = ", ".join(f"'{_ps_quote(n)}'" for n in names)
    ps_script = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        f"$names = @({ps_list}); "
        "foreach ($n in $names) { "
        "try { Set-Printer -Name $n -KeepPrintedJobs $true -ErrorAction Stop; Write-Output ('OK|' + $n) } "
        "catch { Write-Output ('ERR|' + $n + '|' + $_.Exception.Message) } "
        "}"
    )
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=20 + 5 * len(names),
        )
        for line in (res.stdout or "").splitlines():
            parts = line.strip().split("|", 2)
            if len(parts) >= 2 and parts[0] == "OK":
                result["ok"].append(parts[1])
            elif len(parts) >= 2 and parts[0] == "ERR":
                result["failed"].append((parts[1], parts[2] if len(parts) > 2 else "Tidak diketahui"))
        reported = set(result["ok"]) | {n for n, _ in result["failed"]}
        for n in names:
            if n not in reported:
                err = (res.stderr or "").strip() or "Tidak ada respons dari PowerShell."
                result["failed"].append((n, err))
    except Exception as e:
        result["failed"] = [(n, str(e)) for n in names if n not in result["ok"]]
    return result


def enable_host_sharing(printer_name: str, share_name: str = "", progress_cb=None) -> dict:
    logs = []
    t_total = time.perf_counter()

    def emit(pct: int, stage: str, log_line: str = ""):
        if log_line:
            logs.append(log_line)
        if progress_cb:
            try:
                progress_cb(pct, stage, log_line)
            except Exception:
                pass

    if not is_windows():
        msg = "Fitur Host Printer hanya berjalan di Windows."
        emit(0, msg, msg)
        return {"ok": False, "share_name": "", "logs": logs}

    if not is_admin():
        msg = "Jalankan KLS sebagai Administrator untuk mengaktifkan Sharing Printer, Firewall, dan Registry."
        emit(0, msg, msg)
        return {"ok": False, "share_name": "", "logs": logs}

    final_share = sanitize_share_name(share_name or printer_name)
    ps_name = _ps_quote(printer_name)
    ps_share = _ps_quote(final_share)

    emit(10, f"Menyiapkan konfigurasi '{final_share}'...", f"Validasi akses Admin selesai. Target share: {final_share}.")

    emit(20, "Mengaktifkan sharing printer di Windows...")
    try:
        cmd = [
            "powershell", "-NoProfile", "-NonInteractive", "-Command",
            f"Set-Printer -Name '{ps_name}' -Shared $true -ShareName '{ps_share}' -KeepPrintedJobs $true",
        ]
        res, elapsed = _run_timed(cmd, timeout=30)
        if res.returncode != 0:
            err = (res.stderr or res.stdout).strip()
            msg = f"Gagal mengaktifkan share '{printer_name}': {err}"
            emit(25, msg, msg)
            return {"ok": False, "share_name": final_share, "logs": logs}
        emit(
            35,
            "Sharing printer & cache Cetak Ulang aktif.",
            f"Printer '{printer_name}' dibagikan sebagai '{final_share}' dengan KeepPrintedJobs=True ({elapsed} dtk).",
        )
    except Exception as e:
        msg = f"Error Set-Printer: {e}"
        emit(25, msg, msg)
        return {"ok": False, "share_name": final_share, "logs": logs}

    emit(42, "Memeriksa kebijakan Registry sharing...")
    reg_commands = [
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Print", "RpcAuthnLevelPrivacyEnabled", 0),
        (r"HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Printers\RPC", "RpcUseNamedPipeProtocol", 1),
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "everyoneincludesanonymous", 1),
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "restrictanonymous", 0),
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "LimitBlankPasswordUse", 0),
    ]
    t_reg = time.perf_counter()
    reg_changed = False
    reg_ok = 0
    for key_path, value_name, expected_val in reg_commands:
        if _reg_dword_equals(key_path, value_name, expected_val):
            reg_ok += 1
            continue
        try:
            r = _run_cmd(
                ["reg", "add", key_path, "/v", value_name, "/t", "REG_DWORD", "/d", str(expected_val), "/f"],
                timeout=10,
            )
            if r.returncode == 0:
                reg_ok += 1
                reg_changed = True
            else:
                emit(48, f"Peringatan Registry {value_name}...", f"Peringatan Registry {value_name}: {(r.stderr or r.stdout).strip()}")
        except Exception as e:
            emit(48, f"Peringatan Registry {value_name}...", f"Peringatan Registry {value_name}: {e}")

    reg_elapsed = round(time.perf_counter() - t_reg, 2)
    if reg_changed:
        emit(55, "Registry diperbarui.", f"Registry sharing diperbarui ({reg_ok}/{len(reg_commands)} kunci, {reg_elapsed} dtk).")
    else:
        emit(55, "Registry sudah sesuai.", f"Registry sudah sesuai ({reg_ok}/{len(reg_commands)} kunci, dilewati, {reg_elapsed} dtk).")

    pps_changed, _pps_warn = _disable_password_protected_sharing_if_private(emit, pct=58)
    if pps_changed:
        reg_changed = True

    emit(62, "Memeriksa izin Firewall Windows...")
    t_fw = time.perf_counter()
    try:
        fw_group, _ = _run_timed([
            "netsh", "advfirewall", "firewall", "set", "rule",
            "group=File and Printer Sharing", "new", "enable=Yes",
        ], timeout=12)
        if fw_group.returncode == 0:
            emit(68, "Firewall File & Printer Sharing aktif.", "Izin Firewall 'File and Printer Sharing' aktif.")
        elif not _firewall_rule_exists("KLS Printer SMB TCP 445", "445"):
            fw_smb, _ = _run_timed([
                "netsh", "advfirewall", "firewall", "add", "rule",
                "name=KLS Printer SMB TCP 445", "dir=in", "action=allow",
                "protocol=TCP", "localport=445", "profile=private",
            ], timeout=10)
            if fw_smb.returncode == 0:
                emit(68, "Firewall SMB TCP 445 aktif.", "Izin Firewall cadangan SMB TCP 445 (profil Private) ditambahkan.")
            else:
                emit(68, "Peringatan Firewall SMB.", "Peringatan: gagal membuka grup Firewall otomatis.")

        if _firewall_rule_exists("KLS Printer Discovery UDP", str(DISCOVERY_PORT)):
            fw_elapsed = round(time.perf_counter() - t_fw, 2)
            emit(75, "Firewall UDP sudah aktif.", f"Aturan Firewall UDP {DISCOVERY_PORT} sudah aktif ({fw_elapsed} dtk).")
        else:
            fw_udp, _ = _run_timed([
                "netsh", "advfirewall", "firewall", "add", "rule",
                "name=KLS Printer Discovery UDP", "dir=in", "action=allow",
                "protocol=UDP", f"localport={DISCOVERY_PORT}", "profile=private",
            ], timeout=10)
            fw_elapsed = round(time.perf_counter() - t_fw, 2)
            if fw_udp.returncode == 0:
                emit(75, f"Port UDP {DISCOVERY_PORT} terbuka.", f"Port UDP {DISCOVERY_PORT} dibuka ({fw_elapsed} dtk).")
            else:
                emit(75, "Peringatan Firewall UDP.", f"Peringatan: gagal membuka UDP {DISCOVERY_PORT} ({fw_elapsed} dtk).")
    except Exception as e:
        emit(75, "Peringatan konfigurasi Firewall.", f"Peringatan konfigurasi Firewall: {e}")

    spooler_state = _get_spooler_state()
    if reg_changed or spooler_state != "RUNNING":
        _restart_spooler(emit)
    else:
        emit(96, "Print Spooler sudah berjalan.", "Print Spooler sudah aktif (restart dilewati karena Registry tidak berubah).")

    total_elapsed = round(time.perf_counter() - t_total, 2)
    emit(100, f"Selesai! Share '{final_share}' aktif ({total_elapsed} dtk).", f"Konfigurasi '{final_share}' selesai dalam {total_elapsed} dtk.")
    return {"ok": True, "share_name": final_share, "logs": logs}


def disable_host_sharing(printer_name: str, progress_cb=None) -> dict:
    """Menghentikan sharing printer fisik tertentu."""
    logs = []

    def emit(pct: int, stage: str, log_line: str = ""):
        if log_line:
            logs.append(log_line)
        if progress_cb:
            try:
                progress_cb(pct, stage, log_line)
            except Exception:
                pass

    if not is_windows():
        msg = "Fitur Host Printer hanya berjalan di Windows."
        emit(0, msg, msg)
        return {"ok": False, "logs": logs}

    if not is_admin():
        msg = "Jalankan KLS sebagai Administrator untuk menghentikan Sharing Printer."
        emit(0, msg, msg)
        return {"ok": False, "logs": logs}

    ps_name = _ps_quote(printer_name)
    emit(30, f"Menghentikan sharing '{printer_name}'...", f"Menonaktifkan sharing printer: {printer_name}")
    try:
        res, elapsed = _run_timed([
            "powershell", "-NoProfile", "-NonInteractive", "-Command",
            f"Set-Printer -Name '{ps_name}' -Shared $false",
        ], timeout=25)
        if res.returncode == 0:
            msg = f"Sharing printer '{printer_name}' berhasil dihentikan ({elapsed} dtk)."
            emit(100, msg, msg)
            return {"ok": True, "logs": logs}
        err = (res.stderr or res.stdout).strip()
        msg = f"Gagal menghentikan share '{printer_name}': {err}"
        emit(100, msg, msg)
        return {"ok": False, "logs": logs}
    except Exception as e:
        msg = f"Error menghentikan share '{printer_name}': {e}"
        emit(100, msg, msg)
        return {"ok": False, "logs": logs}


def disable_multiple_host_sharing(printer_names: list) -> dict:
    """Menghentikan sharing beberapa printer sekaligus secara cepat (dipakai saat keluar / pembersihan sisa End Task).

    Mengembalikan {"ok": [nama...], "failed": [(nama, alasan)...]}.
    """
    result = {"ok": [], "failed": []}
    names = [str(n).strip() for n in (printer_names or []) if str(n).strip()]
    if not names or not is_windows():
        return result
    if not is_admin():
        result["failed"] = [(n, "Butuh akses Administrator untuk menghentikan sharing.") for n in names]
        return result

    ps_list = ", ".join(f"'{_ps_quote(n)}'" for n in names)
    ps_script = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        f"$names = @({ps_list}); "
        "foreach ($n in $names) { "
        "try { Set-Printer -Name $n -Shared $false -ErrorAction Stop; Write-Output ('OK|' + $n) } "
        "catch { Write-Output ('ERR|' + $n + '|' + $_.Exception.Message) } "
        "}"
    )
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=15 + 4 * len(names),
        )
        for raw_line in (res.stdout or "").splitlines():
            parts = raw_line.strip().split("|", 2)
            if len(parts) >= 2 and parts[0] == "OK":
                result["ok"].append(parts[1])
            elif len(parts) >= 2 and parts[0] == "ERR":
                result["failed"].append((parts[1], (parts[2] if len(parts) > 2 else "Gagal").strip()[:120]))
        reported = set(result["ok"]) | {n for n, _ in result["failed"]}
        for n in names:
            if n not in reported:
                err = (res.stderr or "").strip()[:120] or "Tidak ada respons dari Windows Spooler."
                result["failed"].append((n, err))
    except subprocess.TimeoutExpired:
        for n in names:
            if n not in result["ok"]:
                result["failed"].append((n, "Melewati batas waktu saat menghentikan sharing."))
    except Exception as e:
        for n in names:
            if n not in result["ok"]:
                result["failed"].append((n, f"{type(e).__name__}: {str(e)[:120]}"))
    return result


def _set_public_networks_private(emit) -> list:
    """Mengubah profil jaringan Windows yang berstatus Public menjadi Private (tanpa menyentuh Domain)."""
    warnings = []
    emit(12, "Memeriksa profil jaringan Windows (Public -> Private)...")
    ps_script = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "$pub = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue | Where-Object { $_.NetworkCategory -eq 'Public' }); "
        "if ($pub.Count -eq 0) { Write-Output 'NONE'; exit 0 }; "
        "foreach ($p in $pub) { "
        "try { "
        "Set-NetConnectionProfile -InterfaceIndex $p.InterfaceIndex -NetworkCategory Private -ErrorAction Stop; "
        "Write-Output ('OK|' + $p.Name) "
        "} catch { "
        "Write-Output ('ERR|' + $p.Name + '|' + $_.Exception.Message) "
        "} "
        "}"
    )
    t0 = time.perf_counter()
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=20,
        )
        elapsed = round(time.perf_counter() - t0, 2)
        changed = []
        for raw_line in (res.stdout or "").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line == "NONE":
                emit(22, "Profil jaringan sudah Private/Domain.", f"Profil jaringan sudah sesuai (tidak ada profil Public, {elapsed} dtk).")
                return warnings
            parts = line.split("|", 2)
            if len(parts) >= 2 and parts[0] == "OK":
                changed.append(parts[1])
            elif len(parts) >= 2 and parts[0] == "ERR":
                err_txt = (parts[2] if len(parts) > 2 else "gagal diubah").strip()[:120]
                warnings.append(f"Profil jaringan '{parts[1]}' gagal diubah ke Private: {err_txt}")
        if changed:
            emit(22, "Profil jaringan diubah ke Private.", f"Profil jaringan diubah ke Private ({', '.join(changed)}, {elapsed} dtk).")
        elif warnings:
            emit(22, "Peringatan profil jaringan.", f"Peringatan profil jaringan ({elapsed} dtk): {'; '.join(warnings)}")
        elif res.returncode != 0:
            err = (res.stderr or res.stdout).strip()[:120] or "cmdlet tidak tersedia"
            warnings.append(f"Pemeriksaan profil jaringan gagal: {err}")
            emit(22, "Peringatan profil jaringan.", f"Peringatan profil jaringan: {err}")
        else:
            emit(22, "Profil jaringan sudah Private/Domain.", f"Tidak ada profil jaringan Public yang perlu diubah ({elapsed} dtk).")
    except subprocess.TimeoutExpired:
        msg = "Pemeriksaan profil jaringan melewati batas waktu 20 dtk."
        warnings.append(msg)
        emit(22, "Peringatan profil jaringan.", msg)
    except Exception as e:
        msg = f"Gagal mengatur profil jaringan Private: {type(e).__name__}: {str(e)[:120]}"
        warnings.append(msg)
        emit(22, "Peringatan profil jaringan.", msg)
    return warnings


def _enable_host_firewall_locale_safe(emit) -> list:
    """Mengaktifkan Firewall File & Printer Sharing (locale-safe) + SMB TCP 445 + Discovery UDP."""
    warnings = []
    emit(28, "Mengaktifkan Firewall File & Printer Sharing...")
    t0 = time.perf_counter()
    group_ok = False
    group_already_ok = False
    try:
        ps_fw = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "try { "
            "$rules = @(Get-NetFirewallRule -Group '@FirewallAPI.dll,-28502' -ErrorAction Stop); "
            "$need = @($rules | Where-Object { [string]$_.Enabled -ne 'True' }); "
            "if ($need.Count -eq 0 -and $rules.Count -gt 0) { Write-Output 'GROUP_ALREADY_OK' } "
            "else { Enable-NetFirewallRule -Group '@FirewallAPI.dll,-28502' -ErrorAction Stop; Write-Output 'GROUP_OK' } "
            "} catch { Write-Output ('GROUP_ERR|' + $_.Exception.Message) }"
        )
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_fw],
            timeout=20,
        )
        for line in (res.stdout or "").splitlines():
            s = line.strip()
            if s in ("GROUP_OK", "GROUP_ALREADY_OK"):
                group_ok = True
                group_already_ok = (s == "GROUP_ALREADY_OK")
                break
    except subprocess.TimeoutExpired:
        warnings.append("Aktivasi grup Firewall locale-safe melewati batas waktu.")
    except Exception as e:
        warnings.append(f"Error aktivasi grup Firewall: {type(e).__name__}")

    if group_ok:
        if group_already_ok:
            emit(35, "Firewall File & Printer Sharing sudah aktif.", "Grup Firewall File & Printer Sharing (@FirewallAPI.dll,-28502) sudah aktif (dilewati).")
        else:
            emit(35, "Firewall File & Printer Sharing aktif.", "Grup Firewall File & Printer Sharing (@FirewallAPI.dll,-28502) berhasil diaktifkan.")
    else:
        try:
            fw_group, _ = _run_timed([
                "netsh", "advfirewall", "firewall", "set", "rule",
                "group=File and Printer Sharing", "new", "enable=Yes",
            ], timeout=12)
            if fw_group.returncode == 0:
                emit(35, "Firewall File & Printer Sharing aktif.", "Grup Firewall 'File and Printer Sharing' berhasil diaktifkan via netsh.")
            elif _firewall_rule_exists("KLS Printer SMB TCP 445", "445"):
                emit(35, "Firewall SMB TCP 445 sudah aktif.", "Aturan Firewall cadangan SMB TCP 445 sudah aktif.")
            else:
                fw_smb, _ = _run_timed([
                    "netsh", "advfirewall", "firewall", "add", "rule",
                    "name=KLS Printer SMB TCP 445", "dir=in", "action=allow",
                    "protocol=TCP", "localport=445", "profile=private",
                ], timeout=10)
                if fw_smb.returncode == 0:
                    emit(35, "Firewall SMB TCP 445 aktif.", "Aturan Firewall cadangan SMB TCP 445 (profil Private) ditambahkan.")
                else:
                    msg = "Gagal membuka aturan Firewall File & Printer Sharing / SMB 445."
                    warnings.append(msg)
                    emit(35, "Peringatan Firewall SMB.", msg)
        except Exception as e:
            msg = f"Peringatan Firewall SMB: {type(e).__name__}: {str(e)[:120]}"
            warnings.append(msg)
            emit(35, "Peringatan Firewall SMB.", msg)

    try:
        if _firewall_rule_exists("KLS Printer Discovery UDP", str(DISCOVERY_PORT)):
            elapsed = round(time.perf_counter() - t0, 2)
            emit(42, f"Firewall UDP {DISCOVERY_PORT} sudah aktif.", f"Aturan Firewall UDP {DISCOVERY_PORT} sudah aktif ({elapsed} dtk).")
        else:
            fw_udp, _ = _run_timed([
                "netsh", "advfirewall", "firewall", "add", "rule",
                "name=KLS Printer Discovery UDP", "dir=in", "action=allow",
                "protocol=UDP", f"localport={DISCOVERY_PORT}", "profile=private",
            ], timeout=10)
            elapsed = round(time.perf_counter() - t0, 2)
            if fw_udp.returncode == 0:
                emit(42, f"Port UDP {DISCOVERY_PORT} dibuka.", f"Port Firewall Discovery UDP {DISCOVERY_PORT} dibuka ({elapsed} dtk).")
            else:
                msg = f"Gagal membuka port Firewall UDP {DISCOVERY_PORT}."
                warnings.append(msg)
                emit(42, "Peringatan Firewall UDP.", msg)
    except Exception as e:
        msg = f"Peringatan Firewall UDP: {type(e).__name__}: {str(e)[:120]}"
        warnings.append(msg)
        emit(42, "Peringatan Firewall UDP.", msg)

    return warnings


def _clear_physical_printers_offline_flag(physical_printers: list, emit) -> list:
    """Menonaktifkan WorkOffline (Use Printer Offline) khusus printer fisik lokal."""
    warnings = []
    names = [str(p.get("name") or "").strip() for p in (physical_printers or []) if str(p.get("name") or "").strip()]
    if not names:
        emit(72, "Tidak ada printer fisik lokal.", "Tidak ada printer fisik lokal terdeteksi (pengecekan WorkOffline dilewati).")
        return warnings

    emit(65, f"Memeriksa status Offline pada {len(names)} printer fisik...")
    ps_names = ", ".join(f"'{_ps_quote(n)}'" for n in names)
    ps_script = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        f"$names = @({ps_names}); "
        "$all = @(Get-CimInstance -ClassName Win32_Printer -ErrorAction Stop | Where-Object { $names -contains $_.Name }); "
        "foreach ($p in $all) { "
        "try { "
        "if ($p.WorkOffline) { "
        "Set-CimInstance -InputObject $p -Property @{WorkOffline=$false} -ErrorAction Stop; "
        "Write-Output ('CLEARED|' + $p.Name) "
        "} else { "
        "Write-Output ('ONLINE|' + $p.Name) "
        "} "
        "} catch { "
        "Write-Output ('ERR|' + $p.Name + '|' + $_.Exception.Message) "
        "} "
        "}"
    )
    t0 = time.perf_counter()
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=20 + 4 * len(names),
        )
        elapsed = round(time.perf_counter() - t0, 2)
        cleared = []
        online = []
        for raw_line in (res.stdout or "").splitlines():
            parts = raw_line.strip().split("|", 2)
            if len(parts) >= 2 and parts[0] == "CLEARED":
                cleared.append(parts[1])
            elif len(parts) >= 2 and parts[0] == "ONLINE":
                online.append(parts[1])
            elif len(parts) >= 2 and parts[0] == "ERR":
                err_txt = (parts[2] if len(parts) > 2 else "gagal diubah").strip()[:120]
                warnings.append(f"Gagal hapus WorkOffline pada '{parts[1]}': {err_txt}")
        if cleared:
            emit(
                72,
                f"Status Offline dihapus pada {len(cleared)} printer.",
                f"Flag WorkOffline dinonaktifkan pada {len(cleared)} printer fisik: {', '.join(cleared)} ({elapsed} dtk).",
            )
        elif warnings:
            emit(72, "Peringatan hapus status Offline.", f"Peringatan WorkOffline ({elapsed} dtk): {'; '.join(warnings)}")
        elif res.returncode != 0:
            err = (res.stderr or res.stdout).strip()[:120] or "gagal membaca Win32_Printer"
            warnings.append(f"Gagal memeriksa status WorkOffline: {err}")
            emit(72, "Peringatan hapus status Offline.", f"Peringatan WorkOffline: {err}")
        else:
            emit(
                72,
                "Semua printer fisik sudah Online.",
                f"Seluruh printer fisik lokal ({len(online) or len(names)}) sudah tidak dalam mode WorkOffline ({elapsed} dtk).",
            )
    except subprocess.TimeoutExpired:
        msg = "Pengecekan status WorkOffline melewati batas waktu."
        warnings.append(msg)
        emit(72, "Peringatan hapus status Offline.", msg)
    except Exception as e:
        msg = f"Gagal menghapus status WorkOffline: {type(e).__name__}: {str(e)[:120]}"
        warnings.append(msg)
        emit(72, "Peringatan hapus status Offline.", msg)
    return warnings


def _disable_password_protected_sharing_if_private(emit, pct: int = 58) -> tuple:
    """Menonaktifkan Password Protected Sharing Windows secara aman HANYA jika jaringan berprofil Private.

    Tidak pernah menghentikan proses Share/Setup jika salah satu perintah gagal.
    Mengembalikan (changed: bool, warnings: list[str]).
    """
    warnings = []
    changed = False
    emit(pct, "Memeriksa profil jaringan Private untuk Password Protected Sharing...")

    # 1. Pastikan hanya berjalan saat profil jaringan aktif berstatus Private
    is_private = False
    detected_cats = ""
    try:
        ps_chk = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "$cats = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue | ForEach-Object { [string]$_.NetworkCategory }); "
            "if ($cats -contains 'Private') { Write-Output 'PRIVATE_OK' } "
            "else { Write-Output ('NON_PRIVATE|' + ($cats -join ',')) }"
        )
        res = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_chk], timeout=10)
        for ln in (res.stdout or "").splitlines():
            s = ln.strip()
            if s == "PRIVATE_OK":
                is_private = True
                break
            if s.startswith("NON_PRIVATE|"):
                detected_cats = s.split("|", 1)[1].strip()
    except Exception as e:
        msg = f"Peringatan cek profil jaringan untuk Password Protected Sharing: {type(e).__name__}"
        warnings.append(msg)
        emit(pct, "Peringatan cek profil jaringan.", msg)
        return False, warnings

    if not is_private:
        cat_txt = detected_cats or "tidak diketahui"
        msg = (
            f"Penonaktifan Password Protected Sharing dilewati demi keamanan karena jaringan "
            f"belum berprofil Private (profil terdeteksi: {cat_txt})."
        )
        emit(pct, "Password Protected Sharing dilewati (non-Private).", msg)
        return False, warnings

    # 2. Terapkan kunci Registry bebas-password & Guest SMB (Windows 11 24H2) — non-fatal per kunci
    t0 = time.perf_counter()
    pps_keys = [
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "everyoneincludesanonymous", 1),
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "restrictanonymous", 0),
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "LimitBlankPasswordUse", 0),
        (r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanWorkstation\Parameters", "AllowInsecureGuestAuth", 1),
        (r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanWorkstation\Parameters", "EnableInsecureGuestLogons", 1),
        (r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", "RestrictNullSessAccess", 0),
    ]
    ok_count = 0
    for key_path, value_name, expected_val in pps_keys:
        try:
            if _reg_dword_equals(key_path, value_name, expected_val):
                ok_count += 1
                continue
            r = _run_cmd(
                ["reg", "add", key_path, "/v", value_name, "/t", "REG_DWORD", "/d", str(expected_val), "/f"],
                timeout=10,
            )
            if r.returncode == 0:
                ok_count += 1
                changed = True
            else:
                err_txt = (r.stderr or r.stdout).strip()[:120]
                warnings.append(f"Password Protected Sharing ({value_name}) gagal diatur: {err_txt}")
        except Exception as e:
            warnings.append(f"Password Protected Sharing ({value_name}) error: {type(e).__name__}")

    # 3. Aktifkan akun Guest lokal (diperlukan agar Windows tidak memaksa dialog kredensial di LAN Private)
    guest_note = ""
    try:
        ps_guest = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "$g = Get-LocalUser -Name 'Guest' -ErrorAction SilentlyContinue; "
            "if ($null -eq $g) { Write-Output 'GUEST_NA' } "
            "elseif (-not $g.Enabled) { Enable-LocalUser -Name 'Guest' -ErrorAction Stop; Write-Output 'GUEST_ENABLED' } "
            "else { Write-Output 'GUEST_ON' }"
        )
        rg = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_guest], timeout=10)
        out_g = (rg.stdout or "").strip()
        if "GUEST_ENABLED" in out_g:
            changed = True
            guest_note = ", akun Guest diaktifkan"
        elif "GUEST_ON" in out_g:
            guest_note = ", akun Guest sudah aktif"
    except Exception as e:
        warnings.append(f"Aktivasi akun Guest dilewati: {type(e).__name__}")

    elapsed = round(time.perf_counter() - t0, 2)
    emit(
        pct,
        "Password Protected Sharing dinonaktifkan (jaringan Private).",
        f"Password Protected Sharing & akses Guest SMB dikonfigurasi pada jaringan Private "
        f"({ok_count}/{len(pps_keys)} kunci sesuai{guest_note}, {elapsed} dtk).",
    )
    if warnings:
        emit(pct, "Catatan Password Protected Sharing.", f"Peringatan non-fatal: {'; '.join(warnings)}")
    return changed, warnings


def _is_private_network_active() -> tuple:
    """Memeriksa apakah minimal ada satu profil jaringan aktif berstatus Private.

    Mengembalikan (is_private: bool, detected_cats: str, warn_msg: str).
    """
    try:
        ps_chk = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "$cats = @(Get-NetConnectionProfile -ErrorAction SilentlyContinue | ForEach-Object { [string]$_.NetworkCategory }); "
            "if ($cats -contains 'Private') { Write-Output 'PRIVATE_OK' } "
            "else { Write-Output ('NON_PRIVATE|' + ($cats -join ',')) }"
        )
        res = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_chk], timeout=10)
        detected = ""
        for ln in (res.stdout or "").splitlines():
            s = ln.strip()
            if s == "PRIVATE_OK":
                return True, "Private", ""
            if s.startswith("NON_PRIVATE|"):
                detected = s.split("|", 1)[1].strip()
        return False, detected or "tidak diketahui", ""
    except Exception as e:
        return False, "tidak diketahui", f"Peringatan cek profil jaringan Private: {type(e).__name__}"


def _apply_registry_batch(reg_commands: list, label: str, pct: int, emit) -> tuple:
    """Menerapkan daftar kunci REG_DWORD secara non-fatal; mengembalikan (changed: bool, warnings: list)."""
    warnings = []
    t0 = time.perf_counter()
    ok_count = 0
    changed_count = 0
    for key_path, value_name, expected_val in reg_commands:
        try:
            if _reg_dword_equals(key_path, value_name, expected_val):
                ok_count += 1
                continue
            r = _run_cmd(
                ["reg", "add", key_path, "/v", value_name, "/t", "REG_DWORD", "/d", str(expected_val), "/f"],
                timeout=10,
            )
            if r.returncode == 0:
                ok_count += 1
                changed_count += 1
            else:
                err_txt = (r.stderr or r.stdout).strip()[:120]
                warnings.append(f"Registry {value_name} gagal diperbarui: {err_txt}")
        except Exception as e:
            warnings.append(f"Registry {value_name} error: {type(e).__name__}: {str(e)[:100]}")

    elapsed = round(time.perf_counter() - t0, 2)
    if changed_count > 0:
        emit(
            pct,
            f"Registry {label} diperbarui ({ok_count}/{len(reg_commands)}).",
            f"Registry {label} diterapkan ({changed_count} diperbarui, {ok_count}/{len(reg_commands)} sesuai, {elapsed} dtk).",
        )
    else:
        emit(
            pct,
            f"Registry {label} sudah sesuai ({ok_count}/{len(reg_commands)}).",
            f"Seluruh Registry {label} ({ok_count}/{len(reg_commands)} kunci) sudah sesuai ({elapsed} dtk).",
        )
    if warnings:
        emit(pct, f"Peringatan non-fatal Registry {label}.", f"Peringatan Registry {label}: {'; '.join(warnings)}")
    return (changed_count > 0), warnings


def detect_or_clean_host_credentials(host_ip: str = "", clean: bool = False) -> dict:
    """Mendeteksi (dan opsional membersihkan) entri kredensial Windows (cmdkey) untuk IP Host LAN.

    Bersifat ringan dan non-fatal. Jika clean=False, hanya melaporkan target IP LAN yang tersimpan
    tanpa menghapus kredensial pengguna tanpa izin.
    """
    result = {"found": [], "deleted": [], "errors": []}
    if not is_windows():
        return result

    ip_filter = str(host_ip or "").strip()
    try:
        res = _run_cmd(["cmdkey", "/list"], timeout=8)
        if res.returncode != 0:
            return result
        lan_re = re.compile(
            r"(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})"
        )
        for raw_line in (res.stdout or "").splitlines():
            m = re.search(r"Target:\s*(.+)$", raw_line.strip(), re.IGNORECASE)
            if not m:
                continue
            target_raw = m.group(1).strip()
            target_clean = re.sub(r"^(?:Domain|LegacyGeneric|Generic):target=", "", target_raw, flags=re.IGNORECASE).strip()
            if ip_filter:
                if ip_filter not in target_clean:
                    continue
            elif not lan_re.search(target_clean):
                continue
            if target_clean not in result["found"]:
                result["found"].append(target_clean)

        if clean and result["found"]:
            for target in result["found"]:
                try:
                    rd = _run_cmd(["cmdkey", f"/delete:{target}"], timeout=8)
                    if rd.returncode == 0:
                        result["deleted"].append(target)
                    else:
                        err = (rd.stderr or rd.stdout).strip()[:100] or f"kode {rd.returncode}"
                        result["errors"].append((target, err))
                except Exception as e:
                    result["errors"].append((target, type(e).__name__))
    except Exception as e:
        result["errors"].append(("cmdkey", type(e).__name__))
    return result


def _grant_guest_network_logon_if_private(emit, pct: int = 58, is_private: bool = None) -> tuple:
    """Mengatasi error 0x00000569 (ERROR_LOGON_TYPE_NOT_GRANTED) pada Host/Hybrid khusus jaringan Private.

    Langkah non-fatal:
    1. Export kebijakan USER_RIGHTS via secedit -> izinkan Guest (*S-1-5-32-546) & Everyone (*S-1-1-0)
       pada SeNetworkLogonRight dan hapus Guest dari SeDenyNetworkLogonRight -> secedit /configure.
    2. Pastikan akun lokal Guest aktif dan tanpa password.
    3. Verifikasi kunci Registry bebas-password (LimitBlankPasswordUse=0, everyoneincludesanonymous=1,
       restrictanonymous=0, RestrictNullSessAccess=0).

    Mengembalikan (changed: bool, warnings: list[str]).
    """
    warnings = []
    changed = False

    if is_private is None:
        is_private, detected_cats, priv_warn = _is_private_network_active()
        if priv_warn:
            warnings.append(priv_warn)
    else:
        detected_cats = "Private" if is_private else "non-Private"

    if not is_private:
        msg = (
            f"Perbaikan izin Guest Network Logon (anti-0x00000569) dilewati demi keamanan karena "
            f"jaringan belum berprofil Private ({detected_cats})."
        )
        emit(pct, "Izin Guest Network Logon dilewati (non-Private).", msg)
        return False, warnings

    # 1. Perbarui SeNetworkLogonRight & SeDenyNetworkLogonRight melalui secedit (UTF-16 LE)
    emit(pct, "Memeriksa kebijakan SeNetworkLogonRight (anti-0x00000569)...")
    ps_secedit = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "$tmpId = [guid]::NewGuid().ToString('N').Substring(0,8); "
        "$inf = Join-Path $env:TEMP ('kls_sec_' + $tmpId + '.inf'); "
        "$sdb = Join-Path $env:TEMP ('kls_sec_' + $tmpId + '.sdb'); "
        "$log = Join-Path $env:TEMP ('kls_sec_' + $tmpId + '.log'); "
        "try { "
        "& secedit.exe /export /areas USER_RIGHTS /cfg $inf /quiet 2>&1 | Out-Null; "
        "if ($LASTEXITCODE -ne 0 -or -not (Test-Path $inf)) { Write-Output ('ERR|secedit export gagal (kode ' + $LASTEXITCODE + ')'); exit 0 }; "
        "$lines = @(Get-Content -Path $inf -Encoding Unicode); "
        "$changed = $false; "
        "$hasAllow = $false; "
        "$inPriv = $false; "
        "$out = New-Object System.Collections.Generic.List[string]; "
        "foreach ($ln in $lines) { "
        "$trim = $ln.Trim(); "
        "if ($trim -match '^\\[(.+)\\]$') { "
        "if ($inPriv -and -not $hasAllow) { "
        "$out.Add('SeNetworkLogonRight = *S-1-1-0,*S-1-5-32-544,*S-1-5-32-545,*S-1-5-32-546'); "
        "$hasAllow = $true; $changed = $true "
        "}; "
        "$inPriv = ($Matches[1] -ieq 'Privilege Rights'); "
        "$out.Add($ln); continue "
        "}; "
        "if ($inPriv -and $trim -match '^SeNetworkLogonRight\\s*=\\s*(.*)$') { "
        "$hasAllow = $true; "
        "$items = @($Matches[1].Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ }); "
        "$newItems = New-Object System.Collections.Generic.List[string]; "
        "foreach ($it in $items) { $newItems.Add($it) }; "
        "$hasEveryone = ($items | Where-Object { $_ -ieq '*S-1-1-0' -or $_ -ieq 'Everyone' }).Count -gt 0; "
        "$hasGuestGrp = ($items | Where-Object { $_ -ieq '*S-1-5-32-546' -or $_ -ieq 'Guest' -or $_ -ieq 'Guests' }).Count -gt 0; "
        "if (-not $hasEveryone) { $newItems.Add('*S-1-1-0'); $changed = $true }; "
        "if (-not $hasGuestGrp) { $newItems.Add('*S-1-5-32-546'); $changed = $true }; "
        "$out.Add('SeNetworkLogonRight = ' + ($newItems -join ',')); continue "
        "}; "
        "if ($inPriv -and $trim -match '^SeDenyNetworkLogonRight\\s*=\\s*(.*)$') { "
        "$items = @($Matches[1].Split(',') | ForEach-Object { $_.Trim() } | Where-Object { $_ }); "
        "$kept = @($items | Where-Object { "
        "$low = $_.ToLower(); "
        "($low -ne 'guest') -and ($low -ne 'guests') -and ($low -ne '*s-1-5-32-546') -and ($low -notmatch '^\\*s-1-5-21-[0-9-]+-501$') "
        "}); "
        "if ($kept.Count -ne $items.Count) { $changed = $true }; "
        "$out.Add('SeDenyNetworkLogonRight = ' + ($kept -join ',')); continue "
        "}; "
        "$out.Add($ln) "
        "}; "
        "if ($inPriv -and -not $hasAllow) { "
        "$out.Add('SeNetworkLogonRight = *S-1-1-0,*S-1-5-32-544,*S-1-5-32-545,*S-1-5-32-546'); "
        "$changed = $true "
        "}; "
        "if (-not $changed) { Write-Output 'ALREADY_OK'; exit 0 }; "
        "Set-Content -Path $inf -Value $out -Encoding Unicode; "
        "& secedit.exe /configure /db $sdb /cfg $inf /areas USER_RIGHTS /log $log /quiet 2>&1 | Out-Null; "
        "if ($LASTEXITCODE -eq 0) { Write-Output 'UPDATED' } "
        "else { Write-Output ('ERR|secedit configure gagal (kode ' + $LASTEXITCODE + ')') } "
        "} catch { "
        "Write-Output ('ERR|' + $_.Exception.Message) "
        "} finally { "
        "Remove-Item -Path $inf, $sdb, $log -Force -ErrorAction SilentlyContinue "
        "}"
    )
    t_sec = time.perf_counter()
    try:
        r_sec = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_secedit], timeout=25)
        sec_elapsed = round(time.perf_counter() - t_sec, 2)
        sec_status = ""
        sec_err = ""
        for ln in (r_sec.stdout or "").splitlines():
            s = ln.strip()
            if s in ("UPDATED", "ALREADY_OK"):
                sec_status = s
                break
            if s.startswith("ERR|"):
                sec_err = s.split("|", 1)[1].strip()[:120]
        if sec_status == "UPDATED":
            changed = True
            emit(
                pct,
                "Izin Guest Network Logon (0x00000569) diperbarui.",
                f"Kebijakan lokal diperbarui (secedit): Guest dihapus dari SeDenyNetworkLogonRight & diizinkan di SeNetworkLogonRight ({sec_elapsed} dtk).",
            )
        elif sec_status == "ALREADY_OK":
            emit(
                pct,
                "Izin Guest Network Logon sudah sesuai.",
                f"Kebijakan SeNetworkLogonRight / SeDenyNetworkLogonRight sudah mengizinkan Guest & Everyone ({sec_elapsed} dtk).",
            )
        else:
            err_msg = sec_err or (r_sec.stderr or r_sec.stdout).strip()[:120] or "respons tidak diketahui"
            msg = f"Peringatan konfigurasi secedit (0x00000569): {err_msg}"
            warnings.append(msg)
            emit(pct, "Peringatan izin Guest Network Logon.", msg)
    except subprocess.TimeoutExpired:
        msg = "Konfigurasi secedit (anti-0x00000569) melewati batas waktu 25 dtk (non-fatal)."
        warnings.append(msg)
        emit(pct, "Peringatan izin Guest Network Logon.", msg)
    except Exception as e:
        msg = f"Konfigurasi secedit dilewati (non-fatal): {type(e).__name__}"
        warnings.append(msg)
        emit(pct, "Peringatan izin Guest Network Logon.", msg)

    # 2. Pastikan akun lokal Guest aktif dan tanpa password
    try:
        ps_guest = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "$g = Get-LocalUser -Name 'Guest' -ErrorAction SilentlyContinue; "
            "if ($null -eq $g) { "
            "& net.exe user Guest /active:yes 2>$null | Out-Null; "
            "if ($LASTEXITCODE -eq 0) { & net.exe user Guest \"\" 2>$null | Out-Null; Write-Output 'GUEST_ENABLED' } "
            "else { Write-Output 'GUEST_NA' } "
            "} elseif (-not $g.Enabled) { "
            "Enable-LocalUser -Name 'Guest' -ErrorAction Stop; "
            "try { Set-LocalUser -Name 'Guest' -Password ([securestring]::new()) -ErrorAction SilentlyContinue } catch {}; "
            "Write-Output 'GUEST_ENABLED' "
            "} else { "
            "Write-Output 'GUEST_ON' "
            "}"
        )
        rg = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_guest], timeout=12)
        out_g = (rg.stdout or "").strip()
        if "GUEST_ENABLED" in out_g:
            changed = True
            emit(pct, "Akun lokal Guest aktif (tanpa password).", "Akun lokal Guest diaktifkan tanpa password pada jaringan Private.")
        elif "GUEST_ON" in out_g:
            emit(pct, "Akun lokal Guest sudah aktif.", "Akun lokal Guest sudah aktif di jaringan Private.")
    except Exception as e:
        msg = f"Aktivasi akun lokal Guest dilewati (non-fatal): {type(e).__name__}"
        warnings.append(msg)
        emit(pct, "Aktivasi akun Guest dilewati.", msg)

    # 3. Verifikasi kunci Registry bebas-password Host
    lsa_keys = [
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "LimitBlankPasswordUse", 0),
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "everyoneincludesanonymous", 1),
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "restrictanonymous", 0),
        (r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", "RestrictNullSessAccess", 0),
    ]
    lsa_changed, lsa_warn = _apply_registry_batch(lsa_keys, "Guest/LSA", pct, emit)
    if lsa_changed:
        changed = True
    warnings.extend(lsa_warn)

    return changed, warnings


def _prepare_client_guest_access_if_private(
    emit,
    pct: int = 65,
    is_private: bool = None,
    clean_host_ip: str = "",
) -> tuple:
    """Memastikan Registry akses Guest sisi Client & mendeteksi kredensial Windows lama (cmdkey) di jaringan Private.

    Mengembalikan (changed: bool, warnings: list[str]).
    """
    warnings = []
    changed = False

    if is_private is None:
        is_private, detected_cats, priv_warn = _is_private_network_active()
        if priv_warn:
            warnings.append(priv_warn)
    else:
        detected_cats = "Private" if is_private else "non-Private"

    if not is_private:
        msg = (
            f"Pengaturan akses Guest sisi Client dilewati demi keamanan karena jaringan "
            f"belum berprofil Private ({detected_cats})."
        )
        emit(pct, "Pengaturan Client dilewati (non-Private).", msg)
        return False, warnings

    client_reg_commands = [
        (r"HKLM\SYSTEM\CurrentControlSet\Control\Print", "RpcAuthnLevelPrivacyEnabled", 0),
        (r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanWorkstation\Parameters", "AllowInsecureGuestAuth", 1),
        (r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanWorkstation\Parameters", "EnableInsecureGuestLogons", 1),
        (r"HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Printers\PointAndPrint", "RestrictDriverInstallationToAdministrators", 0),
    ]
    client_reg_changed, client_reg_warn = _apply_registry_batch(client_reg_commands, "Client", pct, emit)
    if client_reg_changed:
        changed = True
    warnings.extend(client_reg_warn)

    # Deteksi kredensial tersimpan lama di Windows Credential Manager (cmdkey /list) secara non-fatal
    cred_info = detect_or_clean_host_credentials(host_ip=clean_host_ip, clean=bool(clean_host_ip))
    found_creds = cred_info.get("found") or []
    deleted_creds = cred_info.get("deleted") or []
    if deleted_creds:
        changed = True
        emit(
            pct,
            "Kredensial lama IP Host dibersihkan.",
            f"Membersihkan {len(deleted_creds)} entri kredensial lama (cmdkey): {', '.join(deleted_creds)}.",
        )
    elif found_creds:
        sample = ", ".join(found_creds[:3])
        emit(
            pct,
            "Pemeriksaan kredensial Client selesai.",
            f"Info cmdkey: ditemukan {len(found_creds)} kredensial tersimpan untuk IP lokal ({sample}). "
            "Jika sambungan masih error 0x00000569 atau meminta sandi lama, hapus entri tersebut di Windows Credential Manager.",
        )

    return changed, warnings


def _clean_stuck_spooler_jobs(emit, pct: int = 76) -> list:
    """Membersihkan antrian cetak yang macet/error secara non-fatal tanpa menghapus cache KeepPrintedJobs."""
    warnings = []
    emit(pct, "Memeriksa dan membersihkan antrian spooler yang macet...")
    ps_script = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "$removed = 0; "
        "try { "
        "$printers = @(Get-Printer -ErrorAction SilentlyContinue); "
        "foreach ($pr in $printers) { "
        "$jobs = @(Get-PrintJob -PrinterName $pr.Name -ErrorAction SilentlyContinue); "
        "foreach ($j in $jobs) { "
        "$st = [string]$j.JobStatus; "
        "if (($st -match 'Error|Blocked|Deleted|Deleting|UserIntervention') -and ($st -notmatch 'Printed|Retained|Complete')) { "
        "try { Remove-PrintJob -PrinterName $pr.Name -ID $j.Id -ErrorAction Stop; $removed++ } catch {} "
        "} "
        "} "
        "}; "
        "Write-Output ('CLEANED|' + $removed) "
        "} catch { "
        "Write-Output ('ERR|' + $_.Exception.Message) "
        "}"
    )
    t0 = time.perf_counter()
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=15,
        )
        elapsed = round(time.perf_counter() - t0, 2)
        cleaned_cnt = None
        for raw_line in (res.stdout or "").splitlines():
            parts = raw_line.strip().split("|", 1)
            if len(parts) == 2 and parts[0] == "CLEANED":
                cleaned_cnt = int(parts[1] or 0)
            elif len(parts) == 2 and parts[0] == "ERR":
                warnings.append(f"Pembersihan antrian macet dilewati: {parts[1][:120]}")
        if cleaned_cnt is not None:
            if cleaned_cnt > 0:
                emit(pct, f"{cleaned_cnt} antrian macet dibersihkan.", f"Membersihkan {cleaned_cnt} antrian spooler macet ({elapsed} dtk).")
            else:
                emit(pct, "Tidak ada antrian spooler macet.", f"Antrian spooler bersih, tidak ada job macet ({elapsed} dtk).")
        elif warnings:
            emit(pct, "Peringatan pembersihan spooler.", warnings[-1])
    except subprocess.TimeoutExpired:
        msg = "Pembersihan antrian spooler macet melewati batas waktu (non-fatal)."
        warnings.append(msg)
        emit(pct, "Pembersihan spooler dilewati.", msg)
    except Exception as e:
        msg = f"Pembersihan antrian spooler dilewati: {type(e).__name__}"
        warnings.append(msg)
        emit(pct, "Pembersihan spooler dilewati.", msg)
    return warnings


def _restart_spooler_once(emit) -> str:
    """Menjalankan 1 kali Restart-Service Spooler -Force dengan Auto-Recovery Tahap 1 (Stop-Process spoolsv)."""
    t0 = time.perf_counter()
    emit(86, "Menyegarkan Print Spooler (Restart-Service Spooler -Force)...", "Menjalankan Restart-Service Spooler -Force (1x)...")

    need_stage1_recovery = False
    stage1_reason = ""
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Restart-Service -Name Spooler -Force -ErrorAction Stop"],
            timeout=18,
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout).strip()[:120] or f"kode {res.returncode}"
            need_stage1_recovery = True
            stage1_reason = f"Restart-Service gagal ({err})"
    except subprocess.TimeoutExpired:
        need_stage1_recovery = True
        stage1_reason = "Restart-Service melewati batas waktu 18 dtk"
    except Exception as e:
        need_stage1_recovery = True
        stage1_reason = f"Restart-Service error ({type(e).__name__})"

    state = _get_spooler_state()
    if not need_stage1_recovery and state != "RUNNING":
        deadline = time.perf_counter() + 5.0
        while state != "RUNNING" and time.perf_counter() < deadline:
            time.sleep(0.5)
            state = _get_spooler_state()
        if state != "RUNNING":
            need_stage1_recovery = True
            stage1_reason = f"status layanan masih {state}"

    if need_stage1_recovery:
        emit(
            90,
            "Print Spooler macet; menjalankan pemulihan otomatis...",
            f"Auto-Recovery Tahap 1: Print Spooler belum aktif ({stage1_reason}). "
            "Menghentikan paksa proses spoolsv lalu menyalakan ulang layanan Spooler...",
        )
        try:
            _run_cmd(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Stop-Process -Name spoolsv -Force -ErrorAction SilentlyContinue"],
                timeout=10,
            )
        except Exception as e:
            emit(91, "Menunggu proses spoolsv berhenti...", f"Peringatan Stop-Process spoolsv: {type(e).__name__}")

        time.sleep(2.0)

        emit(93, "Menyalakan ulang layanan Print Spooler...", "Menjalankan Start-Service -Name Spooler...")
        try:
            _run_cmd(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Start-Service -Name Spooler -ErrorAction Stop"],
                timeout=18,
            )
        except subprocess.TimeoutExpired:
            emit(94, "Memeriksa status akhir Print Spooler...", "Peringatan: Start-Service Spooler melewati batas waktu 18 dtk.")
        except Exception as e:
            emit(94, "Memeriksa status akhir Print Spooler...", f"Peringatan Start-Service Spooler: {type(e).__name__}")

        state = _get_spooler_state()
        deadline = time.perf_counter() + 10.0
        while state != "RUNNING" and time.perf_counter() < deadline:
            time.sleep(0.5)
            state = _get_spooler_state()

    elapsed = round(time.perf_counter() - t0, 2)
    if state == "RUNNING":
        if need_stage1_recovery:
            emit(96, "Print Spooler pulih dan aktif kembali.", f"Auto-Recovery Tahap 1 berhasil: Print Spooler aktif kembali ({elapsed} dtk).")
        else:
            emit(96, "Print Spooler aktif kembali.", f"Print Spooler berhasil di-restart dan aktif ({elapsed} dtk).")
    else:
        emit(
            96,
            f"Print Spooler masih tertahan ({state}).",
            f"Auto-Recovery Tahap 1 selesai, namun status Print Spooler masih {state} setelah {elapsed} dtk.",
        )
    return state


def force_reset_spooler_queue(emit=None) -> dict:
    """Auto-Recovery Tahap 2 (hanya dipanggil setelah konfirmasi user):

    Menghentikan paksa spoolsv, membersihkan file antrian macet di %SystemRoot%\\System32\\spool\\PRINTERS\\*
    (tanpa menghapus driver maupun pengaturan share), lalu menyalakan ulang Spooler dan memverifikasi RUNNING.
    """
    logs = []
    t0 = time.perf_counter()

    def report(pct: int, stage: str, log_line: str = ""):
        if log_line:
            logs.append(log_line)
        if emit:
            try:
                emit(pct, stage, log_line)
            except Exception:
                pass

    if not is_windows():
        msg = "Reset antrian Print Spooler hanya berjalan di Windows."
        report(0, msg, msg)
        return {"ok": False, "spooler_state": "UNKNOWN", "logs": logs, "summary": msg}

    if not is_admin():
        msg = "Butuh akses Administrator untuk mereset paksa antrian Print Spooler."
        report(0, msg, msg)
        return {"ok": False, "spooler_state": "UNKNOWN", "logs": logs, "summary": msg}

    report(15, "Menghentikan paksa layanan Print Spooler (spoolsv)...", "Auto-Recovery Tahap 2: menghentikan paksa proses spoolsv...")
    try:
        _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Stop-Process -Name spoolsv -Force -ErrorAction SilentlyContinue"],
            timeout=10,
        )
    except Exception as e:
        report(25, "Menunggu spoolsv berhenti...", f"Peringatan Stop-Process spoolsv: {type(e).__name__}")

    time.sleep(2.0)

    report(45, "Membersihkan file sisa antrian macet di spool\\PRINTERS...", "Membersihkan file sisa antrian cetak macet (driver & pengaturan share tetap aman)...")
    ps_clean = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "$dir = Join-Path $env:SystemRoot 'System32\\spool\\PRINTERS'; "
        "if (-not (Test-Path $dir)) { Write-Output 'CLEANED|0'; exit 0 }; "
        "$before = @(Get-ChildItem -Path $dir -Force -ErrorAction SilentlyContinue).Count; "
        "Remove-Item -Path (Join-Path $dir '*') -Force -Recurse -ErrorAction SilentlyContinue; "
        "$after = @(Get-ChildItem -Path $dir -Force -ErrorAction SilentlyContinue).Count; "
        "$removed = [Math]::Max(0, $before - $after); "
        "Write-Output ('CLEANED|' + $removed + '|' + $after)"
    )
    try:
        rc = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_clean], timeout=15)
        cleaned_note = "Pembersihan folder spool\\PRINTERS selesai."
        for ln in (rc.stdout or "").splitlines():
            parts = ln.strip().split("|")
            if len(parts) >= 2 and parts[0] == "CLEANED":
                rem = parts[1]
                left = parts[2] if len(parts) >= 3 else "0"
                cleaned_note = f"File sisa antrian macet di spool\\PRINTERS dibersihkan ({rem} berkas dihapus, sisa {left})."
                break
        report(65, "Antrian macet dibersihkan.", cleaned_note)
    except Exception as e:
        report(65, "Pembersihan file antrian dilewati.", f"Peringatan pembersihan spool\\PRINTERS: {type(e).__name__}")

    report(78, "Menyalakan ulang layanan Print Spooler...", "Menjalankan Start-Service -Name Spooler...")
    try:
        _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Start-Service -Name Spooler -ErrorAction Stop"],
            timeout=18,
        )
    except subprocess.TimeoutExpired:
        report(85, "Memeriksa status Print Spooler...", "Peringatan: Start-Service Spooler melewati batas waktu 18 dtk.")
    except Exception as e:
        report(85, "Memeriksa status Print Spooler...", f"Peringatan Start-Service Spooler: {type(e).__name__}")

    state = _get_spooler_state()
    deadline = time.perf_counter() + 12.0
    while state != "RUNNING" and time.perf_counter() < deadline:
        time.sleep(0.5)
        state = _get_spooler_state()

    elapsed = round(time.perf_counter() - t0, 2)
    boot_id = get_windows_boot_id()
    if state == "RUNNING":
        summary = f"Print Spooler berhasil dipulihkan dan aktif kembali ({elapsed} dtk). Seluruh pengaturan KLS siap digunakan."
        report(100, summary, summary)
        return {
            "ok": True,
            "spooler_state": state,
            "setup_status": "active",
            "boot_id": boot_id,
            "logs": logs,
            "summary": summary,
        }

    summary = (
        f"Pengaturan utama KLS sudah tersimpan, namun Print Spooler masih berstatus {state} ({elapsed} dtk). "
        "Silakan Restart PC Anda satu kali agar layanan cetak dan seluruh pengaturan langsung aktif."
    )
    report(100, summary, summary)
    return {
        "ok": False,
        "spooler_state": state,
        "setup_status": "pending_restart",
        "boot_id": boot_id,
        "logs": logs,
        "summary": summary,
    }


def setup_printer_environment(mode: str = "hybrid", emit=None) -> dict:
    """Otomatisasi pengaturan Windows Printer dalam 3 mode: 'host', 'client', atau 'hybrid'.

    - Mode Host ('host' / 'hybrid'): Private Network, Firewall File & Printer Sharing (locale-safe),
      Registry anti-0x0000011b & bebas-password (khusus Private), akun lokal Guest (khusus Private),
      reset WorkOffline khusus printer fisik, dan pastikan KeepPrintedJobs=$true untuk printer shared.
    - Mode Client ('client' / 'hybrid'): Private Network, Registry sisi Client (khusus Private:
      RpcAuthnLevelPrivacyEnabled=0, AllowInsecureGuestAuth=1, EnableInsecureGuestLogons=1,
      RestrictDriverInstallationToAdministrators=0), dan pembersihan antrian spooler macet non-fatal.
    - Diakhiri 1 kali Restart-Service Spooler -Force.
    """
    mode_clean = str(mode or "hybrid").strip().lower()
    if mode_clean not in ("host", "client", "hybrid"):
        mode_clean = "hybrid"

    mode_labels = {
        "host": "Mode Host",
        "client": "Mode Client",
        "hybrid": "Mode Hybrid (Host + Client)",
    }
    mode_label = mode_labels[mode_clean]

    logs = []
    warnings = []
    t_total = time.perf_counter()

    def report(pct: int, stage: str, log_line: str = ""):
        if log_line:
            logs.append(log_line)
        if emit:
            try:
                emit(pct, stage, log_line)
            except Exception:
                pass

    if not is_windows():
        msg = "Setup Printer Otomatis hanya berjalan di Windows."
        report(0, msg, msg)
        return {"ok": False, "mode": mode_clean, "warnings": warnings, "logs": logs, "summary": msg}

    if not is_admin():
        msg = f"Butuh akses Administrator untuk menjalankan Setup Printer ({mode_label})."
        report(0, msg, msg)
        return {"ok": False, "mode": mode_clean, "warnings": warnings, "logs": logs, "summary": msg}

    report(
        5,
        f"Memulai Setup Printer — {mode_label}...",
        f"Validasi akses Administrator berhasil. Memulai Setup Printer ({mode_label}).",
    )

    # 1. Profil jaringan Public -> Private (berlaku untuk semua mode)
    any_changed = False
    log_idx_before_net = len(logs)
    warnings.extend(_set_public_networks_private(report))
    if any("Profil jaringan diubah ke Private" in ln for ln in logs[log_idx_before_net:]):
        any_changed = True

    is_private, detected_cats, priv_warn = _is_private_network_active()
    if priv_warn:
        warnings.append(priv_warn)
    if not is_private:
        skip_msg = (
            f"Pengaturan Registry bebas-password/Guest dilewati demi keamanan karena jaringan "
            f"belum berprofil Private (profil terdeteksi: {detected_cats})."
        )
        report(24, "Registry/Guest dilewati (jaringan non-Private).", skip_msg)

    # 1b. Terapkan 3 kunci Registry RPC over Named Pipes (Host, Client, dan Hybrid — khusus jaringan Private)
    if is_private:
        report(30, "Menerapkan kebijakan RPC over Named Pipes (anti-blokir RPC Windows 10/11)...")
        rpc_named_pipe_commands = [
            (r"HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Printers\RPC", "RpcUseNamedPipeProtocol", 1),
            (r"HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Printers\RPC", "RpcProtocols", 7),
            (r"HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Printers\RPC", "RpcAuthentication", 0),
        ]
        rpc_changed, rpc_warn = _apply_registry_batch(rpc_named_pipe_commands, "RPC Named Pipes", 34, report)
        if rpc_changed:
            any_changed = True
        warnings.extend(rpc_warn)

    # 2. Langkah khusus Mode Host (host & hybrid)
    if mode_clean in ("host", "hybrid"):
        log_idx_before_fw = len(logs)
        warnings.extend(_enable_host_firewall_locale_safe(report))
        if any(("berhasil diaktifkan" in ln or "ditambahkan" in ln or "dibuka" in ln) for ln in logs[log_idx_before_fw:]):
            any_changed = True

        if is_private:
            report(46, "Menerapkan Registry Host (anti-0x0000011b & bebas-password)...")
            host_reg_commands = [
                (r"HKLM\SYSTEM\CurrentControlSet\Control\Print", "RpcAuthnLevelPrivacyEnabled", 0),
                (r"HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Printers\RPC", "RpcUseNamedPipeProtocol", 1),
                (r"HKLM\SOFTWARE\Policies\Microsoft\Windows NT\Printers\RPC", "RpcProtocols", 7),
                (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "everyoneincludesanonymous", 1),
                (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "restrictanonymous", 0),
                (r"HKLM\SYSTEM\CurrentControlSet\Control\Lsa", "LimitBlankPasswordUse", 0),
                (r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters", "RestrictNullSessAccess", 0),
            ]
            host_reg_changed, host_reg_warn = _apply_registry_batch(host_reg_commands, "Host", 54, report)
            if host_reg_changed:
                any_changed = True
            warnings.extend(host_reg_warn)

            # Atasi 0x00000569 (SeNetworkLogonRight / SeDenyNetworkLogonRight) + akun lokal Guest + verifikasi LSA
            guest_logon_changed, guest_logon_warn = _grant_guest_network_logon_if_private(
                report, pct=58, is_private=is_private
            )
            if guest_logon_changed:
                any_changed = True
            warnings.extend(guest_logon_warn)

        # Reset WorkOffline khusus printer fisik lokal + pastikan KeepPrintedJobs pada printer yg sudah Shared
        physical_printers = detect_physical_printers()
        log_idx_before_off = len(logs)
        warnings.extend(_clear_physical_printers_offline_flag(physical_printers, report))
        if any("Flag WorkOffline dinonaktifkan" in ln for ln in logs[log_idx_before_off:]):
            any_changed = True

        shared_printers = [p for p in physical_printers if p.get("shared")]
        need_keep = [p["name"] for p in shared_printers if not p.get("keep_printed")]
        if need_keep:
            report(74, f"Mengaktifkan KeepPrintedJobs pada {len(need_keep)} printer shared...")
            kp_res = enable_keep_printed_jobs(need_keep)
            ok_names = kp_res.get("ok") or []
            fail_items = kp_res.get("failed") or []
            if ok_names:
                any_changed = True
                report(
                    75,
                    "KeepPrintedJobs aktif pada printer shared.",
                    f"Cache Cetak Ulang (KeepPrintedJobs) diaktifkan pada: {', '.join(ok_names)}.",
                )
            for fname, ferr in fail_items:
                msg = f"Gagal aktifkan KeepPrintedJobs pada '{fname}': {ferr}"
                warnings.append(msg)
                report(75, "Peringatan KeepPrintedJobs.", msg)
        elif shared_printers:
            report(
                75,
                "KeepPrintedJobs printer shared sudah aktif.",
                f"Cache Cetak Ulang (KeepPrintedJobs) sudah aktif pada {len(shared_printers)} printer shared.",
            )
        else:
            report(
                75,
                "Tidak ada printer shared (tidak auto-share).",
                "Belum ada printer berstatus Shared (Setup tidak men-share printer secara otomatis).",
            )

    # 3. Langkah khusus Mode Client (client & hybrid)
    if mode_clean in ("client", "hybrid"):
        if is_private:
            pct_client_start = 45 if mode_clean == "client" else 76
            pct_client_done = 65 if mode_clean == "client" else 79
            report(pct_client_start, "Menerapkan akses Guest & Registry sisi Client (anti-0x0000011b & 0x00000569)...")
            client_reg_changed, client_reg_warn = _prepare_client_guest_access_if_private(
                report, pct=pct_client_done, is_private=is_private
            )
            if client_reg_changed:
                any_changed = True
            warnings.extend(client_reg_warn)

        pct_clean = 78 if mode_clean == "client" else 82
        log_idx_before_clean = len(logs)
        warnings.extend(_clean_stuck_spooler_jobs(report, pct=pct_clean))
        if any("Membersihkan " in ln and "antrian spooler macet" in ln for ln in logs[log_idx_before_clean:]):
            any_changed = True

    # 4. Restart Print Spooler 1x hanya jika ada perubahan ATAU Spooler belum RUNNING
    current_spooler = get_spooler_status()
    if (not any_changed) and current_spooler == "RUNNING":
        final_state = "RUNNING"
        report(
            96,
            "Semua pengaturan sudah sesuai & Print Spooler aktif.",
            "Seluruh pengaturan Registry/Firewall/Jaringan sudah sesuai dan Print Spooler sudah RUNNING (restart Spooler dilewati agar lebih aman & cepat).",
        )
    else:
        final_state = _restart_spooler_once(report)

    total_elapsed = round(time.perf_counter() - t_total, 2)
    boot_id = get_windows_boot_id()
    spooler_stuck = (final_state != "RUNNING")
    setup_status = "pending_restart" if spooler_stuck else "active"

    if spooler_stuck:
        summary = (
            f"Pengaturan utama ({mode_label}) sudah berhasil disimpan ({total_elapsed} dtk), "
            f"namun layanan Print Spooler Windows masih macet ({final_state})."
        )
        warnings.append(summary)
        report(100, summary, summary)
        return {
            "ok": False,
            "mode": mode_clean,
            "spooler_stuck": True,
            "spooler_state": final_state,
            "setup_status": setup_status,
            "boot_id": boot_id,
            "warnings": warnings,
            "logs": logs,
            "summary": summary,
        }

    if warnings:
        summary = (
            f"Setup {mode_label} selesai dalam {total_elapsed} dtk dengan {len(warnings)} peringatan "
            "(cek tab Log untuk detail)."
        )
    else:
        summary = f"Setup {mode_label} selesai tanpa kendala ({total_elapsed} dtk)."
    report(100, summary, summary)
    return {
        "ok": True,
        "mode": mode_clean,
        "spooler_stuck": False,
        "spooler_state": final_state,
        "setup_status": setup_status,
        "boot_id": boot_id,
        "warnings": warnings,
        "logs": logs,
        "summary": summary,
    }


def setup_host_printer_environment(progress_cb=None) -> dict:
    """Wrapper kompatibilitas untuk pemanggil lama (menjalankan setup_printer_environment mode 'host')."""
    return setup_printer_environment(mode="host", emit=progress_cb)


def _is_printer_connected(host_ip: str, share_name: str, host_name: str = "") -> bool:
    """Memeriksa langsung ke Windows Spooler (Get-Printer) apakah printer UNC / Local Port sudah terpasang."""
    ip_clean = (host_ip or "").strip().lower()
    host_clean = (host_name or "").strip().lower()
    share_clean = (share_name or "").strip().lower()
    if (not ip_clean and not host_clean) or not share_clean:
        return False
    targets = []
    if ip_clean:
        targets.append((ip_clean, f"\\\\{ip_clean}\\{share_clean}"))
    if host_clean and host_clean != ip_clean:
        targets.append((host_clean, f"\\\\{host_clean}\\{share_clean}"))
    for item in detect_connected_network_printers():
        cname = str(item.get("name") or "").lower()
        cport = str(item.get("port") or "").lower()
        for h_tok, unc_target in targets:
            if (
                unc_target in cname
                or unc_target in cport
                or (h_tok in cname and share_clean in cname)
            ):
                return True
    return False


def _match_local_printer_driver(installed_drivers: list, driver_hint: str = "", printer_name: str = "", share_name: str = "") -> str:
    """Mencocokkan nama driver terpasang di Client terhadap hint driver/nama printer/share dari Host."""
    skip_kw = ("microsoft print to pdf", "microsoft xps", "fax", "onenote", "generic / text")
    candidates = [
        str(d).strip()
        for d in (installed_drivers or [])
        if str(d).strip() and not any(kw in str(d).lower() for kw in skip_kw)
    ]
    if not candidates:
        return ""

    hints = [str(h or "").strip() for h in (driver_hint, printer_name, share_name) if str(h or "").strip()]
    # 1. Exact match (case-insensitive)
    for h in hints:
        h_low = h.lower()
        for d in candidates:
            if d.lower() == h_low:
                return d
    # 2. Direct substring match
    for h in hints:
        h_norm = re.sub(r"[_\-]+", " ", h).strip().lower()
        if len(h_norm) < 4:
            continue
        for d in candidates:
            d_norm = re.sub(r"[_\-]+", " ", d).strip().lower()
            if h_norm in d_norm or d_norm in h_norm:
                return d
    # 3. Token overlap (minimal 2 token bermakna cocok, mis. 'epson' + 'l120' atau 'postek' + 'c168')
    stop_tokens = {"series", "printer", "kls", "lan", "usb", "driver", "class", "v3", "v4", "copy"}
    hint_tokens = set()
    for h in hints:
        for tok in re.findall(r"[a-z0-9]+", h.lower()):
            if len(tok) >= 2 and tok not in stop_tokens:
                hint_tokens.add(tok)
    best_driver = ""
    best_score = 0
    for d in candidates:
        d_tokens = {tok for tok in re.findall(r"[a-z0-9]+", d.lower()) if len(tok) >= 2 and tok not in stop_tokens}
        overlap = hint_tokens & d_tokens
        if len(overlap) >= 2 and len(overlap) > best_score:
            best_score = len(overlap)
            best_driver = d
    return best_driver


def _connect_via_local_port(
    host_ip: str,
    share_name: str,
    printer_name: str,
    driver_name: str,
    emit,
    t_total: float,
) -> dict:
    """Lapisan cadangan ke-3 (Local Port): buat port lokal \\\\<IP>\\<Share> lalu pasang dengan driver lokal Client."""
    unc_path = f"\\\\{host_ip.strip()}\\{share_name.strip()}"
    ps_unc = _ps_quote(unc_path)
    emit(91, f"Menyiapkan Local Port {unc_path} (jalur anti-blokir RPC)...", f"Menjalankan jalur cadangan Local Port untuk {unc_path}...")

    # 1. Buat Local Port jika belum ada
    ps_port = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        f"$pName = '{ps_unc}'; "
        "try { "
        "$ex = Get-PrinterPort -Name $pName -ErrorAction SilentlyContinue; "
        "if ($null -eq $ex) { Add-PrinterPort -Name $pName -ErrorAction Stop; Write-Output 'PORT_CREATED' } "
        "else { Write-Output 'PORT_EXISTS' } "
        "} catch { Write-Output ('PORT_ERR|' + $_.Exception.Message) }"
    )
    try:
        rp = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_port], timeout=20)
        port_out = (rp.stdout or "").strip()
        if "PORT_CREATED" in port_out:
            emit(93, "Local Port berhasil dibuat.", f"Local Port '{unc_path}' berhasil dibuat di Windows.")
        elif "PORT_EXISTS" in port_out:
            emit(93, "Local Port sudah tersedia.", f"Local Port '{unc_path}' sudah ada (dilewati).")
        else:
            err_p = ""
            for ln in port_out.splitlines():
                if ln.startswith("PORT_ERR|"):
                    err_p = ln.split("|", 1)[1].strip()[:140]
                    break
            err_p = err_p or (rp.stderr or port_out).strip()[:140] or "izin ditolak (coba jalankan sebagai Admin)"
            msg = f"Gagal menyiapkan Local Port {unc_path}: {err_p}"
            emit(100, msg, msg)
            return {"ok": False, "method": "local_port", "port": unc_path, "needs_driver": False}
    except Exception as e:
        msg = f"Gagal menyiapkan Local Port {unc_path}: {type(e).__name__}"
        emit(100, msg, msg)
        return {"ok": False, "method": "local_port", "port": unc_path, "needs_driver": False}

    # 2. Cari driver printer yang cocok di laptop Client
    emit(95, "Mencari driver printer yang cocok di laptop ini...")
    installed_drivers = []
    ps_drv = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "Get-PrinterDriver -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name | ConvertTo-Json -Compress"
    )
    try:
        rd = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_drv], timeout=15)
        if rd.returncode == 0 and rd.stdout.strip():
            parsed = json.loads(rd.stdout.strip())
            installed_drivers = [parsed] if isinstance(parsed, str) else list(parsed or [])
    except Exception:
        installed_drivers = []

    matched_driver = _match_local_printer_driver(installed_drivers, driver_name, printer_name, share_name)
    display_base = (printer_name or share_name).strip()
    if not matched_driver:
        total_elapsed = round(time.perf_counter() - t_total, 2)
        msg = (
            f"Port jaringan {unc_path} sudah berhasil disiapkan ({total_elapsed} dtk), "
            f"tetapi driver '{display_base}' belum terinstal di laptop ini. "
            f"Silakan instal driver '{display_base}' satu kali (atau pilih manual di Settings > Printers & scanners "
            f"dengan port '{unc_path}'), lalu klik Sambung ulang."
        )
        emit(100, msg, msg)
        return {"ok": False, "method": "local_port", "port": unc_path, "needs_driver": True}

    # 3. Pasang printer memakai Local Port + Driver lokal
    local_printer_name = f"{display_base} (LAN)"
    emit(97, f"Memasang '{local_printer_name}' dengan driver lokal...", f"Driver cocok ditemukan: '{matched_driver}'. Memasang '{local_printer_name}' pada port {unc_path}...")
    ps_add = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        f"$pName = '{_ps_quote(local_printer_name)}'; "
        f"$dName = '{_ps_quote(matched_driver)}'; "
        f"$port = '{ps_unc}'; "
        "try { "
        "$ex = Get-Printer -Name $pName -ErrorAction SilentlyContinue; "
        "if ($null -eq $ex) { Add-Printer -Name $pName -DriverName $dName -PortName $port -ErrorAction Stop; Write-Output 'ADDED' } "
        "else { Set-Printer -Name $pName -PortName $port -ErrorAction Stop; Write-Output 'UPDATED' } "
        "} catch { Write-Output ('ADD_ERR|' + $_.Exception.Message) }"
    )
    try:
        ra = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_add], timeout=25)
        add_out = (ra.stdout or "").strip()
        if "ADDED" in add_out or "UPDATED" in add_out or _is_printer_connected(host_ip, share_name):
            total_elapsed = round(time.perf_counter() - t_total, 2)
            msg = (
                f"Berhasil terhubung via jalur Local Port sebagai '{local_printer_name}' "
                f"(port {unc_path}, driver '{matched_driver}', {total_elapsed} dtk)."
            )
            emit(100, msg, msg)
            return {
                "ok": True,
                "method": "local_port",
                "port": unc_path,
                "driver": matched_driver,
                "printer_name": local_printer_name,
            }
        err_a = ""
        for ln in add_out.splitlines():
            if ln.startswith("ADD_ERR|"):
                err_a = ln.split("|", 1)[1].strip()[:140]
                break
        err_a = err_a or (ra.stderr or add_out).strip()[:140] or "gagal memasang printer lokal"
        msg = f"Port {unc_path} sudah siap, namun gagal memasang '{local_printer_name}': {err_a}"
        emit(100, msg, msg)
        return {"ok": False, "method": "local_port", "port": unc_path, "needs_driver": False}
    except Exception as e:
        msg = f"Port {unc_path} sudah siap, namun pemasangan printer gagal: {type(e).__name__}"
        emit(100, msg, msg)
        return {"ok": False, "method": "local_port", "port": unc_path, "needs_driver": False}


def _try_connect_by_hostname(host_ip: str, share_name: str, host_name: str, emit, t_total: float) -> bool:
    """Lapisan cadangan ke-2: coba sambungkan printer menggunakan nama komputer Host (\\\\<Hostname>\\<Share>)."""
    resolved_host = (host_name or "").strip()
    if not resolved_host or resolved_host == host_ip.strip():
        try:
            rev = socket.gethostbyaddr(host_ip.strip())[0]
            if rev and rev != host_ip.strip():
                resolved_host = rev.split(".")[0].strip()
        except Exception:
            resolved_host = ""
    if not resolved_host or resolved_host.lower() == host_ip.strip().lower():
        return False

    unc_host = f"\\\\{resolved_host}\\{share_name.strip()}"
    emit(82, f"Mencoba sambung via nama Host ({unc_host})...", f"Koneksi IP gagal; mencoba jalur cadangan via nama komputer Host: {unc_host}...")
    try:
        res, elapsed = _run_timed([
            "powershell", "-NoProfile", "-NonInteractive", "-Command",
            f"Add-Printer -ConnectionName '{_ps_quote(unc_host)}'",
        ], timeout=35)
        if res.returncode == 0 or _is_printer_connected(host_ip, share_name, resolved_host):
            total_elapsed = round(time.perf_counter() - t_total, 2)
            msg = f"Berhasil terhubung ke printer melalui nama Host {unc_host} ({total_elapsed} dtk)."
            emit(100, msg, msg)
            return True
    except Exception as e:
        emit(84, "Mencoba printui.dll via nama Host...", f"Add-Printer via nama Host belum berhasil ({type(e).__name__}); mencoba printui.dll (/q)...")

    proc = None
    try:
        t_fb = time.perf_counter()
        proc = subprocess.Popen(
            ["rundll32", "printui.dll,PrintUIEntry", "/in", "/q", f"/n{unc_host}"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=CREATE_NO_WINDOW,
        )
        deadline = t_fb + 30.0
        while time.perf_counter() < deadline:
            if _is_printer_connected(host_ip, share_name, resolved_host):
                _terminate_process_safely(proc)
                total_elapsed = round(time.perf_counter() - t_total, 2)
                msg = f"Berhasil terhubung ke printer via nama Host {unc_host} ({total_elapsed} dtk)."
                emit(100, msg, msg)
                return True
            time.sleep(3.0)
        _terminate_process_safely(proc)
    except Exception:
        _terminate_process_safely(proc)

    time.sleep(1.5)
    if _is_printer_connected(host_ip, share_name, resolved_host):
        total_elapsed = round(time.perf_counter() - t_total, 2)
        msg = f"Berhasil terhubung ke printer via nama Host {unc_host} ({total_elapsed} dtk)."
        emit(100, msg, msg)
        return True
    emit(89, "Jalur nama Host belum berhasil; beralih ke Local Port...", f"Koneksi via nama Host {unc_host} belum berhasil.")
    return False


def _terminate_process_safely(proc: subprocess.Popen) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=2)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def connect_shared_printer(
    host_ip: str,
    share_name: str,
    progress_cb=None,
    host_name: str = "",
    printer_name: str = "",
    driver_name: str = "",
) -> dict:
    logs = []
    t_total = time.perf_counter()

    def emit(pct: int, stage: str, log_line: str = ""):
        if log_line:
            logs.append(log_line)
        if progress_cb:
            try:
                progress_cb(pct, stage, log_line)
            except Exception:
                pass

    if not is_windows():
        msg = "Koneksi printer sharing hanya berjalan di Windows."
        emit(0, msg, msg)
        return {"ok": False, "logs": logs}

    unc_path = f"\\\\{host_ip.strip()}\\{share_name.strip()}"
    emit(10, f"Memeriksa status koneksi {unc_path}...", f"Menghubungkan ke {unc_path}...")

    if _is_printer_connected(host_ip, share_name, host_name):
        total_elapsed = round(time.perf_counter() - t_total, 2)
        msg = f"Printer {unc_path} sudah terpasang dan terhubung di Windows ({total_elapsed} dtk)."
        emit(100, msg, msg)
        return {"ok": True, "method": "existing", "logs": logs}

    if is_admin():
        key_guest = r"HKLM\SYSTEM\CurrentControlSet\Services\LanmanWorkstation\Parameters"
        if not _reg_dword_equals(key_guest, "AllowInsecureGuestAuth", 1):
            emit(25, "Mengaktifkan izin SMB Guest lokal...")
            try:
                _run_cmd(
                    ["reg", "add", key_guest, "/v", "AllowInsecureGuestAuth", "/t", "REG_DWORD", "/d", "1", "/f"],
                    timeout=8,
                )
            except Exception:
                pass

    emit(
        50,
        f"Memasang printer {unc_path} (pertama kali bisa 1-2 menit)...",
        f"Memasang driver jaringan {unc_path} (pemasangan pertama kali dapat memakan waktu 1-2 menit)...",
    )
    add_err = ""
    try:
        res, elapsed = _run_timed([
            "powershell", "-NoProfile", "-NonInteractive", "-Command",
            f"Add-Printer -ConnectionName '{_ps_quote(unc_path)}'",
        ], timeout=35)
        if res.returncode == 0:
            total_elapsed = round(time.perf_counter() - t_total, 2)
            msg = f"Berhasil terhubung ke printer {unc_path} ({total_elapsed} dtk)."
            emit(100, msg, msg)
            return {"ok": True, "logs": logs}
        raw_err = (res.stderr or res.stdout).strip()
        first_line = next((ln.strip() for ln in raw_err.splitlines() if ln.strip()), "")
        add_err = first_line[:140]
        emit(65, "Memverifikasi status printer di Windows...", f"Add-Printer belum selesai ({elapsed} dtk): {add_err or 'galat tidak diketahui'}")
    except subprocess.TimeoutExpired:
        add_err = "Add-Printer melewati batas waktu 35 dtk"
        emit(65, "Memverifikasi status printer di Windows...", "Add-Printer melewati batas 35 dtk; beralih ke jalur cadangan...")
    except Exception as e:
        add_err = f"{type(e).__name__}: {str(e)[:120]}"
        emit(65, "Memverifikasi status printer di Windows...", f"Add-Printer error: {add_err}")

    # Beberapa driver (misal POSTEK / HRESULT 0x80070006) melaporkan error padahal printer sudah terdaftar di Spooler
    if _is_printer_connected(host_ip, share_name):
        total_elapsed = round(time.perf_counter() - t_total, 2)
        msg = f"Berhasil terhubung ke printer {unc_path} (terverifikasi di Get-Printer, {total_elapsed} dtk)."
        emit(100, msg, msg)
        return {"ok": True, "logs": logs}

    emit(75, "Mencoba jalur cadangan printui.dll (/q)...", "Menjalankan jalur cadangan printui.dll secara senyap (/q)...")
    proc = None
    try:
        t_fb = time.perf_counter()
        proc = subprocess.Popen(
            ["rundll32", "printui.dll,PrintUIEntry", "/in", "/q", f"/n{unc_path}"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=CREATE_NO_WINDOW,
        )
        max_wait = 120.0
        poll_interval = 3.0
        deadline = t_fb + max_wait
        rc_logged = False
        while time.perf_counter() < deadline:
            if _is_printer_connected(host_ip, share_name):
                _terminate_process_safely(proc)
                total_elapsed = round(time.perf_counter() - t_total, 2)
                msg = f"Berhasil terhubung ke printer {unc_path} via jalur cadangan ({total_elapsed} dtk)."
                emit(100, msg, msg)
                return {"ok": True, "logs": logs}

            # rundll32 /q sering keluar lebih dulu sementara Spooler masih memasang driver di latar belakang,
            # jadi kode keluar TIDAK dijadikan penentu sukses/gagal; terus polling Get-Printer sampai batas waktu.
            rc = proc.poll()
            if rc is not None and not rc_logged:
                rc_logged = True
                fb_elapsed = round(time.perf_counter() - t_fb, 2)
                emit(
                    85,
                    "Menunggu Windows menyelesaikan pemasangan driver...",
                    f"printui selesai (kode {rc}, {fb_elapsed} dtk); menunggu printer muncul di Get-Printer...",
                )

            elapsed_fb = time.perf_counter() - t_fb
            pct = min(95, 75 + int((elapsed_fb / max_wait) * 20))
            emit(pct, f"Menunggu pemasangan driver printer ({int(elapsed_fb)}/{int(max_wait)} dtk)...")
            time.sleep(poll_interval)

        _terminate_process_safely(proc)
    except Exception as e:
        _terminate_process_safely(proc)
        emit(95, "Memverifikasi status akhir printer...", f"Jalur cadangan printui error: {type(e).__name__}")

    # Pengecekan akhir jalur IP: beri jeda singkat agar Spooler selesai menulis entri printer
    emit(80, "Memverifikasi hasil koneksi jalur IP...")
    time.sleep(1.5)
    if _is_printer_connected(host_ip, share_name, host_name):
        total_elapsed = round(time.perf_counter() - t_total, 2)
        msg = f"Berhasil terhubung ke printer {unc_path} (terverifikasi pada pengecekan akhir, {total_elapsed} dtk)."
        emit(100, msg, msg)
        return {"ok": True, "method": "ip", "logs": logs}

    # Lapisan Cadangan 2: Coba sambungkan via nama komputer Host (\\<Hostname>\<Share>)
    if _try_connect_by_hostname(host_ip, share_name, host_name, emit, t_total):
        return {"ok": True, "method": "hostname", "logs": logs}

    # Lapisan Cadangan 3: Jalur otomatis Local Port (paling kebal terhadap blokir RPC Windows 10/11)
    lp_res = _connect_via_local_port(host_ip, share_name, printer_name, driver_name, emit, t_total)
    lp_res["logs"] = logs
    return lp_res


class PrinterHostBroadcaster(QThread):
    status_changed = Signal(str)

    def __init__(
        self,
        shared_printers: list,
        branch_name: str = "KANTOR-UTAMA",
        device_name: str = "",
        interval: int = 3,
    ):
        super().__init__()
        self.shared_printers = shared_printers
        self.branch_name = (branch_name or "KANTOR-UTAMA").strip()
        self.device_name = (device_name or socket.gethostname()).strip()
        self.interval = interval
        self.queues_by_printer = {}
        self._running = True

    def update_printers(self, shared_printers: list):
        self.shared_printers = shared_printers

    def update_queues(self, queues_by_printer: dict):
        self.queues_by_printer = dict(queues_by_printer or {})

    def update_identity(self, device_name: str, branch_name: str):
        self.device_name = (device_name or socket.gethostname()).strip()
        self.branch_name = (branch_name or "KANTOR-UTAMA").strip()

    def stop(self):
        self._running = False
        self.wait(2000)

    def run(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        raw_hostname = socket.gethostname()
        self.status_changed.emit("Menyiarkan printer Host di jaringan lokal...")

        try:
            while self._running:
                if self.shared_printers:
                    local_ip = get_local_ip()
                    payload = json.dumps({
                        "app": "KLS",
                        "type": "printer_host",
                        "hostname": self.device_name,
                        "raw_host": raw_hostname,
                        "branch": self.branch_name,
                        "ip": local_ip,
                        "printers": self.shared_printers,
                        "queues": self.queues_by_printer,
                        "ts": int(time.time()),
                    }).encode("utf-8")

                    for target in _get_broadcast_targets(local_ip):
                        try:
                            sock.sendto(payload, (target, DISCOVERY_PORT))
                        except Exception:
                            pass

                for _ in range(self.interval * 10):
                    if not self._running:
                        break
                    time.sleep(0.1)
        finally:
            sock.close()
            self.status_changed.emit("Siaran printer Host berhenti.")


class PrinterClientListener(QThread):
    hosts_updated = Signal(list)

    def __init__(self, ttl_seconds: int = 12):
        super().__init__()
        self.ttl_seconds = ttl_seconds
        self._running = True
        self._hosts = {}

    def stop(self):
        self._running = False
        self.wait(2000)

    def run(self):
        local_hostname = socket.gethostname().lower()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(1.0)

        try:
            sock.bind(("", DISCOVERY_PORT))
        except Exception:
            sock.close()
            return

        last_snapshot = None
        try:
            while self._running:
                try:
                    raw, addr = sock.recvfrom(8192)
                    data = json.loads(raw.decode("utf-8", errors="ignore"))
                    if data.get("app") == "KLS" and data.get("type") == "printer_host":
                        host_ip = str(data.get("ip") or addr[0])
                        host_name = str(data.get("hostname") or addr[0])
                        raw_host = str(data.get("raw_host") or host_name).lower()
                        local_ip = get_local_ip()
                        if host_ip == local_ip or (raw_host == local_hostname and addr[0] == local_ip):
                            continue
                        self._hosts[host_ip] = {
                            "ip": host_ip,
                            "hostname": host_name,
                            "raw_host": str(data.get("raw_host") or host_name),
                            "branch": str(data.get("branch") or "KANTOR-UTAMA"),
                            "printers": data.get("printers") or [],
                            "queues": data.get("queues") or {},
                            "last_seen": time.time(),
                        }
                except socket.timeout:
                    pass
                except Exception:
                    pass

                now = time.time()
                expired = [ip for ip, info in self._hosts.items() if now - info["last_seen"] > self.ttl_seconds]
                for ip in expired:
                    del self._hosts[ip]

                snapshot = sorted(
                    [
                        {
                            "ip": info["ip"],
                            "hostname": info["hostname"],
                            "raw_host": info.get("raw_host") or info["hostname"],
                            "branch": info["branch"],
                            "printers": info["printers"],
                            "queues": info.get("queues") or {},
                        }
                        for info in self._hosts.values()
                    ],
                    key=lambda x: x["ip"],
                )
                if snapshot != last_snapshot:
                    last_snapshot = snapshot
                    self.hosts_updated.emit(snapshot)
        finally:
            sock.close()


def detect_connected_network_printers() -> list:
    """Mengembalikan daftar printer jaringan (shared/connection) yang sudah terpasang di Windows Client."""
    if not is_windows():
        return []

    ps_script = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "Get-Printer | Where-Object { $_.Type -eq 'Connection' -or $_.Name -like '\\\\*' -or $_.Name -like '* on *' -or $_.PortName -like '\\\\*' } | "
        "Select-Object Name, PortName, Shared, DriverName | ConvertTo-Json -Compress"
    )
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            timeout=15,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return []
        data = json.loads(res.stdout.strip())
        if isinstance(data, dict):
            data = [data]
        return [
            {
                "name": str(item.get("Name") or "").strip(),
                "port": str(item.get("PortName") or "").strip(),
            }
            for item in data
            if item.get("Name")
        ]
    except Exception:
        return []


def disconnect_shared_printer(printer_name_or_unc: str) -> dict:
    """Memutus koneksi printer jaringan yang sudah terpasang di Windows Client."""
    if not is_windows():
        return {"ok": False, "msg": "Hanya berjalan di Windows."}

    target = str(printer_name_or_unc or "").strip()
    if not target:
        return {"ok": False, "msg": "Nama printer tujuan kosong."}

    ps_target = _ps_quote(target)
    try:
        res = _run_cmd(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", f"Remove-Printer -Name '{ps_target}' -ErrorAction Stop"],
            timeout=25,
        )
        if res.returncode == 0:
            return {"ok": True, "msg": f"Koneksi ke '{target}' berhasil diputuskan."}
        err = (res.stderr or res.stdout).strip()
        return {"ok": False, "msg": f"Gagal memutus '{target}': {err}"}
    except Exception as e:
        return {"ok": False, "msg": f"Error memutus '{target}': {e}"}


def format_kls_share_name(printer_name: str, branch: str = "") -> str:
    """Membentuk Share Name ringkas baku: KLS-[Printer]-[Cabang] (maks 32 karakter)."""
    clean_p = re.sub(r"[^A-Za-z0-9]+", "-", str(printer_name or "Printer")).strip("-")
    clean_p = clean_p[:16].strip("-")
    clean_b = re.sub(r"[^A-Za-z0-9]+", "-", str(branch or "")).strip("-")
    clean_b = clean_b[:10].strip("-")
    if clean_b:
        return f"KLS-{clean_p}-{clean_b}"
    return f"KLS-{clean_p}"


if __name__ == "__main__":
    print(f"Hak Akses Admin : {is_admin()}")
    print(f"IP Lokal        : {get_local_ip()}")
    printers = detect_physical_printers()
    print(f"Printer Fisik   : {len(printers)} ditemukan (urut abjad)")
    for p in printers:
        jobs = get_print_jobs(p["name"])
        print(
            f"  - {p['name']} | Port: {p['port']} | Share: {p['share_name']} "
            f"| Shared: {p['shared']} | Antrian: {len(jobs)} job"
        )
