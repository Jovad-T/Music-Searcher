#!/bin/bash
# Music Searcher — macOS Native App Bundle Launcher
set -u

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CONTENTS_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
APP_BUNDLE="$(cd "$CONTENTS_DIR/.." && pwd)"
RES_DIR="$CONTENTS_DIR/Resources"
APP_DIR="$RES_DIR/app"
RUNTIME_BIN="$RES_DIR/runtime/bin"
BIN_DIR="$RES_DIR/bin"
PYTHON_EXE="$RUNTIME_BIN/python3"

DATA_ROOT="$HOME/Library/Application Support/MusicSearcher"
LOG_DIR="$DATA_ROOT/logs"
LOCK_DIR="$DATA_ROOT/run"
mkdir -p "$LOG_DIR" "$LOCK_DIR"
LOG_FILE="$LOG_DIR/launcher.log"
PID_FILE="$LOCK_DIR/streamlit.pid"
PORT_FILE="$LOCK_DIR/streamlit.port"

SKIP_UPDATE=0
for arg in "$@"; do
  if [ "$arg" = "--skip-update" ]; then
    SKIP_UPDATE=1
  fi
done

log() {
  printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >> "$LOG_FILE" 2>/dev/null || true
}

show_alert() {
  local msg="$1"
  osascript -e "display alert \"Music Searcher\" message \"${msg//\"/\\\"}\" as warning" >/dev/null 2>&1 || true
}

if [ ! -f "$APP_DIR/app.py" ]; then
  show_alert "app.py 파일을 찾을 수 없습니다. 앱을 다시 설치해 주세요."
  exit 1
fi

if [ ! -x "$PYTHON_EXE" ]; then
  PYTHON_EXE="$(command -v python3 || true)"
fi
if [ -z "${PYTHON_EXE:-}" ] || [ ! -x "$PYTHON_EXE" ]; then
  show_alert "내장 Python 런타임을 찾을 수 없습니다. 앱을 다시 설치해 주세요."
  exit 1
fi

export MUSIC_SEARCHER_DESKTOP="1"
export PYTHONUTF8="1"
export PYTHONIOENCODING="utf-8"
export PYTHONNOUSERSITE="1"
export PATH="$BIN_DIR:$RUNTIME_BIN:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"

# 1. If already running and healthy, simply reopen/focus the existing app URL
if [ -f "$PID_FILE" ] && [ -f "$PORT_FILE" ]; then
  OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  OLD_PORT="$(cat "$PORT_FILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null && [ -n "$OLD_PORT" ]; then
    if curl -sf --max-time 1 "http://127.0.0.1:${OLD_PORT}/_stcore/health" >/dev/null 2>&1; then
      log "Existing instance healthy on port $OLD_PORT (pid $OLD_PID); focusing."
      open "http://localhost:${OLD_PORT}" >/dev/null 2>&1 || true
      exit 0
    fi
  fi
fi

# 2. Launch-time GitHub Releases Auto-Update Check (fast 4s timeout)
if [ "$SKIP_UPDATE" -eq 0 ]; then
  UPD_INFO="$("$PYTHON_EXE" - "$APP_DIR" <<'PYEOF' 2>/dev/null || true
import json, os, re, sys
app_dir = sys.argv[1]
sys.path.insert(0, app_dir)
settings_path = os.path.expanduser("~/Library/Application Support/MusicSearcher/data/settings.json")
auto_upd = True
if os.path.exists(settings_path):
    try:
        with open(settings_path, "r", encoding="utf-8") as f:
            auto_upd = bool(json.load(f).get("auto_update", True))
    except Exception:
        auto_upd = True
if not auto_upd:
    sys.exit(0)
cur_ver = "0.0.0"
try:
    with open(os.path.join(app_dir, "app.py"), "r", encoding="utf-8") as f:
        m = re.search(r'^\s*APP_VERSION\s*=\s*["\']([^"\']+)["\']', f.read(), re.M)
        if m:
            cur_ver = m.group(1).strip()
except Exception:
    pass
from modules.storage import check_github_latest_release
info = check_github_latest_release(cur_ver)
if info.get("has_update") and info.get("download_url"):
    print(f"{cur_ver}|{info['tag_name']}|{info['asset_name']}|{info['download_url']}")
PYEOF
)"
  if [ -n "$UPD_INFO" ]; then
    IFS='|' read -r CUR_V NEW_TAG ASSET_NAME DL_URL <<< "$UPD_INFO"
    ANS="$(osascript -e "button returned of (display dialog \"새로운 버전(${NEW_TAG})이 GitHub에 출시되었습니다!\\n(현재 버전: v${CUR_V})\\n\\n지금 자동으로 다운로드하고 업데이트하시겠습니까?\\n(설치 완료 후 앱이 자동으로 다시 실행됩니다.)\" with title \"Music Searcher 자동 업데이트\" buttons {\"나중에\", \"지금 업데이트\"} default button \"지금 업데이트\" with icon note)" 2>/dev/null || true)"
    if [ "$ANS" = "지금 업데이트" ]; then
      osascript -e "display notification \"${NEW_TAG} 다운로드 및 업데이트를 시작합니다...\" with title \"Music Searcher\"" >/dev/null 2>&1 || true
      UPD_RES="$("$PYTHON_EXE" - "$APP_DIR" "$DL_URL" "$ASSET_NAME" <<'PYEOF' 2>>"$LOG_FILE" || true
