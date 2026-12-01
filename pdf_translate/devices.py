"""デバイス選択（CPU / CUDA / DirectML）.

- 使えるデバイスは「入っているパッケージ」で決まる。
  CUDA は torch の CUDA 版、DirectML は torch-directml が入って
  いるかどうかで決まる。GPU のメーカー名では決めない。
- 自動検出の順序は CUDA > DirectML > CPU。
- 要求したデバイスが使えなければ CPU に切り替え、その理由を返す。
"""
from __future__ import annotations

DEVICE_CPU = "cpu"
DEVICE_CUDA = "cuda"
DEVICE_DIRECTML = "directml"
DEVICE_AUTO = "auto"
DEVICE_CHOICES = (DEVICE_AUTO, DEVICE_CUDA, DEVICE_DIRECTML, DEVICE_CPU)

DEVICE_LABELS = {
    DEVICE_CPU: "CPU",
    DEVICE_CUDA: "CUDA (NVIDIA)",
    DEVICE_DIRECTML: "DirectML (AMD・Intel・NVIDIA共通)",
    DEVICE_AUTO: "自動",
}


def cuda_available() -> bool:
    try:
        import torch

        if not torch.cuda.is_available():
            return False
        torch.cuda.init()
        return True
    except Exception:
        return False


def directml_available() -> bool:
    try:
        import torch_directml  # type: ignore

        if not torch_directml.is_available():
            return False
        torch_directml.device()
        return True
    except Exception:
        return False


def available_devices() -> set[str]:
    out: set[str] = {DEVICE_CPU}
    if cuda_available():
        out.add(DEVICE_CUDA)
    if directml_available():
        out.add(DEVICE_DIRECTML)
    return out


def detect_device(avail: set[str] | None = None) -> str:
    if avail is None:
        avail = available_devices()
    if DEVICE_CUDA in avail:
        return DEVICE_CUDA
    if DEVICE_DIRECTML in avail:
        return DEVICE_DIRECTML
    return DEVICE_CPU


def resolve_device(requested: str, log=None) -> tuple[str, str | None]:
    """要求されたデバイスを解決する。戻り値: (使うデバイス, 注意書き or None)。"""
    req = (requested or DEVICE_AUTO).lower()
    if req == DEVICE_CPU:
        return DEVICE_CPU, None
    if req == DEVICE_CUDA:
        if cuda_available():
            return DEVICE_CUDA, None
        return DEVICE_CPU, "CUDA が使えないため CPU で実行します。diagnose.py で原因を確認してください。"
    if req == DEVICE_DIRECTML:
        if directml_available():
            return DEVICE_DIRECTML, None
        return DEVICE_CPU, "DirectML が使えないため CPU で実行します。torch-directml が入っているか確認してください。"
    return detect_device(), None


def torch_device_for(device: str):
    """transformers 用の torch デバイスを返す。"""
    import torch

    if device == DEVICE_CUDA:
        return torch.device("cuda")
    if device == DEVICE_DIRECTML:
        import torch_directml  # type: ignore

        return torch_directml.device()
    return torch.device("cpu")


def torch_dtype_for(device: str):
    """デバイスに合った dtype を返す。DirectML は fp16 が不安定なため fp32。"""
    import torch

    if device == DEVICE_CUDA:
        return torch.float16
    return torch.float32


def _pkg_version(name: str) -> str:
    """パッケージのバージョンを import せずに調べる。

    `import transformers` は依存関係のバージョンチェックで
    多くの METADATA を読むため、環境によっては数十秒止まることがある。
    """
    try:
        import importlib.metadata

        return importlib.metadata.version(name)
    except Exception:
        return ""


def _nvidia_smi() -> str:
    """nvidia-smi から GPU 名とドライババージョンを取る。無ければ ""。

    CUDA 版 torch が入っているのに CUDA が使えない場合の
    ドライバ側の切り分けに使う。
    """
    try:
        import subprocess

        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if out.returncode == 0:
            return out.stdout.strip().replace("\n", " / ")
        return ""
    except Exception:
        return ""


def describe_devices() -> dict:
    """診断用の情報を返す。diagnose.py と GUI の表示で使う。"""
    import platform
    import sys

    info: dict = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "available": sorted(available_devices()),
        "detected": detect_device(),
        "cuda": cuda_available(),
        "directml": directml_available(),
    }
    try:
        import torch

        info["torch"] = torch.__version__
        try:
            info["torch_cuda_version"] = torch.version.cuda or ""
        except Exception:
            info["torch_cuda_version"] = ""
        # is_available() では理由が分からないため、初期化エラーの文言を残す
        try:
            torch.cuda.init()
            info["cuda_init_error"] = ""
        except Exception as e:  # noqa: BLE001
            info["cuda_init_error"] = str(e)[:300]
    except Exception:
        info["torch"] = ""
        info["torch_cuda_version"] = ""
        info["cuda_init_error"] = ""
    info["nvidia_smi"] = _nvidia_smi()
    # 重いパッケージは import せずバージョンだけ見る
    info["torch_directml"] = _pkg_version("torch-directml")
    info["transformers"] = _pkg_version("transformers")
    info["rapidocr"] = _pkg_version("rapidocr-onnxruntime")
    try:
        import fitz  # type: ignore

        info["pymupdf"] = getattr(fitz, "__version__", getattr(fitz, "VersionBind", "installed"))
    except Exception:
        info["pymupdf"] = ""
    return info
