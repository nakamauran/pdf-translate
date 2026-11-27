"""翻訳の分割・判定ロジックのテスト（モデル不要）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pdf_translate.translator import is_translatable, split_long_text


def test_short_text_not_split():
    assert split_long_text("Hello world.") == ["Hello world."]


def test_long_text_split_by_sentence():
    text = "First sentence here. Second sentence here. Third sentence here. Fourth sentence here."
    chunks = split_long_text(text, max_chars=40)
    assert len(chunks) >= 2
    assert "".join(chunks).replace(" ", "") != ""
    # 分割しても文が消えない
    joined = " ".join(chunks)
    for word in ["First", "Second", "Third", "Fourth"]:
        assert word in joined


def test_empty():
    assert split_long_text("") == []
    assert split_long_text("   ") == []


def test_is_translatable():
    assert is_translatable("Hello world")
    assert is_translatable("Chapter 1: Introduction")
    assert not is_translatable("12345")
    assert not is_translatable("---")
    assert not is_translatable("")
    assert not is_translatable("   ")