import sys
app_dir, dl_url, asset_name = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, app_dir)
from modules.storage import download_and_apply_macos_update
ok, msg = download_and_apply_macos_update(dl_url, asset_name, app_dir)
print("OK" if ok else f"ERR:{msg}")
PYEOF
)"
      if [ "$UPD_RES" = "OK" ]; then
        log "Auto-update handoff launched for $NEW_TAG"
        exit 0
      else
        log "Auto-update failed: $UPD_RES"
        show_alert "자동 업데이트에 실패해 기존 버전으로 실행합니다.\n(${UPD_RES#ERR:})"
      fi
    fi
  fi
fi

# 3. Ensure Streamlit credentials file exists to skip first-run email prompt
mkdir -p "$HOME/.streamlit"
if [ ! -f "$HOME/.streamlit/credentials.toml" ]; then
  printf '[general]\nemail = ""\n' > "$HOME/.streamlit/credentials.toml"
fi

# 4. Find a free localhost port (checking both IPv4 & IPv6)
PORT="$("$PYTHON_EXE" - <<'PYEOF'
import socket
def is_free(port):
    for family, addr in [(socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")]:
        try:
            s = socket.socket(family, socket.SOCK_STREAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((addr, port))
            s.close()
        except OSError:
            if family == socket.AF_INET:
                return False
            # Ignore if IPv6 disabled, fail if address in use
            try:
                t = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
                t.settimeout(0.2)
                connected = (t.connect_ex(("::1", port)) == 0)
                t.close()
                if connected:
                    return False
            except Exception:
                pass
    return True

for p in range(8501, 8601):
    if is_free(p):
        print(p)
        break
else:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    print(s.getsockname()[1])
    s.close()
PYEOF
)"

APP_URL="http://localhost:${PORT}"
HEALTH_URL="http://127.0.0.1:${PORT}/_stcore/health"
log "Starting Streamlit on port $PORT (bundle: $APP_BUNDLE)"

# 5. Start Streamlit server
cd "$APP_DIR"
"$PYTHON_EXE" -m streamlit run "$APP_DIR/app.py" \
  --server.port "$PORT" \
  --server.address localhost \
  --server.headless true \
  --server.fileWatcherType none \
  --server.maxUploadSize 1024 \
  --server.websocketPingInterval 25 \
  --server.disconnectedSessionTTL 3600 \
  --browser.gatherUsageStats false \
  --global.developmentMode false \
  >> "$LOG_FILE" 2>&1 &
ST_PID=$!
echo "$ST_PID" > "$PID_FILE"
echo "$PORT" > "$PORT_FILE"

cleanup() {
  if kill -0 "$ST_PID" 2>/dev/null; then
    kill "$ST_PID" 2>/dev/null || true
    sleep 1
    kill -9 "$ST_PID" 2>/dev/null || true
  fi
  rm -f "$PID_FILE" "$PORT_FILE"
}
trap cleanup EXIT INT TERM

# 6. Wait for Streamlit server health check (up to 45s)
READY=0
for _ in $(seq 1 180); do
  if ! kill -0 "$ST_PID" 2>/dev/null; then
    break
  fi
  if curl -sf --max-time 1 "$HEALTH_URL" >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 0.25
done

if [ "$READY" -ne 1 ]; then
  show_alert "Music Searcher 서버를 시작하지 못했습니다.\n로그 확인: ~/Library/Application Support/MusicSearcher/logs/launcher.log"
  exit 1
fi

# 7. Launch standalone desktop-style browser window (Chrome/Edge/Brave --app mode, or Safari fallback)
CHROME_BIN=""
for cand in \
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  "$HOME/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" \
  "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser" \
  "/Applications/Chromium.app/Contents/MacOS/Chromium"; do
  if [ -x "$cand" ]; then
    CHROME_BIN="$cand"
    break
  fi
done

if [ -n "$CHROME_BIN" ]; then
  PROFILE_DIR="$DATA_ROOT/AppWindowProfile"
  mkdir -p "$PROFILE_DIR"
  "$CHROME_BIN" \
    "--app=${APP_URL}" \
    "--user-data-dir=${PROFILE_DIR}" \
    "--no-first-run" \
    "--no-default-browser-check" \
    "--disable-background-timer-throttling" \
    "--disable-backgrounding-occluded-windows" \
    "--disable-renderer-backgrounding" \
    >/dev/null 2>&1 &
  BROWSER_PID=$!
  wait "$BROWSER_PID" 2>/dev/null || true
  # Brief grace wait in case Chrome handed off to an existing profile window
  sleep 2
  while pgrep -f "user-data-dir=${PROFILE_DIR}" >/dev/null 2>&1; do
    sleep 1
  done
else
  open "$APP_URL"
  osascript -e "display dialog \"Music Searcher가 기본 브라우저(Safari)에서 열렸습니다.\\n\\n사용을 마치면 아래 [서버 종료] 버튼을 눌러주세요.\" with title \"Music Searcher 실행 중\" buttons {\"브라우저 다시 열기\", \"서버 종료\"} default button \"서버 종료\"" >/dev/null 2>&1 || true
fi
