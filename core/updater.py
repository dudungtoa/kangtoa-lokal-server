import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import requests
from PySide6.QtCore import QThread, Signal

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _resolve_pythonw(app_dir: str) -> str:
    py_exec = os.path.join(app_dir, "venv", "Scripts", "pythonw.exe")
    if os.path.exists(py_exec):
        return py_exec
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(pyw):
            return pyw
    return exe


def parse_version(ver_str: str) -> tuple:
    clean = str(ver_str or "").strip().lstrip("vV")
    parts = clean.split("-", 1)
    nums = [int(x) for x in re.findall(r"\d+", parts[0])]
    while len(nums) < 3:
        nums.append(0)

    stage_rank = 4
    pre_num = 0
    if len(parts) > 1:
        tag = parts[1].lower()
        if "alpha" in tag:
            stage_rank = 1
        elif "beta" in tag:
            stage_rank = 2
        elif "rc" in tag:
            stage_rank = 3
        pre_nums = re.findall(r"\d+", tag)
        if pre_nums:
            pre_num = int(pre_nums[0])

    return (nums[0], nums[1], nums[2], stage_rank, pre_num)


class UpdateChecker(QThread):
    update_available = Signal(dict)
    up_to_date = Signal(str)
    check_failed = Signal(str)

    def __init__(self, version_info: dict):
        super().__init__()
        self.current_version = version_info.get("version", "0.1.0-alpha")
        self.repo = version_info.get("repo", "dudungtoa/kangtoa-lokal-server")

    def run(self):
        headers = {"User-Agent": "KLS-AutoUpdater/1.0"}
        remote_data = None

        try:
            rel_url = f"https://api.github.com/repos/{self.repo}/releases/latest"
            resp = requests.get(rel_url, headers=headers, timeout=6)
            if resp.status_code == 200:
                data = resp.json()
                tag = data.get("tag_name", "").lstrip("vV")
                if tag:
                    remote_data = {
                        "version": tag,
                        "release_notes": data.get("body") or "Pembaruan fitur dan perbaikan sistem tersedia.",
                        "url": data.get("html_url", f"https://github.com/{self.repo}/releases"),
                        "repo": self.repo,
                    }
        except Exception:
            pass

        if not remote_data:
            try:
                raw_url = f"https://raw.githubusercontent.com/{self.repo}/main/version.json"
                resp = requests.get(raw_url, headers=headers, timeout=6)
                if resp.status_code == 200:
                    data = resp.json()
                    ver = data.get("version", "")
                    if ver:
                        remote_data = {
                            "version": ver,
                            "release_notes": (
                                data.get("changelog")
                                or data.get("release_notes")
                                or "Pembaruan versi terbaru tersedia di GitHub."
                            ),
                            "url": f"https://github.com/{self.repo}",
                            "repo": self.repo,
                        }
            except Exception as e:
                self.check_failed.emit(f"Gagal memeriksa pembaruan: {e}")
                return

        if not remote_data:
            self.check_failed.emit("Tidak dapat menjangkau server pembaruan GitHub.")
            return

        if parse_version(remote_data["version"]) > parse_version(self.current_version):
            self.update_available.emit(remote_data)
        else:
            self.up_to_date.emit(self.current_version)


def run_auto_update_script(repo: str):
    app_dir = BASE_DIR
    bat_path = os.path.join(app_dir, "apply_update.bat")
    py_exec = _resolve_pythonw(app_dir)

    pip_exec = os.path.join(app_dir, "venv", "Scripts", "pip.exe")
    pip_cmd = f'"{pip_exec}" install -r requirements.txt --quiet' if os.path.exists(pip_exec) else "pip install -r requirements.txt --quiet"

    zip_url = f"https://github.com/{repo}/archive/refs/heads/main.zip"
    repo_name = repo.split("/")[-1]

    script_content = f"""@echo off
title Memperbarui KLS (KangToa Lokal Server)...
cd /d "{app_dir}"
timeout /t 2 /nobreak >nul

if exist ".git" (
    echo Mengunduh pembaruan via Git...
    git fetch origin main
    git reset --hard origin/main
) else (
    echo Mengunduh paket pembaruan dari GitHub...
    powershell -NoProfile -Command "Invoke-WebRequest -Uri '{zip_url}' -OutFile 'update_pkg.zip'; Expand-Archive -Path 'update_pkg.zip' -DestinationPath 'update_tmp' -Force; Copy-Item -Path 'update_tmp\\{repo_name}-main\\*' -Destination '.' -Recurse -Force; Remove-Item 'update_pkg.zip' -Force; Remove-Item 'update_tmp' -Recurse -Force"
)

echo Memperbarui dependensi...
{pip_cmd}

echo Menjalankan ulang KLS...
start "" "{py_exec}" main.py --relaunch
(goto) 2>nul & del "%~f0"
"""

    with open(bat_path, "w", encoding="utf-8") as f:
        f.write(script_content)

    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        cwd=app_dir,
        creationflags=0x08000000 if os.name == "nt" else 0,
    )


