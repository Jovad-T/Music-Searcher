$ErrorActionPreference = "Stop"

$repoDir = Split-Path -Parent $PSScriptRoot
$stageDir = Join-Path $repoDir "build\stage"
$stageDesktopDir = Join-Path $stageDir "desktop"
$releaseDir = Join-Path $repoDir "release"

New-Item -ItemType Directory -Force -Path $stageDir, $stageDesktopDir, $releaseDir | Out-Null

# 1. Recompile MusicSearcher.exe launcher with bundled runtime support
$csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$exeOut = Join-Path $repoDir "MusicSearcher.exe"
$iconPath = Join-Path $PSScriptRoot "MusicSearcher.ico"
$csSource = Join-Path $PSScriptRoot "MusicSearcherLauncher.cs"

Write-Output "Compiling MusicSearcher.exe..."
& $csc /nologo /target:winexe /optimize+ /utf8output /out:$exeOut /win32icon:$iconPath /reference:System.Windows.Forms.dll /reference:System.Drawing.dll $csSource
if ($LASTEXITCODE -ne 0) { throw "csc compilation failed with exit code $LASTEXITCODE" }

# 2. Stage application files alongside bundled runtime & ffmpeg
Copy-Item -Force $exeOut (Join-Path $stageDir "MusicSearcher.exe")
Copy-Item -Force (Join-Path $repoDir "app.py") (Join-Path $stageDir "app.py")
Copy-Item -Force $iconPath (Join-Path $stageDesktopDir "MusicSearcher.ico")
$pngIconPath = Join-Path $PSScriptRoot "MusicSearcher.png"
if (Test-Path $pngIconPath) {
    Copy-Item -Force $pngIconPath (Join-Path $stageDesktopDir "MusicSearcher.png")
}
$stageModulesDir = Join-Path $stageDir "modules"
if (Test-Path $stageModulesDir) { Remove-Item -Recurse -Force $stageModulesDir }
Copy-Item -Recurse -Force (Join-Path $repoDir "modules") $stageModulesDir
$modelsSrc = Join-Path $repoDir "models"
$stageModelsDir = Join-Path $stageDir "models"
if (Test-Path $modelsSrc) {
    if (Test-Path $stageModelsDir) { Remove-Item -Recurse -Force $stageModelsDir }
    Copy-Item -Recurse -Force $modelsSrc $stageModelsDir
}
$mobileSrc = Join-Path $repoDir "mobile_app"
$stageMobileDir = Join-Path $stageDir "mobile_app"
if (Test-Path $mobileSrc) {
    if (Test-Path $stageMobileDir) { Remove-Item -Recurse -Force $stageMobileDir }
    Copy-Item -Recurse -Force $mobileSrc $stageMobileDir
}

# 3. Ensure MusicSearcher.nsi has UTF-8 BOM so NSIS 3.04 parses Korean text cleanly
$nsiPath = Join-Path $PSScriptRoot "MusicSearcher.nsi"
$nsiText = [System.IO.File]::ReadAllText($nsiPath, [System.Text.UTF8Encoding]::new($false))
[System.IO.File]::WriteAllText($nsiPath, $nsiText, [System.Text.UTF8Encoding]::new($true))

# 4. Find makensis.exe and compile installer
$makensis = Get-ChildItem -Path "$env:LOCALAPPDATA\electron-builder\Cache" -Recurse -Filter "makensis.exe" -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
if (-not $makensis) {
    $cmd = Get-Command makensis.exe -ErrorAction SilentlyContinue
    if ($cmd) { $makensis = $cmd.Source }
}
if (-not $makensis) { throw "makensis.exe not found!" }

Write-Output "Building Windows installer with $makensis ..."
& $makensis /V2 $nsiPath
if ($LASTEXITCODE -ne 0) { throw "makensis failed with exit code $LASTEXITCODE" }

Get-Item (Join-Path $releaseDir "MusicSearcher-Setup-*.exe") | Select-Object FullName, Length, LastWriteTime
