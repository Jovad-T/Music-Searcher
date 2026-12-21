#!/bin/bash
# Build self-contained macOS Music Searcher.app and distributable .dmg installer
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BUILD_DIR="$REPO_DIR/build/mac"
CACHE_DIR="$BUILD_DIR/cache"
RELEASE_DIR="$REPO_DIR/release"
APP_NAME="Music Searcher"

mkdir -p "$BUILD_DIR" "$CACHE_DIR" "$RELEASE_DIR"

# 1. Read APP_VERSION from app.py
APP_VERSION="$(python3 - "$REPO_DIR/app.py" <<'PYEOF'
import re, sys
with open(sys.argv[1], "r", encoding="utf-8") as f:
    m = re.search(r'^\s*APP_VERSION\s*=\s*["\']([^"\']+)["\']', f.read(), re.M)
print(m.group(1).strip() if m else "2.9.5")
PYEOF
)"

RAW_ARCH="$(uname -m)"
if [ "$RAW_ARCH" = "arm64" ] || [ "$RAW_ARCH" = "aarch64" ]; then
  ARCH_TAG="arm64"
  PBS_TRIPLE="aarch64-apple-darwin"
  FF_ARCH="arm64"
else
  ARCH_TAG="x64"
  PBS_TRIPLE="x86_64-apple-darwin"
  FF_ARCH="amd64"
fi

echo "==> Building ${APP_NAME} v${APP_VERSION} for macOS (${ARCH_TAG})"

APP_BUNDLE="$BUILD_DIR/${APP_NAME}.app"
CONTENTS_DIR="$APP_BUNDLE/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RES_DIR="$CONTENTS_DIR/Resources"
APP_RES_DIR="$RES_DIR/app"
RUNTIME_DIR="$RES_DIR/runtime"
BIN_DIR="$RES_DIR/bin"

rm -rf "$APP_BUNDLE"
mkdir -p "$MACOS_DIR" "$APP_RES_DIR" "$APP_RES_DIR/desktop" "$RUNTIME_DIR" "$BIN_DIR"

# 2. Download relocatable Python 3.11 (astral-sh/python-build-standalone)
PY_TAR="$CACHE_DIR/python311-${ARCH_TAG}.tar.gz"
if [ ! -f "$PY_TAR" ]; then
  echo "==> Resolving latest python-build-standalone Python 3.11 (${PBS_TRIPLE})..."
  PY_URL="$(python3 - "$PBS_TRIPLE" <<'PYEOF'
import json, os, sys, urllib.request
triple = sys.argv[1]
headers = {"User-Agent": "MusicSearcher-Builder", "Accept": "application/vnd.github+json"}
tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
if tok:
    headers["Authorization"] = f"Bearer {tok}"
try:
    req = urllib.request.Request(
        "https://api.github.com/repos/astral-sh/python-build-standalone/releases/latest",
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    for a in data.get("assets", []):
        name = a.get("name", "")
        if name.startswith("cpython-3.11.") and triple in name and name.endswith("install_only.tar.gz"):
            print(a["browser_download_url"])
            sys.exit(0)
except Exception as ex:
    sys.stderr.write(f"API lookup fallback ({ex})\n")

# Verified rate-limit-free direct download fallback
print(f"https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.11.18%2B20261215-{triple}-install_only.tar.gz")
PYEOF
)"
  echo "==> Downloading Python 3.11 from $PY_URL ..."
  curl -fL --retry 3 "$PY_URL" -o "$PY_TAR"
fi

echo "==> Extracting bundled Python 3.11 runtime..."
tar -xzf "$PY_TAR" --strip-components=1 -C "$RUNTIME_DIR"
PY_EXE="$RUNTIME_DIR/bin/python3"
"$PY_EXE" --version

# 3. Install Python dependencies into bundled runtime
echo "==> Installing Python packages into bundled runtime..."
"$PY_EXE" -m pip install --upgrade pip --no-cache-dir
"$PY_EXE" -m pip install --no-cache-dir \
  streamlit \
  "yt-dlp[default]" \
  librosa \
  numpy \
  onnxruntime \
  requests \
  groq \
  google-genai \
  shazamio \
  nest-asyncio \
  soundfile \
  Pillow \
  cryptography

