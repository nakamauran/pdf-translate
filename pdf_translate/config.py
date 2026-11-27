"""設定の保存・読み込み.

- 保存先: ~/.pdf-translate/config.json
  （Windows なら C:\\Users\\<名前>\\.pdf-translate\\config.json）
- モデル・デバイス・OCR・テキスト保存などの前回の設定を残す。
  トークン類は使わない（翻訳モデルは Hugging Face の公開モデルのため
  ログイン不要。初回だけモデルをダウンロードする）。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

CONFIG_DIR_NAME = ".pdf-translate"
CONFIG_FILE_NAME = "config.json"


def config_path() -> Path:
    return Path.home() / CONFIG_DIR_NAME / CONFIG_FILE_NAME


def _read_config() -> dict:
    try:
        data = json.loads(config_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_config(data: dict) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except Exception:
        pass
    return path


def load_settings() -> dict:
    data = _read_config()
    return data.get("settings", {}) if isinstance(data.get("settings"), dict) else {}


def save_settings(settings: dict) -> Path:
    data = _read_config()
    data["settings"] = dict(settings)
    return _write_config(data)
