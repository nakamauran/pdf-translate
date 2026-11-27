"""設定保存のテスト。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pdf_translate import config as c


def test_save_load_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "config_path", lambda: tmp_path / "config.json")
    c.save_settings({"model": "opus-mt-en-jap", "device": "auto", "ocr": True, "save_txt": False})
    loaded = c.load_settings()
    assert loaded["model"] == "opus-mt-en-jap"
    assert loaded["device"] == "auto"
    assert loaded["ocr"] is True
