# pdf-translate

英語のPDFを**ローカルで**日本語に翻訳するツール。
元のレイアウト（位置・画像・表）を保ったまま日本語に置き換える。
スキャンした画像だけのPDFも OCR で翻訳できる。

PDFも翻訳文も外部に送らない。初回にモデルをダウンロードしたあとはオフラインで動く。
GUI 版と CLI 版があり、CUDA / DirectML / CPU で動く。

## 構成

- 翻訳: transformers + `facebook/nllb-200-distilled-600M`（既定、約1.2GB）
  - 軽量モデル: `Helsinki-NLP/opus-mt-en-jap`（約300MB。速いが訳質は低め）
- PDF: PyMuPDF。原文を redact で消し、同じ矩形に日本語を入れる。画像・図・線は残る。
- OCR: rapidocr-onnxruntime（文字が無いページだけ）。pip だけで入り、外部バイナリは不要。

LLM ではなく専用の翻訳モデルを使っているのは、VRAM 4GB 程度の GPU でも速く安定して動かすため。

## 動作環境

- Windows 10/11（Linux でも動作する）
- Python 3.13 推奨（3.10〜3.13）
- 日本語フォント（Windows は游ゴシックなどが標準で入っている。Linux は Noto Sans CJK JP。
  別のフォントを使う場合は環境変数 `PDF_TRANSLATE_FONT` にフォントファイルのパスを指定する）
- ディスク: モデル（nllb 約1.2GB / opus-mt 約300MB）+ torch 約2〜3GB
- メモリ: 8GB 以上推奨。CPU だと1ページに数分かかるため、GPU の利用を推奨する。

## セットアップ（Windows）

使う GPU に合わせて、どれか1つを実行する。

| GPU | スクリプト | 内容 |
| --- | --- | --- |
| NVIDIA | `setup-gpu-cuda.bat` | torch (cu128) + transformers + PyMuPDF + RapidOCR |
| AMD・Intel（NVIDIA でも可） | `setup-gpu-directml.bat` | Python 3.12 + torch-directml + transformers + PyMuPDF + RapidOCR |
| GPU なし | `setup.bat` | torch (CPU) + transformers + PyMuPDF + RapidOCR |

```powershell
.\setup-gpu-cuda.bat
.\.venv\Scripts\Activate.ps1
python diagnose.py
```

`.bat` は実行ポリシーを回避して同名の `.ps1` を呼ぶ。`.ps1` を直接実行して
「このスクリプトを実行することはできません」と出る場合は `.bat` を使う。
DirectML 版は Python 3.12 専用の仮想環境 `.venv-directml` を作るため、
`setup-gpu-directml.bat` の後は `.\.venv-directml\Scripts\Activate.ps1` を使う。

`diagnose.py` や GUI は、仮想環境を有効化してから（プロンプトの先頭に `(.venv)` が付いた状態で）実行すること。

## 使い方（GUI 版）

```powershell
python -m pdf_translate.gui
```

- PDF ファイル → 出力 PDF → モデル・デバイスを選び、「翻訳を実行」を押す。
- デバイスの既定は「自動（CUDA > DirectML > CPU）」。
- 「スキャンPDFをOCRで翻訳する」をオンにすると、文字が無いページだけ OCR する。
- 「翻訳文テキストも保存」をオンにすると、出力 PDF と同じ名前の .txt も作る。
- 前回の設定は `~/.pdf-translate/config.json` に保存される。

## 使い方（CLI 版）

```powershell
# 基本（デバイス自動）
python -m pdf_translate.translate input.pdf -o output_ja.pdf

# モデルとデバイスを指定
python -m pdf_translate.translate input.pdf --model opus-mt-en-jap --device cuda -o output_ja.pdf

# OCR なし
python -m pdf_translate.translate input.pdf --no-ocr -o output_ja.pdf

# 翻訳文テキストも保存
python -m pdf_translate.translate input.pdf --save-txt -o output_ja.pdf
```

`-o` を省略すると `入力名_ja.pdf` に出力する。

## exe 化（Windows）

```powershell
.\build_exe.ps1                      # CUDA 版（既定）
.\build_exe.ps1 -Provider directml   # DirectML 版
.\build_exe.ps1 -Provider cpu        # CPU 版
```

- ダブルクリックなら `build_exe.bat`（CUDA 版）。
- 出力は `dist\pdf-translate\pdf-translate.exe`。フォルダごと使うこと（exe 単体では動かない）。
- ビルド用の仮想環境は `.venv-build` として別に作る。
- DirectML のビルドは Python 3.12 用に `.venv-build-directml` を使う。
- 翻訳モデルは同梱しない。初回起動時にダウンロードされる。
- 署名なしの exe のため、SmartScreen に警告される場合がある。

## 仕組み

1. PyMuPDF でページ内のテキストブロックを段落ごとに抜き出す。
2. 同じ文は1回だけ訳す。長文は文単位で区切って訳す。
3. 原文の矩形を redact（白塗り）で消す。画像・図・線は残る。
4. 同じ矩形に日本語を入れる。元のフォントサイズから始め、収まらなければ小さくする（最小 6pt）。
5. 文字が無いページは 200dpi で画像化して OCR し、白い下地の上に日本語を重ねる。
6. 日本語フォントは使う文字だけにサブセット化して埋め込む。

## 制限

- 太字・斜体は区別しない。
- 訳文が元の矩形に収まらない場合はフォントが小さくなる。最小サイズでも収まらない場合はログに出る。
- テキストページ内の図に含まれる文字は翻訳しない（ページ全体が画像のスキャン PDF は OCR で対応）。
- 縦書き・数式・特殊記号の多いページは崩れる場合がある。
- 固有名詞や専門用語の誤訳は残る。NLLB はときどき中国語寄りの漢字を使う（例: layout →「布局」）。

## トラブルシューティング

- **diagnose.py で全項目が「未インストール」になる**: pip の依存解決が失敗している。
  セットアップのログを確認すること。rapidocr-onnxruntime 1.3 以降は Python 3.13 に対応していないため、1.2.3 に固定している。
- **CUDA 版 torch が入っているのに `CUDA が使える: False`**: 多くはドライバの問題。
  diagnose.py の nvidia-smi と CUDA 初期化エラーの表示を確認する。CUDA 12.8 にはドライバ 572.60 以降が必要。
- **DirectML 版のセットアップ**: `torch-directml` の Windows wheel は Python 3.12 用です。
  DirectML 用スクリプトは他の環境と分離した `.venv-directml` を使います。
- **`pip install torch` が "from versions: none" で失敗する**: cu121 は Python 3.14 向けの wheel が無い。cu128 を使う。

## テスト

```powershell
python -m pytest tests/ -v
```

翻訳モデルを使わないテスト（デバイス選択・文の分割・設定保存・requirements の整合性・レイアウト維持）。
OCR のテストは rapidocr-onnxruntime が入っている場合だけ実行される。

## ライセンス

MIT License（[LICENSE](LICENSE)）。

翻訳モデルはそれぞれのライセンスに従う。既定の `facebook/nllb-200-distilled-600M` は
CC-BY-NC 4.0（非商用）なので、商用で使う場合は注意すること。

## 変更履歴

- v0.1.3: diagnose.py に nvidia-smi（GPU 名・ドライババージョン）と CUDA 初期化エラーの表示を追加。
- v0.1.2: rapidocr-onnxruntime を 1.2.3 に固定（Python 3.13 対応）。セットアップスクリプトが pip の失敗時に止まるようにした。
- v0.1.1: diagnose.py が transformers を import しないようにした。
- v0.1.0: 初版。