def run_uninstall_script():
    app_dir = BASE_DIR
    temp_dir = tempfile.gettempdir()
    bat_path = os.path.join(temp_dir, "kls_uninstall.bat")

    script_content = f"""@echo off
title Uninstall KLS - KangToa Lokal Server
timeout /t 2 /nobreak >nul

powershell -NoProfile -Command "$lnk = [Environment]::GetFolderPath('Desktop') + '\\KLS - KangToa Lokal Server.lnk'; if (Test-Path $lnk) {{ Remove-Item $lnk -Force }}"

if exist "{app_dir}" (
    rd /s /q "{app_dir}"
)

(goto) 2>nul & del "%~f0"
"""

    with open(bat_path, "w", encoding="utf-8") as f:
        f.write(script_content)

    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        cwd=temp_dir,
        creationflags=0x08000000 if os.name == "nt" else 0,
    )


def fetch_available_versions(repo: str = "dudungtoa/kangtoa-lokal-server") -> list:
    """Mengambil daftar Git Tags (terbaru di atas) via git ls-remote, fallback GitHub API & git lokal."""
    tags = set()
    flags = 0x08000000 if os.name == "nt" else 0
    remote_url = f"https://github.com/{repo}.git"

    # 1. Utamakan git ls-remote langsung ke GitHub (tidak terkena rate-limit 60/jam REST API GitHub)
    try:
        res = subprocess.run(
            ["git", "ls-remote", "--tags", remote_url],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=flags,
            timeout=10,
        )
        if res.returncode == 0 and res.stdout:
            for line in res.stdout.splitlines():
                parts = line.strip().split()
                if len(parts) < 2:
                    continue
                ref = parts[1]
                if ref.startswith("refs/tags/") and not ref.endswith("^{}"):
                    tag_name = ref[len("refs/tags/"):].strip()
                    if tag_name:
                        tags.add(tag_name)
    except Exception:
        pass

    # 2. Fallback GitHub REST API (berguna bila Git belum terpasang)
    if not tags:
        url = f"https://api.github.com/repos/{repo}/tags?per_page=100"
        headers = {"User-Agent": "KLS-AutoUpdater/1.0"}
        try:
            resp = requests.get(url, headers=headers, timeout=8)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list):
                    for item in data:
                        if item.get("name"):
                            tags.add(str(item.get("name")).strip())
        except Exception:
            pass

    # 3. Fallback repo Git lokal (fetch --tags --quiet lalu baca git tag)
    if not tags and os.path.isdir(os.path.join(BASE_DIR, ".git")):
        try:
            subprocess.run(
                ["git", "fetch", "--tags", "--force", "--quiet", "origin"],
                cwd=BASE_DIR,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                creationflags=flags,
                timeout=8,
            )
        except Exception:
            pass
        try:
            res = subprocess.run(
                ["git", "tag", "-l"],
                cwd=BASE_DIR,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=flags,
                timeout=6,
            )
            if res.returncode == 0 and res.stdout:
                for line in res.stdout.splitlines():
                    t = line.strip()
                    if t:
                        tags.add(t)
        except Exception:
            pass

    return sorted(tags, key=parse_version, reverse=True)


