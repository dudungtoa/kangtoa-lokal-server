import copy
import json
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
VERSION_FILE = os.path.join(BASE_DIR, "version.json")

DEFAULT_CONFIG = {
    "first_run": True,
    "theme": "dark",
    "start_minimized_pill": False,
    "pill_pos": [100, 80],
    "main_pos": [160, 100],
    "ping_target": "1.1.1.1",
    "ping_interval_sec": 3,
    "branch_name": "KANTOR-UTAMA",
    "auto_unshare_on_exit": True,
    "last_shared_printers": [],
    "printer_setup_mode": "auto",
    "last_setup_mode": "",
    "last_setup_status": "",
    "last_setup_time": "",
    "last_setup_boot_id": "",
    "speedtest_history": [],
}


def load_version_info() -> dict:
    if os.path.exists(VERSION_FILE):
        try:
            with open(VERSION_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "app_name": "KLS (KangToa Lokal Server)",
        "version": "0.1.0-alpha",
        "repo": "dudungtoa/kangtoa-lokal-server",
        "developer_url": "https://dudungtoa.github.io/my-cv/",
    }


def load_config() -> dict:
    if not os.path.exists(CONFIG_FILE):
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        save_config(cfg)
        return cfg
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        merged = copy.deepcopy(DEFAULT_CONFIG)
        if isinstance(data, dict):
            merged.update(data)
        return merged
    except Exception:
        return copy.deepcopy(DEFAULT_CONFIG)


def save_config(config: dict) -> None:
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Gagal menyimpan konfigurasi: {e}")


def add_speedtest_record(record: dict) -> list:
    cfg = load_config()
    history = cfg.get("speedtest_history", [])
    record["timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    history.insert(0, record)
    cfg["speedtest_history"] = history[:20]
    save_config(cfg)
    return cfg["speedtest_history"]
