<#
  run.ps1 — Khởi động MS PnP Studio.
  Cách dùng:
      powershell -ExecutionPolicy Bypass -File .\run.ps1
      powershell -ExecutionPolicy Bypass -File .\run.ps1 --version
  Hoặc bấm đúp run.bat.
#>
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$venvPy = Join-Path $root '.venv\Scripts\python.exe'

if (-not (Test-Path $venvPy)) {
    Write-Host 'Chưa có .venv — đang tạo môi trường Python 3.12...' -ForegroundColor Cyan
    if (Get-Command py -ErrorAction SilentlyContinue) { & py -3.12 -m venv (Join-Path $root '.venv') }
    else { & python -m venv (Join-Path $root '.venv') }
    if (-not (Test-Path $venvPy)) {
        throw 'Không tạo được .venv. Cài Python 3.12 từ python.org (tick "Add python.exe to PATH") rồi thử lại.'
    }
    Write-Host 'Đang cài thư viện (vài phút)...' -ForegroundColor Cyan
    & $venvPy -m pip install PyQt6 "pydantic>=2" PyYAML pyserial numpy
    if ($LASTEXITCODE -ne 0) { throw 'pip install lỗi. Kiểm tra kết nối mạng rồi thử lại.' }
}

$env:PYTHONPATH = Join-Path $root 'src'
& $venvPy -m pnp_studio @args
exit $LASTEXITCODE
