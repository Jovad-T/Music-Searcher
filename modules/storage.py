import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
try:
    import streamlit as st
except ImportError:
    st = None

CLOUD_TEMP_DIR = os.path.join(tempfile.gettempdir(), "music_searcher_temp")
os.makedirs(CLOUD_TEMP_DIR, exist_ok=True)

IS_DESKTOP = os.environ.get("MUSIC_SEARCHER_DESKTOP") == "1"
SUBPROCESS_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
if sys.platform == "darwin":
    DESKTOP_DATA_DIR = os.path.join(
        os.path.expanduser("~"),
        "Library",
        "Application Support",
        "MusicSearcher",
        "data",
    )
else:
    DESKTOP_DATA_DIR = os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
        "MusicSearcher",
        "data",
    )
DEFAULT_DESKTOP_SAVE_DIR = os.path.join(os.path.expanduser("~"), "Downloads", "MusicSearcher")
DEFAULT_CLIPS_SAVE_DIR = os.path.join(DEFAULT_DESKTOP_SAVE_DIR, "Clips")

if IS_DESKTOP:
    os.makedirs(DESKTOP_DATA_DIR, exist_ok=True)


def _desktop_json_path(name):
    return os.path.join(DESKTOP_DATA_DIR, f"{name}.json")


def read_json_store(name, default):
    if not IS_DESKTOP:
        return default
    path = _desktop_json_path(name)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def write_json_store(name, data):
    if not IS_DESKTOP:
        return False
    try:
        os.makedirs(DESKTOP_DATA_DIR, exist_ok=True)
        path = _desktop_json_path(name)
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
        return True
    except Exception:
        return False


DEFAULT_SEARCH_SOURCES = [
    "YouTube",
    "YouTube Music",
    "SoundCloud",
    "Hearthis",
]

ALL_PUBLIC_SEARCH_SOURCES = [
    "YouTube",
    "YouTube Music",
    "SoundCloud",
    "Bandcamp",
    "Hearthis",
    "Mixcloud",
    "Dailymotion",
    "Bilibili",
]


def load_desktop_settings():
    defaults = {
        "app_theme": "Dark",
        "active_format": "MP3",
        "direct_save": True,
        "auto_analyze": True,
        "embed_artwork": True,
        "save_artwork_file": False,
        "artwork_optin_v297": True,
        "auto_update": True,
        "save_dir": DEFAULT_DESKTOP_SAVE_DIR,
        "yt_browser_cookies": "",
        "yt_cookies_file": "",
        "yt_include_official": True,
        "search_sources": list(DEFAULT_SEARCH_SOURCES),
        "slskd_enabled": False,
        "slskd_url": "http://127.0.0.1:5030",
        "slskd_download_dir": "",
        "deezer_enabled": False,
        "streamrip_enabled": False,
    }
    saved = read_json_store("settings", {})
    if isinstance(saved, dict):
        migrated_optin = bool(saved.get("artwork_optin_v297"))
        defaults.update(saved)
        # v2.9.7 Option A migration: standalone .jpg artwork is opt-in by default
        if not migrated_optin:
            defaults["save_artwork_file"] = False
            defaults["artwork_optin_v297"] = True
        if not isinstance(defaults.get("search_sources"), list) or not defaults["search_sources"]:
            defaults["search_sources"] = list(DEFAULT_SEARCH_SOURCES)
    return defaults


def save_desktop_settings():
    if not IS_DESKTOP:
        return
    write_json_store(
        "settings",
        {
            "app_theme": st.session_state.get("app_theme", "Dark"),
            "active_format": st.session_state.get("active_format", "MP3"),
            "direct_save": st.session_state.get("desktop_direct_save", True),
            "auto_analyze": st.session_state.get("desktop_auto_analyze", True),
            "embed_artwork": st.session_state.get("embed_artwork", True),
            "save_artwork_file": st.session_state.get("save_artwork_file", False),
            "artwork_optin_v297": True,
            "auto_update": st.session_state.get("desktop_auto_update", True),
            "save_dir": st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR),
            "yt_browser_cookies": st.session_state.get("yt_browser_cookies", ""),
            "yt_cookies_file": st.session_state.get("yt_cookies_file", ""),
            "yt_include_official": st.session_state.get("yt_include_official", True),
            "search_sources": st.session_state.get("search_sources", list(DEFAULT_SEARCH_SOURCES)),
            "slskd_enabled": st.session_state.get("slskd_enabled", False),
            "slskd_url": st.session_state.get("slskd_url", "http://127.0.0.1:5030"),
            "slskd_download_dir": st.session_state.get("slskd_download_dir", ""),
            "deezer_enabled": st.session_state.get("deezer_enabled", False),
            "streamrip_enabled": st.session_state.get("streamrip_enabled", False),
        },
    )


def load_source_secrets():
    saved = read_json_store("source_auth", {}) if IS_DESKTOP else {}
    ss = st.session_state if st is not None else {}
    return {
        "slskd_api_key": ss.get("saved_slskd_api_key", "") or saved.get("slskd_api_key", ""),
        "slskd_username": ss.get("saved_slskd_username", "") or saved.get("slskd_username", ""),
        "slskd_password": ss.get("saved_slskd_password", "") or saved.get("slskd_password", ""),
        "deezer_arl": ss.get("saved_deezer_arl", "") or saved.get("deezer_arl", ""),
    }


