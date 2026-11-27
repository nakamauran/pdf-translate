"""PDF翻訳 — CLI版.

使い方:
  python -m pdf_translate.translate input.pdf -o output_ja.pdf
  python -m pdf_translate.translate input.pdf --model nllb-200-distilled-600M --device cuda -o output_ja.pdf
  python -m pdf_translate.translate input.pdf --no-ocr -o output_ja.pdf
  python -m pdf_translate.translate input.pdf --save-txt -o output_ja.pdf
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .ocr import OcrEngine
from .pdf import translate_pdf
from .translator import DEFAULT_MODEL, MODEL_CHOICES, Translator


def run_translation(
    input_path: Path,
    output_path: Path,
    model_name: str = DEFAULT_MODEL,
    device_requested: str = "auto",
    ocr_enabled: bool = True,
    save_txt: bool = False,
    log_fn=None,
) -> int:
    log = log_fn or (lambda m: print(m, flush=True))
    if not input_path.is_file():
        print(f"入力PDFが見つかりません: {input_path}", file=sys.stderr)
        return 2
    if input_path.suffix.lower() != ".pdf":
        print(f"入力は PDF を指定してください: {input_path}", file=sys.stderr)
        return 2
    output_path.parent.mkdir(parents=True, exist_ok=True)
    save_txt_path = output_path.with_suffix(".txt") if save_txt else None

    translator = Translator(model_name=model_name, device_requested=device_requested, log_fn=log)
    ocr_engine = OcrEngine() if ocr_enabled else None
    try:
        stats = translate_pdf(
            input_path=input_path,
            output_path=output_path,
            translator=translator,
            ocr_enabled=ocr_enabled,
            ocr_engine=ocr_engine,
            save_txt_path=save_txt_path,
            log_fn=log,
        )
    except Exception as e:
        print(f"エラー: 翻訳に失敗しました: {e}", file=sys.stderr)
        return 1
    log(f"保存しました: {output_path}（{stats['pages']}ページ）")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="PDFをローカルで英→日に翻訳する（レイアウト維持）")
    p.add_argument("input", type=Path, help="入力PDF")
    p.add_argument("-o", "--output", type=Path, default=None, help="出力PDF（省略時は 入力名_ja.pdf）")
    p.add_argument("--model", choices=MODEL_CHOICES, default=DEFAULT_MODEL, help=f"翻訳モデル（既定: {DEFAULT_MODEL}）")
    p.add_argument("--device", choices=["auto", "cuda", "directml", "cpu"], default="auto", help="デバイス（既定: auto）")
    p.add_argument("--no-ocr", action="store_true", help="スキャンPDFのOCRをしない")
    p.add_argument("--save-txt", action="store_true", help="翻訳文テキスト（.txt）も保存する")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = p.parse_args(argv)
    output = args.output or args.input.with_name(f"{args.input.stem}_ja.pdf")
    return run_translation(
        input_path=args.input,
        output_path=output,
        model_name=args.model,
        device_requested=args.device,
        ocr_enabled=not args.no_ocr,
        save_txt=args.save_txt,
    )


if __name__ == "__main__":
    raise SystemExit(main())
