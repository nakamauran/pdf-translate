# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: PDF翻訳を Windows exe 化する.

使い方: build_exe.bat をダブルクリックするか、PowerShell で
    .\\build_exe.ps1 [-Provider cuda|directml|cpu]
を実行する。手動なら pyinstaller pdf-translate.spec。

出来上がりは onedir 形式: dist\\pdf-translate\\pdf-translate.exe と
同じフォルダ内の DLL・データ一式。exe だけコピーしても動かない。
onedir の理由: torch だけで数GBになるため、onefile にすると起動の
たびに全展開して数分かかる。onedir なら展開不要で起動が速い。

翻訳モデル（opus-mt 約300MB / nllb 約1.2GB）は同梱しない。
初回起動時に Hugging Face のキャッシュへダウンロードされる。

exe に入るのは、ビルドした venv に入っているものだけ。
CUDA 版の exe を作るには CUDA 版の venv で、
DirectML 版は DirectML 版の venv でビルドすること。
"""
from PyInstaller.utils.hooks import collect_all

import importlib.util
import os
from pathlib import Path

datas = []
binaries = []
hiddenimports = [
    "pdf_translate",
    "pdf_translate.translate",
    "pdf_translate.gui",
    "pdf_translate.devices",
    "pdf_translate.config",
    "pdf_translate.translator",
    "pdf_translate.pdf",
    "pdf_translate.ocr",
    "pdf_translate.fonts",
    "torch",
    "torch_directml",
    "transformers",
    "sentencepiece",
    "sacremoses",
    "fitz",
    "PyMuPDF",
    "rapidocr_onnxruntime",
    "onnxruntime",
    "PIL",
    "numpy",
    "huggingface_hub",
    "safetensors",
    "tqdm",
    "requests",
    "filelock",
    "packaging",
    "yaml",
    "tkinter",
]

for _pkg in ("torch",):
    try:
        _datas, _binaries, _hidden = collect_all(_pkg)
    except Exception as _exc:  # noqa: BLE001
        print(f"[警告] {_pkg} の回収に失敗しました: {_exc}")
        continue
    datas += _datas
    binaries += _binaries
    hiddenimports += _hidden


def _collect_nvidia_dlls(locations=None):
    if locations is None:
        try:
            _nv_spec = importlib.util.find_spec("nvidia")
            locations = getattr(_nv_spec, "submodule_search_locations", None)
        except Exception:
            locations = None
    dlls = []
    if not locations:
        return dlls
    for _base in locations:
        if not os.path.isdir(_base):
            continue
        for _root, _dirs, _files in os.walk(_base):
            if "bin" not in Path(_root).parts:
                continue
            for _name in _files:
                if _name.lower().endswith(".dll"):
                    dlls.append((os.path.join(_root, _name), "."))
    return dlls


def _is_torch_cuda_build():
    try:
        import torch

        return bool(torch.version.cuda)
    except Exception:
        return False


try:
    _nvidia_dlls = _collect_nvidia_dlls()
    if _nvidia_dlls:
        binaries += _nvidia_dlls
        print(f"[情報] nvidia 実行時 DLL を {len(_nvidia_dlls)} 件同梱します")
    elif _is_torch_cuda_build():
        print("[警告] torch の CUDA 版が入っているのに nvidia 実行時 DLL が見つかりません。")
except Exception as _exc:  # noqa: BLE001
    print(f"[警告] nvidia 実行時 DLL の解決に失敗しました: {_exc}")

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "sphinx"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="pdf-translate",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="pdf-translate",
)