def save_source_secrets(slskd_api_key=None, slskd_username=None, slskd_password=None, deezer_arl=None):
    cur = load_source_secrets()
    data = {
        "slskd_api_key": cur["slskd_api_key"] if slskd_api_key is None else str(slskd_api_key).strip(),
        "slskd_username": cur["slskd_username"] if slskd_username is None else str(slskd_username).strip(),
        "slskd_password": cur["slskd_password"] if slskd_password is None else str(slskd_password).strip(),
        "deezer_arl": cur["deezer_arl"] if deezer_arl is None else str(deezer_arl).strip(),
    }
    if st is not None:
        st.session_state.saved_slskd_api_key = data["slskd_api_key"]
        st.session_state.saved_slskd_username = data["slskd_username"]
        st.session_state.saved_slskd_password = data["slskd_password"]
        st.session_state.saved_deezer_arl = data["deezer_arl"]
    if IS_DESKTOP:
        write_json_store("source_auth", data)
    return True


def load_api_keys():
    desktop_keys = read_json_store("api_keys", {}) if IS_DESKTOP else {}
    ss = st.session_state if st is not None else {}
    keys = {
        "gemini": ss.get("saved_gemini_key", "") or desktop_keys.get("gemini", ""),
        "groq": ss.get("saved_groq_key", "") or desktop_keys.get("groq", ""),
        "openrouter": ss.get("saved_openrouter_key", "") or desktop_keys.get("openrouter", ""),
    }
    try:
        if st is not None:
            if not keys["gemini"] and "GEMINI_API_KEY" in st.secrets:
                keys["gemini"] = st.secrets["GEMINI_API_KEY"]
            if not keys["groq"] and "GROQ_API_KEY" in st.secrets:
                keys["groq"] = st.secrets["GROQ_API_KEY"]
            if not keys["openrouter"] and "OPENROUTER_API_KEY" in st.secrets:
                keys["openrouter"] = st.secrets["OPENROUTER_API_KEY"]
    except Exception:
        pass
    return keys


def save_api_keys(gemini, groq, openrouter=None):
    g_val = str(gemini or "").strip()
    q_val = str(groq or "").strip()
    if openrouter is None:
        o_val = load_api_keys().get("openrouter", "")
    else:
        o_val = str(openrouter or "").strip()
    if st is not None:
        st.session_state.saved_gemini_key = g_val
        st.session_state.saved_groq_key = q_val
        st.session_state.saved_openrouter_key = o_val
    if IS_DESKTOP:
        write_json_store("api_keys", {"gemini": g_val, "groq": q_val, "openrouter": o_val})
    return True


def load_state_list(session_key, store_name):
    if session_key in st.session_state:
        return st.session_state[session_key]
    data = read_json_store(store_name, [])
    if not isinstance(data, list):
        data = []
    st.session_state[session_key] = data
    return data


def save_state_list(session_key, store_name, data):
    st.session_state[session_key] = data
    write_json_store(store_name, data)
    return True


def load_state_dict(session_key, store_name, defaults=None):
    base = dict(defaults or {})
    if session_key in st.session_state and isinstance(st.session_state[session_key], dict):
        base.update(st.session_state[session_key])
        return base
    saved = read_json_store(store_name, {})
    if isinstance(saved, dict):
        base.update(saved)
    st.session_state[session_key] = base
    return base


def save_state_dict(session_key, store_name, data):
    st.session_state[session_key] = data
    write_json_store(store_name, data)
    return True


