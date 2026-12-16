import json
import os
from datetime import datetime

CONFIG_FILE = "config.json"
VERSION_FILE = "version.json"

DEFAULT_CONFIG = {
    "first_run": True,
    "theme": "dark",
    "start_minimized_pill": False,
    "pill_pos": [100, 80],
    "main_pos": [160, 100],
    "ping_target": "1.1.1.1",
    "ping_interval_sec": 3,
    "branch_name": "KANTOR-UTAMA",
    "speedtest_history": []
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
        "developer_url": "https://dudungtoa.github.io/my-cv/"
    }


def load_config() -> dict:
    if not os.path.exists(CONFIG_FILE):
        save_config(DEFAULT_CONFIG)
        return DEFAULT_CONFIG.copy()
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        merged = DEFAULT_CONFIG.copy()
        merged.update(data)
        return merged
    except Exception:
        return DEFAULT_CONFIG.copy()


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