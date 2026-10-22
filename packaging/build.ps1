# Builds the distributable Windows app (CPU).
#   full  (default): bundles the 600 MB model -> install and use offline
#   -Lite         : ships without weights (~140 MB), downloads them on first run
#
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Lite
param([switch]$Lite)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "venv not found: $py" }

$suffix = if ($Lite) { '-lite' } else { '' }

Write-Host '== cleaning =='
Remove-Item build, dist -Recurse -Force -ErrorAction SilentlyContinue

Write-Host '== freezing (PyInstaller) =='
& $py -m PyInstaller packaging\vieneu.spec --noconfirm --distpath dist --workpath build
if (-not (Test-Path 'dist\VieNeuTTS\VieNeuTTS.exe')) { throw 'PyInstaller did not produce dist\VieNeuTTS\VieNeuTTS.exe' }

if ($Lite) {
    Write-Host '== lite build: model weights are downloaded on first launch =='
} else {
    Write-Host '== copying offline model bundle (~600 MB) =='
    $dest = Join-Path $root 'dist\VieNeuTTS\models\bundle'
    New-Item -ItemType Directory -Force $dest | Out-Null
    robocopy (Join-Path $root 'models\bundle') $dest /E /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE)" }
}

Write-Host '== zipping =='
New-Item -ItemType Directory -Force (Join-Path $root 'release') | Out-Null
$zip = Join-Path $root "release\VieNeuTTS-win64-cpu$suffix.zip"
Remove-Item $zip -Force -ErrorAction SilentlyContinue
Compress-Archive -Path (Join-Path $root 'dist\VieNeuTTS\*') -DestinationPath $zip -CompressionLevel Optimal

Write-Host '== building installer =='
$iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($iscc) {
    & $iscc "/DSourceDir=$root\dist\VieNeuTTS" "/DOutBase=VieNeuTTS-Setup-1.0.0$suffix" packaging\installer.iss | Select-Object -Last 3
    if ($LASTEXITCODE -ne 0) { throw "ISCC failed ($LASTEXITCODE)" }
} else {
    Write-Warning 'Inno Setup not found - skipping installer, zip only (see packaging\installer.iss)'
}

$folderMb = [math]::Round((Get-ChildItem (Join-Path $root 'dist\VieNeuTTS') -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
$zipMb = [math]::Round((Get-Item $zip).Length / 1MB)
Write-Host "== done: dist\VieNeuTTS ($folderMb MB) -> release\$(Split-Path $zip -Leaf) ($zipMb MB) =="