def open_local_folder(folder_path):
    try:
        os.makedirs(folder_path, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(folder_path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", folder_path])
        else:
            subprocess.Popen(["xdg-open", folder_path])
        return True
    except Exception:
        return False


def save_to_desktop_folder(src_file, clean_title, target_codec, save_dir):
    os.makedirs(save_dir, exist_ok=True)
    base_name = clean_title or "track"
    ext = f".{target_codec}"
    dest = os.path.join(save_dir, f"{base_name}{ext}")
    counter = 1
    while os.path.exists(dest):
        dest = os.path.join(save_dir, f"{base_name} ({counter}){ext}")
        counter += 1
    shutil.move(src_file, dest)
    return dest


def list_available_drives():
    if sys.platform != "win32":
        return ["/"]
    drives = []
    for ch in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{ch}:\\"
        if os.path.exists(root):
            drives.append(root)
    return drives


def list_subfolders_info(folder_path, audio_exts=None):
    """Return immediate non-hidden subfolders sorted by name with quick audio file counts."""
    if not folder_path or not os.path.isdir(folder_path):
        return []
    exts = audio_exts or {".mp3", ".flac", ".wav", ".m4a", ".aiff", ".aif", ".ogg"}
    folders = []
    try:
        with os.scandir(folder_path) as it:
            for entry in it:
                if not entry.is_dir(follow_symlinks=False):
                    continue
                if entry.name.startswith(".") or entry.name.startswith("$"):
                    continue
                audio_cnt = 0
                try:
                    with os.scandir(entry.path) as sub_it:
                        for sub in sub_it:
                            if sub.is_file() and os.path.splitext(sub.name)[1].lower() in exts:
                                audio_cnt += 1
                except OSError:
                    pass
                folders.append({"name": entry.name, "path": entry.path, "audio_count": audio_cnt})
    except OSError:
        return []
    folders.sort(key=lambda x: x["name"].lower())
    return folders


def pick_local_folder_dialog(initial_dir="", title="폴더 선택"):
    """Open native folder picker dialog (Windows IFileOpenDialog / macOS Finder AppleScript)."""
    init_dir = initial_dir if (initial_dir and os.path.isdir(initial_dir)) else os.path.expanduser("~")
    if sys.platform == "darwin":
        try:
            safe_title = str(title or "폴더 선택").replace("\\", "\\\\").replace('"', '\\"')
            safe_init = init_dir.replace("\\", "\\\\").replace('"', '\\"')
            script = (
                f'try\n'
                f'  set defaultLoc to POSIX file "{safe_init}"\n'
                f'  set chosenFolder to choose folder with prompt "{safe_title}" default location defaultLoc\n'
                f'  return POSIX path of chosenFolder\n'
                f'on error\n'
                f'  return ""\n'
                f'end try'
            )
            proc = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=120,
            )
            chosen = (proc.stdout or "").strip().rstrip("/")
            if chosen and os.path.isdir(chosen):
                return chosen
        except Exception:
            pass
        return None
    if sys.platform != "win32":
        return None
    ps_script = r'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public static class ModernFolderPicker {
    [ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")]
    private class FileOpenDialogRCW {}

    [ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IFileOpenDialog {
        [PreserveSig] int Show(IntPtr parent);
        void SetFileTypes(uint cFileTypes, IntPtr rgFilterSpec);
        void SetFileTypeIndex(uint iFileType);
        void GetFileTypeIndex(out uint piFileType);
        void Advise(IntPtr pfde, out uint pdwCookie);
        void Unadvise(uint dwCookie);
        void SetOptions(uint fos);
        void GetOptions(out uint pfos);
        void SetDefaultFolder(IShellItem psi);
        void SetFolder(IShellItem psi);
        void GetFolder(out IShellItem ppsi);
        void GetCurrentSelection(out IShellItem ppsi);
        void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string pszName);
        void GetFileName([MarshalAs(UnmanagedType.LPWStr)] out string pszName);
        void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string pszTitle);
        void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string pszText);
        void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string pszLabel);
        void GetResult(out IShellItem ppsi);
    }

    [ComImport, Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface IShellItem {
        void BindToHandler(IntPtr pbc, ref Guid bhid, ref Guid riid, out IntPtr ppv);
        void GetParent(out IShellItem ppsi);
        void GetDisplayName(uint sigdnName, [MarshalAs(UnmanagedType.LPWStr)] out string ppszName);
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
    private static extern void SHCreateItemFromParsingName(
        [MarshalAs(UnmanagedType.LPWStr)] string pszPath,
        IntPtr pbc,
        ref Guid riid,
        [MarshalAs(UnmanagedType.Interface)] out IShellItem ppv);

    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();

    public static string Pick(string initialDir, string title) {
        var dialog = (IFileOpenDialog)new FileOpenDialogRCW();
        uint options;
        dialog.GetOptions(out options);
        dialog.SetOptions(options | 0x00000020 | 0x00000040); // FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM
        if (!string.IsNullOrEmpty(title)) dialog.SetTitle(title);
        if (!string.IsNullOrEmpty(initialDir)) {
            try {
                Guid iid = new Guid("43826D1E-E718-42EE-BC55-A1E261C37BFE");
                IShellItem item;
                SHCreateItemFromParsingName(initialDir, IntPtr.Zero, ref iid, out item);
                dialog.SetFolder(item);
            } catch {}
        }
        int hr = dialog.Show(GetForegroundWindow());
        if (hr != 0) return "";
        IShellItem result;
        dialog.GetResult(out result);
        string path;
        result.GetDisplayName(0x80058000, out path); // SIGDN_FILESYSPATH
        return path ?? "";
    }
}
"@
$res = [ModernFolderPicker]::Pick($env:MS_PICK_INIT, $env:MS_PICK_TITLE)
Write-Output $res
'''
    env = os.environ.copy()
    env["MS_PICK_INIT"] = init_dir
    env["MS_PICK_TITLE"] = title
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            creationflags=SUBPROCESS_FLAGS,
            timeout=180,
        )
        chosen = (proc.stdout or "").strip().splitlines()
        if chosen and chosen[-1].strip() and os.path.isdir(chosen[-1].strip()):
            return chosen[-1].strip()
    except Exception:
        pass
    return None


def pick_local_file_dialog(
    initial_dir="",
    title="파일 선택",
    file_filter="Audio/Video (*.mp3;*.wav;*.flac;*.m4a;*.mp4;*.mov)|*.mp3;*.wav;*.flac;*.m4a;*.mp4;*.mov;*.mkv;*.webm|All Files (*.*)|*.*",
):
    """Open the native Windows Explorer file picker dialog."""
    if sys.platform != "win32":
        return None
    init_dir = initial_dir if (initial_dir and os.path.isdir(initial_dir)) else os.path.expanduser("~")
    ps_script = r'''
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$dlg = New-Object System.Windows.Forms.OpenFileDialog
$dlg.Title = $env:MS_PICK_TITLE
$dlg.InitialDirectory = $env:MS_PICK_INIT
$dlg.Filter = $env:MS_PICK_FILTER
if ($dlg.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) {
    Write-Output $dlg.FileName
}
$owner.Dispose()
'''
    env = os.environ.copy()
    env["MS_PICK_INIT"] = init_dir
    env["MS_PICK_TITLE"] = title
    env["MS_PICK_FILTER"] = file_filter
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            creationflags=SUBPROCESS_FLAGS,
            timeout=180,
        )
        chosen = (proc.stdout or "").strip().splitlines()
        if chosen and chosen[-1].strip() and os.path.isfile(chosen[-1].strip()):
            return chosen[-1].strip()
    except Exception:
        pass
    return None


def read_clipboard_track_query():
    """Read OS clipboard text (Windows / macOS) and clean multi-line Soundeo/Beatport track copy into 'Artist - Title'."""
    raw = read_clipboard_raw()
    if not raw:
        return ""
    try:
        # Keep direct URLs untouched
        if raw.startswith(("http://", "https://")):
            return raw.splitlines()[0].strip()
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        # Filter out pure metadata lines like "126 BPM", "8A", "05:32", "MP3", "WAV", "$1.99"
        cleaned = []
        for ln in lines:
            if re.fullmatch(r"[\d.,:\s]+(bpm|min|mb|kb|kbps)?", ln, flags=re.I):
                continue
            if re.fullmatch(r"(1[0-2]|[1-9])[AB]", ln, flags=re.I):
                continue
            if re.fullmatch(r"[\$€£₩]?\s*\d+([.,]\d+)?", ln):
                continue
            cleaned.append(ln)
            if len(cleaned) >= 2:
                break
        if len(cleaned) == 2:
            if " - " in cleaned[0]:
                return cleaned[0]
            return f"{cleaned[0]} - {cleaned[1]}"
        return cleaned[0] if cleaned else raw[:120]
    except Exception:
        return ""


def read_clipboard_raw():
    """Return raw trimmed text from OS clipboard (Windows PowerShell / macOS pbpaste)."""
    if sys.platform == "darwin":
        try:
            proc = subprocess.run(
                ["pbpaste"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
            )
            return (proc.stdout or "").strip()
        except Exception:
            return ""
    if sys.platform != "win32":
        return ""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Get-Clipboard -Raw"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            creationflags=SUBPROCESS_FLAGS,
            timeout=5,
        )
        return (proc.stdout or "").strip()
    except Exception:
        return ""


def normalize_browser_url(raw_text):
    """Normalize a pasted URL or domain into a valid http(s) URL."""
    if not raw_text:
        return ""
    first_line = raw_text.strip().splitlines()[0].strip()
    if not first_line:
        return ""
    if first_line.startswith(("http://", "https://")):
        return first_line
    if "." in first_line and " " not in first_line:
        return "https://" + first_line
    return ""


def load_chrome_bookmarks(max_items=300):
    """Read local Google Chrome / Edge / Brave bookmarks (read-only) for 1-click split-screen digging."""
    if sys.platform == "darwin":
        app_sup = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
        candidate_files = [
            ("Chrome", os.path.join(app_sup, "Google", "Chrome", "Default", "Bookmarks")),
            ("Chrome", os.path.join(app_sup, "Google", "Chrome", "Profile 1", "Bookmarks")),
            ("Chrome", os.path.join(app_sup, "Google", "Chrome", "Profile 2", "Bookmarks")),
            ("Edge", os.path.join(app_sup, "Microsoft Edge", "Default", "Bookmarks")),
            ("Brave", os.path.join(app_sup, "BraveSoftware", "Brave-Browser", "Default", "Bookmarks")),
        ]
    else:
        local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        candidate_files = [
            ("Chrome", os.path.join(local_app, "Google", "Chrome", "User Data", "Default", "Bookmarks")),
            ("Chrome", os.path.join(local_app, "Google", "Chrome", "User Data", "Profile 1", "Bookmarks")),
            ("Chrome", os.path.join(local_app, "Google", "Chrome", "User Data", "Profile 2", "Bookmarks")),
            ("Edge", os.path.join(local_app, "Microsoft", "Edge", "User Data", "Default", "Bookmarks")),
        ]
    bookmarks = []
    seen_urls = set()

    def _walk(node, folder_path, browser_tag):
        if len(bookmarks) >= max_items or not isinstance(node, dict):
            return
        ntype = node.get("type")
        if ntype == "url":
            url = (node.get("url") or "").strip()
            name = (node.get("name") or url).strip()
            if url.startswith(("http://", "https://")) and url not in seen_urls:
                seen_urls.add(url)
                bookmarks.append({
                    "name": name,
                    "url": url,
                    "folder": folder_path,
                    "browser": browser_tag,
                })
        elif ntype == "folder":
            sub_name = (node.get("name") or "").strip()
            next_path = f"{folder_path}/{sub_name}" if folder_path and sub_name else (sub_name or folder_path)
            for child in node.get("children", []):
                _walk(child, next_path, browser_tag)

    for btag, fpath in candidate_files:
        if not os.path.isfile(fpath):
            continue
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                data = json.load(f)
            roots = data.get("roots") or {}
            for root_key in ("bookmark_bar", "other", "synced"):
                root_node = roots.get(root_key)
                if root_node:
                    _walk(root_node, "", btag)
        except Exception:
            continue
        if bookmarks:
            break

    # Prioritize DJ/music-related bookmarks near the top while keeping all accessible
    dj_hints = ("soundeo", "beatport", "djcity", "traxsource", "soundcloud", "1001tracklists", "bpm", "bandcamp", "junodownload", "mixcloud", "spotify", "youtube", "rekordbox", "music", "dj")
    bookmarks.sort(key=lambda b: (0 if any(h in (b["url"] + " " + b["name"]).lower() for h in dj_hints) else 1))
    return bookmarks


def launch_side_by_side_soundeo(url="https://soundeo.com/"):
    """Open browser window on left 50% and Music Searcher on right 50% (Windows & macOS)."""
    target_url = normalize_browser_url(url) or "https://soundeo.com/"
    if sys.platform == "darwin":
        safe_url = target_url.replace("\\", "\\\\").replace('"', '\\"')
        mac_script = f'''
tell application "Finder"
    set screenBounds to bounds of window of desktop
end tell
set screenW to item 3 of screenBounds
set screenH to item 4 of screenBounds
set halfW to round (screenW / 2)

set openedBrowser to ""
if exists POSIX file "/Applications/Google Chrome.app" then
    set openedBrowser to "Google Chrome"
else if exists POSIX file "/Applications/Microsoft Edge.app" then
    set openedBrowser to "Microsoft Edge"
else
    set openedBrowser to "Safari"
end if

if openedBrowser is "Safari" then
    tell application "Safari"
        activate
        make new document with properties {{URL:"{safe_url}"}}
        set bounds of front window to {{0, 25, halfW, screenH}}
    end tell
else
    tell application openedBrowser
        activate
        make new window
        set URL of active tab of front window to "{safe_url}"
        set bounds of front window to {{0, 25, halfW, screenH}}
        repeat with w in windows
            try
                if (name of w contains "Music Searcher") then
                    set bounds of w to {{halfW, 25, screenW, screenH}}
                end if
            end try
        end repeat
    end tell
end if
'''
        try:
            subprocess.Popen(["osascript", "-e", mac_script])
            return True
        except Exception:
            try:
                subprocess.Popen(["open", target_url])
                return True
            except Exception:
                return False
    if sys.platform != "win32":
        return False
    ps_script = r'''
Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Collections.Generic;
using System.Text;
using System.Runtime.InteropServices;
public static class WinSnap {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc cb, IntPtr lParam);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder sb, int n);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
    [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h, int X, int Y, int W, int H, bool repaint);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    private static bool IsBrowserPid(uint pid) {
        try {
            var p = System.Diagnostics.Process.GetProcessById((int)pid);
            string n = (p.ProcessName ?? "").ToLowerInvariant();
            return n == "msedge" || n == "chrome" || n == "brave" || n == "firefox" || n == "opera" || n == "vivaldi";
        } catch { return false; }
    }
    public static IntPtr FindByTitle(string needle) {
        IntPtr found = IntPtr.Zero;
        EnumWindows((h, l) => {
            if (!IsWindowVisible(h)) return true;
            uint pid;
            GetWindowThreadProcessId(h, out pid);
            if (!IsBrowserPid(pid)) return true;
            var sb = new StringBuilder(256);
            GetWindowText(h, sb, 256);
            if (sb.ToString().IndexOf(needle, StringComparison.OrdinalIgnoreCase) >= 0) {
                found = h; return false;
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }
    public static List<IntPtr> ListBrowserWindows() {
        var list = new List<IntPtr>();
        EnumWindows((h, l) => {
            if (!IsWindowVisible(h)) return true;
            var sb = new StringBuilder(256);
            GetWindowText(h, sb, 256);
            string t = sb.ToString();
            if (string.IsNullOrWhiteSpace(t)) return true;
            if (t.IndexOf("Music Searcher", StringComparison.OrdinalIgnoreCase) >= 0) return true;
            if (t.IndexOf("Chrome", StringComparison.OrdinalIgnoreCase) >= 0 ||
                t.IndexOf("Edge", StringComparison.OrdinalIgnoreCase) >= 0) {
                list.Add(h);
            }
            return true;
        }, IntPtr.Zero);
        return list;
    }
}
"@
$wa = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$halfW = [int]($wa.Width / 2)
$h = $wa.Height
$x0 = $wa.X
$y0 = $wa.Y

# Snap Music Searcher to right 50%
$msWin = [WinSnap]::FindByTitle("Music Searcher")
if ($msWin -ne [IntPtr]::Zero) {
    [WinSnap]::ShowWindow($msWin, 9) | Out-Null
    [WinSnap]::MoveWindow($msWin, $x0 + $halfW, $y0, $wa.Width - $halfW, $h, $true) | Out-Null
}

# Prefer user's Google Chrome (with real address bar, bookmarks bar & existing logins), fallback to Edge
$browser = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "$env:ProgramFiles (x86)\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
    "$env:ProgramFiles (x86)\Microsoft\Edge\Application\msedge.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($browser) {
    $before = New-Object 'System.Collections.Generic.HashSet[IntPtr]'
    foreach ($w in [WinSnap]::ListBrowserWindows()) { [void]$before.Add($w) }

    $args = "--new-window `"$($env:MS_SOUNDEO_URL)`" --window-position=$x0,$y0 --window-size=$halfW,$h"
    Start-Process -FilePath $browser -ArgumentList $args

    $targetWin = [IntPtr]::Zero
    for ($i = 0; $i -lt 28; $i++) {
        Start-Sleep -Milliseconds 200
        foreach ($w in [WinSnap]::ListBrowserWindows()) {
            if (-not $before.Contains($w)) {
                $targetWin = $w
                break
            }
        }
        if ($targetWin -ne [IntPtr]::Zero) { break }
    }
    if ($targetWin -ne [IntPtr]::Zero) {
        [WinSnap]::ShowWindow($targetWin, 9) | Out-Null
        [WinSnap]::MoveWindow($targetWin, $x0, $y0, $halfW, $h, $true) | Out-Null
        [WinSnap]::SetForegroundWindow($targetWin) | Out-Null
    }
}
'''
    env = os.environ.copy()
    env["MS_SOUNDEO_URL"] = target_url
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
            env=env,
            creationflags=SUBPROCESS_FLAGS,
        )
        return True
    except Exception:
        return False


GITHUB_REPO = "Jovad-T/Music-Searcher"


def _parse_semver_tuple(ver_str):
    s = str(ver_str or "").strip().lstrip("vV")
    m = re.search(r"(\d+)(?:\.(\d+))?(?:\.(\d+))?", s)
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0))


def check_github_latest_release(current_version):
    """Query GitHub Releases latest endpoint and compare with current_version."""
    import requests as _req

    res = {
        "has_update": False,
        "current_version": str(current_version or "0.0.0").lstrip("vV"),
        "latest_version": "",
        "tag_name": "",
        "download_url": "",
        "asset_name": "",
        "release_url": f"https://github.com/{GITHUB_REPO}/releases",
        "notes": "",
        "error": "",
    }
    try:
        r = _req.get(
            f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
            headers={
                "User-Agent": f"MusicSearcher-Desktop/{res['current_version']}",
                "Accept": "application/vnd.github+json",
            },
            timeout=6,
        )
        if r.status_code != 200:
            res["error"] = f"GitHub API 응답 오류 (HTTP {r.status_code})"
            return res
        data = r.json() or {}
        tag = str(data.get("tag_name") or "").strip()
        latest_ver = tag.lstrip("vV")
        res["tag_name"] = tag
        res["latest_version"] = latest_ver
        res["release_url"] = data.get("html_url") or res["release_url"]
        res["notes"] = str(data.get("body") or "").strip()

        assets = data.get("assets") or []
        if sys.platform == "darwin":
            import platform as _plat
            arch_hint = "arm64" if _plat.machine().lower() in ("arm64", "aarch64") else "x64"
            dmg_cands = [
                (str(a.get("name") or ""), str(a.get("browser_download_url") or ""))
                for a in assets
                if str(a.get("name") or "").lower().endswith(".dmg") and a.get("browser_download_url")
            ]
            # Prefer matching architecture first, then universal/generic .dmg
            dmg_cands.sort(
                key=lambda item: (
                    0 if arch_hint in item[0].lower() else (1 if ("universal" in item[0].lower() or ("arm64" not in item[0].lower() and "x64" not in item[0].lower())) else 2)
                )
            )
            if dmg_cands:
                res["asset_name"], res["download_url"] = dmg_cands[0]
        else:
            for asset in assets:
                name = str(asset.get("name") or "")
                url = str(asset.get("browser_download_url") or "")
                if name.lower().startswith("musicsearcher-setup-") and name.lower().endswith(".exe") and url:
                    res["asset_name"] = name
                    res["download_url"] = url
                    break

        if latest_ver and _parse_semver_tuple(latest_ver) > _parse_semver_tuple(res["current_version"]):
            res["has_update"] = True
    except Exception as ex:
        res["error"] = str(ex)
    return res


def download_and_apply_macos_update(download_url, asset_name, app_dir, progress_cb=None):
    """Download macOS .dmg installer, replace Music Searcher.app bundle, and relaunch."""
    import tempfile
    import uuid
    import requests as _req

    if sys.platform != "darwin" or not download_url:
        return False, "macOS 데스크톱 환경에서만 실행할 수 있습니다."

    updates_dir = os.path.join(
        os.path.expanduser("~"),
        "Library",
        "Application Support",
        "MusicSearcher",
        "updates",
    )
    os.makedirs(updates_dir, exist_ok=True)
    safe_name = re.sub(r'[\\*?:"<>|/]', "", str(asset_name or "MusicSearcher-Mac.dmg")).strip() or "MusicSearcher-Mac.dmg"
    dest_dmg = os.path.join(updates_dir, safe_name)
    part_dmg = dest_dmg + ".part"

    try:
        with _req.get(download_url, stream=True, timeout=(15, 60), headers={"User-Agent": "MusicSearcher-Mac"}) as r:
            if r.status_code != 200:
                return False, f"다운로드 실패 (HTTP {r.status_code})"
            total = int(r.headers.get("Content-Length") or 0)
            received = 0
            with open(part_dmg, "wb") as f:
                for chunk in r.iter_content(chunk_size=131072):
                    if not chunk:
                        continue
                    f.write(chunk)
                    received += len(chunk)
                    if progress_cb and total > 0:
                        frac = min(1.0, received / total)
                        progress_cb(
                            frac,
                            f"⬇️ 다운로드 중... {received / (1024 * 1024):.1f} MB / {total / (1024 * 1024):.1f} MB ({int(frac * 100)}%)",
                        )
        if not os.path.exists(part_dmg) or os.path.getsize(part_dmg) < 10 * 1024 * 1024:
            try:
                os.remove(part_dmg)
            except Exception:
                pass
            return False, "다운로드된 DMG 파일 크기가 비정상적입니다."

        if os.path.exists(dest_dmg):
            os.remove(dest_dmg)
        os.replace(part_dmg, dest_dmg)

        # Detect enclosing .app bundle if running from inside Music Searcher.app
        target_app = "/Applications/Music Searcher.app"
        cur = os.path.abspath(app_dir or "")
        while cur and cur != os.path.dirname(cur):
            if cur.endswith(".app") and os.path.isdir(cur):
                target_app = cur
                break
            cur = os.path.dirname(cur)

        sh_path = os.path.join(tempfile.gettempdir(), f"ms_mac_update_{uuid.uuid4().hex[:8]}.sh")
        mnt_dir = os.path.join(tempfile.gettempdir(), f"ms_dmg_mnt_{uuid.uuid4().hex[:8]}")
        esc_dmg = dest_dmg.replace("'", "'\\''")
        esc_app = target_app.replace("'", "'\\''")
        esc_mnt = mnt_dir.replace("'", "'\\''")
        sh_body = (
            "#!/bin/bash\n"
            "sleep 2\n"
            f"DMG='{esc_dmg}'\n"
            f"TARGET_APP='{esc_app}'\n"
            f"MNT='{esc_mnt}'\n"
            "mkdir -p \"$MNT\"\n"
            "if hdiutil attach -nobrowse -quiet -mountpoint \"$MNT\" \"$DMG\"; then\n"
            "  SRC_APP=\"$(find \"$MNT\" -maxdepth 2 -name '*.app' -print -quit)\"\n"
            "  if [ -n \"$SRC_APP\" ]; then\n"
            "    pkill -f 'streamlit run.*app.py' >/dev/null 2>&1 || true\n"
            "    sleep 1\n"
            "    rm -rf \"$TARGET_APP\"\n"
            "    ditto \"$SRC_APP\" \"$TARGET_APP\"\n"
            "    xattr -dr com.apple.quarantine \"$TARGET_APP\" >/dev/null 2>&1 || true\n"
            "  fi\n"
            "  hdiutil detach \"$MNT\" -quiet >/dev/null 2>&1 || true\n"
            "fi\n"
            "rmdir \"$MNT\" >/dev/null 2>&1 || true\n"
            "rm -f \"$DMG\" >/dev/null 2>&1 || true\n"
            "if [ -d \"$TARGET_APP\" ]; then\n"
            "  open -n \"$TARGET_APP\" --args --skip-update\n"
            "fi\n"
            "rm -f \"$0\" >/dev/null 2>&1 || true\n"
        )
        with open(sh_path, "w", encoding="utf-8", newline="\n") as sf:
            sf.write(sh_body)
        os.chmod(sh_path, 0o755)
        subprocess.Popen(["/bin/bash", sh_path], start_new_session=True)
        return True, target_app
    except Exception as ex:
        try:
            if os.path.exists(part_dmg):
                os.remove(part_dmg)
        except Exception:
            pass
        return False, str(ex)


def download_and_apply_desktop_update(download_url, asset_name, app_dir, progress_cb=None):
    """Cross-platform dispatcher for Windows (.exe) and macOS (.dmg) auto-updates."""
    if sys.platform == "darwin":
        return download_and_apply_macos_update(download_url, asset_name, app_dir, progress_cb=progress_cb)
    return download_and_apply_windows_update(download_url, asset_name, app_dir, progress_cb=progress_cb)


def download_and_apply_windows_update(download_url, asset_name, app_dir, progress_cb=None):
    """Download the Windows NSIS installer and hand off silent upgrade + auto-relaunch."""
    import tempfile
    import uuid
    import requests as _req

    if os.name != "nt" or not download_url:
        return False, "Windows 데스크톱 환경에서만 자동 업데이트를 실행할 수 있습니다."

    updates_dir = os.path.join(
        os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
        "MusicSearcher",
        "updates",
    )
    os.makedirs(updates_dir, exist_ok=True)
    safe_name = re.sub(r'[\\*?:"<>|/]', "", str(asset_name or "MusicSearcher-Setup.exe")).strip() or "MusicSearcher-Setup.exe"
    dest_exe = os.path.join(updates_dir, safe_name)
    part_exe = dest_exe + ".part"

    try:
        with _req.get(download_url, stream=True, timeout=(15, 60), headers={"User-Agent": "MusicSearcher-Desktop"}) as r:
            if r.status_code != 200:
                return False, f"다운로드 실패 (HTTP {r.status_code})"
            total = int(r.headers.get("Content-Length") or 0)
            received = 0
            with open(part_exe, "wb") as f:
                for chunk in r.iter_content(chunk_size=131072):
                    if not chunk:
                        continue
                    f.write(chunk)
                    received += len(chunk)
                    if progress_cb and total > 0:
                        frac = min(1.0, received / total)
                        progress_cb(
                            frac,
                            f"⬇️ 다운로드 중... {received / (1024 * 1024):.1f} MB / {total / (1024 * 1024):.1f} MB ({int(frac * 100)}%)",
                        )
        if not os.path.exists(part_exe) or os.path.getsize(part_exe) < 10 * 1024 * 1024:
            try:
                os.remove(part_exe)
            except Exception:
                pass
            return False, "다운로드된 설치 파일 크기가 비정상적입니다."

        if os.path.exists(dest_exe):
            os.remove(dest_exe)
        os.replace(part_exe, dest_exe)

        default_inst = os.path.join(
            os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
            "Programs",
            "MusicSearcher",
        )
        # Never overwrite a git source repo; install to default Programs dir if launched from repo
        target_inst = default_inst if os.path.isdir(os.path.join(app_dir, ".git")) else app_dir

        ps_path = os.path.join(tempfile.gettempdir(), f"ms_apply_update_{uuid.uuid4().hex[:8]}.ps1")
        log_path = os.path.join(updates_dir, "last_update.log")
        esc_setup = dest_exe.replace("'", "''")
        esc_inst = target_inst.replace("'", "''")
        esc_log = log_path.replace("'", "''")
        ps_body = (
            f"$log = '{esc_log}'\r\n"
            f"$setup = '{esc_setup}'\r\n"
            f"$inst = '{esc_inst}'\r\n"
            "function Write-Log($m) { Add-Content -Path $log -Value \"$(Get-Date -Format 'HH:mm:ss') $m\" -ErrorAction SilentlyContinue }\r\n"
            "Set-Content -Path $log -Value \"$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') Start Windows auto-update\" -ErrorAction SilentlyContinue\r\n"
            "Start-Sleep -Seconds 2\r\n"
            "try {\r\n"
            "    Write-Log 'Stopping existing MusicSearcher.exe...'\r\n"
            "    Get-Process -Name 'MusicSearcher' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue\r\n"
            "    Start-Sleep -Seconds 2\r\n"
            "    Write-Log \"Running installer: $setup /S /D=$inst\"\r\n"
            "    $p = Start-Process -FilePath $setup -ArgumentList \"/S /D=$inst\" -PassThru -Wait\r\n"
            "    Write-Log \"Installer exited with code $($p.ExitCode)\"\r\n"
            "    Start-Sleep -Seconds 1\r\n"
            "    $exe = Join-Path $inst 'MusicSearcher.exe'\r\n"
            "    if (Test-Path $exe) {\r\n"
            "        Write-Log \"Relaunching $exe\"\r\n"
            "        Start-Process -FilePath $exe -ArgumentList '--skip-update' -WorkingDirectory $inst\r\n"
            "    } else {\r\n"
            "        Write-Log \"ERROR: $exe not found\"\r\n"
            "    }\r\n"
            "} catch {\r\n"
            "    Write-Log \"EXCEPTION: $_\"\r\n"
            "} finally {\r\n"
            "    Remove-Item -Force -ErrorAction SilentlyContinue $setup\r\n"
            "    Remove-Item -Force -ErrorAction SilentlyContinue $PSCommandPath\r\n"
            "}\r\n"
        )
        with open(ps_path, "w", encoding="utf-8-sig") as pf:
            pf.write(ps_body)

        # Spawn updater COMPLETELY detached from MusicSearcher.exe's Job Object & process tree
        # so NSIS's `taskkill /F /IM MusicSearcher.exe /T` NEVER kills the updater itself!
        ps_cmd = f'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{ps_path}"'
        launched = False
        try:
            esc_cmd = ps_cmd.replace("'", "''")
            cim_proc = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    f"$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{{CommandLine='{esc_cmd}'}}; if ($r.ReturnValue -ne 0) {{ exit 1 }}",
                ],
                capture_output=True,
                creationflags=SUBPROCESS_FLAGS,
                timeout=10,
            )
            launched = (cim_proc.returncode == 0)
        except Exception:
            launched = False

        if not launched:
            detach_flags = (
                SUBPROCESS_FLAGS
                | getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                | 0x01000000  # CREATE_BREAKAWAY_FROM_JOB
            )
            subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", ps_path],
                creationflags=detach_flags,
                close_fds=True,
            )
        return True, target_inst
    except Exception as ex:
        try:
            if os.path.exists(part_exe):
                os.remove(part_exe)
        except Exception:
            pass
        return False, str(ex)
