[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if (-not [Environment]::Is64BitOperatingSystem -or
        [Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString() -ne 'X64') {
        throw 'This bootstrap supports Windows x64.'
    }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        winget install -e --id Git.Git --source winget --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE) { throw 'Git installation failed.' }
        $env:PATH += ";$env:ProgramFiles\Git\cmd"
    }
    $pyExe = if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -c 'import sys; print(sys.executable) if sys.version_info >= (3,10) else sys.exit(1)' 2>$null }
    if (-not $pyExe -and (Get-Command python -ErrorAction SilentlyContinue)) {
        $pyExe = & python -c 'import sys; print(sys.executable) if sys.version_info >= (3,10) else sys.exit(1)' 2>$null
    }
    if (-not $pyExe) {
        winget install -e --id Python.Python.3.14 --scope user --source winget --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE) { throw 'Python installation failed.' }
        $pyExe = "$env:LOCALAPPDATA\Programs\Python\Python314\python.exe"
    }
    $tag = 'llvm-mingw-20261117-ucrt-x86_64'
    $base = Join-Path $env:LOCALAPPDATA 'LoadWise\toolchains'
    $compiler = Join-Path $base "$tag\bin\clang++.exe"
    if (-not $env:CXX -and -not (Test-Path -LiteralPath $compiler) -and
        -not (Get-Command g++ -ErrorAction SilentlyContinue) -and
        -not (Get-Command clang++ -ErrorAction SilentlyContinue)) {
        New-Item -ItemType Directory -Force $base | Out-Null
        $zip = Join-Path $base "$tag.zip"
        $sha = '4d002e330a0f703625aa5ccbc37e96f8f824413e163bfc7336774aabd2c3a412'
        if (-not (Test-Path -LiteralPath $zip) -or (Get-FileHash $zip).Hash -ne $sha) {
            curl.exe --fail --location --silent --show-error "https://github.com/mstorsjo/llvm-mingw/releases/download/20261117/$tag.zip" -o $zip
            if ($LASTEXITCODE) { throw 'Compiler download failed.' }
        }
        if ((Get-FileHash $zip).Hash -ne $sha) { throw 'Compiler archive checksum mismatch.' }
        tar.exe -xf $zip -C $base
        if ($LASTEXITCODE) { throw 'Compiler extraction failed.' }
    }
    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        & $pyExe -m venv .venv
        if ($LASTEXITCODE) { throw 'Python venv creation failed.' }
    }
    & .\.venv\Scripts\python.exe scripts/host.py preflight
    if ($LASTEXITCODE) { throw 'Executable preflight failed.' }
    & .\.venv\Scripts\python.exe scripts/host.py test
    if ($LASTEXITCODE) { throw 'Host build or tests failed.' }
} finally {
    Pop-Location
}
