"""PDF翻訳 — GUI版（tkinter）.

翻訳は別スレッドで実行し、実行中は実行ボタンを無効にする。

使い方:
  python -m pdf_translate.gui
  python -m pdf_translate

項目:
  PDFファイル / 出力PDF / モデル / デバイス
  （自動・CUDA・DirectML・CPU）/ OCRあり・なし / 翻訳文テキストも保存
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__ as _ver
from . import config as config_mod
from . import devices as devices_mod
from .translate import run_translation
from .translator import DEFAULT_MODEL, MODEL_CHOICES

VERSION = f"v{_ver}"

DEVICE_CHOICES = ["auto", "cuda", "directml", "cpu"]
DEVICE_DISPLAY = {
    "auto": "自動（CUDA > DirectML > CPU）",
    "cuda": "CUDA (NVIDIA)",
    "directml": "DirectML (AMD・Intel・NVIDIA共通)",
    "cpu": "CPU",
}
DISPLAY_TO_DEVICE = {v: k for k, v in DEVICE_DISPLAY.items()}
MODEL_DISPLAY = {
    "nllb-200-distilled-600M": "nllb-200-distilled-600M（高精度・既定）",
    "opus-mt-en-jap": "opus-mt-en-jap（軽い・速いが訳質は低め）",
}
DISPLAY_TO_MODEL = {v: k for k, v in MODEL_DISPLAY.items()}


class TranslateApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"PDF翻訳（英→日・ローカル） {VERSION}")
        self.geometry("720x640")
        self._busy = False
        self._log_lines: list[str] = []
        self.pdf_path: str = ""
        self.output_path: str = ""
        self._build_ui()
        self._load_saved()

    def _build_ui(self) -> None:
        main = ttk.Frame(self, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main, text="PDFファイル（英語）", font=("", 10, "bold")).pack(anchor=tk.W)
        row = ttk.Frame(main)
        row.pack(fill=tk.X, pady=(2, 6))
        self.pdf_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.pdf_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(row, text="選ぶ", command=self.on_choose_pdf, width=6).pack(side=tk.LEFT, padx=(4, 0))

        ttk.Label(main, text="出力PDF（日本語）", font=("", 10, "bold")).pack(anchor=tk.W)
        row2 = ttk.Frame(main)
        row2.pack(fill=tk.X, pady=(2, 6))
        self.output_var = tk.StringVar()
        ttk.Entry(row2, textvariable=self.output_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(row2, text="選ぶ", command=self.on_choose_output, width=6).pack(side=tk.LEFT, padx=(4, 0))
        ttk.Label(main, text="元のレイアウト（位置・画像・表）を保ったまま日本語に置き換えます。").pack(anchor=tk.W)

        grid = ttk.Frame(main)
        grid.pack(fill=tk.X, pady=(10, 0))
        ttk.Label(grid, text="モデル", font=("", 10, "bold")).grid(row=0, column=0, sticky=tk.W)
        ttk.Label(grid, text="デバイス", font=("", 10, "bold")).grid(row=0, column=1, sticky=tk.W, padx=(12, 0))
        self.model_var = tk.StringVar(value=MODEL_DISPLAY[DEFAULT_MODEL])
        model_combo = ttk.Combobox(grid, textvariable=self.model_var, state="readonly", width=34)
        model_combo["values"] = [MODEL_DISPLAY[c] for c in MODEL_CHOICES]
        model_combo.grid(row=1, column=0, sticky=tk.W)
        self.device_var = tk.StringVar(value=DEVICE_DISPLAY["auto"])
        device_combo = ttk.Combobox(grid, textvariable=self.device_var, state="readonly", width=34)
        device_combo["values"] = [DEVICE_DISPLAY[c] for c in DEVICE_CHOICES]
        device_combo.grid(row=1, column=1, sticky=tk.W, padx=(12, 0))
        ttk.Label(main, text="nllb が一番正確です。opus-mt は軽いですが訳質は低めです。").pack(anchor=tk.W, pady=(2, 0))

        opts = ttk.Frame(main)
        opts.pack(fill=tk.X, pady=(10, 0))
        self.ocr_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(opts, text="スキャンPDF（画像だけのページ）をOCRで翻訳する", variable=self.ocr_var).pack(side=tk.LEFT)
        self.save_txt_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text="翻訳文テキストも保存", variable=self.save_txt_var).pack(side=tk.LEFT, padx=(12, 0))

        btn_row = ttk.Frame(main)
        btn_row.pack(fill=tk.X, pady=(12, 4))
        self.btn_run = ttk.Button(btn_row, text="翻訳を実行", command=self.on_run)
        self.btn_run.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.btn_open = ttk.Button(btn_row, text="出力PDFを開く", command=self.on_open_output, width=18)
        self.btn_open.pack(side=tk.LEFT, padx=(6, 0))

        ttk.Label(main, text="ログ", font=("", 10, "bold")).pack(anchor=tk.W, pady=(6, 0))
        log_frame = ttk.Frame(main)
        log_frame.pack(fill=tk.BOTH, expand=True)
        self.log_text = tk.Text(log_frame, height=12, state=tk.DISABLED)
        scrollbar = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        self.log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        status_bar = ttk.Frame(self)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        self.status_var = tk.StringVar(value="準備完了。PDFファイルを選んでください。")
        ttk.Label(status_bar, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(status_bar, textvariable=tk.StringVar(value=VERSION), relief=tk.SUNKEN, anchor=tk.E).pack(side=tk.RIGHT)

    def _load_saved(self) -> None:
        settings = config_mod.load_settings()
        if settings.get("model") in MODEL_DISPLAY:
            self.model_var.set(MODEL_DISPLAY[str(settings["model"])])
        device = str(settings.get("device", "auto"))
        if device in DEVICE_DISPLAY:
            self.device_var.set(DEVICE_DISPLAY[device])
        if isinstance(settings.get("ocr"), bool):
            self.ocr_var.set(bool(settings["ocr"]))
        if isinstance(settings.get("save_txt"), bool):
            self.save_txt_var.set(bool(settings["save_txt"]))
        avail = devices_mod.available_devices()
        detected = devices_mod.detect_device(avail)
        self.append_log(f"利用可能なデバイス: {sorted(avail)}")
        self.append_log(f"検出されたデバイス: {devices_mod.DEVICE_LABELS.get(detected, detected)}")
        from . import fonts as fonts_mod

        font = fonts_mod.find_japanese_font()
        self.append_log(f"日本語フォント: {font or '見つかりません（README参照）'}")

    def append_log(self, msg: str) -> None:
        self._log_lines.append(msg)
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, msg + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def set_status(self, text: str) -> None:
        self.status_var.set(text)
        self.update_idletasks()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = tk.DISABLED if busy else tk.NORMAL
        try:
            self.btn_run.configure(state=state)
        except tk.TclError:
            pass

    def on_choose_pdf(self) -> None:
        path = filedialog.askopenfilename(
            title="PDFファイルを選んでください",
            filetypes=[("PDF", "*.pdf"), ("すべて", "*.*")],
        )
        if not path:
            return
        self.pdf_path = path
        self.pdf_var.set(path)
        if not self.output_var.get().strip():
            self.output_path = str(Path(path).with_name(f"{Path(path).stem}_ja.pdf"))
            self.output_var.set(self.output_path)
        self.set_status(f"PDFファイル: {path}")

    def on_choose_output(self) -> None:
        initial = self.output_var.get().strip() or "output_ja.pdf"
        path = filedialog.asksaveasfilename(
            title="出力PDFの保存先",
            initialfile=Path(initial).name,
            defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf"), ("すべて", "*.*")],
        )
        if path:
            self.output_path = path
            self.output_var.set(path)

    def on_open_output(self) -> None:
        path = self.output_var.get().strip()
        if not path or not Path(path).is_file():
            messagebox.showinfo("出力がありません", "まだ出力PDFがありません。実行してから開いてください。")
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.run(["open", path], check=False)
            else:
                subprocess.run(["xdg-open", path], check=False)
        except Exception as e:
            messagebox.showerror("開けませんでした", f"{path}\n{e}")

    def on_run(self) -> None:
        pdf = self.pdf_var.get().strip()
        if not pdf or not Path(pdf).is_file():
            messagebox.showwarning("PDFファイル未選択", "まずPDFファイルを選んでください。")
            return
        output = self.output_var.get().strip() or str(Path(pdf).with_name(f"{Path(pdf).stem}_ja.pdf"))
        self.output_path = output
        self.output_var.set(output)
        if self._busy:
            return
        model = DISPLAY_TO_MODEL.get(self.model_var.get(), DEFAULT_MODEL)
        device = DISPLAY_TO_DEVICE.get(self.device_var.get(), "auto")
        ocr_enabled = bool(self.ocr_var.get())
        save_txt = bool(self.save_txt_var.get())
        try:
            config_mod.save_settings({"model": model, "device": device, "ocr": ocr_enabled, "save_txt": save_txt})
        except Exception:
            pass
        self.set_busy(True)
        self.set_status("翻訳を実行しています...")
        self.append_log(f"入力: {pdf}")
        self.append_log(f"出力: {output}")

        def log_fn(msg: str) -> None:
            self.after(0, lambda m=msg: self.append_log(m))

        def work() -> None:
            try:
                rc = run_translation(
                    input_path=Path(pdf),
                    output_path=Path(output),
                    model_name=model,
                    device_requested=device,
                    ocr_enabled=ocr_enabled,
                    save_txt=save_txt,
                    log_fn=log_fn,
                )
                self.after(0, lambda: self._on_done(rc, output))
            except Exception as e:
                msg = str(e)
                tb = traceback.format_exc()
                self.after(0, lambda msg=msg, tb=tb: self._on_error(msg, tb))

        threading.Thread(target=work, daemon=True).start()

    def _on_done(self, rc: int, output: str) -> None:
        self.set_busy(False)
        if rc == 0:
            self.set_status(f"完了: {output}")
            messagebox.showinfo("完了", f"翻訳が終わりました。\n保存先: {output}")
        else:
            self.set_status("失敗しました。ログを確認してください。")
            messagebox.showerror("失敗しました", "翻訳に失敗しました。ログを確認してください。")

    def _on_error(self, msg: str, tb: str = "") -> None:
        self.set_busy(False)
        self.append_log(f"エラー: {msg}")
        messagebox.showerror("エラー", f"{msg}\n\n詳細はログを確認してください。")
        self.set_status("エラーが発生しました。")


def main() -> None:
    app = TranslateApp()
    app.mainloop()


if __name__ == "__main__":
    main()
