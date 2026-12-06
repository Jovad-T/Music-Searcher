$ErrorActionPreference = "Stop"

$repoDir = Split-Path -Parent $PSScriptRoot
$exePath = Join-Path $repoDir "MusicSearcher.exe"
$iconPath = Join-Path $PSScriptRoot "MusicSearcher.ico"

if (-not (Test-Path $exePath)) {
    throw "MusicSearcher.exe not found at $exePath"
}

$wsh = New-Object -ComObject WScript.Shell

$targets = @(
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "Music Searcher.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Programs")) "Music Searcher.lnk")
)

foreach ($lnkPath in $targets) {
    $shortcut = $wsh.CreateShortcut($lnkPath)
    $shortcut.TargetPath = $exePath
    $shortcut.WorkingDirectory = $repoDir
    $shortcut.IconLocation = "$iconPath,0"
    $shortcut.Description = "Music Searcher Desktop App"
    $shortcut.Save()
    Write-Output "Created shortcut: $lnkPath"
}
