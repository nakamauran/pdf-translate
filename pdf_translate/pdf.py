"""PDF のレイアウトを保ったまま翻訳する本体.

方針（PyMuPDF）:
- 文字PDF: ページ内のテキストブロックを抜き出し、段落ごとに訳す。
  元の場所に赤枠（redact）で原文を消し、同じ矩形に日本語を入れる。
  画像・図・線は redact の対象外のためそのまま残る。
  日本語は元のフォントサイズから始め、矩形に収まらなければ
  少しずつ小さくする（最小 6pt）。それでも収まらない場合は
  警告をログに出し、入る分だけ入れる。
- スキャンPDF（文字が無いページ）: ページを画像化して OCR し、
  OCR の矩形に白い下地を敷いて日本語を重ねる。
  テキストがあるページでは OCR は走らせない（2重翻訳を防ぐため）。
  埋め込み画像の中の文字は対象外。

処理は2段階:
  1) 全ページの翻訳を先に済ませ、訳文で使う文字を集める。
  2) 日本語フォントを使う文字だけに絞って（サブセット化）から、
     各ページに redact + 日本語挿入をする。
  サブセット化しないと TTC フォントが丸ごと埋め込まれ、
  出力PDFが 10MB を超えるため。

制限:
- 太字・斜体は区別せず、すべて通常の日本語フォントで入れる。
- 表の中の文字もブロック単位で訳すため、セルの罫線は残るが
  日本語がセルからはみ出す場合はフォントが小さくなる。
- 縦書き・数式・特殊記号の多いページは崩れる場合がある。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import fitz  # PyMuPDF

from . import fonts as fonts_mod
from .ocr import OcrEngine
from .translator import Translator, is_translatable

MIN_FONTSIZE = 6.0


def merge_block_lines(block: dict) -> tuple[str, float]:
    """1ブロックの行を段落文にまとめる。戻り値: (文, 最大フォントサイズ)。"""
    lines_text: list[str] = []
    max_size = 0.0
    for line in block.get("lines", []):
        parts: list[str] = []
        for span in line.get("spans", []):
            t = span.get("text", "")
            if t:
                parts.append(t)
            try:
                max_size = max(max_size, float(span.get("size", 0) or 0))
            except Exception:
                pass
        line_text = "".join(parts).strip()
        if line_text:
            lines_text.append(line_text)
    if not lines_text:
        return "", max_size
    out = lines_text[0]
    for nxt in lines_text[1:]:
        if out.endswith("-"):
            out = out[:-1] + nxt
        else:
            out = out + " " + nxt
    out = re.sub(r"\s+", " ", out).strip()
    return out, max_size


def extract_text_blocks(page: "fitz.Page") -> list[dict]:
    """ページから翻訳対象のブロックを抜き出す。"""
    d = page.get_text("dict")
    blocks: list[dict] = []
    for b in d.get("blocks", []):
        if b.get("type", 0) != 0:
            continue
        text, size = merge_block_lines(b)
        if not text or not is_translatable(text):
            continue
        bbox = b.get("bbox")
        if not bbox:
            continue
        rect = fitz.Rect(bbox)
        if rect.width < 3 or rect.height < 3:
            continue
        blocks.append({"text": text, "bbox": rect, "size": size or 11.0})
    return blocks


def _insert_fitted(page: "fitz.Page", rect: "fitz.Rect", text: str, fontfile: str, start_size: float) -> float:
    """矩形に収まる最大フォントサイズで日本語を入れる。使ったサイズを返す。"""
    size = max(MIN_FONTSIZE, min(start_size, 16.0))
    while size >= MIN_FONTSIZE:
        rc = page.insert_textbox(
            rect,
            text,
            fontname="jp",
            fontfile=fontfile,
            fontsize=size,
            color=(0, 0, 0),
            align=0,
        )
        if rc >= 0:
            return size
        size -= 0.5
    page.insert_textbox(
        rect, text, fontname="jp", fontfile=fontfile, fontsize=MIN_FONTSIZE, color=(0, 0, 0), align=0
    )
    return MIN_FONTSIZE


def translate_pdf(
    input_path: Path,
    output_path: Path,
    translator: Translator,
    ocr_enabled: bool = True,
    ocr_engine: OcrEngine | None = None,
    font_path: str | None = None,
    save_txt_path: Path | None = None,
    log_fn=None,
) -> dict:
    """PDF全体を翻訳して output_path に保存する。統計を返す。"""
    log = log_fn or (lambda m: None)
    font = font_path or fonts_mod.find_japanese_font()
    if not font:
        raise RuntimeError(
            "日本語フォントが見つかりません。Windows なら游ゴシック/MSゴシック、"
            "Linux なら Noto Sans CJK JP を入れるか、環境変数 PDF_TRANSLATE_FONT で指定してください。"
        )
    log(f"日本語フォント: {font}")

    doc = fitz.open(str(input_path))
    total_pages = len(doc)

    # ---- 第1段階: 全ページの翻訳を済ませる ----
    plans: list[dict] = []
    all_translated: list[str] = []
    total_blocks = 0
    ocr_pages = 0
    for pno in range(total_pages):
        page = doc[pno]
        log(f"--- {pno + 1}/{total_pages} ページ ---")
        blocks = extract_text_blocks(page)
        if blocks:
            texts = [b["text"] for b in blocks]
            translated = translator.translate_texts(texts)
            total_blocks += len(blocks)
            all_translated.extend(translated)
            plans.append({"page": pno, "kind": "text", "blocks": blocks, "translated": translated})
            log(f"  テキストブロック {len(blocks)} 件を翻訳しました")
            continue
        if not ocr_enabled:
            log("  文字が無いページです（OCRオフのためスキップ）")
            plans.append({"page": pno, "kind": "empty", "note": "文字なし"})
            continue
        engine = ocr_engine or OcrEngine()
        if not engine.load():
            log("  文字が無いページです（OCRが使えないためスキップ。rapidocr-onnxruntime を入れると翻訳できます）")
            plans.append({"page": pno, "kind": "empty", "note": "文字なし・OCRなし"})
            continue
        ocr_pages += 1
        log("  文字が無いため OCR で読み取ります")
        pix = page.get_pixmap(dpi=200)
        img_bytes = pix.tobytes("png")
        zoom = 200 / 72.0
        items = engine.ocr_image_bytes(img_bytes)
        ocr_texts = [it["text"] for it in items if is_translatable(it["text"])]
        if not ocr_texts:
            log("  OCRで文字が見つかりませんでした")
            plans.append({"page": pno, "kind": "empty", "note": "OCRで文字なし"})
            continue
        translated = translator.translate_texts(ocr_texts)
        all_translated.extend(translated)
        plans.append(
            {"page": pno, "kind": "ocr", "items": items, "translated": translated, "zoom": zoom}
        )
        log(f"  OCR {len(ocr_texts)} 件を翻訳しました")

    # ---- フォントのサブセット化（使う文字だけに絞る） ----
    use_font = font
    tmp_font: str | None = None
    subset = fonts_mod.subset_font_for_texts(font, all_translated)
    if subset:
        tmp_font = subset
        use_font = subset
        log("日本語フォントをサブセット化しました")
    else:
        log("日本語フォントは丸ごと埋め込みます（fontTools が無いか、サブセット化に失敗しました）")

    # ---- 第2段階: 各ページに redact + 日本語挿入 ----
    overflow_blocks = 0
    txt_lines: list[str] = []
    for plan in plans:
        page = doc[plan["page"]]
        pno = plan["page"]
        if plan["kind"] == "text":
            blocks = plan["blocks"]
            translated = plan["translated"]
            for b in blocks:
                page.add_redact_annot(b["bbox"], fill=(1, 1, 1))
            try:
                page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)
            except TypeError:
                page.apply_redactions()
            for b, ja in zip(blocks, translated):
                used = _insert_fitted(page, b["bbox"], ja, use_font, b["size"])
                if used <= MIN_FONTSIZE + 0.01:
                    overflow_blocks += 1
                    log(f"  注意: {pno + 1}ページの1ブロックが矩形に収まりきりませんでした（最小フォントで入れました）")
                txt_lines.append(f"[p{pno + 1}] {ja}")
        elif plan["kind"] == "ocr":
            zoom = plan["zoom"]
            ti = 0
            for it in plan["items"]:
                if not is_translatable(it["text"]):
                    continue
                ja = plan["translated"][ti]
                ti += 1
                x0, y0, x1, y1 = it["bbox"]
                rect = fitz.Rect(x0 / zoom, y0 / zoom, x1 / zoom, y1 / zoom)
                rect = fitz.Rect(rect.x0 - 1, rect.y0 - 1, rect.x1 + 1, rect.y1 + 1)
                page.draw_rect(rect, color=(1, 1, 1), fill=(1, 1, 1))
                h = max(6.0, rect.height)
                _insert_fitted(page, rect, ja, use_font, h * 0.9)
                txt_lines.append(f"[p{pno + 1}] {ja}")
        else:
            txt_lines.append(f"[p{pno + 1}] （{plan.get('note', '文字なし')}）")

    # doc.subset_fonts() は TTC 由来のフォントでエラーになる場合があるため使わない
    doc.save(str(output_path), garbage=3, deflate=True)
    doc.close()
    # 一時フォントは保存後に消す
    if tmp_font:
        try:
            os.unlink(tmp_font)
        except Exception:
            pass

    if save_txt_path is not None:
        save_txt_path.write_text("\n".join(txt_lines) + "\n", encoding="utf-8")
        log(f"翻訳文テキストも保存しました: {save_txt_path}")

    stats = {
        "pages": total_pages,
        "blocks": total_blocks,
        "ocr_pages": ocr_pages,
        "overflow_blocks": overflow_blocks,
    }
    log(f"完了: {total_pages}ページ、ブロック {total_blocks}件、OCRページ {ocr_pages}ページ")
    if overflow_blocks:
        log(f"注意: {overflow_blocks}件は矩形に収まりきらず最小フォントで入れました")
    return stats
