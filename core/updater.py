import os
import re
import subprocess
import sys
import tempfile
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
    """Mengambil daftar Git Tags dari repositori GitHub (terbaru di atas)."""
    url = f"https://api.github.com/repos/{repo}/tags"
    headers = {"User-Agent": "KLS-AutoUpdater/1.0"}
    try:
        resp = requests.get(url, headers=headers, timeout=8)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list):
                return [str(item.get("name")) for item in data if item.get("name")]
    except Exception:
        pass
    return []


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
    git fetch --tags origin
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
