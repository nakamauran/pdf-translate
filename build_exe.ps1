# pdf-translate の exe ビルド
# 使い方: .\build_exe.ps1 [-Provider cuda|directml|cpu]（既定は cuda）
param([string]$Provider = "")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$validProviders = @("cpu", "cuda", "directml")
if ($Provider -ne "") {
    $Provider = $Provider.ToLower()
    if ($validProviders -notcontains $Provider) {
        Write-Host "[エラー] プロバイダの指定が正しくありません: $Provider"
        Read-Host "Enter キーで終了します"
        exit 1
    }
} else {
    $Provider = "cuda"
}
Write-Host "プロバイダ: $Provider"

if ($Provider -eq "directml") {
    $venvDir = ".venv-build-directml"
    $candidates = @(@{ Cmd = "py"; Args = @("-3.12") })
} else {
    $venvDir = ".venv-build"
    $candidates = @(
        @{ Cmd = "py"; Args = @("-3.13") },
        @{ Cmd = "py"; Args = @("-3.12") },
        @{ Cmd = "python"; Args = @() },
        @{ Cmd = "py"; Args = @() }
    )
}
$py = $null
$pyArgs = @()
foreach ($c in $candidates) {
    try {
        $ver = & $c.Cmd @($c.Args) --version 2>$null
        if ($ver -match "^Python 3\.(\d+)\.") {
            $minor = [int]$Matches[1]
            if ($Provider -eq "directml" -or ($minor -ge 10 -and $minor -le 14)) {
                $py = $c.Cmd
                $pyArgs = $c.Args
                Write-Host "Python: $ver"
                break
            }
        }
    } catch { }
}
if (-not $py) {
    if ($Provider -eq "directml") {
        Write-Host "[エラー] DirectML 版には Python 3.12 が必要です。"
    } else {
        Write-Host "[エラー] Python 3.10〜3.14 が見つかりません。"
    }
    Read-Host "Enter キーで終了します"
    exit 1
}

$venvPath = Join-Path $PSScriptRoot $venvDir
if (-not (Test-Path $venvPath)) { & $py @pyArgs -m venv $venvPath }
& (Join-Path $venvPath "Scripts\Activate.ps1")
python -m pip install --upgrade pip

$reqFile = switch ($Provider) {
    "cuda" { "requirements-gpu-cuda.txt" }
    "directml" { "requirements-gpu-directml.txt" }
    default { "requirements.txt" }
}
pip install -r $reqFile
if ($LASTEXITCODE -ne 0) { Write-Host "[エラー] パッケージのインストールに失敗しました。"; Read-Host "Enter キーで終了します"; exit 1 }
pip install pyinstaller pyinstaller-hooks-contrib
if ($LASTEXITCODE -ne 0) { Write-Host "[エラー] PyInstaller のインストールに失敗しました。"; Read-Host "Enter キーで終了します"; exit 1 }

foreach ($d in @("build", "dist")) {
    $p = Join-Path $PSScriptRoot $d
    if (Test-Path $p) { Remove-Item -Recurse -Force $p }
}
pyinstaller --clean pdf-translate.spec
if ($LASTEXITCODE -ne 0) { Write-Host "[エラー] ビルドに失敗しました。"; Read-Host "Enter キーで終了します"; exit 1 }

Write-Host ""
Write-Host "完了: $PWD\dist\pdf-translate\pdf-translate.exe（フォルダごと使うこと）"
Read-Host "Enter キーで終了します"
