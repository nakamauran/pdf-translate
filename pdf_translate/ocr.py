"""スキャンPDF（画像だけのページ）の OCR。

rapidocr-onnxruntime を使う。pip で入るだけで外部バイナリ不要。
CPU で動く。onnxruntime が DirectML プロバイダを使える環境では
GPU を使う場合もあるが、ここでは CPU で確実に動かす（OCR は翻訳より
軽く、CPU でも実用速度のため）。

rapidocr が入っていなければ OCR は使えない扱いにし、テキストPDFの
翻訳はそのまま続ける。呼び出し側が「OCRなしで続ける」とログに出す。
"""
from __future__ import annotations


def ocr_available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401

        return True
    except Exception:
        return False


class OcrEngine:
    """RapidOCR の薄いラッパー。遅延読み込み。"""

    def __init__(self):
        self._engine = None

    def load(self) -> bool:
        if self._engine is not None:
            return True
        try:
            from rapidocr_onnxruntime import RapidOCR

            self._engine = RapidOCR()
            return True
        except Exception:
            self._engine = None
            return False

    def ocr_image_bytes(self, img_bytes: bytes) -> list[dict]:
        """画像バイト列から [{text, bbox}] を返す。bbox は画像座標 (x0,y0,x1,y1)。"""
        if not self.load():
            return []
        assert self._engine is not None
        result, _ = self._engine(img_bytes)
        out: list[dict] = []
        if not result:
            return out
        for box, text, _score in result:
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            t = (text or "").strip()
            if not t:
                continue
            out.append(
                {
                    "text": t,
                    "bbox": (float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys))),
                }
            )
        # 上から下、左から右に並べる（読み順に近づける）
        out.sort(key=lambda d: (d["bbox"][1], d["bbox"][0]))
        return out
