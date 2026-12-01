"""requirements の整合性テスト.

- CUDA 版は --extra-index-url を使い、torch を 2.11.0+cu128 に固定する。
  --index-url だと PyPI が見えなくなる。
- cu121 は使わない（Python 3.14 向けの wheel が無い）。
- rapidocr-onnxruntime は 1.2.3 に固定する。1.3 以降は Python 3.13 向けの
  wheel が無く、pip がインストール全体を中断する。
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_cuda_requirements():
    text = (ROOT / "requirements-gpu-cuda.txt").read_text(encoding="utf-8")
    assert "--extra-index-url https://download.pytorch.org/whl/cu128" in text
    assert "--index-url https://download.pytorch.org/whl/cu128" not in text
    assert "torch==2.11.0+cu128" in text
    assert "cu121" not in text


def test_rapidocr_is_pinned_to_1_2():
    """rapidocr は全 requirements ファイルで 1.2.3 に固定されていること。"""
    for name in ("requirements.txt", "requirements-gpu-cuda.txt", "requirements-gpu-directml.txt"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "rapidocr-onnxruntime==1.2.3" in text, name
        assert "rapidocr-onnxruntime>=1.3" not in text, name


def test_cpu_requirements_has_pymupdf_and_transformers():
    text = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "PyMuPDF" in text
    assert "transformers" in text
    assert "rapidocr-onnxruntime" in text


def test_directml_requirements():
    text = (ROOT / "requirements-gpu-directml.txt").read_text(encoding="utf-8")
    assert "torch==2.4.1" in text
    assert "torch-directml==0.2.5.dev240914" in text
    assert "transformers" in text
    setup = (ROOT / "setup-gpu-directml.ps1").read_text(encoding="utf-8")
    assert "py -3.12 -m venv .venv-directml" in setup