# Trim large test suites inside site-packages to keep DMG lean
SITE_PKG="$("$PY_EXE" -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")"
for sub in numpy/tests scipy/tests pandas/tests pyarrow/tests matplotlib/tests; do
  rm -rf "$SITE_PKG/$sub" || true
done

echo "==> Verifying bundled Python imports..."
"$PY_EXE" -c "import streamlit, yt_dlp, librosa, numpy, onnxruntime, requests, groq, shazamio, nest_asyncio, soundfile, PIL; from google import genai; print('MAC RUNTIME OK:', streamlit.__version__, yt_dlp.version.__version__, onnxruntime.__version__)"

# 4. Bundle static macOS ffmpeg & ffprobe binaries (no Homebrew dylib dependency)
download_static_ff() {
  local tool="$1"
  local dest="$BIN_DIR/$tool"
  local zip_path="$CACHE_DIR/${tool}-${FF_ARCH}.zip"
  local urls=(
    "https://ffmpeg.martin-riedl.de/redirect/latest/macos/${FF_ARCH}/release/${tool}.zip"
  )
  if [ "$FF_ARCH" = "amd64" ]; then
    urls+=("https://evermeet.cx/ffmpeg/getrelease/${tool}/zip")
  fi

  if [ ! -f "$zip_path" ]; then
    local ok=0
    for u in "${urls[@]}"; do
      echo "==> Downloading static macOS ${tool} (${FF_ARCH}) from $u ..."
      if curl -fL --retry 3 --max-time 180 "$u" -o "$zip_path"; then
        ok=1
        break
      fi
    done
    if [ "$ok" -ne 1 ]; then
      rm -f "$zip_path"
      return 1
    fi
  fi

  local tmp_ex="$BUILD_DIR/tmp_${tool}"
  rm -rf "$tmp_ex"
  mkdir -p "$tmp_ex"
  unzip -qo "$zip_path" -d "$tmp_ex"
  local found
  found="$(find "$tmp_ex" -type f -name "$tool" -print -quit)"
  if [ -z "$found" ]; then
    return 1
  fi
  cp -f "$found" "$dest"
  chmod +x "$dest"
  rm -rf "$tmp_ex"
  return 0
}

download_static_ff "ffmpeg"
download_static_ff "ffprobe"
"$BIN_DIR/ffmpeg" -version | head -n 1

# 5. Copy application source, modules, models, and mobile_app
echo "==> Staging application files..."
cp -f "$REPO_DIR/app.py" "$APP_RES_DIR/app.py"
cp -f "$SCRIPT_DIR/MusicSearcher.png" "$APP_RES_DIR/desktop/MusicSearcher.png"
cp -R "$REPO_DIR/modules" "$APP_RES_DIR/modules"
if [ -d "$REPO_DIR/models" ]; then
  cp -R "$REPO_DIR/models" "$APP_RES_DIR/models"
fi
if [ -d "$REPO_DIR/mobile_app" ]; then
  cp -R "$REPO_DIR/mobile_app" "$APP_RES_DIR/mobile_app"
fi
find "$APP_RES_DIR" -name "__pycache__" -type d -exec rm -rf {} + || true

# 6. Install launcher executable
cp -f "$SCRIPT_DIR/mac_launcher.sh" "$MACOS_DIR/MusicSearcher"
chmod +x "$MACOS_DIR/MusicSearcher"

