"""ローカル翻訳エンジン（英→日）.

外部APIは使わない。Hugging Face の公開モデルを初回にダウンロードし、
以後はオフラインで動く。

モデル:
- nllb-200-distilled-600M（既定）: facebook/nllb-200-distilled-600M、約1.2GB。
  VRAM 4GB でも fp16 なら載る。
- opus-mt-en-jap: Helsinki-NLP/opus-mt-en-jap、約300MB。
  軽くて速いが訳質は低め。

デバイスは CUDA / DirectML / CPU。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import devices as devices_mod

MODEL_CHOICES = ["nllb-200-distilled-600M", "opus-mt-en-jap"]
DEFAULT_MODEL = "nllb-200-distilled-600M"

MODEL_IDS = {
    "opus-mt-en-jap": "Helsinki-NLP/opus-mt-en-jap",
    "nllb-200-distilled-600M": "facebook/nllb-200-distilled-600M",
}

# opus-mt は 512 トークンが上限。長文は文単位で切る。
MAX_CHUNK_CHARS = 400

_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")


def split_long_text(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """長い英文を文単位で切る。短ければそのまま1件。"""
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]
    parts = _SENT_SPLIT_RE.split(text)
    chunks: list[str] = []
    cur = ""
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if cur and len(cur) + 1 + len(p) > max_chars:
            chunks.append(cur)
            cur = p
        else:
            cur = f"{cur} {p}".strip() if cur else p
    if cur:
        chunks.append(cur)
    # 1文自体が長すぎる場合は文字数で切る（単語の途中では切らない）
    out: list[str] = []
    for c in chunks:
        if len(c) <= max_chars:
            out.append(c)
            continue
        words = c.split(" ")
        buf = ""
        for w in words:
            if buf and len(buf) + 1 + len(w) > max_chars:
                out.append(buf)
                buf = w
            else:
                buf = f"{buf} {w}".strip() if buf else w
        if buf:
            out.append(buf)
    return out


def _is_cached(model_id: str) -> bool:
    """モデルが Hugging Face のキャッシュに既にあるか。

    ある場合は HF_HUB_OFFLINE=1 にして読み込む。オンライン確認のままだと、
    回線が不安定なときに from_pretrained が長く止まることがあるため。
    初回（キャッシュ無し）はオンラインのままダウンロードする。
    """
    cache_dir = Path(os.environ.get("HF_HOME", Path.home() / ".cache" / "huggingface")) / "hub"
    dirname = "models--" + model_id.replace("/", "--")
    snapshots = cache_dir / dirname / "snapshots"
    try:
        return snapshots.is_dir() and any(snapshots.iterdir())
    except Exception:
        return False


def is_translatable(text: str) -> bool:
    """翻訳する価値があるか。数字・記号だけ、ページ番号だけは訳さない。"""
    s = text.strip()
    if not s:
        return False
    # 英字が1つも無ければ訳さない（数字・記号のみ）
    return any("a" <= ch <= "z" or "A" <= ch <= "Z" for ch in s)


class Translator:
    """翻訳モデルを1つ持つ。モデルは初回の翻訳時に読み込む。"""

    def __init__(self, model_name: str = DEFAULT_MODEL, device_requested: str = "auto", log_fn=None):
        if model_name not in MODEL_IDS:
            raise ValueError(f"未知のモデル: {model_name}（選べるのは {MODEL_CHOICES}）")
        self.model_name = model_name
        self.device_requested = device_requested
        self.log_fn = log_fn or (lambda m: None)
        self.device: str = "cpu"
        self._tokenizer = None
        self._model = None
        self._torch = None
        self._cache: dict[str, str] = {}

    def _log(self, msg: str) -> None:
        try:
            self.log_fn(msg)
        except Exception:
            pass

    def load(self) -> None:
        """モデルを読み込む。初回はダウンロードがあるため時間がかかる。"""
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        self._torch = torch
        device, note = devices_mod.resolve_device(self.device_requested)
        if note:
            self._log(note)
        self.device = device
        torch_device = devices_mod.torch_device_for(device)
        dtype = devices_mod.torch_dtype_for(device)
        model_id = MODEL_IDS[self.model_name]
        if _is_cached(model_id):
            os.environ["HF_HUB_OFFLINE"] = "1"
            self._log("翻訳モデルはキャッシュから読み込みます（オフライン）")
        self._log(f"翻訳モデルを読み込みます: {model_id} (device={device})")
        self._tokenizer = AutoTokenizer.from_pretrained(model_id)
        try:
            # transformers 5.x は dtype、4.x は torch_dtype
            self._model = AutoModelForSeq2SeqLM.from_pretrained(model_id, dtype=dtype)
        except TypeError:
            self._model = AutoModelForSeq2SeqLM.from_pretrained(model_id, torch_dtype=dtype)
        self._model.to(torch_device)
        self._model.eval()
        if device == "cuda":
            torch.cuda.empty_cache()
        self._log(f"翻訳モデルの読み込み完了: {self.model_name} (device={device})")

    def translate_texts(self, texts: list[str], batch_size: int = 8) -> list[str]:
        """英文リストを日本語リストに訳す。訳さないものはそのまま返す。"""
        if self._model is None:
            self.load()
        assert self._tokenizer is not None and self._model is not None
        torch = self._torch
        assert torch is not None
        torch_device = devices_mod.torch_device_for(self.device)

        results: list[str] = [""] * len(texts)
        # キャッシュ＋翻訳不要なものを先に埋める
        todo_idx: list[int] = []
        todo_texts: list[str] = []
        for i, t in enumerate(texts):
            s = (t or "").strip()
            if not s:
                results[i] = ""
            elif s in self._cache:
                results[i] = self._cache[s]
            elif not is_translatable(s):
                results[i] = s
                self._cache[s] = s
            else:
                todo_idx.append(i)
                todo_texts.append(s)
        if not todo_texts:
            return results

        # 長文は文単位に分割して訳し、あとでつなげる
        expanded: list[str] = []
        owners: list[int] = []  # expanded[k] が todo_texts の何番目か
        for j, t in enumerate(todo_texts):
            for chunk in split_long_text(t):
                expanded.append(chunk)
                owners.append(j)

        translated_chunks: list[str] = [""] * len(expanded)
        is_nllb = self.model_name.startswith("nllb")
        for start in range(0, len(expanded), batch_size):
            batch = expanded[start : start + batch_size]
            if is_nllb:
                # NLLB は src_lang / tgt_lang を tokenizer に設定する
                try:
                    self._tokenizer.src_lang = "eng_Latn"  # type: ignore[attr-defined]
                except Exception:
                    pass
                inputs = self._tokenizer(batch, return_tensors="pt", padding=True, truncation=True, max_length=512)
                inputs = {k: v.to(torch_device) for k, v in inputs.items()}
                with torch.no_grad():
                    forced = None
                    try:
                        forced = self._tokenizer.convert_tokens_to_ids("jpn_Jpan")  # type: ignore[attr-defined]
                    except Exception:
                        forced = None
                    gen_kwargs: dict = {"max_new_tokens": 256}
                    if self.device == "cpu":
                        # CPU は遅いためビーム数を絞る（GPU では既定のまま）
                        gen_kwargs["num_beams"] = 2
                    if forced is not None:
                        gen_kwargs["forced_bos_token_id"] = forced
                    out = self._model.generate(**inputs, **gen_kwargs)
                decoded = self._tokenizer.batch_decode(out, skip_special_tokens=True)
            else:
                inputs = self._tokenizer(batch, return_tensors="pt", padding=True, truncation=True, max_length=512)
                inputs = {k: v.to(torch_device) for k, v in inputs.items()}
                with torch.no_grad():
                    gen_kw2 = {"max_new_tokens": 256}
                    if self.device == "cpu":
                        gen_kw2["num_beams"] = 2
                    out = self._model.generate(**inputs, **gen_kw2)
                decoded = self._tokenizer.batch_decode(out, skip_special_tokens=True)
            for k, d in enumerate(decoded):
                translated_chunks[start + k] = d.strip()

        # 分割したものを元の文に戻す
        joined: dict[int, list[str]] = {}
        for k, owner in enumerate(owners):
            joined.setdefault(owner, []).append(translated_chunks[k])
        for j, orig_idx in enumerate(todo_idx):
            ja = "".join(joined.get(j, []))
            results[orig_idx] = ja
            self._cache[todo_texts[j]] = ja
        return results

    def translate_one(self, text: str) -> str:
        return self.translate_texts([text])[0]
