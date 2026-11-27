"""レイアウト維持のテスト（スタブ翻訳を使うため翻訳モデルは不要）。"""
import os
import sys
from pathlib import Path

import fitz
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pdf_translate import fonts as fonts_mod  # noqa: E402
from pdf_translate.pdf import extract_text_blocks, translate_pdf  # noqa: E402

pytestmark = pytest.mark.skipif(
    fonts_mod.find_japanese_font() is None, reason="日本語フォントが入っていない環境"
)


def make_sample_pdf(path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Introduction", fontsize=16)
    page.insert_text((72, 140), "This is a sample document for translation.", fontsize=11)
    page.insert_text((72, 160), "It has two paragraphs and a table-like line.", fontsize=11)
    page.insert_text((72, 200), "Conclusion: the layout should be preserved.", fontsize=11)
    rect = fitz.Rect(72, 230, 200, 280)
    page.draw_rect(rect, color=(1, 0, 0), fill=(1, 0, 0))
    doc.save(str(path))
    doc.close()


class StubTranslator:
    # 原文を含まない訳文を返す（原文が消えたかの判定のため）
    def translate_texts(self, texts, batch_size=8):
        return ["[YAKU]日本語訳文" for _ in texts]


def test_extract_blocks(tmp_path):
    pdf = tmp_path / "sample.pdf"
    make_sample_pdf(pdf)
    doc = fitz.open(str(pdf))
    blocks = extract_text_blocks(doc[0])
    doc.close()
    assert len(blocks) >= 3
    assert any("Introduction" in b["text"] for b in blocks)
    assert any("sample document" in b["text"] for b in blocks)


def test_translate_preserves_layout(tmp_path):
    src = tmp_path / "sample.pdf"
    out = tmp_path / "sample_ja.pdf"
    make_sample_pdf(src)
    stats = translate_pdf(src, out, StubTranslator(), ocr_enabled=False, log_fn=lambda m: None)
    assert stats["pages"] == 1
    assert stats["blocks"] >= 3
    assert out.is_file()
    doc = fitz.open(str(out))
    assert len(doc) == 1
    text = doc[0].get_text()
    drawings = doc[0].get_drawings()
    doc.close()
    assert "[YAKU]" in text
    assert "This is a sample document" not in text
    assert len(drawings) >= 1


def test_translate_with_txt(tmp_path):
    src = tmp_path / "sample.pdf"
    out = tmp_path / "sample_ja.pdf"
    txt = tmp_path / "sample_ja.txt"
    make_sample_pdf(src)
    translate_pdf(src, out, StubTranslator(), ocr_enabled=False, save_txt_path=txt, log_fn=lambda m: None)
    assert txt.is_file()
    content = txt.read_text(encoding="utf-8")
    assert "[YAKU]" in content


def test_output_is_small_with_subset_font(tmp_path):
    # サブセット化により出力PDFが軽くなること
    pytest.importorskip("fontTools")
    src = tmp_path / "sample.pdf"
    out = tmp_path / "sample_ja.pdf"
    make_sample_pdf(src)
    translate_pdf(src, out, StubTranslator(), ocr_enabled=False, log_fn=lambda m: None)
    size = os.path.getsize(out)
    assert size < 1_000_000, f"output too big: {size} bytes"


def test_ocr_scanned_page(tmp_path):
    pytest.importorskip("rapidocr_onnxruntime")
    # 画像だけのPDF（文字を画像化して貼る）を作る
    src_doc = fitz.open()
    p = src_doc.new_page(width=595, height=842)
    p.insert_text((72, 100), "Hello world.", fontsize=20)
    p.insert_text((72, 140), "This is a scanned page.", fontsize=16)
    pix = p.get_pixmap(dpi=200)
    img_doc = fitz.open()
    pg = img_doc.new_page(width=595, height=842)
    pg.insert_image(fitz.Rect(0, 0, 595, 842), pixmap=pix)
    src = tmp_path / "scan.pdf"
    img_doc.save(str(src))
    out = tmp_path / "scan_ja.pdf"
    stats = translate_pdf(src, out, StubTranslator(), ocr_enabled=True, log_fn=lambda m: None)
    assert stats["ocr_pages"] == 1
    doc = fitz.open(str(out))
    text = doc[0].get_text()
    doc.close()
    assert "[YAKU]" in text
