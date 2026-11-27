"""デバイス選択のテスト（torch が無くても動く）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pdf_translate import devices as d


def test_choices():
    assert "auto" in d.DEVICE_CHOICES
    assert "cuda" in d.DEVICE_CHOICES
    assert "directml" in d.DEVICE_CHOICES
    assert "cpu" in d.DEVICE_CHOICES


def test_detect_cpu_only_when_no_gpu(monkeypatch):
    monkeypatch.setattr(d, "cuda_available", lambda: False)
    monkeypatch.setattr(d, "directml_available", lambda: False)
    assert d.detect_device() == "cpu"
    assert d.available_devices() == {"cpu"}


def test_resolve_cpu_never_falls_back():
    dev, note = d.resolve_device("cpu")
    assert dev == "cpu" and note is None


def test_resolve_cuda_falls_back_with_note(monkeypatch):
    monkeypatch.setattr(d, "cuda_available", lambda: False)
    dev, note = d.resolve_device("cuda")
    assert dev == "cpu"
    assert note and "CUDA" in note


def test_resolve_directml_falls_back_with_note(monkeypatch):
    monkeypatch.setattr(d, "directml_available", lambda: False)
    dev, note = d.resolve_device("directml")
    assert dev == "cpu"
    assert note and "DirectML" in note


def test_resolve_auto_prefers_cuda(monkeypatch):
    monkeypatch.setattr(d, "cuda_available", lambda: True)
    monkeypatch.setattr(d, "directml_available", lambda: True)
    assert d.detect_device() == "cuda"


def test_describe_devices_reports_nvidia_smi_and_cuda_error():
    """diagnose 用の情報に nvidia-smi と CUDA 初期化エラーが含まれること。"""
    from pdf_translate import devices

    info = devices.describe_devices()
    assert "nvidia_smi" in info
    assert "cuda_init_error" in info
    assert isinstance(info["nvidia_smi"], str)
    assert isinstance(info["cuda_init_error"], str)
