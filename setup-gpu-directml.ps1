# pdf-translate セットアップ（DirectML / AMD・Intel）
Set-Location $PSScriptRoot
$pythonVersion = & py -3.12 --version 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[エラー] DirectML 版には Python 3.12 が必要です（Python 3.12 用 wheel のみ配布されています）。"
    exit 1
}
Write-Host "Python: $pythonVersion"
py -3.12 -m venv .venv-directml
if ($LASTEXITCODE -ne 0) {
    Write-Host "[エラー] Python 3.12 の仮想環境を作成できませんでした。"
    exit 1
}
.\.venv-directml\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-gpu-directml.txt
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "[エラー] パッケージのインストールに失敗しました。上のメッセージを確認してください。"
    exit 1
}
Write-Host ""
Write-Host "セットアップ完了。python diagnose.py で環境を確認できます。"
Write-Host "この環境を使うときは .venv-directml を有効化してください。"
Write-Host "GUI: python -m pdf_translate.gui"
Write-Host "CLI: python -m pdf_translate.translate input.pdf --device directml -o output_ja.pdf"
