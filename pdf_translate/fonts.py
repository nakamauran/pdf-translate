"""日本語フォントの探索とサブセット化.

PyMuPDF は日本語フォントを内蔵していないため、翻訳文の挿入には
システムに入っている日本語フォントのファイルが必要。
Windows なら游ゴシック / MS ゴシック、Linux なら Noto Sans CJK JP を探す。
見つからなければ None を返し、呼び出し側が分かるエラーを出す。

サブセット化:
- 日本語フォント（TTC）は丸ごと埋め込むと 10MB 超になる
  （NotoSansCJK-Regular.ttc は約19MB）。
  使う文字だけに絞った TTF を作れば、出力PDFは 100KB 前後になる。
- fontTools が入っていればサブセット化し、無ければ丸ごと埋め込む
  （フォールバック。fontTools が無くても翻訳は動く）。
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

# 優先順位順。TTC も PyMuPDF は fontfile として読める。
_CANDIDATES = [
    # Windows
    r"C:\Windows\Fonts\YuGothM.ttc",
    r"C:\Windows\Fonts\YuGothR.ttc",
    r"C:\Windows\Fonts\msgothic.ttc",
    r"C:\Windows\Fonts\meiryo.ttc",
    # Linux (Noto Sans CJK JP)
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    # macOS
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/Library/Fonts/Arial Unicode.ttf",
]


def find_japanese_font(preferred: str | None = None) -> str | None:
    """使える日本語フォントのパスを返す。無ければ None。"""
    if preferred:
        p = Path(preferred)
        if p.is_file():
            return str(p)
    for cand in _CANDIDATES:
        if os.path.isfile(cand):
            return cand
    env = os.environ.get("PDF_TRANSLATE_FONT")
    if env and os.path.isfile(env):
        return env
    return None


def list_candidates() -> list[str]:
    return [c for c in _CANDIDATES if os.path.isfile(c)]


def subset_font_for_texts(font_path: str, texts: list[str]) -> str | None:
    """翻訳文で使う文字だけに絞った一時 TTF を作る。失敗時は None。

    戻り値のパスは呼び出し側が PDF 保存後に消すこと。
    fontTools が無い、TTC の中身が読めない、文字が無い、などの場合は
    None を返し、呼び出し側は元のフォントを丸ごと使う。
    """
    chars = set()
    for t in texts:
        chars.update(t)
    # 数字・句読点・空白も入れておく（訳文に混ざるため）
    chars.update("0123456789.,;:!?()[]{}<>\"'/-_=+*&%$#@ \n\t")
    if not chars:
        return None
    try:
        from fontTools import subset
        from fontTools.ttLib import TTCollection, TTFont
    except Exception:
        return None
    try:
        text = "".join(sorted(chars))
        if str(font_path).lower().endswith(".ttc"):
            collection = TTCollection(font_path)
            font = None
            for f in collection.fonts:
                try:
                    name = f["name"].getDebugName(1) or ""
                except Exception:
                    name = ""
                if "JP" in name and "Mono" not in name:
                    font = f
                    break
            if font is None:
                font = collection.fonts[0]
        else:
            font = TTFont(font_path)
        options = subset.Options()
        options.no_hinting = True
        options.desubroutinize = True
        options.name_IDs = []
        subsetter = subset.Subsetter(options=options)
        subsetter.populate(text=text)
        subsetter.subset(font)
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".ttf", prefix="pdf_translate_font_")
        tmp.close()
        font.save(tmp.name)
        return tmp.name
    except Exception:
        return None
