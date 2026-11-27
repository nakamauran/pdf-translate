"""環境診断。GPU が使えないときの切り分け用.

使い方:
  python diagnose.py

注意:
- 仮想環境（.venv）を有効化してから実行すること。
- 初回は torch の読み込みに数十秒かかる場合がある。
- transformers は import せず、バージョンだけ metadata で見る
  （import 時の依存チェックで長く止まる場合があるため）。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> int:
    print("診断中です。初回は torch の読み込みで数十秒かかる場合があります...", flush=True)
    from pdf_translate import devices as devices_mod
    from pdf_translate import fonts as fonts_mod

    info = devices_mod.describe_devices()
    print(f"Python: {info['python']}")
    print(f"環境: {info['platform']}")
    print(f"torch: {info['torch'] or '未インストール'} (CUDA {info['torch_cuda_version'] or '-'})")
    print(f"torch-directml: {info['torch_directml'] or '未インストール'}")
    print(f"transformers: {info['transformers'] or '未インストール'}")
    print(f"PyMuPDF: {info['pymupdf'] or '未インストール'}")
    print(f"RapidOCR: {info['rapidocr'] or '未インストール（スキャンPDFの翻訳には必要）'}")
    print(f"日本語フォント: {fonts_mod.find_japanese_font() or '見つかりません'}")
    print(f"利用可能なデバイス: {info['available']}")
    print(f"検出されたデバイス: {info['detected']}")
    print(f"CUDA が使える: {info['cuda']}")
    print(f"DirectML が使える: {info['directml']}")
    if not info["cuda"]:
        print(f"nvidia-smi: {info.get('nvidia_smi') or '実行できませんでした'}")
        if info.get("cuda_init_error"):
            print(f"CUDA 初期化エラー: {info['cuda_init_error']}")
    if info["detected"] == "cpu":
        print("")
        print("GPU が検出されませんでした。確認すること:")
        print("  - 仮想環境が有効化されているか（プロンプトの先頭に (.venv) があるか）")
        print("  - CUDA の場合: requirements-gpu-cuda.txt（cu128）で torch を入れたか")
        print("    （cu121 は Python 3.14 には wheel が無く失敗します）")
        print("  - DirectML の場合: requirements-gpu-directml.txt で torch-directml を入れたか")
        print("  - Python は 3.13 推奨です（py --version で確認）")
        print("  - torch の CUDA 版が入っているのに CUDA が使えない場合、原因はドライバ側。")
        print("    nvidia-smi が実行できない → NVIDIA ドライバが入っていない。")
        print("    CUDA 12.8 にはドライバ 572.60 以降が必要。")
        print("    ドライバが古い場合は NVIDIA のサイトか GeForce Experience で更新する。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
