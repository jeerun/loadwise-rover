[CmdletBinding()]
param(
    [string]$Installation = (Join-Path $env:USERPROFILE 'isaac62'),
    [string]$Report
)

$ErrorActionPreference = 'Stop'
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$os = Get-CimInstance Win32_OperatingSystem
$smi = Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue
$devices = @()
if ($smi) {
    $gpuRows = & $smi.Source --query-gpu=name,driver_version,memory.total,memory.free --format=csv,noheader,nounits
    if ($LASTEXITCODE -ne 0) { throw 'nvidia-smi could not query the GPU.' }
    foreach ($row in $gpuRows) {
        $data = $row -split ',\s*'
        $devices += [ordered]@{ model=$data[0]; driver=$data[1]; total_MiB=[int]$data[2]; free_MiB=[int]$data[3] }
    }
}
$drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot([IO.Path]::GetFullPath($Installation)))
$runtime = Join-Path $Installation 'python.bat'
$checker = Join-Path $Installation 'isaac-sim.compatibility_check.bat'
$result = [ordered]@{
    utc = [DateTime]::UtcNow.ToString('o'); platform = $os.Caption; build = $os.BuildNumber
    cpu = $cpu.Name; cores = $cpu.NumberOfCores; logical_processors = $cpu.NumberOfLogicalProcessors
    memory_visible_KiB = $os.TotalVisibleMemorySize; disks_free_bytes_at_installation_volume = $drive.AvailableFreeSpace
    gpu = $devices; python_launcher_present = Test-Path -LiteralPath $runtime
    kit_compatibility_launcher_present = Test-Path -LiteralPath $checker
}
$json = $result | ConvertTo-Json -Depth 5
if ($Report) {
    $out = [IO.Path]::GetFullPath($Report)
    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($out)) | Out-Null
    [IO.File]::WriteAllText($out, $json + [Environment]::NewLine)
}
$json
