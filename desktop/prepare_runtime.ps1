$ErrorActionPreference = "Stop"

$repoDir = Split-Path -Parent $PSScriptRoot
$buildDir = Join-Path $repoDir "build"
$cacheDir = Join-Path $buildDir "cache"
$stageDir = Join-Path $buildDir "stage"
$runtimeDir = Join-Path $stageDir "runtime"
$binDir = Join-Path $stageDir "bin"

New-Item -ItemType Directory -Force -Path $cacheDir, $stageDir, $binDir | Out-Null

$pyZip = Join-Path $cacheDir "python-3.11.9-embed-amd64.zip"
$getPip = Join-Path $cacheDir "get-pip.py"

if (-not (Test-Path $pyZip)) {
    Write-Output "Downloading Python 3.11.9 embeddable..."
    Invoke-WebRequest -UseBasicParsing -Uri "https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip" -OutFile $pyZip
}

if (-not (Test-Path $getPip)) {
    Write-Output "Downloading get-pip.py..."
    Invoke-WebRequest -UseBasicParsing -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile $getPip
}

if (Test-Path $runtimeDir) {
    Remove-Item -Recurse -Force $runtimeDir
}
New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null

Write-Output "Extracting Python 3.11.9 embeddable..."
Expand-Archive -Path $pyZip -DestinationPath $runtimeDir -Force

# Enable site-packages in python311._pth
$pthFile = Join-Path $runtimeDir "python311._pth"
@(
    "python311.zip",
    ".",
    "..",
    "Lib\site-packages",
    "import site"
) | Set-Content -Path $pthFile -Encoding ASCII

$pyExe = Join-Path $runtimeDir "python.exe"

Write-Output "Bootstrapping pip..."
& $pyExe $getPip --no-warn-script-location
if ($LASTEXITCODE -ne 0) { throw "get-pip.py failed with exit code $LASTEXITCODE" }

Write-Output "Installing Python dependencies into bundled runtime..."
$packages = @(
    "streamlit",
    "yt-dlp[default]",
    "librosa",
    "numpy",
    "onnxruntime",
    "requests",
    "groq",
    "google-genai",
    "shazamio",
    "nest-asyncio",
    "soundfile",
    "Pillow",
    "cryptography"
)
& $pyExe -m pip install --no-cache-dir --no-warn-script-location @packages
if ($LASTEXITCODE -ne 0) { throw "pip install failed with exit code $LASTEXITCODE" }

# Copy ffmpeg & ffprobe
$ffmpegSrcDir = Split-Path -Parent (Get-Command ffmpeg.exe).Source
Write-Output "Copying ffmpeg & ffprobe from $ffmpegSrcDir..."
Copy-Item -Force (Join-Path $ffmpegSrcDir "ffmpeg.exe") (Join-Path $binDir "ffmpeg.exe")
if (Test-Path (Join-Path $ffmpegSrcDir "ffprobe.exe")) {
    Copy-Item -Force (Join-Path $ffmpegSrcDir "ffprobe.exe") (Join-Path $binDir "ffprobe.exe")
}

# Trim large test suites inside site-packages to keep installer lean
$sitePkg = Join-Path $runtimeDir "Lib\site-packages"
$trimTargets = @(
    "numpy\tests",
    "scipy\tests",
    "pandas\tests",
    "pyarrow\tests",
    "matplotlib\tests"
)
foreach ($rel in $trimTargets) {
    $full = Join-Path $sitePkg $rel
    if (Test-Path $full) {
        Remove-Item -Recurse -Force $full -ErrorAction SilentlyContinue
    }
}

Write-Output "Verifying bundled runtime imports..."
& $pyExe -c "import streamlit, yt_dlp, librosa, numpy, requests, groq, shazamio, nest_asyncio, soundfile; from google import genai; print('RUNTIME OK:', streamlit.__version__, yt_dlp.version.__version__)"
if ($LASTEXITCODE -ne 0) { throw "Runtime verification failed!" }

Write-Output "Bundled runtime ready at $stageDir"
