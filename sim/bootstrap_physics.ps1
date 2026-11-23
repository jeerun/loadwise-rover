[CmdletBinding()]
param([string]$GazeboEnv = (Join-Path $env:LOCALAPPDATA 'LoadWise\gazebo-harmonic'))
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent
if ($GazeboEnv -match '\s') { throw "Gazebo's Windows instructions require a no-spaces environment path. Set -GazeboEnv accordingly." }
function Invoke-Checked([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe exited with $LASTEXITCODE" }
}

$pixi = (Get-Command pixi.exe -ErrorAction SilentlyContinue).Source
if (!$pixi) { $pixi = Join-Path $env:LOCALAPPDATA 'pixi\bin\pixi.exe' }
if (!(Test-Path -LiteralPath $pixi)) {
    Invoke-Checked winget @('install','--id','prefix-dev.pixi','--exact','--version','0.84.2','--source','winget',
        '--accept-source-agreements','--accept-package-agreements','--disable-interactivity')
}
Invoke-Checked $pixi @('--version')
New-Item -ItemType Directory -Force $GazeboEnv | Out-Null
foreach ($name in @('pixi.toml','pixi.lock')) {
    $source = Join-Path $PSScriptRoot "gazebo-env\$name"
    $dest = Join-Path $GazeboEnv $name
    if (Test-Path -LiteralPath $dest) {
        $sameText = ([IO.File]::ReadAllText($dest) -replace "`r`n", "`n") -ceq ([IO.File]::ReadAllText($source) -replace "`r`n", "`n")
        if (!$sameText) {
            throw "Existing $dest differs. Pass a separate -GazeboEnv path to preserve it."
        }
    } else { Copy-Item -LiteralPath $source -Destination $dest }
}
$manifest = Join-Path $GazeboEnv 'pixi.toml'
Invoke-Checked $pixi @('install','--locked','--manifest-path',$manifest)
Invoke-Checked $pixi @('run','--locked','--manifest-path',$manifest,'gz','sim','--versions')
$physicsPython = Join-Path $repoRoot 'build\physics-env\Scripts\python.exe'
if (!(Test-Path -LiteralPath $physicsPython)) {
    Invoke-Checked py @('-3.14','-m','venv',(Join-Path $repoRoot 'build\physics-env'))
}
Invoke-Checked $physicsPython @('-m','pip','install','--only-binary=:all:','-r',(Join-Path $PSScriptRoot 'contact-requirements.txt'))
Invoke-Checked $physicsPython @('-c',"import mujoco; m=mujoco.MjModel.from_xml_string('<mujoco/>'); d=mujoco.MjData(m); mujoco.mj_step(m,d); print(mujoco.__version__, d.time)")
$testWorld = Join-Path $repoRoot 'build\gazebo_setup_check.sdf'
Invoke-Checked $physicsPython @((Join-Path $PSScriptRoot 'gazebo_world.py'),'--profile','raised_offset','--out',$testWorld)
Invoke-Checked $pixi @('run','--locked','--manifest-path',$manifest,'gz','sim','-s','-r','--iterations','100','-v','3',$testWorld)

