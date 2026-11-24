[CmdletBinding()]
param(
    [string]$Tools = (Join-Path $env:USERPROFILE 'LoadWiseTools'),
    [string]$Destination = (Join-Path $env:USERPROFILE 'isaac62')
)

$ErrorActionPreference = 'Stop'
$name = 'isaac-sim-standalone-6.2.0-windows-x86_64.zip'
$remote = "https://downloads.isaacsim.nvidia.com/$name"
$bytes = 10528731217
$md5 = '86dabd127e9e8c225c239b41a8e3909b'
$Tools = [IO.Path]::GetFullPath($Tools)
$Destination = [IO.Path]::GetFullPath($Destination)
$receiptName = '.loadwise-isaac-6.2.0.json'
$receipt = Join-Path $Destination $receiptName
$launcher = Join-Path $Destination 'python.bat'
if ((Test-Path -LiteralPath $receipt) -and (Test-Path -LiteralPath $launcher)) {
    $previous = Get-Content -Raw -LiteralPath $receipt | ConvertFrom-Json
    if ($previous.md5 -eq $md5) {
        Write-Output "Verified installation receipt: $receipt"
        return
    }
}
if (Test-Path -LiteralPath $Destination) {
    throw "Choose an empty new installation path. Existing directory at $Destination."
}
$staging = "$Destination.extracting"
$pending = Join-Path $staging '.loadwise-isaac-extracting'
if ((Test-Path -LiteralPath $staging) -and
    (!(Test-Path -LiteralPath $pending) -or (Get-Content -Raw -LiteralPath $pending).Trim() -ne $md5)) {
    throw "Unrecognized staging directory at $staging. Inspect it before restarting."
}
New-Item -ItemType Directory -Force -Path $Tools | Out-Null
$archive = Join-Path $Tools $name
if (!(Test-Path -LiteralPath $archive) -or (Get-Item -LiteralPath $archive).Length -lt $bytes) {
    & curl.exe --fail --silent --show-error --retry 2 --continue-at - --output $archive $remote
    if ($LASTEXITCODE -ne 0) { throw "Download interrupted. Re-run to resume." }
}
if ((Get-Item -LiteralPath $archive).Length -ne $bytes) { throw 'Unexpected archive size.' }
if ((Get-FileHash -Algorithm MD5 -LiteralPath $archive).Hash -ne $md5) {
    throw 'Archive fails the checksum published by NVIDIA. Inspect it before retrying.'
}
$digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $archive).Hash.ToLowerInvariant()
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [IO.Compression.ZipFile]::OpenRead($archive)
try {
    $entries = $zip.Entries
    $uncompressed = [int64]0
    $longest = 0
    $hasLauncher = $false
    foreach ($entry in $entries) {
        $relative = $entry.FullName.Replace('\','/')
        if ($relative -match '(^/|:|(^|/)\.\.(/|$))') { throw "Invalid archive entry: $relative" }
        if ($relative -eq 'python.bat') { $hasLauncher = $true }
        $uncompressed += $entry.Length
        $longest = [Math]::Max($longest, $relative.Length)
    }
    if (!$hasLauncher) { throw 'Standalone Python launcher missing from archive.' }
    $entryCount = $entries.Count
} finally {
    $zip.Dispose()
}
$tarExit = $null
if (!(Test-Path -LiteralPath $staging)) {
    New-Item -ItemType Directory -Path $staging | Out-Null
    [IO.File]::WriteAllText($pending, $md5)
    & tar.exe -xf $archive -C $staging
    $tarExit = $LASTEXITCODE
}
# Windows bsdtar can skip a Unicode filename with a warning. Validate every entry
# against the verified central directory and repair missing or truncated entries.
$repaired = 0
$zip = [IO.Compression.ZipFile]::OpenRead($archive)
try {
    foreach ($entry in $zip.Entries) {
        $dest = [IO.Path]::GetFullPath([IO.Path]::Combine($staging, $entry.FullName))
        if (!$dest.StartsWith($staging + '\', [StringComparison]::OrdinalIgnoreCase)) {
            throw "Invalid archive destination."
        }
        if ($entry.FullName.EndsWith('/')) { [IO.Directory]::CreateDirectory($dest) | Out-Null; continue }
        if (([IO.File]::Exists($dest)) -and ([IO.FileInfo]::new($dest).Length -eq $entry.Length)) { continue }
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dest)) | Out-Null
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $dest, $true)
        if ([IO.FileInfo]::new($dest).Length -ne $entry.Length) { throw "Incomplete entry: $dest" }
        $repaired++
    }
} finally {
    $zip.Dispose()
}
$verified = [ordered]@{
    package = $name; source = $remote; bytes = $bytes; md5 = $md5; sha256 = $digest
    archive_entries = $entryCount; uncompressed_bytes = $uncompressed; longest_entry_characters = $longest
    tar_exit = $tarExit; restored_entries = $repaired
    extracted_utc = [DateTime]::UtcNow.ToString('o')
}
$verified | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $staging $receiptName) -Encoding utf8
# Only publish this newly owned, validated sibling directory under its intended name.
if ([IO.Path]::GetDirectoryName($Destination) -ne [IO.Path]::GetDirectoryName($staging)) {
    throw 'Staging and destination must be siblings.'
}
[IO.Directory]::Move($staging, $Destination)
Write-Output "Extracted verified Isaac Sim 6.2.0 to $Destination"
