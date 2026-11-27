# pdf-translate セットアップ（DirectML / AMD・Intel）
Set-Location $PSScriptRoot
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-gpu-directml.txt
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "[エラー] パッケージのインストールに失敗しました。上のメッセージを確認してください。"
    exit 1
}
Write-Host ""
Write-Host "セットアップ完了。python diagnose.py で環境を確認できます。"
Write-Host "GUI: python -m pdf_translate.gui"
Write-Host "CLI: python -m pdf_translate.translate input.pdf --device directml -o output_ja.pdf"
