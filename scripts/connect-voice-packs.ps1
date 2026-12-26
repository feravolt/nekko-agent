# Run after installing the optional voice packs. Keep the application's own
# checksums and subfolders, and leave the user's voice library in the profile.
$ErrorActionPreference = 'Stop'
$source = Join-Path $env:USERPROFILE '.nekko\nekko-agent\voice-packs'
$target = 'C:\AI\MODELS\audio\voice-packs'
$parent = Get-Item -LiteralPath (Split-Path -LiteralPath $target)
if (!$parent.PSIsContainer -or $parent.LinkType) { throw 'Check the audio models directory.' }
if (Get-Process -Name NekkoAgent,nekkod -ErrorAction SilentlyContinue) { throw 'Close Nekko Agent before moving its voice packs.' }
$dir = Get-Item -LiteralPath $source -ErrorAction SilentlyContinue
if ($dir -and $dir.LinkType -eq 'Junction' -and $dir.Target -eq $target) { return }
if ($dir) {
    if ($dir.LinkType -or !$dir.PSIsContainer -or $dir.FullName -ne $source -or $dir.PSDrive.Name -ne 'C') {
        throw 'Expected the ordinary voice-packs directory on drive C.'
    }
    if (Test-Path -LiteralPath $target) { throw 'Both locations exist. No folders were merged.' }
} elseif (!(Test-Path -LiteralPath $target -PathType Container)) {
    throw 'Install the four voice packs in Settings first.'
}
$check = if ($dir) { $source } else { $target }
if ((Get-Item -LiteralPath $check).LinkType) { throw 'Unexpected link in the pack location.' }
foreach ($name in 'kokoro','transcribe','ffmpeg','openvoice') {
    $pack = Get-Content -LiteralPath (Join-Path $check "$name\pack.json") -Raw | ConvertFrom-Json
    if (!$pack.version -or !$pack.files.Count) { throw "Incomplete pack: $name" }
}
if ($dir) { Move-Item -LiteralPath $source -Destination $target }
try {
    New-Item -ItemType Junction -Path $source -Target $target -ErrorAction Stop | Out-Null
} catch {
    if ($dir -and !(Test-Path -LiteralPath $source) -and (Get-Item -LiteralPath $target).FullName -eq $target) {
        Move-Item -LiteralPath $target -Destination $source
    }
    throw
}
Get-Item -LiteralPath $source | Select-Object FullName, LinkType, Target
