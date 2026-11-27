"""フォント探索と OCR 可用性のテスト。"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pdf_translate import fonts as fonts_mod
from pdf_translate.ocr import OcrEngine, ocr_available


def test_find_japanese_font():
    font = fonts_mod.find_japanese_font()
    if font is None:
        pytest.skip("日本語フォントが入っていない環境")
    assert Path(font).is_file()


def test_ocr_engine_without_package_returns_empty():
    # rapidocr が無ければ load() は False、ocr は空リスト（例外を出さない）
    eng = OcrEngine()
    if not ocr_available():
        assert eng.load() is False
        assert eng.ocr_image_bytes(b"") == []
