"""PDF翻訳 — exe 版の起動ファイル（GUI）.

PyInstaller のエントリポイント。`python -m pdf_translate.gui` と同じ
GUI を開く。exe 化するときは pdf-translate.spec がこのファイルを使う。
"""
from pdf_translate.gui import main

if __name__ == "__main__":
    main()