# 7. Generate macOS .icns icon from MusicSearcher.png
echo "==> Generating MusicSearcher.icns..."
ICONSET="$BUILD_DIR/MusicSearcher.iconset"
rm -rf "$ICONSET"
mkdir -p "$ICONSET"
SRC_PNG="$SCRIPT_DIR/MusicSearcher.png"
sips -z 16 16     "$SRC_PNG" --out "$ICONSET/icon_16x16.png"      >/dev/null
sips -z 32 32     "$SRC_PNG" --out "$ICONSET/icon_16x16@2x.png"   >/dev/null
sips -z 32 32     "$SRC_PNG" --out "$ICONSET/icon_32x32.png"      >/dev/null
sips -z 64 64     "$SRC_PNG" --out "$ICONSET/icon_32x32@2x.png"   >/dev/null
sips -z 128 128   "$SRC_PNG" --out "$ICONSET/icon_128x128.png"    >/dev/null
sips -z 256 256   "$SRC_PNG" --out "$ICONSET/icon_128x128@2x.png" >/dev/null
sips -z 256 256   "$SRC_PNG" --out "$ICONSET/icon_256x256.png"    >/dev/null
sips -z 512 512   "$SRC_PNG" --out "$ICONSET/icon_256x256@2x.png" >/dev/null
sips -z 512 512   "$SRC_PNG" --out "$ICONSET/icon_512x512.png"    >/dev/null
sips -z 1024 1024 "$SRC_PNG" --out "$ICONSET/icon_512x512@2x.png" >/dev/null
iconutil -c icns "$ICONSET" -o "$RES_DIR/MusicSearcher.icns"
rm -rf "$ICONSET"

# 8. Write Info.plist
cat > "$CONTENTS_DIR/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>${APP_NAME}</string>
    <key>CFBundleDisplayName</key>
    <string>${APP_NAME}</string>
    <key>CFBundleIdentifier</key>
    <string>com.jovadt.musicsearcher</string>
    <key>CFBundleVersion</key>
    <string>${APP_VERSION}</string>
    <key>CFBundleShortVersionString</key>
    <string>${APP_VERSION}</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleExecutable</key>
    <string>MusicSearcher</string>
    <key>CFBundleIconFile</key>
    <string>MusicSearcher.icns</string>
    <key>LSMinimumSystemVersion</key>
    <string>12.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
PLIST

# 9. Ad-hoc sign the app bundle (required for Apple Silicon macOS)
echo "==> Ad-hoc code signing ${APP_NAME}.app..."
codesign --force --deep --sign - "$APP_BUNDLE"

# 10. Create distributable compressed DMG with Applications shortcut
DMG_STAGE="$BUILD_DIR/dmg_stage"
rm -rf "$DMG_STAGE"
mkdir -p "$DMG_STAGE"
cp -R "$APP_BUNDLE" "$DMG_STAGE/"
ln -s /Applications "$DMG_STAGE/Applications"

cat > "$DMG_STAGE/처음 실행 안내.txt" <<'GUIDE'
[Music Searcher macOS 설치 및 처음 실행 방법]

1. 'Music Searcher.app' 아이콘을 옆의 'Applications(응용 프로그램)' 폴더로 드래그해 복사하세요.
2. 응용 프로그램 폴더에서 'Music Searcher'를 실행하세요.

※ 만약 macOS 보안 경고("확인되지 않은 개발자" 또는 "손상되어 열 수 없음")가 뜨는 경우:
   - 방법 A: 'Music Searcher' 앱을 마우스 오른쪽 클릭(또는 Control+클릭) → [열기] 클릭
   - 방법 B: 터미널(Terminal)을 열고 아래 명령어 한 줄을 붙여넣고 Enter:
       xattr -cr "/Applications/Music Searcher.app"

이후부터는 일반 맥 앱처럼 바로 실행되며, 새 버전 출시 시 자동으로 업데이트됩니다!
GUIDE

DMG_OUT="$RELEASE_DIR/MusicSearcher-Mac-${APP_VERSION}-${ARCH_TAG}.dmg"
rm -f "$DMG_OUT"
echo "==> Packaging DMG: $DMG_OUT ..."
hdiutil create \
  -volname "${APP_NAME} ${APP_VERSION}" \
  -srcfolder "$DMG_STAGE" \
  -ov \
  -format UDZO \
  "$DMG_OUT"

ls -lh "$DMG_OUT"
shasum -a 256 "$DMG_OUT"
echo "==> macOS build complete: $DMG_OUT"