def spawn_relaunch_script():
    """Menjalankan ulang KLS setelah proses update/switch versi selesai di background worker."""
    py_exec = _resolve_pythonw(BASE_DIR)
    bat_path = os.path.join(tempfile.gettempdir(), "kls_relaunch.bat")
    bat_content = f"""@echo off
cd /d "{BASE_DIR}"
timeout /t 2 /nobreak >nul
start "" "{py_exec}" "{os.path.join(BASE_DIR, 'main.py')}" --relaunch
(goto) 2>nul & del "%~f0"
"""
    with open(bat_path, "w", encoding="utf-8") as f:
        f.write(bat_content)
    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        cwd=BASE_DIR,
        creationflags=0x08000000 if os.name == "nt" else 0,
        close_fds=True,
    )


class VersionOperationWorker(QThread):
    """Worker background untuk Upgrade (main) maupun Switch/Downgrade (Git Tag) dengan progres 0-100%."""

    progress = Signal(int, str)
    finished_result = Signal(bool, str)

    def __init__(self, mode: str = "update", target_tag: str = "", repo: str = "dudungtoa/kangtoa-lokal-server"):
        super().__init__()
        self.mode = mode  # "update" | "switch"
        self.target_tag = "".join(c for c in str(target_tag or "") if c.isalnum() or c in ".-_")
        self.repo = repo

    def _run_git(self, args: list, timeout: int = 45) -> subprocess.CompletedProcess:
        flags = 0x08000000 if os.name == "nt" else 0
        return subprocess.run(
            ["git"] + args,
            cwd=BASE_DIR,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=flags,
            timeout=timeout,
        )

    def _download_and_extract_zip(self, zip_url: str):
        tmp_dir = tempfile.mkdtemp(prefix="kls_upd_")
        zip_path = os.path.join(tmp_dir, "pkg.zip")
        extract_dir = os.path.join(tmp_dir, "extract")
        try:
            self.progress.emit(20, "Mengecek & mengambil data versi dari GitHub...")
            with requests.get(zip_url, headers={"User-Agent": "KLS-AutoUpdater/1.0"}, stream=True, timeout=30) as r:
                r.raise_for_status()
                total = int(r.headers.get("Content-Length") or 0)
                downloaded = 0
                with open(zip_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if not chunk:
                            continue
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            pct = 20 + int((downloaded / total) * 35)
                            self.progress.emit(min(55, pct), "Mengunduh & memindahkan ke versi target...")

            self.progress.emit(60, "Mengunduh & memindahkan ke versi target...")
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(extract_dir)

            subdirs = [
                os.path.join(extract_dir, d)
                for d in os.listdir(extract_dir)
                if os.path.isdir(os.path.join(extract_dir, d))
            ]
            src_root = subdirs[0] if subdirs else extract_dir
            skip_names = {"venv", ".git", "config.json", "__pycache__"}
            for name in os.listdir(src_root):
                if name in skip_names:
                    continue
                src_item = os.path.join(src_root, name)
                dst_item = os.path.join(BASE_DIR, name)
                if os.path.isdir(src_item):
                    shutil.copytree(src_item, dst_item, dirs_exist_ok=True)
                else:
                    shutil.copy2(src_item, dst_item)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def run(self):
        try:
            if self.mode == "switch" and not self.target_tag:
                self.finished_result.emit(False, "Tag versi tujuan tidak valid.")
                return

            has_git = os.path.isdir(os.path.join(BASE_DIR, ".git"))
            self.progress.emit(15, "Mengecek & mengambil data versi dari GitHub...")

            if has_git:
                if self.mode == "switch":
                    fetch_res = self._run_git(["fetch", "--tags", "--force", "origin"], timeout=45)
                else:
                    fetch_res = self._run_git(["fetch", "origin", "main"], timeout=45)
                if fetch_res.returncode != 0:
                    err = (fetch_res.stderr or fetch_res.stdout).strip().splitlines()[:1]
                    self.finished_result.emit(
                        False,
                        f"Gagal mengambil data dari GitHub: {err[0] if err else 'git fetch gagal'}",
                    )
                    return

                self.progress.emit(45, "Mengunduh & memindahkan ke versi target...")
                if self.mode == "switch":
                    sw_res = self._run_git(["checkout", "-f", self.target_tag], timeout=30)
                else:
                    sw_res = self._run_git(["reset", "--hard", "origin/main"], timeout=30)
                if sw_res.returncode != 0:
                    err = (sw_res.stderr or sw_res.stdout).strip().splitlines()[:1]
                    self.finished_result.emit(
                        False,
                        f"Gagal memindahkan versi: {err[0] if err else 'git checkout/reset gagal'}",
                    )
                    return
                self.progress.emit(65, "Mengunduh & memindahkan ke versi target...")
            else:
                if self.mode == "switch":
                    zip_url = f"https://github.com/{self.repo}/archive/refs/tags/{self.target_tag}.zip"
                else:
                    zip_url = f"https://github.com/{self.repo}/archive/refs/heads/main.zip"
                self._download_and_extract_zip(zip_url)

            self.progress.emit(80, "Memverifikasi file & dependensi aplikasi...")
            if not os.path.exists(os.path.join(BASE_DIR, "main.py")):
                self.finished_result.emit(False, "Verifikasi gagal: file main.py tidak ditemukan.")
                return

            req_path = os.path.join(BASE_DIR, "requirements.txt")
            if os.path.exists(req_path):
                pip_exec = os.path.join(BASE_DIR, "venv", "Scripts", "pip.exe")
                cmd = (
                    [pip_exec, "install", "-r", req_path, "--quiet"]
                    if os.path.exists(pip_exec)
                    else [sys.executable, "-m", "pip", "install", "-r", req_path, "--quiet"]
                )
                flags = 0x08000000 if os.name == "nt" else 0
                try:
                    subprocess.run(
                        cmd,
                        cwd=BASE_DIR,
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        creationflags=flags,
                        timeout=90,
                    )
                except Exception:
                    pass

            self.progress.emit(92, "Memverifikasi file & dependensi aplikasi...")
            self.progress.emit(100, "Selesai! Versi berhasil diperbarui.")
            self.finished_result.emit(True, "Selesai! Versi berhasil diperbarui.")
        except Exception as e:
            self.finished_result.emit(False, f"Proses gagal: {e}")


def run_version_switch_script(target_tag: str, repo: str = "dudungtoa/kangtoa-lokal-server"):
    """Membuat dan menjalankan skrip batch sementara untuk pindah/downgrade ke tag GitHub tertentu."""
    safe_tag = "".join(c for c in str(target_tag) if c.isalnum() or c in ".-_")
    if not safe_tag:
        return

    py_exec = _resolve_pythonw(BASE_DIR)
    zip_url = f"https://github.com/{repo}/archive/refs/tags/{safe_tag}.zip"
    pip_exec = os.path.join(BASE_DIR, "venv", "Scripts", "pip.exe")
    pip_cmd = f'"{pip_exec}" install -r requirements.txt --quiet' if os.path.exists(pip_exec) else "pip install -r requirements.txt --quiet"

    bat_content = f"""@echo off
cd /d "{BASE_DIR}"
timeout /t 2 /nobreak >nul
if exist ".git" (
    git fetch --tags --force origin
    git checkout -f {safe_tag}
) else (
    powershell -NoProfile -Command "Invoke-WebRequest -Uri '{zip_url}' -OutFile 'switch_pkg.zip'; Expand-Archive -Path 'switch_pkg.zip' -DestinationPath 'switch_tmp' -Force; $sub = Get-ChildItem 'switch_tmp' -Directory | Select-Object -First 1; if ($sub) {{ Copy-Item -Path ($sub.FullName + '\\*') -Destination '.' -Recurse -Force }}; Remove-Item 'switch_pkg.zip' -Force; Remove-Item 'switch_tmp' -Recurse -Force"
)
{pip_cmd}
start "" "{py_exec}" "{os.path.join(BASE_DIR, 'main.py')}" --relaunch
(goto) 2>nul & del "%~f0"
"""
    bat_path = os.path.join(tempfile.gettempdir(), "kls_switch_version.bat")
    with open(bat_path, "w", encoding="utf-8") as f:
        f.write(bat_content)

    subprocess.Popen(
        ["cmd.exe", "/c", bat_path],
        creationflags=0x08000000 if os.name == "nt" else 0,
        close_fds=True,
    )
