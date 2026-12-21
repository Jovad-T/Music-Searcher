import time
import datetime
import random
# 🚨 _strptime 모듈 스레딩 충돌 방지를 위한 강제 초기화
try:
    time.strptime("2026-01-01", "%Y-%m-%d")
    datetime.datetime.strptime("2026-01-01", "%Y-%m-%d")
except Exception:
    pass

import streamlit as st
import yt_dlp
import os
import sys
import shutil
import importlib.metadata
import tempfile
import re
import concurrent.futures
import json
import librosa
import numpy as np
import asyncio
import subprocess
import urllib.parse
import warnings
import uuid
import base64
import contextlib
import requests

_APP_DIR = os.path.dirname(os.path.abspath(__file__))
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

from modules.storage import (
    ALL_PUBLIC_SEARCH_SOURCES,
    CLOUD_TEMP_DIR,
    DEFAULT_DESKTOP_SAVE_DIR,
    DEFAULT_SEARCH_SOURCES,
    IS_DESKTOP,
    SUBPROCESS_FLAGS,
    check_github_latest_release,
    download_and_apply_desktop_update,
    launch_side_by_side_soundeo,
    load_api_keys,
    load_chrome_bookmarks,
    load_desktop_settings,
    load_source_secrets,
    normalize_browser_url,
    open_local_folder,
    pick_local_file_dialog,
    pick_local_folder_dialog,
    read_clipboard_raw,
    read_clipboard_track_query,
    read_json_store,
    save_api_keys,
    save_desktop_settings,
    save_source_secrets,
    save_to_desktop_folder,
    write_json_store,
)
from modules.download_sources import (
    BROWSER_COOKIE_CHOICES,
    PLATFORM_COLORS,
    DeezerClient,
    SlskdClient,
    detect_platform_from_url,
    download_direct_http_audio,
    download_via_streamrip,
    extract_ytdlp_resilient,
    fetch_direct_url_multi,
    find_ranked_candidates,
    get_ytdlp_js_opts,
    is_streamrip_available,
    search_all_sources,
    search_soundcloud,
    search_youtube,
)
from modules.theme import get_theme_palette, inject_beatport_theme
from modules.audio_tools import analyze_track_detailed, analyze_track_pro, get_compatible_keys
from modules.mixset_builder import build_dj_mixset_mp3
from modules.dj_charts import (
    ALL_DJ_GENRES,
    AVAILABLE_CHART_SOURCES,
    DIGGING_GENRE_OPTIONS,
    QUICK_DIGGING_GENRES,
    TOTAL_DIGGING_POOLS,
    enforce_must_include_tracks,
    enrich_tracks_with_itunes_media,
    extract_query_from_dj_pool_url,
    gather_live_dj_charts,
    parse_genre_queries,
    parse_must_include_tracks,
    resolve_target_track_count,
    search_dj_pools_by_genre,
)
from modules.ai_models import (
    clear_model_cache,
    fetch_live_gemini_models,
    fetch_live_groq_models,
    fetch_live_openrouter_models,
)
from modules.view_library import render_library_view
from modules.view_clips import render_clips_view
from modules.view_career import render_career_view
from modules.view_academy import render_academy_view
try:
    from mobile_app.server import ensure_embedded_mobile_server
except Exception:
    ensure_embedded_mobile_server = None

APP_VERSION = "2.9.7"

# 콘솔 경고문 숨김 처리
warnings.filterwarnings("ignore", category=FutureWarning)

_ICON_PNG_PATH = os.path.join(_APP_DIR, "desktop", "MusicSearcher.png")
_PAGE_ICON = _ICON_PNG_PATH if os.path.exists(_ICON_PNG_PATH) else "🎧"
st.set_page_config(page_title="Music Searcher", page_icon=_PAGE_ICON, layout="wide")

# ==========================================
# 🎨 Beatport-Inspired 테마 엔진 초기화
# ==========================================
if 'app_theme' not in st.session_state:
    st.session_state.app_theme = load_desktop_settings().get("app_theme", "Dark") if IS_DESKTOP else "Dark"

palette = get_theme_palette(st.session_state.app_theme)
C_BG_MAIN = palette["BG_MAIN"]
C_BG_GRAD = palette["BG_GRAD"]
C_BG_CARD = palette["BG_CARD"]
C_BG_HOVER = palette["BG_HOVER"]
C_BG_SEC = palette["BG_SEC"]
C_TEXT_MAIN = palette["TEXT_MAIN"]
C_TEXT_SUB = palette["TEXT_SUB"]
C_TEXT_MUTED = palette["TEXT_MUTED"]
C_TEXT_DARK = palette["TEXT_DARK"]
C_BORDER = palette["BORDER"]
C_ACCENT = palette["ACCENT"]
C_ACCENT_HOVER = palette["ACCENT_HOVER"]
C_SUCCESS = palette["SUCCESS"]
C_WARN = palette["WARN"]
C_DANGER = palette["DANGER"]
C_PURPLE = palette["PURPLE"]

yt_icon = f'<svg height="15" width="20" viewBox="0 0 24 24" style="fill: {C_DANGER}; vertical-align: middle; margin-right: 6px;"><path d="M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z"/></svg>'

def _ytdlp_js_opts():
    return get_ytdlp_js_opts()


def _get_source_runtime_cfg():
    sec = load_source_secrets()
    return {
        "yt_browser_cookies": st.session_state.get("yt_browser_cookies", ""),
        "yt_cookies_file": st.session_state.get("yt_cookies_file", ""),
        "yt_include_official": st.session_state.get("yt_include_official", True),
        "search_sources": st.session_state.get("search_sources", list(DEFAULT_SEARCH_SOURCES)),
        "slskd_enabled": st.session_state.get("slskd_enabled", False),
        "slskd_url": st.session_state.get("slskd_url", "http://127.0.0.1:5030"),
        "slskd_download_dir": st.session_state.get("slskd_download_dir", ""),
        "slskd_api_key": sec.get("slskd_api_key", ""),
        "slskd_username": sec.get("slskd_username", ""),
        "slskd_password": sec.get("slskd_password", ""),
        "deezer_enabled": st.session_state.get("deezer_enabled", False),
        "deezer_arl": sec.get("deezer_arl", ""),
        "streamrip_enabled": st.session_state.get("streamrip_enabled", False),
    }


def _platform_badge_html(platform, quality_hint=""):
    plat = str(platform or "YouTube")
    if plat == "YouTube":
        icon_part = yt_icon
    elif plat == "SoundCloud":
        icon_part = f'<svg height="15" width="24" viewBox="0 0 24 24" style="fill: {C_WARN}; vertical-align: middle; margin-right: 6px;"><path d="M19.36 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.64-4.96z"/></svg>'
    else:
        col = PLATFORM_COLORS.get(plat, C_ACCENT)
        txt_col = "#008A50" if (plat == "Soulseek" and st.session_state.app_theme == "Light") else col
        icon_part = (
            f"<span style='display:inline-block; font-size:10.5px; font-weight:800; "
            f"color:{txt_col}; background:{col}1E; border:1px solid {col}66; "
            f"border-radius:4px; padding:1px 6px; margin-right:6px; vertical-align:middle;'>{plat}</span>"
        )
    q_part = ""
    if quality_hint:
        q_part = (
            f" <span style='display:inline-block; font-size:10.5px; font-weight:700; "
            f"color:{C_ACCENT}; background:{C_ACCENT}1A; border:1px solid {C_ACCENT}55; "
            f"border-radius:4px; padding:0px 5px; margin-left:4px; vertical-align:middle;'>{quality_hint}</span>"
        )
    return icon_part, q_part


def get_installed_ytdlp_version():
    try:
        return importlib.metadata.version("yt-dlp")
    except Exception:
        return getattr(getattr(yt_dlp, "version", None), "__version__", "unknown")


def update_ytdlp_package():
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp[default]"]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        creationflags=SUBPROCESS_FLAGS,
        timeout=120,
    )
    new_ver = get_installed_ytdlp_version()
    return proc.returncode == 0, new_ver, (proc.stdout or "") + "\n" + (proc.stderr or "")

def load_ai_history():
    if "ai_history" in st.session_state:
        return st.session_state.ai_history
    return read_json_store("ai_history", [])

def save_ai_history(history_data):
    st.session_state.ai_history = history_data
    write_json_store("ai_history", history_data)
    return True

def load_bookmarks():
    if "bookmarks" in st.session_state:
        return st.session_state.bookmarks
    return read_json_store("bookmarks", [])

def save_bookmarks(bms):
    st.session_state.bookmarks = bms
    write_json_store("bookmarks", bms)
    return True

def generate_mix_sequence(tracks, bpm_range=None, target_time_sec=None):
    if not tracks: return []
    valid_tracks = tracks
    if bpm_range:
        valid_tracks = [t for t in tracks if bpm_range[0] <= t['bpm'] <= bpm_range[1]]
    if not valid_tracks: return []
        
    ordered = [min(valid_tracks, key=lambda x: x['bpm'])]
    remaining = list(valid_tracks)
    remaining.remove(ordered[0])
    current_time = ordered[0].get('duration', 210)
    
    while remaining:
        if target_time_sec and current_time >= target_time_sec: break
        current = ordered[-1]
        compatible = [t for t in remaining if t['camelot'] in current['comp_keys']]
        if compatible:
            next_t = min(compatible, key=lambda x: abs(x['bpm'] - current['bpm']))
        else:
            next_t = min(remaining, key=lambda x: abs(x['bpm'] - current['bpm']))
        ordered.append(next_t)
        remaining.remove(next_t)
        current_time += next_t.get('duration', 210)
    return ordered

def fetch_tracks(platform, query):
    cfg = _get_source_runtime_cfg()
    if platform == 'YouTube':
        return search_youtube(
            query,
            limit=10,
            include_official=cfg.get("yt_include_official", True),
            runtime_cfg=cfg,
        )
    if platform == 'SoundCloud':
        return search_soundcloud(query, limit=15, runtime_cfg=cfg)
    return search_all_sources(query, enabled_sources=[platform], runtime_cfg=cfg)


def fetch_direct_url(url):
    return fetch_direct_url_multi(url, runtime_cfg=_get_source_runtime_cfg())

_PREVIEW_MEM_CACHE = {}


def _preview_cache_put(key, val):
    if len(_PREVIEW_MEM_CACHE) >= 12:
        try:
            _PREVIEW_MEM_CACHE.pop(next(iter(_PREVIEW_MEM_CACHE)))
        except Exception:
            _PREVIEW_MEM_CACHE.clear()
    _PREVIEW_MEM_CACHE[key] = val


def resolve_playable_preview(url, platform=None, track_item=None):
    """Fetch browser-playable audio bytes across YouTube, SoundCloud, Bandcamp, Hearthis, Deezer, Soulseek, etc."""
    cache_key = f"{platform or ''}:{url}"
    if cache_key in _PREVIEW_MEM_CACHE:
        return _PREVIEW_MEM_CACHE[cache_key]

    item = track_item or {}
    plat = platform or item.get("platform") or detect_platform_from_url(url)
    cfg = _get_source_runtime_cfg()

    # Deezer: instant 30s official MP3 preview
    if plat == "Deezer" or item.get("source_type") == "deezer":
        tid = item.get("deezer_id") or (re.search(r"/track/(\d+)", str(url)).group(1) if re.search(r"/track/(\d+)", str(url)) else "")
        if tid:
            try:
                r = requests.get(f"https://api.deezer.com/track/{tid}", timeout=6)
                if r.status_code == 200 and r.json().get("preview"):
                    res = (r.json()["preview"], "audio/mp3")
                    _preview_cache_put(cache_key, res)
                    return res
            except Exception:
                pass

    # Soulseek / Qobuz / Tidal: lookup instant studio preview by track title via Deezer/iTunes
    if plat in ("Soulseek", "Qobuz", "Tidal") or item.get("source_type") in ("slskd", "streamrip"):
        q_title = item.get("title") or ""
        if q_title:
            try:
                r = requests.get("https://api.deezer.com/search", params={"q": q_title, "limit": 2}, timeout=5)
                if r.status_code == 200:
                    for it in r.json().get("data", []):
                        if it.get("preview"):
                            res = (it["preview"], "audio/mp3")
                            _preview_cache_put(cache_key, res)
                            return res
            except Exception:
                pass
        return None, None

    # Hearthis direct stream URL
    if item.get("direct_audio_url"):
        try:
            dr = requests.get(item["direct_audio_url"], timeout=15, headers={"User-Agent": "Mozilla/5.0"}, stream=True)
            if dr.status_code == 200:
                buf = bytearray()
                for chunk in dr.iter_content(chunk_size=32768):
                    buf.extend(chunk)
                    if len(buf) >= 3 * 1024 * 1024:
                        break
                if len(buf) > 10000:
                    res = (bytes(buf), "audio/mp3")
                    _preview_cache_put(cache_key, res)
                    return res
        except Exception:
            pass

    is_sc = (plat == 'SoundCloud') or ("soundcloud" in str(url).lower())
    mime_map = {
        ".m4a": "audio/mp4",
        ".mp4": "audio/mp4",
        ".webm": "audio/webm",
        ".mp3": "audio/mp3",
        ".ogg": "audio/ogg",
        ".opus": "audio/ogg",
    }

    if is_sc:
        ydl_opts = {
            'format': 'bestaudio/best',
            'quiet': True,
            'geo_bypass': True,
            'nocheckcertificate': True,
            'source_address': '0.0.0.0',
            'retries': 4,
            'fragment_retries': 4,
            'socket_timeout': 20,
        }
        info, _ = extract_ytdlp_resilient(url, ydl_opts, download=False, runtime_cfg=cfg)
        if 'entries' in info and info['entries']:
            info = info['entries'][0]
            if not info.get('url') or 'api.soundcloud.com' in str(info.get('url', '')):
                info, _ = extract_ytdlp_resilient(info.get('webpage_url') or info.get('url'), ydl_opts, download=False, runtime_cfg=cfg)
        stream_url = info.get('url') or ''
        if not stream_url:
            return None, None
        cmd = [
            'ffmpeg', '-y', '-v', 'error',
            '-i', stream_url,
            '-t', '300',
            '-vn', '-c:a', 'libmp3lame', '-b:a', '128k',
            '-f', 'mp3', 'pipe:1',
        ]
        proc = subprocess.run(cmd, capture_output=True, creationflags=SUBPROCESS_FLAGS, timeout=45)
        if proc.returncode == 0 and proc.stdout:
            res = (proc.stdout, 'audio/mp3')
            _preview_cache_put(cache_key, res)
            return res
        return None, None

    # YouTube / Bandcamp / Dailymotion / Bilibili / Mixcloud: download locally via resilient multi-client extractor
    tmp_dir = CLOUD_TEMP_DIR if os.path.isdir(CLOUD_TEMP_DIR) else tempfile.gettempdir()
    os.makedirs(tmp_dir, exist_ok=True)
    tok = uuid.uuid4().hex[:8]
    out_tmpl = os.path.join(tmp_dir, f"prev_{tok}.%(ext)s")
    base_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best",
        "outtmpl": out_tmpl,
        "quiet": True,
        "geo_bypass": True,
        "nocheckcertificate": True,
        "retries": 3,
        "socket_timeout": 18,
        "source_address": "0.0.0.0",
    }
    fpath = None
    try:
        _, fpath = extract_ytdlp_resilient(url, base_opts, download=True, runtime_cfg=cfg)
        if fpath and os.path.exists(fpath) and os.path.getsize(fpath) > 10000:
            ext = os.path.splitext(fpath)[1].lower()
            mime = mime_map.get(ext, "audio/mp4")
            with open(fpath, "rb") as af:
                raw_bytes = af.read()
            res = (raw_bytes, mime)
            _preview_cache_put(cache_key, res)
            return res
    except Exception:
        pass
    finally:
        if fpath and os.path.exists(fpath):
            try: os.remove(fpath)
            except Exception: pass

    return None, None

def process_downloaded_file(i_dict, target_codec, orig_file, down_dir):
    artist, track, raw_title = i_dict.get('artist'), i_dict.get('track'), i_dict.get('title', '')
    uploader = i_dict.get('uploader', '')
    if artist and track: clean_title = f"{artist} - {track}"
    elif " - " in raw_title: clean_title = raw_title
    elif uploader and uploader.lower() not in raw_title.lower(): clean_title = f"{uploader} - {raw_title}"
    else: clean_title = raw_title
    
    clean_title = re.sub(r'^\d+[\.\-\s]+', '', clean_title).strip()
    clean_title = re.sub(r'[\\*?:"<>|/]', "", clean_title)
    
    target_ext = f".{target_codec}"
    d_file = os.path.splitext(orig_file)[0] + target_ext
    new_file = os.path.join(down_dir, f"{clean_title}_{uuid.uuid4().hex[:6]}{target_ext}")
    
    if os.path.exists(d_file):
        if d_file != new_file:
            if os.path.exists(new_file):
                try: os.remove(new_file)
                except: pass
            os.replace(d_file, new_file)
        
        artist_tag, title_tag = "", clean_title
        if " - " in clean_title:
            parts = clean_title.split(" - ", 1)
            artist_tag, title_tag = parts[0].strip(), parts[1].strip()
            
        temp_filepath = new_file + f".temp{target_ext}"
        cmd = ['ffmpeg', '-y', '-i', new_file]
        if artist_tag: cmd.extend(['-metadata', f'artist={artist_tag}'])
        cmd.extend(['-metadata', f'title={title_tag}', '-codec', 'copy'])
        if target_codec == 'mp3':
            cmd.extend(['-write_xing', '0', '-id3v2_version', '3'])
        elif target_codec == 'aiff':
            cmd.extend(['-write_id3v2', '1', '-id3v2_version', '3'])
        cmd.append(temp_filepath)
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SUBPROCESS_FLAGS)
            if os.path.exists(temp_filepath): os.replace(temp_filepath, new_file)
        except Exception:
            if os.path.exists(temp_filepath):
                try: os.remove(temp_filepath)
                except: pass
    return clean_title, new_file

def _track_match_tokens(text):
    return set(re.findall(r"[a-z0-9가-힣]{2,}", (text or "").lower()))


def resolve_ai_preview_stream(track_query):
    """Full-track preview resolver for AI Studio (YouTube full audio buffer first, Deezer 30s fallback)."""
    try:
        search_opts = {
            "extract_flat": "in_playlist", "quiet": True, "geo_bypass": True,
            "nocheckcertificate": True, "socket_timeout": 12, "source_address": "0.0.0.0",
        }
        with yt_dlp.YoutubeDL(search_opts) as ydl:
            res = ydl.extract_info(f"ytsearch3:{track_query}", download=False)
            entries = (res or {}).get("entries") or []
            chosen = None
            for e in entries:
                if e and (not e.get("duration") or 60 <= e.get("duration") <= 720):
                    chosen = e
                    break
            if not chosen and entries:
                chosen = entries[0]
            if chosen:
                v_url = chosen.get("url") or chosen.get("webpage_url")
                if v_url and not v_url.startswith("http"):
                    v_url = f"https://www.youtube.com/watch?v={v_url}"
                p_data, p_mime = resolve_playable_preview(v_url, "YouTube")
                if p_data:
                    return p_data, p_mime
    except Exception:
        pass
    try:
        clean_q = re.sub(r"\((?:extended|original|radio|club|vip|remix|edit)[^)]*\)", "", track_query, flags=re.I).strip()
        r = requests.get("https://api.deezer.com/search", params={"q": clean_q, "limit": 3}, timeout=4)
        if r.status_code == 200:
            q_toks = _track_match_tokens(clean_q)
            for item in r.json().get("data", []):
                prev = item.get("preview")
                cand = f"{(item.get('artist') or {}).get('name', '')} {item.get('title', '')}"
                if prev and len(q_toks & _track_match_tokens(cand)) / max(1, len(q_toks)) >= 0.5:
                    return prev, "audio/mp3"
    except Exception:
        pass
    return None, None


def fetch_and_analyze_single_track(full_name, target_dir):
    temp_id = uuid.uuid4().hex[:8]
    os.makedirs(target_dir, exist_ok=True)

    # 1. Fast path: Deezer 30s studio MP3 preview (~2s total with KeyNet AI, immune to YouTube limits)
    dz_tmp = None
    try:
        clean_q = re.sub(r"\((?:extended|original|radio|club|vip|remix|edit)[^)]*\)", "", full_name, flags=re.I).strip()
        r = requests.get("https://api.deezer.com/search", params={"q": clean_q, "limit": 5}, timeout=5)
        if r.status_code == 200:
            q_toks = _track_match_tokens(clean_q)
            for item in r.json().get("data", []):
                prev = item.get("preview")
                cand = f"{(item.get('artist') or {}).get('name', '')} {item.get('title', '')}"
                overlap = len(q_toks & _track_match_tokens(cand)) / max(1, len(q_toks))
                if prev and overlap >= 0.5:
                    pr = requests.get(prev, timeout=8)
                    if pr.status_code == 200 and len(pr.content) > 20000:
                        dz_tmp = os.path.join(target_dir, f"tmp_dz_{temp_id}.mp3")
                        with open(dz_tmp, "wb") as f:
                            f.write(pr.content)
                        bpm, rb_key, camelot, cues, dur = analyze_track_pro(dz_tmp)
                        if bpm and camelot:
                            return {
                                "name": full_name, "bpm": bpm, "key": rb_key, "camelot": camelot,
                                "comp_keys": get_compatible_keys(camelot), "cues": cues,
                                "duration": item.get("duration") or dur or 210,
                            }
                    break
    except Exception:
        pass
    finally:
        if dz_tmp and os.path.exists(dz_tmp):
            try: os.remove(dz_tmp)
            except Exception: pass

    # 2. Fallback: 2-step YouTube search -> single video audio download with resilient client fallback
    cfg = _get_source_runtime_cfg()
    search_opts = {
        "extract_flat": "in_playlist", "quiet": True, "geo_bypass": True,
        "nocheckcertificate": True, "socket_timeout": 12, "source_address": "0.0.0.0",
    }
    dl_opts = {
        "format": "bestaudio/best",
        "outtmpl": os.path.join(target_dir, f"tmp_fast_{temp_id}.%(ext)s"),
        "quiet": True,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "retries": 3,
        "socket_timeout": 15,
        "source_address": "0.0.0.0",
    }

    for query in [full_name, f"{full_name} audio"]:
        dl_file = None
        converted_file = None
        try:
            vid_url = None
            with yt_dlp.YoutubeDL(search_opts) as ydl:
                res = ydl.extract_info(f"ytsearch1:{query}", download=False)
                entries = (res or {}).get("entries") or []
                if entries and entries[0]:
                    vid_url = entries[0].get("url") or entries[0].get("webpage_url")
                    if vid_url and not vid_url.startswith("http"):
                        vid_url = f"https://www.youtube.com/watch?v={vid_url}"
            if not vid_url:
                continue

            _, dl_file = extract_ytdlp_resilient(vid_url, dl_opts, download=True, runtime_cfg=cfg)

            if dl_file and os.path.exists(dl_file):
                converted_file = os.path.splitext(dl_file)[0] + f"_conv_{temp_id}.mp3"
                subprocess.run(
                    ['ffmpeg', '-y', '-v', 'error', '-i', dl_file, '-t', '90', '-codec:a', 'libmp3lame', '-b:a', '96k', converted_file],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SUBPROCESS_FLAGS, timeout=25,
                )
                target_audio = converted_file if os.path.exists(converted_file) else dl_file
                bpm, rb_key, camelot, cues, duration = analyze_track_pro(target_audio)
                if bpm and camelot:
                    return {
                        "name": full_name, "bpm": bpm, "key": rb_key, "camelot": camelot,
                        "comp_keys": get_compatible_keys(camelot), "cues": cues, "duration": duration or 210,
                    }
        except Exception:
            pass
        finally:
            for f in [dl_file, converted_file]:
                if f and os.path.exists(f):
                    try: os.remove(f)
                    except Exception: pass

    return None

inject_beatport_theme(palette)

def _format_to_codec(active_fmt):
    fmt = str(active_fmt or "MP3").upper()
    if fmt == "FLAC":
        return "flac"
    if fmt == "AIFF":
        return "aiff"
    return "mp3"


def _codec_to_mime(target_codec):
    if target_codec == "flac":
        return "audio/flac"
    if target_codec == "aiff":
        return "audio/aiff"
    return "audio/mpeg"


def _format_quality_label(active_fmt):
    fmt = str(active_fmt or "MP3").upper()
    if fmt == "FLAC":
        return "Lossless"
    if fmt == "AIFF":
        return "16bit 44.1k"
    return "320 kbps"


def _estimate_size_mb(duration, active_fmt):
    if not duration:
        return "- MB"
    fmt = str(active_fmt or "MP3").upper()
    if fmt == "AIFF":
        mb = (duration * 44100 * 2 * 2) / (1024 * 1024)
    elif fmt == "FLAC":
        mb = (duration * 850 * 1000 / 8) / (1024 * 1024)
    else:
        mb = (duration * 320 * 1000 / 8) / (1024 * 1024)
    return f"{mb:.1f} MB"


def _fetch_cover_art_bytes(clean_title, i_dict=None, fallback_thumb_url=""):
    """Find the best square cover art as baseline JPEG bytes: Deezer/iTunes album art first, then YouTube/SoundCloud thumbnail (center-cropped)."""
    import io
    from PIL import Image

    i_dict = i_dict or {}
    raw_bytes = None
    q = re.sub(r"\[.*?\]|\((?:official|lyric|audio|video|mv|hd|4k)[^)]*\)", "", clean_title or i_dict.get("title", "") or "", flags=re.I).strip()
    q_toks = _track_match_tokens(q)

    def _good_match(cand_text):
        if not q_toks:
            return False
        return len(q_toks & _track_match_tokens(cand_text)) / max(1, len(q_toks)) >= 0.6

    # 1. iTunes official artwork first (1000x1000, mzstatic.com — fast & globally reachable)
    if raw_bytes is None and q:
        try:
            r = requests.get("https://itunes.apple.com/search", params={"term": q, "entity": "song", "limit": 5}, timeout=5)
            if r.status_code == 200:
                for item in r.json().get("results", []):
                    cand = f"{item.get('artistName', '')} {item.get('trackName', '')}"
                    art = item.get("artworkUrl100")
                    if art and _good_match(cand):
                        cr = requests.get(art.replace("100x100bb", "1000x1000bb"), timeout=6)
                        if cr.status_code == 200 and len(cr.content) > 5000:
                            raw_bytes = cr.content
                        break
        except Exception:
            pass

    # 2. Deezer official album cover fallback (skip fast if dzcdn times out)
    if raw_bytes is None and q:
        try:
            r = requests.get("https://api.deezer.com/search", params={"q": q, "limit": 5}, timeout=4)
            if r.status_code == 200:
                for item in r.json().get("data", []):
                    cand = f"{(item.get('artist') or {}).get('name', '')} {item.get('title', '')}"
                    cover_url = (item.get("album") or {}).get("cover_xl") or (item.get("album") or {}).get("cover_big")
                    if cover_url and _good_match(cand):
                        cr = requests.get(cover_url, timeout=3)
                        if cr.status_code == 200 and len(cr.content) > 5000:
                            raw_bytes = cr.content
                        break
        except Exception:
            pass

    # 3. Source thumbnail (YouTube maxres -> hq, SoundCloud artwork)
    if raw_bytes is None:
        thumb_urls = []
        vid_id = str(i_dict.get("id") or "")
        src_hint = " ".join([
            str(i_dict.get("extractor", "")),
            str(i_dict.get("platform", "")),
            str(i_dict.get("webpage_url", "")),
            str(i_dict.get("url", "")),
        ]).lower()
        if ("youtu" in src_hint or (not src_hint.strip() and len(vid_id) == 11)) and len(vid_id) == 11:
            thumb_urls += [f"https://i.ytimg.com/vi/{vid_id}/maxresdefault.jpg", f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg"]
        thumbs = sorted(
            [t for t in (i_dict.get("thumbnails") or []) if isinstance(t, dict) and t.get("url")],
            key=lambda t: (t.get("width") or 0) * (t.get("height") or 0),
            reverse=True,
        )
        thumb_urls += [t["url"] for t in thumbs[:3]]
        for extra_u in (i_dict.get("thumbnail"), fallback_thumb_url):
            if extra_u and isinstance(extra_u, str) and extra_u.startswith("http"):
                if "sndcdn.com" in extra_u and "-large." in extra_u:
                    thumb_urls.insert(0, extra_u.replace("-large.", "-t500x500."))
                thumb_urls.append(extra_u)
        seen_urls = set()
        for tu in thumb_urls:
            if tu in seen_urls:
                continue
            seen_urls.add(tu)
            try:
                tr = requests.get(tu, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
                if tr.status_code == 200 and len(tr.content) > 3000:
                    raw_bytes = tr.content
                    break
            except Exception:
                continue

    if not raw_bytes:
        return None

    try:
        img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        w, h = img.size
        side = min(w, h)
        if side < 100:
            return None
        if abs(w - h) > 4:
            left, top = (w - side) // 2, (h - side) // 2
            img = img.crop((left, top, left + side, top + side))
        if side > 1000:
            img = img.resize((1000, 1000), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=92, progressive=False, optimize=True)
        return buf.getvalue()
    except Exception:
        return None


def _fetch_cover_art_file(clean_title, i_dict, work_dir):
    """Write normalized cover art JPEG into work_dir and return its path (or None)."""
    art_bytes = _fetch_cover_art_bytes(clean_title, i_dict)
    if not art_bytes:
        return None
    try:
        out_path = os.path.join(work_dir, f"cover_{uuid.uuid4().hex[:8]}.jpg")
        with open(out_path, "wb") as f:
            f.write(art_bytes)
        return out_path
    except Exception:
        return None


def _save_artwork_next_to_audio(art_bytes, audio_dest_path):
    if not art_bytes or not audio_dest_path:
        return None
    try:
        art_path = os.path.splitext(audio_dest_path)[0] + ".jpg"
        with open(art_path, "wb") as af:
            af.write(art_bytes)
        return art_path
    except Exception:
        return None


def _save_standalone_artwork_to_folder(art_bytes, title, save_dir):
    if not art_bytes:
        return None
    os.makedirs(save_dir, exist_ok=True)
    safe_base = re.sub(r'[\\*?:"<>|/]', "", str(title or "artwork")).strip() or "artwork"
    dest = os.path.join(save_dir, f"{safe_base}.jpg")
    counter = 1
    while os.path.exists(dest):
        dest = os.path.join(save_dir, f"{safe_base} ({counter}).jpg")
        counter += 1
    with open(dest, "wb") as af:
        af.write(art_bytes)
    return dest


def _embed_cover_art(audio_path, target_codec, cover_path):
    """Embed cover art as ID3 APIC (MP3/AIFF) or FLAC PICTURE block so Rekordbox / Serato / CDJ / XDJ show artwork."""
    if not cover_path or not os.path.exists(cover_path) or not os.path.exists(audio_path):
        return False
    ext_f = os.path.splitext(audio_path)[1]
    tmp_out = audio_path + f".art{ext_f}"
    cmd = [
        "ffmpeg", "-y", "-v", "error", "-i", audio_path, "-i", cover_path,
        "-map", "0:a", "-map", "1:v", "-c:a", "copy", "-c:v", "mjpeg",
        "-disposition:v", "attached_pic",
        "-metadata:s:v", "title=Album cover", "-metadata:s:v", "comment=Cover (front)",
    ]
    if target_codec == "mp3":
        cmd += ["-id3v2_version", "3", "-write_xing", "0"]
    elif target_codec == "aiff":
        cmd += ["-write_id3v2", "1", "-id3v2_version", "3"]
    cmd.append(tmp_out)
    try:
        res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SUBPROCESS_FLAGS, timeout=60)
        if res.returncode == 0 and os.path.exists(tmp_out) and os.path.getsize(tmp_out) > 0:
            os.replace(tmp_out, audio_path)
            return True
    except Exception:
        pass
    if os.path.exists(tmp_out):
        try: os.remove(tmp_out)
        except Exception: pass
    return False


def _extract_audio_with_progress(url_or_item, target_codec, active_fmt, file_prefix, down_dir, prog_bar):
    """Download from Stage 1/2/3 source (YouTube/YT Music/SoundCloud/Bandcamp/Hearthis/Soulseek/Deezer/streamrip),
    encode to MP3/FLAC/AIFF, tag metadata, and optionally run fast BPM/Key analysis + artwork."""
    if isinstance(url_or_item, dict):
        track_item = dict(url_or_item)
        url = str(track_item.get("url") or track_item.get("webpage_url") or "")
    else:
        url = str(url_or_item or "")
        track_item = {"url": url, "platform": detect_platform_from_url(url), "source_type": "ytdlp"}

    source_type = track_item.get("source_type") or "ytdlp"
    platform = track_item.get("platform") or detect_platform_from_url(url)
    cfg = _get_source_runtime_cfg()

    def _fmt_speed(spd):
        if not spd:
            return ""
        if spd >= 1024 * 1024:
            return f" · {spd / (1024 * 1024):.1f} MB/s"
        return f" · {spd / 1024:.0f} KB/s"

    def progress_hook(d):
        st_status = d.get("status")
        if st_status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            dl_b = d.get("downloaded_bytes") or 0
            frag_i = d.get("fragment_index")
            frag_c = d.get("fragment_count")
            if total and total > 0:
                raw_pct = max(0.0, min(1.0, dl_b / total))
            elif frag_i and frag_c and frag_c > 0:
                raw_pct = max(0.0, min(1.0, frag_i / frag_c))
            else:
                raw_pct = 0.25
            bar_val = 0.05 + raw_pct * 0.60
            spd_txt = _fmt_speed(d.get("speed"))
            prog_bar.progress(bar_val, text=f"⬇️ [{platform}] 오디오 다운로드 중... {int(raw_pct * 100)}%{spd_txt}")
        elif st_status == "finished":
            prog_bar.progress(0.68, text=f"🎛️ {active_fmt} 오디오 변환 준비 중...")

    def _prog_cb(frac, txt):
        prog_bar.progress(max(0.0, min(1.0, float(frac))), text=txt)

    os.makedirs(down_dir, exist_ok=True)
    prog_bar.progress(0.03, text=f"🔎 [{platform}] 음원 스트림 연결 중...")
    safe_prefix = re.sub(r"[^A-Za-z0-9_-]", "_", str(file_prefix))[:32]
    tmp_token = uuid.uuid4().hex[:8]

    i_dict = {}
    orig_file = None

    if source_type == "slskd" and track_item.get("slskd_meta"):
        client = SlskdClient(
            cfg.get("slskd_url"),
            api_key=cfg.get("slskd_api_key", ""),
            username=cfg.get("slskd_username", ""),
            password=cfg.get("slskd_password", ""),
        )
        orig_file, i_dict = client.download_track(
            track_item["slskd_meta"],
            cfg.get("slskd_download_dir", ""),
            down_dir,
            progress_cb=_prog_cb,
        )
    elif source_type == "deezer" or platform == "Deezer":
        dz_id = track_item.get("deezer_id")
        if not dz_id:
            m_dz = re.search(r"/track/(\d+)", url)
            dz_id = m_dz.group(1) if m_dz else ""
        if not dz_id:
            raise RuntimeError("Deezer 트랙 ID를 찾을 수 없습니다.")
        dz_client = DeezerClient(cfg.get("deezer_arl", ""))
        orig_file, i_dict = dz_client.download_track(
            dz_id,
            down_dir,
            prefer_lossless=(target_codec in ("flac", "aiff")),
            progress_cb=_prog_cb,
        )
    elif source_type == "streamrip" or platform in ("Qobuz", "Tidal"):
        orig_file, i_dict = download_via_streamrip(url, down_dir, progress_cb=_prog_cb)
    elif source_type == "direct_http" and track_item.get("direct_audio_url"):
        try:
            orig_file, i_dict = download_direct_http_audio(
                track_item["direct_audio_url"],
                down_dir,
                f"{safe_prefix}_{tmp_token}",
                track_meta=track_item,
                progress_cb=_prog_cb,
            )
        except Exception:
            # Automatic fallback to yt-dlp page URL if direct HTTP fails
            base_opts = {
                "format": "bestaudio/best",
                "outtmpl": os.path.join(down_dir, f"{safe_prefix}_{tmp_token}.%(ext)s"),
                "quiet": True,
                "geo_bypass": True,
                "nocheckcertificate": True,
                "retries": 5,
                "fragment_retries": 5,
                "socket_timeout": 20,
                "concurrent_fragment_downloads": 4,
                "progress_hooks": [progress_hook],
                "source_address": "0.0.0.0",
            }
            i_dict, orig_file = extract_ytdlp_resilient(url, base_opts, download=True, runtime_cfg=cfg)
    else:
        base_opts = {
            "format": "bestaudio/best",
            "outtmpl": os.path.join(down_dir, f"{safe_prefix}_{tmp_token}.%(ext)s"),
            "quiet": True,
            "geo_bypass": True,
            "nocheckcertificate": True,
            "retries": 5,
            "fragment_retries": 5,
            "socket_timeout": 20,
            "concurrent_fragment_downloads": 4,
            "progress_hooks": [progress_hook],
            "source_address": "0.0.0.0",
        }
        i_dict, orig_file = extract_ytdlp_resilient(url, base_opts, download=True, runtime_cfg=cfg)

    if not orig_file or not os.path.exists(orig_file):
        raise RuntimeError("원본 오디오 파일을 다운로드하지 못했습니다.")

    # Preserve fallback metadata from track_item if extractor returned minimal fields
    if not i_dict.get("title") and track_item.get("title"):
        i_dict["title"] = track_item["title"]
    if not i_dict.get("uploader") and track_item.get("uploader"):
        i_dict["uploader"] = track_item["uploader"]
    if not i_dict.get("thumbnail") and track_item.get("thumbnail"):
        i_dict["thumbnail"] = track_item["thumbnail"]
    i_dict.setdefault("platform", platform)

    # Unified high-precision FFmpeg encoding to MP3 (320k) / FLAC (Lossless) / AIFF (16-bit 44.1kHz PCM)
    target_ext = f".{target_codec}"
    converted_file = os.path.splitext(orig_file)[0] + target_ext
    need_convert = os.path.splitext(orig_file)[1].lower() != target_ext
    # Always normalize MP3/AIFF/FLAC through a clean temp target if same extension
    tmp_conv_out = (converted_file + f".enc{target_ext}") if not need_convert else converted_file

    if target_codec == "aiff":
        prog_bar.progress(0.76, text="🎛️ AIFF (16-bit 44.1kHz PCM · CDJ/XDJ 표준) 인코딩 중...")
        ff_cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", orig_file,
            "-vn", "-c:a", "pcm_s16be", "-ar", "44100", "-ac", "2",
            "-af", "aresample=async=1:first_pts=0",
            "-write_id3v2", "1", "-id3v2_version", "3",
            "-f", "aiff", tmp_conv_out,
        ]
    elif target_codec == "flac":
        prog_bar.progress(0.76, text="🎛️ FLAC (무손실 44.1kHz) 인코딩 중...")
        ff_cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", orig_file,
            "-vn", "-c:a", "flac", "-ar", "44100", "-ac", "2",
            "-af", "aresample=async=1:first_pts=0",
            tmp_conv_out,
        ]
    else:
        prog_bar.progress(0.76, text="🎛️ MP3 (320kbps · 44.1kHz) 인코딩 중...")
        ff_cmd = [
            "ffmpeg", "-y", "-v", "error", "-i", orig_file,
            "-vn", "-c:a", "libmp3lame", "-b:a", "320k", "-ar", "44100", "-ac", "2",
            "-af", "aresample=async=1:first_pts=0",
            "-write_xing", "0", "-id3v2_version", "3",
            tmp_conv_out,
        ]

    conv_res = subprocess.run(
        ff_cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=SUBPROCESS_FLAGS,
        timeout=180,
    )
    if conv_res.returncode != 0 or not os.path.exists(tmp_conv_out):
        raise RuntimeError(f"{active_fmt} 변환 실패: {(conv_res.stderr or '').strip()[:140]}")
    if tmp_conv_out != converted_file:
        os.replace(tmp_conv_out, converted_file)
    elif orig_file != converted_file and os.path.exists(orig_file):
        try:
            os.remove(orig_file)
        except Exception:
            pass
    prog_bar.progress(0.84, text="🏷️ ID3 메타데이터 태그 적용 중...")

    clean_t, final_file_path = process_downloaded_file(i_dict, target_codec, orig_file, down_dir)

    det = None
    if st.session_state.get("desktop_auto_analyze", True) and os.path.exists(final_file_path):
        prog_bar.progress(0.87, text="🧠 KeyNet AI · 3구간 정밀 BPM · Deezer 교차 검증 중...")
        det = analyze_track_detailed(final_file_path, track_query=clean_t, prefer_tags=False)
        if det and det.get("bpm") and det.get("camelot"):
            # Embed TBPM & TKEY directly into MP3/FLAC/AIFF so Rekordbox/Serato/XDJ read them immediately
            ext_f = os.path.splitext(final_file_path)[1]
            tag_tmp = final_file_path + f".tagged{ext_f}"
            t_cmd = [
                "ffmpeg", "-y", "-v", "error", "-i", final_file_path,
                "-metadata", f"TBPM={det['bpm']}",
                "-metadata", f"BPM={det['bpm']}",
                "-metadata", f"TKEY={det['key']}",
                "-metadata", f"initialkey={det['camelot']}",
                "-codec", "copy",
            ]
            if target_codec == "mp3":
                t_cmd.extend(["-write_xing", "0", "-id3v2_version", "3"])
            elif target_codec == "aiff":
                t_cmd.extend(["-write_id3v2", "1", "-id3v2_version", "3"])
            t_cmd[t_cmd.index("-codec"):t_cmd.index("-codec")] = ["-map", "0"]
            t_cmd.append(tag_tmp)
            try:
                subprocess.run(t_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SUBPROCESS_FLAGS, timeout=20)
                if os.path.exists(tag_tmp):
                    os.replace(tag_tmp, final_file_path)
            except Exception:
                try:
                    if os.path.exists(tag_tmp):
                        os.remove(tag_tmp)
                except Exception:
                    pass

    art_bytes = None
    want_embed_art = st.session_state.get("embed_artwork", True)
    want_save_art = st.session_state.get("save_artwork_file", False)
    if (want_embed_art or want_save_art) and os.path.exists(final_file_path):
        prog_bar.progress(0.94, text="🖼️ 앨범 아트워크 검색 · 적용 중...")
        cover_file = None
        try:
            art_bytes = _fetch_cover_art_bytes(clean_t, i_dict, fallback_thumb_url=track_item.get("thumbnail", ""))
            if want_embed_art and art_bytes:
                cover_file = os.path.join(down_dir, f"cover_{uuid.uuid4().hex[:8]}.jpg")
                with open(cover_file, "wb") as cf:
                    cf.write(art_bytes)
                _embed_cover_art(final_file_path, target_codec, cover_file)
        except Exception:
            pass
        finally:
            if cover_file and os.path.exists(cover_file):
                try: os.remove(cover_file)
                except Exception: pass

    prog_bar.progress(0.97, text="💾 파일 저장 마무리 중...")
    return clean_t, final_file_path, det, art_bytes


def _extract_with_candidate_fallback(candidates, target_codec, active_fmt, file_prefix, down_dir, prog_bar):
    """Try ranked candidates in order; if one fails (geo/age/403/timeout), automatically fall back to the next source."""
    last_err = None
    for idx, cand in enumerate(candidates[:4]):
        try:
            if idx > 0:
                plat = cand.get("platform", "Alt")
                prog_bar.progress(0.04, text=f"🔄 대체 소스 재시도 ({idx + 1}/{min(4, len(candidates))}) · [{plat}]...")
            return _extract_audio_with_progress(cand, target_codec, active_fmt, f"{file_prefix}_c{idx}", down_dir, prog_bar)
        except Exception as ex:
            last_err = ex
            continue
    if last_err is not None:
        raise last_err
    raise RuntimeError("다운로드 가능한 음원 후보를 찾지 못했습니다.")


def _format_analysis_badge(det):
    if not det or not det.get("bpm") or not det.get("camelot"):
        return ""
    bpm_val = det["bpm"]
    bpm_str = f"{bpm_val:.1f}" if isinstance(bpm_val, float) else str(bpm_val)
    drift_note = "" if det.get("bpm_stable", True) else " ⚠️가변"
    alt_str = f" · 후보 {det['alt_camelot']}" if det.get("alt_camelot") else ""
    conf_str = f" {det['key_conf']}%" if det.get("key_conf") else ""
    return (
        f"<span style='color:{C_ACCENT}; font-weight:800;'>"
        f"{bpm_str} BPM{drift_note} &nbsp;·&nbsp; {det['key']} ({det['camelot']}{conf_str}{alt_str}🎧)"
        f"</span>"
    )


def _download_track_audio_fast(query, tmp_dir, tag):
    """Download raw audio stream quickly for DJ mixset assembly across all enabled sources with auto-fallback."""
    cfg = _get_source_runtime_cfg()
    cands = find_ranked_candidates(
        query,
        enabled_sources=cfg.get("search_sources", DEFAULT_SEARCH_SOURCES),
        runtime_cfg=cfg,
        max_candidates=4,
    )
    for cand in cands:
        try:
            src_type = cand.get("source_type") or "ytdlp"
            if src_type == "deezer" and cand.get("deezer_id") and cfg.get("deezer_arl"):
                fpath, _ = DeezerClient(cfg["deezer_arl"]).download_track(cand["deezer_id"], tmp_dir, prefer_lossless=False)
                if fpath and os.path.exists(fpath) and os.path.getsize(fpath) > 15000:
                    return fpath
            elif src_type == "direct_http" and cand.get("direct_audio_url"):
                fpath, _ = download_direct_http_audio(cand["direct_audio_url"], tmp_dir, f"mixsrc_{tag}", track_meta=cand)
                if fpath and os.path.exists(fpath) and os.path.getsize(fpath) > 15000:
                    return fpath
            elif src_type == "ytdlp" and cand.get("url"):
                out_tmpl = os.path.join(tmp_dir, f"mixsrc_{tag}_{uuid.uuid4().hex[:6]}.%(ext)s")
                opts = {
                    "format": "bestaudio[ext=m4a]/bestaudio[ext=webm]/bestaudio/best",
                    "outtmpl": out_tmpl,
                    "quiet": True,
                    "geo_bypass": True,
                    "nocheckcertificate": True,
                    "retries": 3,
                    "fragment_retries": 3,
                    "socket_timeout": 18,
                    "source_address": "0.0.0.0",
                }
                _, fpath = extract_ytdlp_resilient(cand["url"], opts, download=True, runtime_cfg=cfg)
                if fpath and os.path.exists(fpath) and os.path.getsize(fpath) > 15000:
                    return fpath
        except Exception:
            continue
    return None


def _render_mixset_builder_panel(playlist_title, track_entries, key_prefix, is_local_files=False):
    """Render Pro DJ Auto-Mixset MP3 generator UI (Beatmatch + EQ Bass Swap / Filter Sweep / Echo Out + Timestamp Tracklist)."""
    with st.expander("🎚️ DJ 자동 믹스셋 MP3 제작 (비트매칭 · Pro FX 트랜지션 · 320kbps)", expanded=False):
        st.caption("선택한 플레이리스트 곡들을 무음 제거·음량 평준화·BPM 동기화·프로 DJ 트랜지션(EQ Bass Swap / Filter Sweep / Echo Out)으로 하나의 320kbps MP3 믹스셋 음원으로 자동 제작합니다.")
        mc1, mc2, mc3, mc4 = st.columns([3.0, 2.8, 2.1, 2.1])
        with mc1:
            mix_style_lbl = st.selectbox(
                "믹스 스타일",
                ["🎧 Full Club Blend (전체 곡)", "⚡ Highlight Mix (곡당 ~1분 45초)"],
                key=f"mx_style_{key_prefix}",
            )
            mix_style = "highlight" if "Highlight" in mix_style_lbl else "club_full"
        with mc2:
            fx_lbl = st.selectbox(
                "트랜지션 기법 (FX)",
                [
                    "⚡ Auto Pro DJ (자동 스마트 조합)",
                    "🎛️ EQ Bass Swap (클럽 표준)",
                    "🌊 Filter Sweep (하이패스 스윕)",
                    "🔊 Echo Out (1/2박 에코 아웃)",
                ],
                key=f"mx_fx_{key_prefix}",
            )
            tx_mode = (
                "eq_swap" if "EQ Bass" in fx_lbl
                else ("filter_sweep" if "Filter Sweep" in fx_lbl
                      else ("echo_out" if "Echo Out" in fx_lbl else "auto_pro"))
            )
        with mc3:
            ov_lbl = st.selectbox(
                "겹침 길이",
                ["16박 (권장)", "8박 (빠름)", "32박 (롱블렌드)"],
                key=f"mx_ov_{key_prefix}",
            )
            ov_beats = 8 if "8박" in ov_lbl else (32 if "32박" in ov_lbl else 16)
        with mc4:
            bpm_mode = st.selectbox(
                "BPM 동기화",
                ["자동 매칭", "122 BPM", "124 BPM", "126 BPM", "128 BPM", "130 BPM"],
                key=f"mx_bpm_{key_prefix}",
            )
            m_bpm = None
            if "BPM" in bpm_mode:
                m_bpm = float(bpm_mode.split()[0])

        res_state_key = f"mixset_result_{key_prefix}"
        if st.button(
            f"🎚️ 총 {len(track_entries)}곡 원클릭 DJ 믹스셋 MP3 생성하기",
            type="primary",
            use_container_width=True,
            key=f"btn_build_mixset_{key_prefix}",
        ):
            save_root = st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR) if IS_DESKTOP else st.session_state.local_dir
            mix_dir = os.path.join(save_root, "Mixsets")
            os.makedirs(mix_dir, exist_ok=True)
            safe_title = re.sub(r'[\\*?:"<>|/]', "", playlist_title or "AI_DJ_Mixset").strip() or "AI_DJ_Mixset"
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
            out_mp3 = os.path.join(mix_dir, f"{safe_title}_{stamp}_Mixset.mp3")

            prog_bar = st.progress(0.0, text="⏳ 믹스셋 제작 준비 중...")
            temp_dl_dir = None
            skipped = []
            try:
                ready_items = []
                if is_local_files:
                    for it in track_entries:
                        if it.get("path") and os.path.exists(it["path"]):
                            ready_items.append(it)
                        else:
                            skipped.append(it.get("name", "unknown"))
                else:
                    temp_dl_dir = tempfile.mkdtemp(prefix="ms_mixsrc_")
                    n_tr = max(1, len(track_entries))
                    for idx, it in enumerate(track_entries, start=1):
                        q_name = it["name"]
                        prog_bar.progress(
                            0.02 + 0.48 * ((idx - 1) / n_tr),
                            text=f"⬇️ [{idx}/{n_tr}] 음원 확보 중: {q_name}",
                        )
                        try:
                            fpath = _download_track_audio_fast(q_name, temp_dl_dir, f"{idx:02d}")
                            if fpath:
                                ready_items.append({"name": q_name, "path": fpath, "bpm": it.get("bpm")})
                            else:
                                skipped.append(q_name)
                        except Exception:
                            skipped.append(q_name)

                if len(ready_items) < 2:
                    prog_bar.empty()
                    st.error("믹스셋을 만들 수 있는 음원이 2곡 미만입니다. 공개 음원 검색 결과를 확인해주세요.")
                else:
                    def _on_mix_prog(frac, msg):
                        mapped = (0.50 + frac * 0.50) if not is_local_files else frac
                        prog_bar.progress(min(1.0, max(0.0, mapped)), text=msg)

                    mix_res = build_dj_mixset_mp3(
                        ready_items,
                        out_mp3,
                        style=mix_style,
                        overlap_beats=ov_beats,
                        master_bpm=m_bpm,
                        transition_mode=tx_mode,
                        progress_cb=_on_mix_prog,
                    )
                    mix_res["skipped"] = skipped
                    st.session_state[res_state_key] = mix_res
                    prog_bar.empty()
            except Exception as ex:
                prog_bar.empty()
                st.error(f"믹스셋 생성 중 오류가 발생했습니다: {ex}")
            finally:
                if temp_dl_dir and os.path.isdir(temp_dl_dir):
                    shutil.rmtree(temp_dl_dir, ignore_errors=True)

        if st.session_state.get(res_state_key):
            mr = st.session_state[res_state_key]
            if os.path.exists(mr["mp3_path"]):
                st.success(
                    f"🎉 DJ 믹스셋 MP3 완성! (총 길이 **{mr['duration_str']}** · {len(mr['timestamps'])}곡 믹싱)\n\n"
                    f"📁 저장 위치: `{mr['mp3_path']}`"
                )
                if mr.get("skipped"):
                    st.warning("공개 음원을 찾지 못해 건너뛴 곡: " + ", ".join(mr["skipped"][:8]))

                rb1, rb2 = st.columns(2)
                with rb1:
                    if IS_DESKTOP:
                        if st.button("📂 믹스셋 폴더 열기", key=f"open_mx_dir_{key_prefix}", use_container_width=True):
                            open_local_folder(os.path.dirname(mr["mp3_path"]))
                with rb2:
                    tl_txt = "\n".join(
                        f"{t['time']}  {t['name']}  [{t['bpm']} BPM]" + (f"  ({t['fx']})" if t.get("fx") else "")
                        for t in mr["timestamps"]
                    )
                    st.download_button(
                        "📄 타임스탬프 트랙리스트 (.txt)",
                        data=tl_txt,
                        file_name=os.path.basename(mr["tracklist_path"]),
                        mime="text/plain",
                        use_container_width=True,
                        key=f"dl_mx_tl_{key_prefix}",
                    )

                with open(mr["mp3_path"], "rb") as mf:
                    st.audio(mf.read(), format="audio/mp3")

                st.markdown("**⏱ YouTube / Mixcloud용 타임스탬프 트랙리스트**")
                st.code(tl_txt, language=None)


def _batch_download_playlist_in_order(playlist_title, track_queries, active_fmt, base_save_dir):
    """Download an AI playlist in exact play order (01_, 02_, ...) into a dedicated subfolder + Rekordbox M3U8."""
    safe_pl = re.sub(r'[\\*?:"<>|/]', "", playlist_title or "AI_Playlist").strip() or "AI_Playlist"
    out_folder = os.path.join(base_save_dir, safe_pl)
    os.makedirs(out_folder, exist_ok=True)
    target_codec = _format_to_codec(active_fmt)

    prog_slot = st.empty()
    sub_prog_slot = st.empty()
    overall = prog_slot.progress(0.0, text=f"📦 총 {len(track_queries)}곡 플레이 순서대로 일괄 추출 시작...")

    saved_files = []
    failed_tracks = []
    total = max(1, len(track_queries))

    cfg = _get_source_runtime_cfg()
    for idx, q in enumerate(track_queries, start=1):
        num_tag = f"{idx:02d}"
        overall.progress((idx - 1) / total, text=f"📦 [{idx}/{total}] 멀티 소스 검색·추출 중: {q}")
        try:
            valid = find_ranked_candidates(
                q,
                enabled_sources=cfg.get("search_sources", DEFAULT_SEARCH_SOURCES),
                runtime_cfg=cfg,
                max_candidates=4,
            )
            if not valid:
                failed_tracks.append(f"#{num_tag} {q} (공개 음원 없음)")
                continue

            sub_prog = sub_prog_slot.progress(0.0, text=f"#{num_tag} {q} 다운로드 중...")
            clean_t, final_path, _, art_bytes = _extract_with_candidate_fallback(
                valid, target_codec, active_fmt, f"batch_{num_tag}", st.session_state.local_dir, sub_prog
            )
            if os.path.exists(final_path):
                numbered_title = f"{num_tag}_{clean_t}"
                dest_path = save_to_desktop_folder(final_path, numbered_title, target_codec, out_folder)
                if st.session_state.get("save_artwork_file", False) and art_bytes:
                    _save_artwork_next_to_audio(art_bytes, dest_path)
                saved_files.append(os.path.basename(dest_path))
            else:
                failed_tracks.append(f"#{num_tag} {q} (파일 생성 실패)")
        except Exception as ex:
            failed_tracks.append(f"#{num_tag} {q} ({str(ex)[:60]})")

    overall.progress(1.0, text=f"✅ 일괄 추출 완료! ({len(saved_files)}/{total}곡 저장)")
    sub_prog_slot.empty()

    # Write M3U8 playlist file so Rekordbox / Serato / VLC loads tracks in exact play order
    if saved_files:
        m3u_path = os.path.join(out_folder, "00_DJ_Playlist.m3u8")
        try:
            with open(m3u_path, "w", encoding="utf-8") as mf:
                mf.write("#EXTM3U\n")
                for fname in saved_files:
                    mf.write(f"{fname}\n")
        except Exception:
            pass

    return out_folder, saved_files, failed_tracks


def render_inline_search_box(target_id):
    if st.session_state.get('inline_search_target') == target_id:
        st.markdown(f"<div style='margin-top: 2px; margin-bottom: 12px; padding: 14px; border: 1px solid {C_ACCENT}; border-radius: 0 0 8px 8px; background-color: {C_BG_SEC}; box-shadow: 0 4px 12px rgba(0,0,0,0.2);'>", unsafe_allow_html=True)
        c_head, c_close = st.columns([8.5, 1.5])
        with c_head: st.markdown(f"<span style='color:{C_ACCENT}; font-weight:800; font-size:15px;'>⬇️ 즉시 재생 및 다운로드 (멀티 소스 Top 6)</span>", unsafe_allow_html=True)
        with c_close:
            if st.button("✖ 닫기", key=f"close_{target_id}", use_container_width=True):
                st.session_state.inline_search_target = None
                st.rerun()
                
        if not st.session_state.get('inline_search_results'): st.warning("검색 결과가 없습니다.")
        else:
            for r_idx, video in enumerate(st.session_state.inline_search_results):
                v_duration = video.get('duration')
                t_str = f"{int(v_duration) // 60}:{int(v_duration) % 60:02d}" if v_duration else "미상"
                v_title = video.get('title', 'Unknown')
                unique_k = f"{target_id}_{r_idx}_{video.get('id', uuid.uuid4().hex[:6])}"
                p_icon, q_badge = _platform_badge_html(video.get("platform", "YouTube"), video.get("quality_hint", ""))
                
                c_title, c_play, c_art, c_dl = st.columns([5.3, 1.5, 1.0, 2.2])
                with c_title:
                    st.markdown(f"<div style='padding-top:6px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;'>{p_icon}<span style='color:{C_TEXT_MAIN}; font-size:14px; font-weight:600;'>{v_title}</span>{q_badge} <span style='color:{C_TEXT_DARK}; font-size:13px;'>({t_str})</span></div>", unsafe_allow_html=True)
                with c_play:
                    if st.button("▶ Play", key=f"inl_play_{unique_k}", use_container_width=True):
                        with st.spinner("연결 중..."):
                            try:
                                p_data, p_mime = resolve_playable_preview(video['url'], video.get('platform'), track_item=video)
                                if p_data:
                                    st.session_state.inline_preview_target = unique_k
                                    st.session_state.inline_preview_url = p_data
                                    st.session_state.inline_preview_mime = p_mime
                                    st.rerun()
                                else:
                                    st.warning("재생 가능한 스트림을 찾지 못했습니다.")
                            except Exception:
                                st.warning("재생 불가")
                with c_art:
                    ready_art_map = st.session_state.setdefault("ready_art_downloads", {})
                    if unique_k in ready_art_map:
                        a_info = ready_art_map[unique_k]
                        st.download_button(
                            label="🖼️ JPG",
                            data=a_info["bytes"],
                            file_name=a_info["filename"],
                            mime="image/jpeg",
                            key=f"save_art_inl_{unique_k}",
                            help="아트워크 이미지 저장",
                            use_container_width=True,
                        )
                    else:
                        if st.button("🖼️", key=f"inl_art_{unique_k}", help="고화질 아트워크(.jpg) 다운로드", use_container_width=True):
                            with st.spinner("아트워크 검색 중..."):
                                art_b = _fetch_cover_art_bytes(v_title, video, fallback_thumb_url=video.get("thumbnail", ""))
                                if art_b:
                                    if IS_DESKTOP and st.session_state.get("desktop_direct_save", True):
                                        saved_art = _save_standalone_artwork_to_folder(
                                            art_b, v_title, st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR)
                                        )
                                        st.session_state.inline_dl_status[unique_k] = f"🖼️ 아트워크 저장 완료: {os.path.basename(saved_art)}"
                                    else:
                                        safe_art = re.sub(r'[\\*?:"<>|/]', "", str(v_title or "artwork")).strip() or "artwork"
                                        ready_art_map[unique_k] = {"bytes": art_b, "filename": f"{safe_art}.jpg"}
                                        st.session_state.inline_dl_status[unique_k] = "🖼️ 아트워크 준비 완료! 위 [🖼️ JPG]를 누르세요"
                                else:
                                    st.session_state.inline_dl_status[unique_k] = "⚠️ 아트워크 이미지를 찾지 못했습니다."
                                st.rerun()
                with c_dl:
                    active_fmt = st.session_state.get('active_format', 'MP3')
                    if unique_k in st.session_state.get('ready_downloads', {}):
                        f_info = st.session_state.ready_downloads[unique_k]
                        st.download_button(
                            label=f"💾 기기에 저장 ({active_fmt})",
                            data=f_info['bytes'],
                            file_name=f_info['filename'],
                            mime=f_info['mime'],
                            key=f"save_btn_inl_{unique_k}",
                            use_container_width=True
                        )
                    else:
                        if st.button(f"⬇ {active_fmt} 추출", key=f"inl_dl_{unique_k}", use_container_width=True):
                            st.session_state[f"_trig_inl_dl_{unique_k}"] = True

                inl_prog_slot = st.empty()
                if st.session_state.get(f"_trig_inl_dl_{unique_k}"):
                    st.session_state[f"_trig_inl_dl_{unique_k}"] = False
                    active_fmt = st.session_state.get('active_format', 'MP3')
                    target_codec = _format_to_codec(active_fmt)
                    dl_prog = inl_prog_slot.progress(0.0, text="⏳ 추출 준비 중...")
                    try:
                        clean_t, final_file_path, det, art_bytes = _extract_audio_with_progress(
                            video, target_codec, active_fmt, f"inl_{unique_k}", st.session_state.local_dir, dl_prog
                        )
                        badge_html = _format_analysis_badge(det)
                        if os.path.exists(final_file_path):
                            if IS_DESKTOP and st.session_state.get("desktop_direct_save", True):
                                saved_path = save_to_desktop_folder(
                                    final_file_path, clean_t, target_codec,
                                    st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR)
                                )
                                art_note = ""
                                if st.session_state.get("save_artwork_file", False) and art_bytes:
                                    if _save_artwork_next_to_audio(art_bytes, saved_path):
                                        art_note = " + 🖼️JPG"
                                saved_name = os.path.basename(saved_path)
                                st.session_state.inline_dl_status[unique_k] = (
                                    f"✅ 폴더 저장 완료: {saved_name}{art_note} | {badge_html}" if badge_html else f"✅ 폴더 저장 완료: {saved_name}{art_note}"
                                )
                            else:
                                with open(final_file_path, "rb") as f_bytes:
                                    st.session_state.ready_downloads[unique_k] = {
                                        "bytes": f_bytes.read(),
                                        "filename": f"{clean_t}.{target_codec}",
                                        "mime": _codec_to_mime(target_codec)
                                    }
                                if st.session_state.get("save_artwork_file", False) and art_bytes:
                                    st.session_state.setdefault("ready_art_downloads", {})[unique_k] = {
                                        "bytes": art_bytes,
                                        "filename": f"{clean_t}.jpg"
                                    }
                                try: os.remove(final_file_path)
                                except: pass
                                st.session_state.inline_dl_status[unique_k] = (
                                    f"✅ 준비 완료! 위 [💾 기기에 저장]을 누르세요 | {badge_html}" if badge_html else f"✅ 준비 완료: {clean_t}.{target_codec}"
                                )
                        else:
                            st.session_state.inline_dl_status[unique_k] = "⚠️ 추출된 파일을 찾을 수 없습니다."
                        dl_prog.progress(1.0, text="✅ 완료!")
                        inl_prog_slot.empty()
                        st.rerun()
                    except Exception as ex:
                        inl_prog_slot.empty()
                        st.session_state.inline_dl_status[unique_k] = f"⚠️ 추출 실패 (원인: {str(ex)})"
                        st.rerun()

                if st.session_state.get('inline_preview_target') == unique_k and st.session_state.get('inline_preview_url'):
                    if st.session_state.get('inline_preview_mime'):
                        st.audio(st.session_state.inline_preview_url, format=st.session_state.inline_preview_mime, autoplay=True)
                    else:
                        st.audio(st.session_state.inline_preview_url, autoplay=True)
                
                if unique_k in st.session_state.get('inline_dl_status', {}):
                    status_msg = st.session_state.inline_dl_status[unique_k]
                    s_color = C_SUCCESS if "완료" in status_msg else C_DANGER
                    st.markdown(f"<div style='text-align:right; color:{s_color}; font-size:13px; font-weight:700;'>{status_msg}</div>", unsafe_allow_html=True)
                st.markdown(f"<hr style='margin: 6px 0; border-top: 1px dashed {C_BORDER};'>", unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

def trigger_search(query_str):
    st.session_state.search_mode = "track"
    st.session_state.search_input_value = query_str
    st.session_state.search_query = query_str
    st.session_state.auto_search = True
    st.session_state.current_view = "Search"
    st.session_state.page = 1

def save_key_callback():
    curr_gemini = st.session_state.get("gemini_api_key_input", "").strip()
    curr_groq = st.session_state.get("groq_api_key_input", "").strip()
    curr_or = st.session_state.get("openrouter_api_key_input", "").strip()
    
    if curr_gemini or curr_groq or curr_or:
        save_api_keys(curr_gemini, curr_groq, curr_or)
        clear_model_cache()
        st.session_state.force_refresh_models = True
        st.session_state.key_save_status = "success"
    else:
        st.session_state.key_save_status = "empty"

# 세션 상태 초기화
_desktop_cfg = load_desktop_settings() if IS_DESKTOP else {}
if 'desktop_direct_save' not in st.session_state: st.session_state.desktop_direct_save = _desktop_cfg.get("direct_save", True)
if 'desktop_auto_analyze' not in st.session_state: st.session_state.desktop_auto_analyze = _desktop_cfg.get("auto_analyze", True)
if 'embed_artwork' not in st.session_state: st.session_state.embed_artwork = _desktop_cfg.get("embed_artwork", True)
if 'save_artwork_file' not in st.session_state: st.session_state.save_artwork_file = _desktop_cfg.get("save_artwork_file", False)
if 'desktop_auto_update' not in st.session_state: st.session_state.desktop_auto_update = _desktop_cfg.get("auto_update", True)
if 'desktop_save_dir' not in st.session_state: st.session_state.desktop_save_dir = _desktop_cfg.get("save_dir", DEFAULT_DESKTOP_SAVE_DIR)
if 'yt_browser_cookies' not in st.session_state: st.session_state.yt_browser_cookies = _desktop_cfg.get("yt_browser_cookies", "")
if 'yt_cookies_file' not in st.session_state: st.session_state.yt_cookies_file = _desktop_cfg.get("yt_cookies_file", "")
if 'yt_include_official' not in st.session_state: st.session_state.yt_include_official = _desktop_cfg.get("yt_include_official", True)
if 'search_sources' not in st.session_state: st.session_state.search_sources = list(_desktop_cfg.get("search_sources", DEFAULT_SEARCH_SOURCES))
if 'slskd_enabled' not in st.session_state: st.session_state.slskd_enabled = _desktop_cfg.get("slskd_enabled", False)
if 'slskd_url' not in st.session_state: st.session_state.slskd_url = _desktop_cfg.get("slskd_url", "http://127.0.0.1:5030")
if 'slskd_download_dir' not in st.session_state: st.session_state.slskd_download_dir = _desktop_cfg.get("slskd_download_dir", "")
if 'deezer_enabled' not in st.session_state: st.session_state.deezer_enabled = _desktop_cfg.get("deezer_enabled", False)
if 'streamrip_enabled' not in st.session_state: st.session_state.streamrip_enabled = _desktop_cfg.get("streamrip_enabled", False)
if 'bookmarks' not in st.session_state: st.session_state.bookmarks = load_bookmarks()
if 'ai_history' not in st.session_state: st.session_state.ai_history = load_ai_history()
if 'current_view' not in st.session_state: st.session_state.current_view = "Search"
if 'search_query' not in st.session_state: st.session_state.search_query = ""
if 'search_results' not in st.session_state: st.session_state.search_results = []
if 'search_mode' not in st.session_state: st.session_state.search_mode = "track"
if 'pool_genre_query' not in st.session_state: st.session_state.pool_genre_query = ""
if 'pool_selected_genres' not in st.session_state: st.session_state.pool_selected_genres = []
if 'pool_use_bpm' not in st.session_state: st.session_state.pool_use_bpm = False
if 'pool_bpm_range' not in st.session_state: st.session_state.pool_bpm_range = (118, 130)
if 'pool_selected_sources' not in st.session_state: st.session_state.pool_selected_sources = list(TOTAL_DIGGING_POOLS)
if 'pool_search_result' not in st.session_state: st.session_state.pool_search_result = None
if 'pool_filter_source' not in st.session_state: st.session_state.pool_filter_source = "전체"
if 'pool_text_filter' not in st.session_state: st.session_state.pool_text_filter = ""
if 'pool_page' not in st.session_state: st.session_state.pool_page = 1
if 'pool_active_preview' not in st.session_state: st.session_state.pool_active_preview = None
if 'pool_preview_url' not in st.session_state: st.session_state.pool_preview_url = None
if 'pool_preview_mime' not in st.session_state: st.session_state.pool_preview_mime = None
if 'pool_dl_status' not in st.session_state: st.session_state.pool_dl_status = {}
if 'pool_inline_target' not in st.session_state: st.session_state.pool_inline_target = None
if 'pool_inline_results' not in st.session_state: st.session_state.pool_inline_results = []
if 'page' not in st.session_state: st.session_state.page = 1
if 'active_preview' not in st.session_state: st.session_state.active_preview = None
if 'preview_url' not in st.session_state: st.session_state.preview_url = None
if 'ai_active_preview' not in st.session_state: st.session_state.ai_active_preview = None
if 'ai_preview_url' not in st.session_state: st.session_state.ai_preview_url = None
if 'active_format' not in st.session_state: st.session_state.active_format = _desktop_cfg.get("active_format", "MP3")
if 'download_queue' not in st.session_state: st.session_state.download_queue = []
if 'download_status' not in st.session_state: st.session_state.download_status = {}
if 'ready_downloads' not in st.session_state: st.session_state.ready_downloads = {}
if 'analyzed_cache' not in st.session_state: st.session_state.analyzed_cache = {}
if 'local_dir' not in st.session_state: st.session_state.local_dir = CLOUD_TEMP_DIR

global_loaded_keys = load_api_keys()
if 'gemini_api_key_input' not in st.session_state: st.session_state.gemini_api_key_input = global_loaded_keys.get("gemini", "")
if 'groq_api_key_input' not in st.session_state: st.session_state.groq_api_key_input = global_loaded_keys.get("groq", "")
if 'openrouter_api_key_input' not in st.session_state: st.session_state.openrouter_api_key_input = global_loaded_keys.get("openrouter", "")

if 'inline_search_target' not in st.session_state: st.session_state.inline_search_target = None
if 'inline_search_results' not in st.session_state: st.session_state.inline_search_results = []
if 'inline_preview_target' not in st.session_state: st.session_state.inline_preview_target = None
if 'inline_preview_url' not in st.session_state: st.session_state.inline_preview_url = None
if 'inline_dl_status' not in st.session_state: st.session_state.inline_dl_status = {}

if 'search_input_value' not in st.session_state:
    st.session_state.search_input_value = st.session_state.search_query
if 'soundeo_split' not in st.session_state:
    st.session_state.soundeo_split = False
if 'soundeo_url' not in st.session_state:
    st.session_state.soundeo_url = "https://soundeo.com/"
if 'pending_search_query' in st.session_state:
    _pq = st.session_state.pop('pending_search_query')
    st.session_state.search_input_value = _pq
    st.session_state.search_query = _pq
    st.session_state.auto_search = True


# ==========================================
# 🚀 1. Beatport-Style 브랜드 헤더 & 메인 네비게이션
# ==========================================
mode_pill = f"DESKTOP v{APP_VERSION} · {st.session_state.active_format}" if IS_DESKTOP else f"WEB v{APP_VERSION} · {st.session_state.active_format}"
_logo_mark_html = '<div class="bp-logo-mark">MS</div>'
if os.path.exists(_ICON_PNG_PATH):
    try:
        with open(_ICON_PNG_PATH, "rb") as _icf:
            _b64_icon = base64.b64encode(_icf.read()).decode("ascii")
        _logo_mark_html = (
            f'<img src="data:image/png;base64,{_b64_icon}" alt="Music Searcher" '
            f'style="width:42px; height:42px; border-radius:10px; box-shadow:0 4px 14px rgba(1,255,149,0.22); flex-shrink:0;" />'
        )
    except Exception:
        pass

st.markdown(
    f"""
    <div class="bp-brand-bar">
        <div class="bp-brand-left">
            {_logo_mark_html}
            <div>
                <div class="bp-brand-title">MUSIC SEARCHER</div>
                <div class="bp-brand-sub">PRO DJ DIGGING · LIBRARY · ACADEMY · VIRAL CLIPS · CAREER SUITE</div>
            </div>
        </div>
        <div class="bp-live-pill">● {mode_pill}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

nav_items = [
    ("Search", "🔍 SEARCH"),
    ("Tracklist", "🔗 TRACKS"),
    ("AI", "🎛️ AI STUDIO"),
    ("Library", "🗂️ LIBRARY"),
    ("Academy", "🎓 ACADEMY"),
    ("Clips", "🎬 CLIPS"),
    ("Career", "💼 CAREER"),
    ("Bookmarks", f"⭐ SAVED ({len(st.session_state.bookmarks)})"),
]
nav_cols = st.columns([1.15, 1.05, 1.3, 1.15, 1.25, 1.0, 1.15, 1.35])
for col, (v_key, v_lbl) in zip(nav_cols, nav_items):
    with col:
        if st.button(
            v_lbl,
            type="primary" if st.session_state.current_view == v_key else "secondary",
            use_container_width=True,
            key=f"nav_{v_key}",
        ):
            st.session_state.current_view = v_key
            st.rerun()

# ==========================================
# 🚀 2. 컴팩트 유틸리티 바 (포맷 · Soundeo 분할 · 50:50 창 · 모바일 QR · 저장폴더 · 테마 · 설정)
# ==========================================
u1, u2, u3, u_sd1, u_sd2, u_mob, u4, u5, u6 = st.columns([0.65, 0.72, 0.72, 1.55, 1.5, 1.35, 1.25, 0.92, 1.34])
with u1:
    if st.button("MP3", type="primary" if st.session_state.active_format == "MP3" else "secondary", use_container_width=True, key="fmt_mp3_global", help="320kbps MP3 · 호환성 최고 · 용량 가벼움"):
        st.session_state.active_format = "MP3"
        save_desktop_settings()
        st.rerun()
with u2:
    if st.button("FLAC", type="primary" if st.session_state.active_format == "FLAC" else "secondary", use_container_width=True, key="fmt_flac_global", help="무손실 압축 FLAC (XDJ-RX3 / CDJ-3000 지원)"):
        st.session_state.active_format = "FLAC"
        save_desktop_settings()
        st.rerun()
with u3:
    if st.button("AIFF", type="primary" if st.session_state.active_format == "AIFF" else "secondary", use_container_width=True, key="fmt_aiff_global", help="무압축 16-bit 44.1kHz AIFF + ID3 태그 (XDJ-RX3 · 모든 CDJ 클럽 표준)"):
        st.session_state.active_format = "AIFF"
        save_desktop_settings()
        st.rerun()
with u_sd1:
    is_sd_on = bool(st.session_state.get("soundeo_split"))
    if st.button(
        "🎧 Soundeo 분할 ON" if is_sd_on else "🎧 Soundeo 분할",
        type="primary" if is_sd_on else "secondary",
        use_container_width=True,
        key="btn_toggle_soundeo_split",
        help="앱 내부 왼쪽에 Soundeo.com을 띄우고 오른쪽에서 바로 검색·다운로드합니다.",
    ):
        st.session_state.soundeo_split = not is_sd_on
        if st.session_state.soundeo_split:
            st.session_state.current_view = "Search"
        st.rerun()
with u_sd2:
    if IS_DESKTOP:
        with st.popover("🪟 좌우 50:50 창", use_container_width=True):
            st.markdown("**🪟 좌우 50:50 크롬 브라우저 열기**")
            st.caption("왼쪽 50%에 실제 크롬 창(주소창·북마크바·로그인 유지), 오른쪽 50%에 Music Searcher를 자동 배치합니다.")
            if st.session_state.get("_dual_url_synced") != st.session_state.get("soundeo_url"):
                st.session_state.dual_pop_url_input = st.session_state.get("soundeo_url", "https://soundeo.com/")
                st.session_state._dual_url_synced = st.session_state.get("soundeo_url")
            dual_url_in = st.text_input(
                "열 사이트 주소 (URL 붙여넣기)",
                placeholder="https://soundeo.com/ 또는 크롬 북마크 주소 붙여넣기",
                key="dual_pop_url_input",
            )
            dp1, dp2 = st.columns(2)
            with dp1:
                if st.button("🚀 이 주소로 50:50 열기", type="primary", use_container_width=True, key="btn_dual_open_url"):
                    _norm = normalize_browser_url(dual_url_in) or "https://soundeo.com/"
                    st.session_state.soundeo_url = _norm
                    launch_side_by_side_soundeo(_norm)
                    st.session_state.soundeo_split = False
                    st.session_state.current_view = "Search"
                    st.toast(f"좌우 50:50 크롬 창 실행: {_norm}")
            with dp2:
                if st.button("📋 클립보드 URL 바로 열기", use_container_width=True, key="btn_dual_paste_open"):
                    _clip_u = normalize_browser_url(read_clipboard_raw())
                    if _clip_u:
                        st.session_state.soundeo_url = _clip_u
                        launch_side_by_side_soundeo(_clip_u)
                        st.session_state.soundeo_split = False
                        st.session_state.current_view = "Search"
                        st.toast(f"클립보드 주소로 50:50 실행: {_clip_u}")
                    else:
                        st.warning("클립보드에 올바른 웹 주소(URL)가 없습니다.")

            st.divider()
            bm_h1, bm_h2 = st.columns([7.5, 2.5])
            with bm_h1:
                st.markdown("**⭐ 내 크롬 북마크에서 바로 열기**")
            with bm_h2:
                if st.button("🔄", key="btn_refresh_chrome_bm", help="크롬 북마크 새로고침", use_container_width=True):
                    st.session_state.chrome_bookmarks_cache = load_chrome_bookmarks()
            if "chrome_bookmarks_cache" not in st.session_state:
                st.session_state.chrome_bookmarks_cache = load_chrome_bookmarks()
            _cbms = st.session_state.chrome_bookmarks_cache
            if _cbms:
                _bm_labels = []
                for _b in _cbms:
                    _host = urllib.parse.urlparse(_b["url"]).netloc.replace("www.", "")
                    _fld = f"[{_b['folder']}] " if _b.get("folder") else ""
                    _bm_labels.append(f"{_fld}{_b['name'][:42]} ({_host})")
                _sel_idx = st.selectbox(
                    "북마크 검색 / 선택",
                    range(len(_cbms)),
                    format_func=lambda idx: _bm_labels[idx],
                    key="sel_chrome_bm_dual",
                )
                _chosen_bm = _cbms[_sel_idx]
                st.caption(f"🔗 `{_chosen_bm['url'][:80]}`")
                bc1, bc2 = st.columns(2)
                with bc1:
                    if st.button("🪟 50:50 크롬 창으로", type="primary", use_container_width=True, key="btn_bm_open_5050"):
                        st.session_state.soundeo_url = _chosen_bm["url"]
                        launch_side_by_side_soundeo(_chosen_bm["url"])
                        st.session_state.soundeo_split = False
                        st.session_state.current_view = "Search"
                        st.toast(f"50:50 실행: {_chosen_bm['name']}")
                with bc2:
                    if st.button("🎧 앱 내 분할 화면에", use_container_width=True, key="btn_bm_open_inline"):
                        st.session_state.soundeo_url = _chosen_bm["url"]
                        st.session_state.soundeo_split = True
                        st.session_state.current_view = "Search"
                        st.rerun()
            else:
                st.caption("크롬/엣지 북마크를 찾지 못했습니다. 위 입력창에 주소를 직접 붙여넣어 열 수 있습니다.")
with u_mob:
    if IS_DESKTOP and ensure_embedded_mobile_server is not None:
        with st.popover("📱 모바일 앱", use_container_width=True):
            st.markdown("**📱 아이폰 · 안드로이드 DJ 모바일 앱 (PWA)**")
            st.caption("플레이리스트 생성(실시간 차트·69장르) + DJ 아카데미 전용 모바일 앱을 휴대폰 홈 화면에 설치해 사용하세요.")
            m_ok, m_ip, m_port = ensure_embedded_mobile_server(8502)
            if m_ok:
                mob_url = f"http://{m_ip}:{m_port}"
                qr_src = "https://api.qrserver.com/v1/create-qr-code/?size=200x200&margin=8&data=" + urllib.parse.quote(mob_url)
                st.markdown(
                    f"<div style='text-align:center; padding:8px; background:#ffffff; border-radius:10px; margin:6px 0;'>"
                    f"<img src='{qr_src}' width='180' height='180' style='display:block; margin:0 auto;' />"
                    f"</div>",
                    unsafe_allow_html=True,
                )
                st.code(mob_url, language=None)
                st.caption("🍎 **아이폰(Safari)**: 공유(□↑) → 홈 화면에 추가\n🤖 **안드로이드(Chrome)**: 메뉴(⋮) → 앱 설치\n✅ PC에 저장된 API Key가 자동 연동됩니다.")
                st.link_button("↗ PC 브라우저에서 모바일 화면 미리보기", f"http://127.0.0.1:{m_port}", use_container_width=True)
                st.caption("💡 PC 꺼져 있어도 24시간 쓰려면 `mobile_app/MOBILE_GUIDE.md` 안내대로 무료 클라우드(Render)에 올리실 수 있습니다.")
            else:
                st.warning("모바일 서버 포트(8502)를 열지 못했습니다.")
with u4:
    if IS_DESKTOP and st.session_state.get("desktop_direct_save", True):
        if st.button("📂 저장 폴더", key="btn_open_save_dir_top", help=st.session_state.desktop_save_dir, use_container_width=True):
            open_local_folder(st.session_state.desktop_save_dir)
with u5:
    theme_lbl = "☀️ Light" if st.session_state.app_theme == "Dark" else "🌙 Dark"
    if st.button(theme_lbl, type="secondary", use_container_width=True, key="toggle_theme"):
        st.session_state.app_theme = "Light" if st.session_state.app_theme == "Dark" else "Dark"
        save_desktop_settings()
        st.rerun()
with u6:
    with st.popover("🛠️ 설정 / API", use_container_width=True):
        st.markdown("**🔑 AI API Keys (전 기능 공통 적용)**")
        cur_keys = load_api_keys()
        pop_gemini = st.text_input("Gemini API Key", value=cur_keys.get("gemini", ""), type="password", key="pop_gemini_key")
        pop_groq = st.text_input("Groq API Key", value=cur_keys.get("groq", ""), type="password", key="pop_groq_key")
        pop_or = st.text_input("OpenRouter API Key (선택 · Claude/GPT/무료)", value=cur_keys.get("openrouter", ""), type="password", placeholder="sk-or-...", key="pop_or_key")
        if st.button("💾 API Key 저장", key="btn_save_keys_pop", use_container_width=True):
            save_api_keys(pop_gemini, pop_groq, pop_or)
            clear_model_cache()
            st.session_state.force_refresh_models = True
            st.session_state.gemini_api_key_input = pop_gemini.strip()
            st.session_state.groq_api_key_input = pop_groq.strip()
            st.session_state.openrouter_api_key_input = pop_or.strip()
            st.success("API Key가 저장되고 최신 모델 목록이 새로고침됩니다!")

        st.divider()
        st.markdown("**🖼️ 아트워크 · 다운로드 저장 설정**")
        new_embed_art = st.toggle(
            "🖼️ 앨범 아트워크 파일 내부 삽입 (MP3 · FLAC · AIFF)",
            value=st.session_state.get("embed_artwork", True),
            key="toggle_embed_artwork",
            help="iTunes/Deezer 공식 커버(최대 1000px)를 음원 태그 내부에 자동 삽입합니다. Rekordbox · CDJ · XDJ에 표시됩니다.",
        )
        new_save_art = st.toggle(
            "🖼️ 그림 파일(.jpg) 별도 함께 저장 (요청 시)",
            value=st.session_state.get("save_artwork_file", False),
            key="toggle_save_artwork_file",
            help="초기 기본값은 꺼짐(OFF)입니다. 켜두면 AIFF/MP3/FLAC 다운로드 시 같은 폴더에 동일 이름의 .jpg 커버 이미지를 함께 저장합니다.",
        )

        if IS_DESKTOP:
            new_direct = st.toggle(
                "지정 폴더에 바로 저장 (원클릭)",
                value=st.session_state.get("desktop_direct_save", True),
                key="toggle_desktop_direct_save",
            )
            new_auto_analyze = st.toggle(
                "추출 후 BPM · Key 고속 자동 분석",
                value=st.session_state.get("desktop_auto_analyze", True),
                key="toggle_desktop_auto_analyze",
                help="끄면 BPM/Key 분석을 건너뛰고 즉시 저장됩니다.",
            )
            if "pending_desktop_save_dir" in st.session_state:
                st.session_state.input_desktop_save_dir = st.session_state.pop("pending_desktop_save_dir")
            elif "input_desktop_save_dir" not in st.session_state:
                st.session_state.input_desktop_save_dir = st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR)

            new_dir = st.text_input(
                "저장 폴더 경로",
                key="input_desktop_save_dir",
            )
            if (
                new_direct != st.session_state.get("desktop_direct_save")
                or new_auto_analyze != st.session_state.get("desktop_auto_analyze")
                or new_embed_art != st.session_state.get("embed_artwork", True)
                or new_save_art != st.session_state.get("save_artwork_file", False)
                or new_dir.strip() != st.session_state.get("desktop_save_dir")
            ):
                st.session_state.desktop_direct_save = new_direct
                st.session_state.desktop_auto_analyze = new_auto_analyze
                st.session_state.embed_artwork = new_embed_art
                st.session_state.save_artwork_file = new_save_art
                if new_dir.strip():
                    st.session_state.desktop_save_dir = new_dir.strip()
                save_desktop_settings()

            b_pop1, b_pop2 = st.columns(2)
            with b_pop1:
                if st.button("📂 찾아보기", key="btn_browse_save_dir_pop", use_container_width=True):
                    chosen_save = pick_local_folder_dialog(st.session_state.desktop_save_dir, title="음원 저장 폴더 선택")
                    if chosen_save:
                        st.session_state.desktop_save_dir = chosen_save
                        st.session_state.pending_desktop_save_dir = chosen_save
                        save_desktop_settings()
                        st.rerun()
            with b_pop2:
                if st.button("↗ 폴더 열기", key="btn_open_save_dir_pop", use_container_width=True):
                    open_local_folder(st.session_state.desktop_save_dir)
        else:
            if (
                new_embed_art != st.session_state.get("embed_artwork", True)
                or new_save_art != st.session_state.get("save_artwork_file", False)
            ):
                st.session_state.embed_artwork = new_embed_art
                st.session_state.save_artwork_file = new_save_art

        st.divider()
        with st.expander("🛡️ 1~2단계: YouTube/SoundCloud 우회 · 쿠키 · 다중 소스", expanded=False):
            new_inc_off = st.toggle(
                "YouTube Music 공식 음원 (- Topic · VEVO) 포함",
                value=st.session_state.get("yt_include_official", True),
                key="toggle_yt_include_official",
                help="켜두면 YouTube Music 공식 스튜디오 음원(- Topic)과 VEVO 트랙이 검색 결과에 포함됩니다.",
            )
            cookie_keys = list(BROWSER_COOKIE_CHOICES.keys())
            cur_bk = st.session_state.get("yt_browser_cookies", "")
            cur_idx = cookie_keys.index(cur_bk) if cur_bk in cookie_keys else 0
            new_browser_c = st.selectbox(
                "브라우저 쿠키 연동 (연령제한 · 봇 차단 · SoundCloud Go+ 우회)",
                options=cookie_keys,
                index=cur_idx,
                format_func=lambda k: BROWSER_COOKIE_CHOICES.get(k, k),
                key="sel_yt_browser_cookies",
                help="로그인된 브라우저 쿠키를 사용해 YouTube 봇 차단/연령제한 및 SoundCloud Go+ 풀트랙을 다운로드합니다. 실패 시 자동으로 비로그인 모드로 폴백합니다.",
            )
            if "pending_yt_cookies_file" in st.session_state:
                st.session_state.input_yt_cookies_file = st.session_state.pop("pending_yt_cookies_file")
            elif "input_yt_cookies_file" not in st.session_state:
                st.session_state.input_yt_cookies_file = st.session_state.get("yt_cookies_file", "")
            new_cfile = st.text_input(
                "cookies.txt 파일 경로 (선택 · Windows Chrome 잠금 시 최우선 적용)",
                key="input_yt_cookies_file",
                placeholder="예: C:\\Users\\...\\cookies.txt (비워두면 위 브라우저 설정 사용)",
            )
            if IS_DESKTOP:
                if st.button("📄 cookies.txt 파일 선택", key="btn_pick_cookies_txt", use_container_width=True):
                    picked_c = pick_local_file_dialog(
                        title="Netscape cookies.txt 선택",
                        file_filter="Cookie Files (*.txt)|*.txt|All Files (*.*)|*.*",
                    )
                    if picked_c:
                        st.session_state.yt_cookies_file = picked_c
                        st.session_state.pending_yt_cookies_file = picked_c
                        save_desktop_settings()
                        st.rerun()

            if (
                new_inc_off != st.session_state.get("yt_include_official", True)
                or new_browser_c != st.session_state.get("yt_browser_cookies", "")
                or new_cfile.strip() != st.session_state.get("yt_cookies_file", "")
            ):
                st.session_state.yt_include_official = new_inc_off
                st.session_state.yt_browser_cookies = new_browser_c
                st.session_state.yt_cookies_file = new_cfile.strip()
                save_desktop_settings()

            js_detected = list(get_ytdlp_js_opts().get("js_runtimes", {}).keys())
            if js_detected:
                st.caption(f"✅ JS 챌린지 런타임 감지됨: `{', '.join(js_detected)}` (YouTube EJS 자동 적용)")
            else:
                st.caption("⚠️ Node.js 또는 Deno가 감지되지 않았습니다. 설치 시 YouTube 추출 성공률이 더 높아집니다.")

        with st.expander("💎 3단계: 무손실 소스 연동 (Soulseek · Deezer HiFi · Qobuz/Tidal)", expanded=False):
            src_sec = load_source_secrets()
            st.markdown("**1) Soulseek (`slskd` 로컬 연동 · 진짜 무손실 FLAC/AIFF/Extended Mix)**")
            new_slskd_on = st.toggle(
                "Soulseek (`slskd`) 검색 · 다운로드 활성화",
                value=st.session_state.get("slskd_enabled", False),
                key="toggle_slskd_enabled",
            )
            new_slskd_url = st.text_input(
                "slskd 서버 주소",
                value=st.session_state.get("slskd_url", "http://127.0.0.1:5030"),
                key="input_slskd_url",
                placeholder="http://127.0.0.1:5030",
            )
            new_slskd_key = st.text_input(
                "slskd API Key (권장) 또는 아래 아이디/비밀번호 입력",
                value=src_sec.get("slskd_api_key", ""),
                type="password",
                key="input_slskd_api_key",
            )
            sk_u, sk_p = st.columns(2)
            with sk_u:
                new_slskd_user = st.text_input("slskd 아이디 (선택)", value=src_sec.get("slskd_username", ""), key="input_slskd_user")
            with sk_p:
                new_slskd_pass = st.text_input("slskd 비밀번호 (선택)", value=src_sec.get("slskd_password", ""), type="password", key="input_slskd_pass")
            if "pending_slskd_dir" in st.session_state:
                st.session_state.input_slskd_dir = st.session_state.pop("pending_slskd_dir")
            elif "input_slskd_dir" not in st.session_state:
                st.session_state.input_slskd_dir = st.session_state.get("slskd_download_dir", "")
            new_slskd_dir = st.text_input(
                "slskd 다운로드 폴더 경로 (비워두면 slskd에서 자동 탐색)",
                key="input_slskd_dir",
                placeholder="예: C:\\slskd\\downloads",
            )
            sc_b1, sc_b2 = st.columns(2)
            with sc_b1:
                if IS_DESKTOP and st.button("📂 slskd 폴더 선택", key="btn_pick_slskd_dir", use_container_width=True):
                    picked_sd = pick_local_folder_dialog(st.session_state.get("slskd_download_dir", ""), title="slskd downloads 폴더 선택")
                    if picked_sd:
                        st.session_state.slskd_download_dir = picked_sd
                        st.session_state.pending_slskd_dir = picked_sd
                        save_desktop_settings()
                        st.rerun()
            with sc_b2:
                if st.button("🔌 slskd 연결 테스트", key="btn_test_slskd", use_container_width=True):
                    ok_s, msg_s, _ = SlskdClient(
                        new_slskd_url, api_key=new_slskd_key, username=new_slskd_user, password=new_slskd_pass
                    ).test_connection()
                    if ok_s:
                        st.success(msg_s)
                    else:
                        st.error(msg_s)

            st.divider()
            st.markdown("**2) Deezer HiFi / 320kbps 직접 다운로드 (`ARL` 쿠키)**")
            new_dz_on = st.toggle(
                "Deezer 직접 검색 · 무손실(FLAC)/320k 다운로드 활성화",
                value=st.session_state.get("deezer_enabled", False),
                key="toggle_deezer_enabled",
                help="본인 Deezer 계정의 ARL 쿠키를 입력하면 YouTube를 거치지 않고 16-bit/44.1kHz FLAC 또는 320kbps MP3를 직접 받아 AIFF/FLAC/MP3로 저장합니다.",
            )
            new_dz_arl = st.text_input(
                "Deezer ARL 쿠키 (브라우저 F12 → Application → Cookies → deezer.com → arl)",
                value=src_sec.get("deezer_arl", ""),
                type="password",
                key="input_deezer_arl",
            )
            if st.button("🟣 Deezer 연결 테스트", key="btn_test_deezer", use_container_width=True):
                ok_d, msg_d, _ = DeezerClient(new_dz_arl).test_connection()
                if ok_d:
                    st.success(msg_d)
                else:
                    st.error(msg_d)

            st.divider()
            st.markdown("**3) Qobuz · Tidal 무손실 URL 연동 (`streamrip` CLI)**")
            if is_streamrip_available():
                st.success("✅ `streamrip` (`rip`) 감지됨 — 검색창에 Qobuz / Tidal 트랙 링크를 붙여넣으면 무손실로 바로 AIFF/FLAC 추출됩니다.")
            else:
                st.caption("ℹ️ Qobuz/Tidal 링크를 직접 받으려면 터미널에서 `pip install streamrip` 후 `rip config open`으로 계정을 설정하세요.")

            if st.button("💾 3단계 무손실 연동 설정 저장", type="primary", key="btn_save_stage3", use_container_width=True):
                st.session_state.slskd_enabled = new_slskd_on
                st.session_state.slskd_url = new_slskd_url.strip() or "http://127.0.0.1:5030"
                st.session_state.slskd_download_dir = new_slskd_dir.strip()
                st.session_state.deezer_enabled = new_dz_on
                save_desktop_settings()
                save_source_secrets(
                    slskd_api_key=new_slskd_key,
                    slskd_username=new_slskd_user,
                    slskd_password=new_slskd_pass,
                    deezer_arl=new_dz_arl,
                )
                st.success("✅ 무손실 음원 연동 설정이 저장되었습니다!")

        if IS_DESKTOP:

            st.divider()
            st.markdown("**🚀 앱 자동 업데이트 (GitHub Releases)**")
            st.caption(f"현재 앱 버전: `v{APP_VERSION}`")
            new_auto_upd = st.toggle(
                "앱 실행 시 최신 버전 자동 확인 및 업데이트",
                value=st.session_state.get("desktop_auto_update", True),
                key="toggle_desktop_auto_update",
                help="켜두면 앱을 실행할 때마다 GitHub Releases의 최신 버전을 자동 확인해 원클릭으로 업데이트합니다.",
            )
            if new_auto_upd != st.session_state.get("desktop_auto_update", True):
                st.session_state.desktop_auto_update = new_auto_upd
                save_desktop_settings()

            if st.button("🔄 지금 최신 버전 확인", key="btn_check_app_update", use_container_width=True):
                with st.spinner("GitHub Releases 최신 버전 확인 중..."):
                    st.session_state.app_update_info = check_github_latest_release(APP_VERSION)

            upd_info = st.session_state.get("app_update_info")
            if upd_info:
                if upd_info.get("error"):
                    st.warning(f"업데이트 확인 실패: {upd_info['error']}")
                elif upd_info.get("has_update"):
                    st.info(f"🎉 새 버전 **{upd_info['tag_name']}** 출시됨! (현재 v{APP_VERSION})")
                    if upd_info.get("notes"):
                        st.caption(upd_info["notes"][:320])
                    if upd_info.get("download_url"):
                        if st.button(f"⬇️ {upd_info['tag_name']} 자동 업데이트 설치", type="primary", key="btn_apply_app_update", use_container_width=True):
                            upd_prog = st.progress(0.0, text="⬇️ 최신 설치 파일 다운로드 준비 중...")
                            ok_upd, msg_upd = download_and_apply_desktop_update(
                                upd_info["download_url"],
                                upd_info["asset_name"],
                                _APP_DIR,
                                progress_cb=lambda frac, txt: upd_prog.progress(frac, text=txt),
                            )
                            if ok_upd:
                                upd_prog.progress(1.0, text="✅ 설치 실행 중... 잠시 후 새 버전으로 자동 재실행됩니다!")
                                st.success("업데이트 설치가 시작되었습니다. 잠시 후 앱이 자동으로 재실행됩니다.")
                            else:
                                upd_prog.empty()
                                st.error(f"업데이트 실패: {msg_upd}")
                    if upd_info.get("release_url"):
                        st.link_button("↗ GitHub 릴리즈 페이지 열기", upd_info["release_url"], use_container_width=True)
                else:
                    st.success(f"✅ 최신 버전(`v{APP_VERSION}`)을 사용 중입니다!")

            st.divider()
            st.markdown("**🔄 YouTube/SoundCloud 엔진 (yt-dlp)**")
            st.caption(f"현재 설치 버전: `{get_installed_ytdlp_version()}`")
            if st.button("🔄 yt-dlp 최신 버전 업데이트", key="btn_update_ytdlp", use_container_width=True):
                with st.spinner("yt-dlp 최신 버전을 확인 및 설치 중..."):
                    ok, new_ver, log_out = update_ytdlp_package()
                if ok:
                    st.success(f"업데이트 완료! 현재 버전: {new_ver} (앱을 다시 열면 새 엔진이 적용됩니다)")
                else:
                    st.error("업데이트에 실패했습니다.")
                    st.code(log_out[-600:])

st.markdown(f"<hr style='margin: 8px 0 16px 0; border: none; border-top: 1px solid {C_BORDER};'>", unsafe_allow_html=True)


# ==========================================
# 🚀 3. 화면별 개별 콘텐츠 렌더링
# ==========================================

if st.session_state.current_view == "Library":
    render_library_view(palette)

elif st.session_state.current_view == "Academy":
    render_academy_view(palette)

elif st.session_state.current_view == "Clips":
    render_clips_view(palette)

elif st.session_state.current_view == "Career":
    render_career_view(palette)

elif st.session_state.current_view == "AI":
    st.markdown('''
    <div class="bp-hero">
        <div class="bp-hero-kicker">AI HARMONIC MIX & CURATION STUDIO</div>
        <h3 class="bp-hero-title">🎛️ Harmonic Mix Builder & AI Playlist Curation</h3>
        <p class="bp-hero-desc">내 음원 파일로 카멜롯 휠 하모닉 믹스셋을 자동 설계하고, 듀얼 AI(Groq/Gemini) 큐레이션으로 새 트랙을 디깅하세요.</p>
    </div>
    ''', unsafe_allow_html=True)
    
    st.markdown("<br>", unsafe_allow_html=True)
    
    if 'custom_playlist' not in st.session_state: st.session_state.custom_playlist = []
    if 'uploader_key' not in st.session_state: st.session_state.uploader_key = 0

    tab1, tab2 = st.tabs(["📂 내 음원 파일로 믹스셋 짜기", "✨ AI 맞춤형 플레이리스트"])

    with tab1:
        st.markdown(f"<br><p style='color:{C_ACCENT}; font-weight:700; margin-bottom:10px;'>🎯 플레이리스트 생성 옵션</p>", unsafe_allow_html=True)
        default_min, default_max = 120, 128
        if st.session_state.custom_playlist:
            bpms = [t['bpm'] for t in st.session_state.custom_playlist if t.get('bpm')]
            if bpms:
                default_min = max(60, int(min(bpms)) - 2)
                default_max = min(220, int(round(max(bpms))) + 2)
                if default_min >= default_max:
                    default_max = min(220, default_min + 5)
                
        col_time, col_bpm = st.columns([1, 1])
        with col_time: target_time_str = st.selectbox("⏳ 목표 플레이 타임", ["15분 (Short Mix)", "30분 (Standard Mix)", "1시간 (Long Mix)", "제한 없음 (전체 곡)"])
        with col_bpm: target_bpm_range = st.slider("🎚 목표 BPM 범위", min_value=60, max_value=220, value=(default_min, default_max), step=1)
            
        st.markdown("<br>", unsafe_allow_html=True)
        uploaded_files = st.file_uploader("🎵 분석할 음원 파일 추가 (여러 파일 동시 선택 및 드래그 앤 드롭 가능)", type=["mp3", "flac", "aiff", "aif", "wav"], accept_multiple_files=True, key=f"mix_uploader_{st.session_state.uploader_key}")
        
        if uploaded_files:
            current_names = [t['name'] for t in st.session_state.custom_playlist]
            for f in uploaded_files:
                if f.name not in current_names:
                    with st.spinner(f"오디오 정밀 스캔 중: {f.name}"):
                        ext_suffix = os.path.splitext(f.name)[1] or ".mp3"
                        os.makedirs(st.session_state.local_dir, exist_ok=True)
                        saved_tmp = os.path.join(st.session_state.local_dir, f"upload_{uuid.uuid4().hex[:8]}{ext_suffix}")
                        with open(saved_tmp, "wb") as tmp:
                            tmp.write(f.getvalue())
                        bpm, rb_key, camelot, cues, duration = analyze_track_pro(saved_tmp)
                        if bpm and camelot:
                            st.session_state.custom_playlist.append({
                                "name": f.name, "bpm": bpm, "key": rb_key, "camelot": camelot,
                                "comp_keys": get_compatible_keys(camelot), "cues": cues, "duration": duration,
                                "path": saved_tmp,
                            })
                        else:
                            try: os.remove(saved_tmp)
                            except Exception: pass
            st.session_state.uploader_key += 1
            st.rerun()

        if st.session_state.custom_playlist:
            st.markdown(f"<p style='color:{C_ACCENT}; font-weight:700; margin-bottom:10px;'>📋 업로드된 원본 트랙 리스트</p>", unsafe_allow_html=True)
            tracks_to_delete = []
            for idx, track in enumerate(st.session_state.custom_playlist):
                col_num, col_title, col_del = st.columns([0.6, 8.4, 1])
                with col_num: st.markdown(f"<div style='color:{C_ACCENT}; font-weight:800; padding-top:10px; font-size:17px;'>{idx+1}</div>", unsafe_allow_html=True)
                with col_title:
                    c_badge = f"{track['key']} ({track['camelot']})" if track['camelot'] else track['key']
                    st.markdown(f'''
                    <div style="background-color:{C_BG_CARD}; border:1px solid {C_BORDER}; border-radius:8px; padding:10px 14px; color:{C_TEXT_MAIN}; font-weight:600; font-size:16px; display:flex; justify-content:space-between; align-items:center;">
                        <span>{track['name']}</span>
                        <span style="color:{C_ACCENT}; font-size:16px; font-weight:700; background-color:{C_BG_HOVER}; padding:2px 8px; border-radius:4px; border:1px solid {C_BORDER};">{track['bpm']} BPM &nbsp;|&nbsp; {c_badge}</span>
                    </div>
                    ''', unsafe_allow_html=True)
                with col_del:
                    if st.button("삭제", key=f"del_track_{idx}", use_container_width=True): tracks_to_delete.append(idx)
                        
            if tracks_to_delete:
                for idx in sorted(tracks_to_delete, reverse=True): st.session_state.custom_playlist.pop(idx)
                st.rerun()

            st.markdown("<br>", unsafe_allow_html=True)
            valid_data = st.session_state.custom_playlist
            if valid_data:
                st.markdown(f"<p style='color:{C_ACCENT}; font-weight:700; margin-top:20px; margin-bottom:10px;'>🎛️ AI 추천 최종 믹싱 플레이리스트</p>", unsafe_allow_html=True)
                target_time_sec = None
                if "15분" in target_time_str: target_time_sec = 15 * 60
                elif "30분" in target_time_str: target_time_sec = 30 * 60
                elif "1시간" in target_time_str: target_time_sec = 60 * 60
                mix_seq = generate_mix_sequence(valid_data, bpm_range=target_bpm_range, target_time_sec=target_time_sec)
                
                if not mix_seq:
                    st.warning("선택하신 BPM 범위에 해당하는 곡이 없습니다. 범위를 넓혀보세요!")
                else:
                    seq_elements = []
                    for idx, t in enumerate(mix_seq):
                        cues = t.get('cues', {'intro': {'bb': '1마디 1박', 't': '00:00'}, 'build': {'bb': '17마디 1박', 't': '01:04'}, 'drop': {'bb': '33마디 1박', 't': '02:08'}, 'outro': {'bb': '81마디 1박', 't': '04:30'}})
                        if isinstance(cues.get('intro'), str):
                            cues = {'intro': {'bb': cues['intro'], 't': cues['intro']}, 'build': {'bb': '분석중', 't': '00:00'}, 'drop': {'bb': cues['drop'], 't': cues['drop']}, 'outro': {'bb': cues['outro'], 't': cues['outro']}}
                        c_str = f"{t['key']} ({t['camelot']})" if t['camelot'] else t['key']
                        card = (
                            f'<div style="background-color:{C_BG_CARD}; border: 1px solid {C_BORDER}; border-radius: 8px; padding: 12px 16px; margin-bottom: 4px;">'
                            f'<span style="color:{C_ACCENT}; font-weight:800; margin-right:10px;">#{idx+1}</span>'
                            f'<span style="color:{C_TEXT_MAIN}; font-weight:600; font-size:16px;">{t["name"]}</span><br>'
                            f'<span style="color:{C_TEXT_MUTED}; font-weight:700; font-size:16px; margin-left: 28px;">[{t["bpm"]} BPM | {c_str}]</span>'
                            f'<div style="margin-top: 10px; margin-left: 28px; padding: 10px; background-color: {C_BG_SEC}; border-radius: 6px; font-size: 17px; color: {C_TEXT_MUTED}; border-left: 2px solid {C_ACCENT}; line-height: 1.6;">'
                            f'📍 <b>추천 큐 포인트 (마디/박자)</b><br>'
                            f'<span style="color:{C_SUCCESS};">▶ Intro</span> {cues["intro"]["bb"]} ({cues["intro"]["t"]}) &nbsp;|&nbsp; '
                            f'<span style="color:{C_PURPLE};">📈 Build-up</span> {cues["build"]["bb"]} ({cues["build"]["t"]}) &nbsp;|&nbsp; '
                            f'<span style="color:{C_WARN};">🔥 Drop</span> {cues["drop"]["bb"]} ({cues["drop"]["t"]}) &nbsp;|&nbsp; '
                            f'<span style="color:{C_DANGER};">⏬ Outro</span> {cues["outro"]["bb"]} ({cues["outro"]["t"]})'
                            f'</div>'
                            f'</div>'
                        )
                        seq_elements.append(card)
                        
                        if idx < len(mix_seq) - 1:
                            next_t = mix_seq[idx+1]
                            next_cues = next_t.get('cues', {'intro': {'bb': '1마디 1박', 't': '00:00'}, 'build': {'bb': '17마디 1박', 't': '01:04'}, 'drop': {'bb': '33마디 1박', 't': '02:08'}, 'outro': {'bb': '81마디 1박', 't': '04:30'}})
                            if isinstance(next_cues.get('intro'), str):
                                next_cues = {'intro': {'bb': next_cues['intro'], 't': next_cues['intro']}, 'build': {'bb': '분석중', 't': '00:00'}, 'drop': {'bb': next_cues['drop'], 't': next_cues['drop']}, 'outro': {'bb': next_cues['outro'], 't': next_cues['outro']}}
                            key_match = next_t['camelot'] in t['comp_keys']
                            bpm_diff = next_t['bpm'] - t['bpm']
                            bpm_str = f"+{bpm_diff}" if bpm_diff >= 0 else f"{bpm_diff}"
                            if key_match: match_text = f"<span style='color:{C_SUCCESS}; font-weight:700;'>✨ Perfect Match (Key 호환)</span> &nbsp;|&nbsp; <span style='color:{C_TEXT_SUB};'>BPM {bpm_str}</span>"
                            else: match_text = f"<span style='color:{C_DANGER}; font-weight:700;'>⚠️ Key 불일치 (루프/효과음 믹싱 권장)</span> &nbsp;|&nbsp; <span style='color:{C_TEXT_SUB};'>BPM {bpm_str}</span>"
                                
                            divider = (
                                f'<div style="text-align:center; background-color:{C_BG_SEC}; border-radius:6px; padding:12px 0; margin: 6px 0; font-size:17px;">'
                                f'⬇️ {match_text}<br>'
                                f'<div style="margin-top:12px; color:{C_TEXT_MAIN}; text-align:left; display:inline-block; line-height: 1.6;">'
                                f'<div style="background-color:{C_BG_CARD}; padding:8px 14px; border-radius:6px; border:1px solid {C_BORDER}; margin-bottom: 6px;">'
                                f'🎧 <b>Option 1 (Standard Blend):</b> 윗 곡 <span style="color:{C_DANGER};">[Outro / {cues["outro"]["bb"]}]</span> ➡️ 아래 곡 <span style="color:{C_SUCCESS};">[Intro / {next_cues["intro"]["bb"]}]</span> 매칭'
                                f'</div>'
                                f'<div style="background-color:{C_BG_CARD}; padding:8px 14px; border-radius:6px; border:1px solid {C_BORDER};">'
                                f'🎧 <b>Option 2 (Drop/Slam Mix):</b> 윗 곡 <span style="color:{C_PURPLE};">[Build-up / {cues["build"]["bb"]}]</span> ➡️ 아래 곡 <span style="color:{C_WARN};">[Drop / {next_cues["drop"]["bb"]}]</span> 즉시 전환'
                                f'</div>'
                                f'</div>'
                                f'</div>'
                            )
                            seq_elements.append(divider)
                    st.markdown("".join(seq_elements), unsafe_allow_html=True)
                    if len(mix_seq) >= 2:
                        st.markdown("<br>", unsafe_allow_html=True)
                        _local_mix_entries = [{"name": t["name"], "path": t.get("path"), "bpm": t.get("bpm")} for t in mix_seq]
                        _render_mixset_builder_panel("My_Local_Harmonic_Mixset", _local_mix_entries, "tab1_local", is_local_files=True)

    with tab2:
        st.markdown(f"<br><p style='color:{C_ACCENT}; font-weight:700; margin-bottom:10px;'>✨ 자연어 & 레퍼런스 기반 플레이리스트 큐레이션</p>", unsafe_allow_html=True)
        st.markdown(f"<p style='color:{C_TEXT_MUTED}; font-size:15px; margin-bottom:20px;'>듀얼 엔진(Groq/Gemini) 자동 우회 시스템과 모델별 추론/사고 엔진 선택이 지원됩니다. (입력하신 API 키는 현재 브라우저 세션에만 안전하게 보관됩니다.)</p>", unsafe_allow_html=True)
        
        saved_keys = load_api_keys()
        
        col_groq, col_gemini, col_or, col_save = st.columns([3.0, 3.0, 3.0, 1.4])
        with col_groq:
            api_key_groq = st.text_input("⚡ Groq API Key (초고속)", type="password", placeholder="gsk_...", key="groq_api_key_input")
            if saved_keys.get("groq"): st.markdown(f"<span style='color:{C_SUCCESS}; font-size:12px; font-weight:600;'>✓ 적용됨 ({saved_keys['groq'][:6]}...)</span>", unsafe_allow_html=True)
        with col_gemini:
            api_key_gemini = st.text_input("🧠 Gemini API Key (정밀/한글)", type="password", placeholder="AI Studio 키", key="gemini_api_key_input")
            if saved_keys.get("gemini"): st.markdown(f"<span style='color:{C_SUCCESS}; font-size:12px; font-weight:600;'>✓ 적용됨 ({saved_keys['gemini'][:6]}...)</span>", unsafe_allow_html=True)
        with col_or:
            api_key_or = st.text_input("🌐 OpenRouter Key (Claude/GPT/무료)", type="password", placeholder="sk-or-... (선택)", key="openrouter_api_key_input")
            if saved_keys.get("openrouter"): st.markdown(f"<span style='color:{C_SUCCESS}; font-size:12px; font-weight:600;'>✓ 적용됨 ({saved_keys['openrouter'][:8]}...)</span>", unsafe_allow_html=True)
        with col_save:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            st.button("💾 Keys 적용", use_container_width=True, key="btn_save_keys", on_click=save_key_callback)

        if st.session_state.get("key_save_status") == "success":
            st.success("✅ 현재 브라우저 세션에 키가 안전하게 적용되었습니다!")
            st.session_state.key_save_status = None
        elif st.session_state.get("key_save_status") == "empty":
            st.warning("키를 입력하세요")
            st.session_state.key_save_status = None
            
        st.markdown(f"<hr style='margin: 15px 0; border: none; border-top: 1px solid {C_BORDER};'>", unsafe_allow_html=True)
        
        col_engine_sel, col_model_sel = st.columns([4.6, 5.4])
        with col_engine_sel:
            engine_choice = st.radio(
                "🚀 메인 AI 엔진 선택 (오류·한도 초과 시 3중 자동 우회)",
                ["Groq (초고속 ⚡)", "Gemini (정밀/한글 🧠)", "OpenRouter (Claude·GPT·무료 🌐)"],
                horizontal=True,
            )
        
        _live_groq_key = api_key_groq.strip() or saved_keys.get("groq", "")
        _live_gemini_key = api_key_gemini.strip() or saved_keys.get("gemini", "")
        _live_or_key = api_key_or.strip() or saved_keys.get("openrouter", "")
        _force_ref = bool(st.session_state.pop("force_refresh_models", False))

        with col_model_sel:
            ms_c1, ms_c2 = st.columns([8.2, 1.8])
            with ms_c2:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button("🔄 갱신", key="btn_refresh_ai_models", use_container_width=True, help="연결된 API에서 최신 사고/모델 목록을 즉시 다시 불러옵니다."):
                    clear_model_cache()
                    _force_ref = True

            groq_models, groq_live, groq_cnt, groq_sync = fetch_live_groq_models(_live_groq_key, force_refresh=_force_ref)
            gemini_models, gemini_live, gemini_cnt, gemini_sync = fetch_live_gemini_models(_live_gemini_key, force_refresh=_force_ref)
            or_models, or_live, or_cnt, or_sync = fetch_live_openrouter_models(_live_or_key, force_refresh=_force_ref)

            with ms_c1:
                if "Groq" in engine_choice:
                    selected_model_name = st.selectbox("🤖 Groq 사고/모델 버전 선택 (API 자동 연동)", list(groq_models.keys()), index=0, key="sel_groq_live_model")
                    selected_groq_model = groq_models[selected_model_name]
                    selected_gemini_model = next(iter(gemini_models.values()))
                    selected_or_model = next(iter(or_models.values()))
                    if groq_live:
                        st.markdown(f"<span style='color:{C_SUCCESS}; font-size:12px; font-weight:600;'>✅ Groq API 실시간 연동 · 최신 모델 {groq_cnt}개 자동 반영 ({groq_sync})</span>", unsafe_allow_html=True)
                    else:
                        st.caption("ℹ️ Groq API Key를 적용하면 최신 사고/모델 목록이 자동 반영됩니다.")
                elif "Gemini" in engine_choice:
                    selected_model_name = st.selectbox("🤖 Gemini 사고/모델 버전 선택 (API 자동 연동)", list(gemini_models.keys()), index=0, key="sel_gemini_live_model")
                    selected_gemini_model = gemini_models[selected_model_name]
                    selected_groq_model = next(iter(groq_models.values()))
                    selected_or_model = next(iter(or_models.values()))
                    if gemini_live:
                        st.markdown(f"<span style='color:{C_SUCCESS}; font-size:12px; font-weight:600;'>✅ Gemini API 실시간 연동 · 최신 모델 {gemini_cnt}개 자동 반영 ({gemini_sync})</span>", unsafe_allow_html=True)
                    else:
                        st.caption("ℹ️ Gemini API Key를 적용하면 최신 사고/모델 목록이 자동 반영됩니다.")
                else:
                    selected_model_name = st.selectbox("🤖 OpenRouter 모델 선택 (무료 :free + 최신 플래그십)", list(or_models.keys()), index=0, key="sel_or_live_model")
                    selected_or_model = or_models[selected_model_name]
                    selected_groq_model = next(iter(groq_models.values()))
                    selected_gemini_model = next(iter(gemini_models.values()))
                    if or_live:
                        st.markdown(f"<span style='color:{C_SUCCESS}; font-size:12px; font-weight:600;'>✅ OpenRouter 실시간 연동 · 무료+최신 모델 {or_cnt}개 자동 반영 ({or_sync})</span>", unsafe_allow_html=True)
                    else:
                        st.caption("ℹ️ OpenRouter API Key (`sk-or-...`)를 입력하면 무료/Claude/GPT 최신 목록이 자동 반영됩니다.")

        ref_yt_link = st.text_input("🔗 YouTube 레퍼런스 영상 링크 (선택 사항)", placeholder="예: https://www.youtube.com/watch?v=...", key="gemini_ref_yt_input")
        curation_genres = ALL_DJ_GENRES
        
        col_genre_select, col_time_opt, col_count = st.columns([5.2, 2.6, 2.2])
        with col_genre_select:
            selected_genres = st.multiselect("선호 장르 선택 (선택 사항, 복수 선택 가능)", curation_genres, default=[], help="비워둘 경우 AI가 레퍼런스 및 요청 내용만으로 장르를 결정합니다.")
        with col_time_opt:
            target_time_opt = st.selectbox(
                "⏱️ 목표 플레이 타임",
                ["곡 수로 지정", "15분 (~5곡)", "30분 (~10곡)", "45분 (~15곡)", "1시간 (~20곡)", "1시간 30분 (~30곡)", "2시간 (~40곡)"],
                index=0,
                key="ai_target_playtime_sel",
                help="시간을 고르면 DJ 믹싱 평균(곡당 약 3분) 기준으로 곡 수를 자동 설정합니다.",
            )
        with col_count:
            track_count = st.selectbox("추천 곡 수", [5, 10, 15, 20, 25, 30, 40], index=1, disabled=(target_time_opt != "곡 수로 지정"))

        must_include_raw = st.text_area(
            "🎯 필수 포함 희망곡 (한 줄에 1곡 — 100% 무조건 포함)",
            placeholder="예:\nFisher - Losing It\nPeggy Gou - (It Goes Like) Nanana\nHUGEL - Morenita",
            height=135,
            key="ai_must_include_tracks",
            help="여기에 적은 곡들은 AI가 빠뜨리지 않도록 프롬프트 최우선 반영 + 생성 후 코드 검증으로 100% 포함을 보장합니다.",
        )

        user_prompt = st.text_area("어떤 분위기나 상황의 음악이 필요한가요?", placeholder="예: 70~80년대 정통 디스코 사운드, 브라스와 현악기 세션이 살아있는 신나는 곡 (bpm 100~115)", height=85, key="gemini_user_prompt_input")

        with st.container(border=True):
            st.markdown(f"<div style='color:{C_ACCENT}; font-weight:800; font-size:14px; margin-bottom:6px;'>🔥 실시간 DJ 차트 인기곡 반영 (원클릭 ON/OFF)</div>", unsafe_allow_html=True)
            ch_c1, ch_c2, ch_c3 = st.columns([5.8, 2.5, 1.7])
            with ch_c1:
                selected_chart_sources = st.pills(
                    "반영할 실시간 DJ 차트/풀 소스 (6개 모두 원클릭 선택)",
                    AVAILABLE_CHART_SOURCES,
                    selection_mode="multi",
                    default=["Beatport", "DJcity", "Soundeo"],
                    key="ai_live_chart_pills",
                ) or []
            with ch_c2:
                chart_mix_ratio = st.slider(
                    "차트 인기곡 반영 비율 (%)",
                    min_value=0,
                    max_value=100,
                    value=50,
                    step=10,
                    key="ai_live_chart_ratio",
                    help="0%는 미반영, 50%는 절반가량을 실시간 인기 차트에서 선곡, 100%는 최신 차트 인기곡 중심으로 구성합니다.",
                )
            with ch_c3:
                st.markdown("<div style='height:26px;'></div>", unsafe_allow_html=True)
                if st.button("🔄 차트 미리보기", key="btn_preview_live_charts", use_container_width=True):
                    if selected_chart_sources:
                        with st.spinner("🔥 Beatport · DJcity · Soundeo 실시간 차트 수집 중..."):
                            _pv_tracks, _pv_counts = gather_live_dj_charts(selected_chart_sources, selected_genres)
                        st.session_state.last_live_charts = {"tracks": _pv_tracks, "counts": _pv_counts}
                    else:
                        st.warning("차트 소스를 1개 이상 선택하세요.")

            if st.session_state.get("last_live_charts"):
                _lc_counts = st.session_state.last_live_charts.get("counts", {})
                _lc_tracks = st.session_state.last_live_charts.get("tracks", [])
                _summary_parts = [f"{k} {v}곡" for k, v in _lc_counts.items() if v > 0]
                if _summary_parts:
                    st.caption(f"✅ 최근 수집된 실시간 차트 ({len(_lc_tracks)}곡): " + " · ".join(_summary_parts))
                    with st.expander("📋 수집된 실시간 인기 차트 트랙 보기", expanded=False):
                        _grouped = {}
                        for _ct in _lc_tracks:
                            _grouped.setdefault(_ct["source"], []).append(_ct["track"])
                        for _src, _items in _grouped.items():
                            st.markdown(f"**[{_src}]** ({len(_items)}곡)")
                            st.caption(" / ".join(_items[:15]))

        if st.button("🎵 AI 플레이리스트 생성", use_container_width=True, key="btn_gen_ai_playlist"):
            active_groq = api_key_groq.strip() or saved_keys.get("groq")
            active_gemini = api_key_gemini.strip() or saved_keys.get("gemini")
            active_or = api_key_or.strip() or saved_keys.get("openrouter")
            
            if not active_groq and not active_gemini and not active_or:
                st.warning("Groq, Gemini, OpenRouter API Key 중 하나는 반드시 입력해주세요.")
            elif not user_prompt and not must_include_raw.strip() and not selected_genres and not ref_yt_link and not (selected_chart_sources and chart_mix_ratio > 0):
                st.warning("필수 희망곡, 레퍼런스 링크, 선호 장르, 분위기/상황 설명 또는 실시간 DJ 차트 소스 중 적어도 하나를 입력해주세요.")
            else:
                # 입력된 키를 현재 세션에 자동 반영
                save_api_keys(active_gemini or "", active_groq or "", active_or or "")

                # Parse mandatory tracks & target playtime
                _time_map = {"15분 (~5곡)": 15, "30분 (~10곡)": 30, "45분 (~15곡)": 45, "1시간 (~20곡)": 60, "1시간 30분 (~30곡)": 90, "2시간 (~40곡)": 120}
                _sel_mins = _time_map.get(target_time_opt, 0)
                must_tracks = parse_must_include_tracks(must_include_raw)
                effective_count, effective_mins = resolve_target_track_count(track_count, _sel_mins, user_prompt)
                if len(must_tracks) > effective_count:
                    effective_count = len(must_tracks)
                track_count = effective_count
                if effective_mins > 0:
                    st.info(f"⏱️ 목표 플레이 타임 **{effective_mins}분** 기준으로 약 **{track_count}곡** 구성을 자동 설정했습니다.")
                if must_tracks:
                    st.info(f"🎯 필수 포함 희망곡 **{len(must_tracks)}곡** 100% 반영 모드 활성화")
                ref_info_context = ""
                if ref_yt_link:
                    with st.spinner("🔗 YouTube 레퍼런스 영상 분석 중..."):
                        try:
                            ydl_ref_opts = {'quiet': True, 'skip_download': True, 'retries': 4, 'socket_timeout': 20, 'source_address': '0.0.0.0'}
                            r_info, _ = extract_ytdlp_resilient(ref_yt_link, ydl_ref_opts, download=False, runtime_cfg=_get_source_runtime_cfg())
                            r_title, r_artist = r_info.get('title', ''), r_info.get('artist') or r_info.get('uploader', '')
                            r_tags = ", ".join(r_info.get('tags', [])[:6]) if r_info.get('tags') else ""
                            ref_info_context = f"\n- 기준 레퍼런스 곡: '{r_title}' (아티스트: {r_artist})\n- 태그: {r_tags}\n(이 곡의 장르, 질감, BPM 분위기와 결이 유사한 곡 선곡할 것)"
                        except Exception as re_err: st.warning(f"레퍼런스 링크 분석 실패: {re_err}")

                live_chart_context = ""
                if selected_chart_sources and chart_mix_ratio > 0:
                    with st.spinner("🔥 Beatport · DJcity · Soundeo 실시간 인기 차트 수집 중..."):
                        live_chart_tracks, chart_counts = gather_live_dj_charts(selected_chart_sources, selected_genres)
                    st.session_state.last_live_charts = {"tracks": live_chart_tracks, "counts": chart_counts}
                    if live_chart_tracks:
                        # Round-robin interleave across selected sources so every pool is represented evenly
                        by_src = {}
                        for _item in live_chart_tracks:
                            by_src.setdefault(_item["source"], []).append(_item)
                        interleaved = []
                        max_len = max(len(v) for v in by_src.values())
                        for _idx_rr in range(max_len):
                            for _s_name in selected_chart_sources:
                                _arr = by_src.get(_s_name, [])
                                if _idx_rr < len(_arr):
                                    interleaved.append(_arr[_idx_rr])
                                if len(interleaved) >= 75:
                                    break
                            if len(interleaved) >= 75:
                                break

                        remaining_slots = max(0, track_count - len(must_tracks))
                        target_chart_cnt = max(0, min(remaining_slots, round(remaining_slots * chart_mix_ratio / 100)))
                        pool_lines = "\n".join(f"  - [{it['source']}] {it['track']}" for it in interleaved)
                        src_badges = " · ".join(f"{k} {v}곡" for k, v in chart_counts.items() if v > 0)
                        st.info(f"🔥 실시간 DJ 차트 반영 완료: {src_badges} (목표 반영 비율 {chart_mix_ratio}% · 약 {target_chart_cnt}곡)")
                        live_chart_context = (
                            f"\n[실시간 DJ 차트 인기 트랙 풀 ({', '.join(selected_chart_sources)})]\n"
                            f"- 아래 트랙들은 지금 막 Beatport / DJcity / Soundeo 등에서 실시간으로 수집한 최신 인기곡입니다.\n"
                            f"- 필수 포함 희망곡을 모두 넣은 뒤 남은 {remaining_slots}곡 중 약 {target_chart_cnt}곡은 아래 실시간 차트 목록에서 요청된 장르·분위기·BPM에 가장 잘 어울리는 실제 인기 트랙을 우선 선택하여 반영하세요.\n"
                            f"- 실시간 차트 목록에서 선택한 곡은 reason 맨 앞에 `[Beatport 인기]`, `[DJcity 인기]`, `[Soundeo 인기]`, `[Traxsource 인기]`처럼 출처 태그를 꼭 표시하세요.\n"
                            f"- 나머지 곡은 위 인기 트랙들과 DJ 믹싱 흐름이 자연스럽게 이어지는 검증된 트랙으로 채우세요.\n"
                            f"{pool_lines}"
                        )

                genre_instruction = f"- 지정 장르: {', '.join(selected_genres)}" if selected_genres else "- 장르: 요청 상황에 최적화된 장르"
                if any("banger" in g.lower() for g in selected_genres):
                    genre_instruction += "\n- [Banger 스타일 지침]: 드롭 임팩트가 강렬하고 클럽·페스티벌 피크타임에 관객이 즉각 반응하는 고에너지 플로어 필러(Club Banger / Peak-Time Anthem) 위주로 선곡하세요."
                if effective_mins > 0:
                    genre_instruction += f"\n- 목표 플레이 타임: 약 {effective_mins}분 분량 (정확히 {track_count}곡 구성)"
                must_instruction = ""
                if must_tracks:
                    _mlines = "\n".join(f"  * {m['raw']}" for m in must_tracks)
                    must_instruction = (
                        f"\n[최우선 절대 조건 — 필수 포함 희망곡 ({len(must_tracks)}곡, 단 1곡도 누락 금지!)]\n"
                        f"- 아래 곡들은 사용자가 반드시 포함해달라고 지정한 곡입니다. 전체 {track_count}곡 안에 **전부 빠짐없이** 포함하고, 전체 DJ 셋 흐름에 자연스럽게 배치하세요.\n"
                        f"- 필수 포함 희망곡의 reason 맨 앞에는 `[필수 희망곡]` 태그를 붙이세요.\n"
                        f"{_mlines}"
                    )
                user_req_text = f"- 세부 분위기/조건: {user_prompt}" if user_prompt else ""
                
                prompt_text = f"""당신은 전 세계 클럽과 페스티벌 트렌드를 꿰뚫고 있는 한국인 프로 DJ이자 음악 큐레이터입니다.
                다음 조건, 필수 포함 희망곡, 레퍼런스, 그리고 실시간 DJ 차트 트렌드를 바탕으로 정확히 {track_count}곡의 플레이리스트를 구성하세요.
                {must_instruction}
                [선곡 기준 및 조건]
                {genre_instruction}
                {ref_info_context}
                {user_req_text}
                {live_chart_context}
                [언어 규칙 — 반드시 준수]
                - `title`과 `artist`는 정확한 음원 검색을 위해 원어(영어/원곡 표기 그대로)로 작성하세요.
                - `description`과 모든 트랙의 `reason`은 반드시 **자연스러운 한국어**로만 작성하세요. (영어 문장 절대 금지!)
                - 예시 reason: "[Beatport 인기] 묵직한 베이스라인과 그루비한 딥하우스 리듬으로 셋 초반 분위기를 매끄럽게 끌어올리는 트랙입니다."
                [출력 형식 제약]
                반드시 아래 JSON 규격으로만 응답해야 합니다. 마크다운이나 기타 텍스트는 일절 제외하세요.
                {{ "playlistTitle": "테마를 관통하는 감성적인 플레이리스트 제목 (한국어 또는 영문+한국어)", "description": "선곡 테마 설명 (반드시 한국어 2~3문장)", "tracks": [ {{ "title": "원어 곡 제목", "artist": "원어 아티스트명", "reason": "해당 곡 선곡 이유 (반드시 한국어 1문장, 출처/[필수 희망곡] 태그 포함)" }} ] }}"""
                
                primary_engine = "Groq" if "Groq" in engine_choice else ("Gemini" if "Gemini" in engine_choice else "OpenRouter")
                engine_queue = [primary_engine] + [e for e in ("Groq", "Gemini", "OpenRouter") if e != primary_engine]
                
                success, last_error, executed_model = False, None, None
                parsed_playlist = None

                for target_engine in engine_queue:
                    if target_engine == "Groq" and not active_groq: continue
                    if target_engine == "Gemini" and not active_gemini: continue
                    if target_engine == "OpenRouter" and not active_or: continue
                    
                    target_model_name = (
                        selected_groq_model if target_engine == "Groq"
                        else (selected_gemini_model if target_engine == "Gemini" else selected_or_model)
                    )
                    with st.spinner(f"[{target_engine} | {target_model_name}] 모델이 {track_count}곡을 선곡 중입니다..."):
                        try:
                            raw_output = ""
                            if target_engine == "Groq":
                                from groq import Groq
                                client = Groq(api_key=active_groq)
                                completion = client.chat.completions.create(
                                    model=selected_groq_model,
                                    messages=[
                                        {
                                            "role": "system",
                                            "content": "당신은 한국인 프로 DJ 큐레이터입니다. JSON의 title과 artist는 원어 그대로 유지하고, description과 모든 트랙의 reason은 반드시 자연스러운 한국어로만 작성하세요. 영어 설명 문장은 절대 쓰지 마세요.",
                                        },
                                        {"role": "user", "content": prompt_text},
                                    ],
                                    temperature=0.7,
                                    response_format={"type": "json_object"}
                                )
                                raw_output = completion.choices[0].message.content
                            elif target_engine == "OpenRouter":
                                or_resp = requests.post(
                                    "https://openrouter.ai/api/v1/chat/completions",
                                    headers={
                                        "Authorization": f"Bearer {active_or}",
                                        "Content-Type": "application/json",
                                        "HTTP-Referer": "https://music-searcher.local",
                                        "X-Title": "Music Searcher Pro DJ",
                                    },
                                    json={
                                        "model": selected_or_model,
                                        "messages": [
                                            {
                                                "role": "system",
                                                "content": "당신은 한국인 프로 DJ 큐레이터입니다. 반드시 순수 JSON으로만 응답하고, title과 artist는 원어 그대로 유지하며 description과 모든 트랙의 reason은 반드시 자연스러운 한국어로만 작성하세요.",
                                            },
                                            {"role": "user", "content": prompt_text},
                                        ],
                                        "temperature": 0.7,
                                    },
                                    timeout=60,
                                )
                                if or_resp.status_code != 200:
                                    raise RuntimeError(f"OpenRouter HTTP {or_resp.status_code}: {or_resp.text[:220]}")
                                raw_output = or_resp.json()["choices"][0]["message"]["content"]
                            else:
                                try:
                                    from google import genai
                                    from google.genai import types
                                    client = genai.Client(api_key=active_gemini)
                                    response = client.models.generate_content(model=selected_gemini_model, contents=prompt_text, config=types.GenerateContentConfig(response_mime_type="application/json"))
                                    raw_output = response.text
                                except ImportError:
                                    import google.generativeai as legacy_genai
                                    legacy_genai.configure(api_key=active_gemini)
                                    legacy_model = legacy_genai.GenerativeModel(model_name=selected_gemini_model, generation_config={"response_mime_type": "application/json"})
                                    raw_output = legacy_model.generate_content(prompt_text).text
                            
                            clean_text = raw_output.strip()
                            if clean_text.startswith("```json"): clean_text = clean_text[7:]
                            if clean_text.startswith("```"): clean_text = clean_text[3:]
                            if clean_text.endswith("```"): clean_text = clean_text[:-3]
                            
                            parsed_playlist = json.loads(clean_text.strip())
                            if must_tracks and isinstance(parsed_playlist, dict):
                                parsed_playlist["tracks"] = enforce_must_include_tracks(
                                    parsed_playlist.get("tracks", []), must_tracks, track_count
                                )
                            success, executed_model = True, f"{target_engine} ({target_model_name})"
                            break
                            
                        except Exception as ex:
                            last_error = ex
                            st.warning(f"⚠️ [{target_engine}] 호출 실패 (원인: {ex}) - 우회 경로를 탐색합니다...")
                            time.sleep(0.5)
                            
                if not success:
                    st.error(f"모든 AI 엔진 호출에 실패했습니다: {last_error}")
                else:
                    with st.spinner("iTunes API에서 고화질 앨범 아트와 메타데이터를 연동 중입니다..."):
                        for trk in parsed_playlist.get("tracks", []):
                            try:
                                q_str = urllib.parse.quote(f"{trk['artist']} {trk['title']}")
                                itunes_res = requests.get(f"https://itunes.apple.com/search?term={q_str}&entity=song&limit=1", timeout=3).json()
                                if itunes_res.get('resultCount', 0) > 0:
                                    high_res_img = itunes_res['results'][0].get('artworkUrl100', '').replace('100x100bb', '300x300bb')
                                    trk['cover'] = high_res_img
                                else: trk['cover'] = ""
                            except: trk['cover'] = ""

                    analyzed_ai_tracks = []
                    tracks_list = parsed_playlist.get("tracks", [])
                    if tracks_list:
                        with st.spinner("🎧 선곡된 트랙들을 고속 병렬 분석 중입니다 (Deezer 프리뷰 + KeyNet AI)..."):
                            my_prog = st.progress(0.0, text="고속 병렬 BPM · Key 분석 중...")
                            track_names = [f"{trk.get('artist', '')} - {trk.get('title', '')}" for trk in tracks_list]
                            
                            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
                                futures = [executor.submit(fetch_and_analyze_single_track, name, st.session_state.local_dir) for name in track_names]
                                completed_count = 0
                                for f in concurrent.futures.as_completed(futures):
                                    res = f.result()
                                    if res: analyzed_ai_tracks.append(res)
                                    completed_count += 1
                                    my_prog.progress(completed_count / len(track_names), text=f"오디오 분석 중... ({completed_count}/{len(track_names)}) 완료")
                            
                            my_prog.empty()

                    mix_seq_result = None
                    if analyzed_ai_tracks:
                        mix_seq_result = generate_mix_sequence(analyzed_ai_tracks)
                        missed_count = len(tracks_list) - len(analyzed_ai_tracks)
                        if missed_count > 0:
                            st.session_state.analysis_msg = f"⚠️ {missed_count}곡은 유튜브 연령 제한 등으로 분석에서 제외되었습니다."
                        else:
                            st.session_state.analysis_msg = f"✨ 총 {len(analyzed_ai_tracks)}곡의 클래식 조성 및 카멜롯 휠 하모닉 믹스 정렬이 완료되었습니다!"
                    else:
                        st.session_state.analysis_msg = "⚠️ 음원 분석에 실패했습니다. 유튜브 연결 상태를 확인해주세요."

                    st.session_state.ai_playlist = parsed_playlist
                    st.session_state.ai_mix_sequence = mix_seq_result
                    st.session_state.ai_active_preview = None
                    st.session_state.ai_preview_url = None
                    
                    history_entry = {
                        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), 
                        "model": executed_model,
                        "request_summary": user_prompt if user_prompt else (", ".join(selected_genres) if selected_genres else "레퍼런스 기반"),
                        "playlist": parsed_playlist,
                        "mix_sequence": mix_seq_result 
                    }
                    st.session_state.ai_history.insert(0, history_entry)
                    save_ai_history(st.session_state.ai_history)

        if 'ai_playlist' in st.session_state and st.session_state.ai_playlist:
            pl = st.session_state.ai_playlist
            tracks = pl.get('tracks', [])
            
            col_title_area, col_export_btn = st.columns([6.5, 3.5])
            with col_title_area:
                st.markdown(f"<br><h3 style='color:{C_ACCENT}; font-weight:800; margin-bottom:4px; word-break: keep-all; overflow-wrap: break-word; line-height: 1.4;'>🎧 {pl.get('playlistTitle', 'AI 추천 플레이리스트')} ({len(tracks)}곡)</h3>", unsafe_allow_html=True)
            with col_export_btn:
                st.markdown("<div style='height:18px;'></div>", unsafe_allow_html=True)
                json_export_str = json.dumps(pl, ensure_ascii=False, indent=4)
                h_safe_title = re.sub(r'[\\*?:"<>|/]', "", pl.get('playlistTitle', 'playlist')).replace(' ', '_')
                st.download_button(
                    label="📥 플레이리스트 파일로 내보내기", 
                    data=json_export_str, 
                    file_name=f"{h_safe_title}.json", 
                    mime="application/json", 
                    use_container_width=True, 
                    key="download_current_playlist_file"
                )

            st.markdown(f"<p style='color:{C_TEXT_SUB}; font-size:16px; margin-bottom:14px;'>{pl.get('description', '')}</p>", unsafe_allow_html=True)

            if IS_DESKTOP and tracks:
                _batch_order = (
                    [t["name"] for t in st.session_state.ai_mix_sequence]
                    if st.session_state.get("ai_mix_sequence")
                    else [f"{trk.get('artist', '')} - {trk.get('title', '')}" for trk in tracks]
                )
                _order_label = "하모닉 믹스 플레이 순서" if st.session_state.get("ai_mix_sequence") else "AI 큐레이션 셋리스트 순서"
                bd_c1, bd_c2 = st.columns([7.5, 2.5])
                with bd_c1:
                    if st.button(
                        f"📦 {_order_label}대로 전체 일괄 추출 (01_ ~ {len(_batch_order):02d}_ + Rekordbox M3U8)",
                        type="primary",
                        use_container_width=True,
                        key="btn_batch_dl_curr_ai",
                    ):
                        _out_dir, _ok_files, _fail_files = _batch_download_playlist_in_order(
                            pl.get("playlistTitle", "AI_Playlist"),
                            _batch_order,
                            st.session_state.active_format,
                            st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR),
                        )
                        st.success(f"✅ {len(_ok_files)}/{len(_batch_order)}곡 번호순 저장 완료! 폴더: `{_out_dir}` (00_DJ_Playlist.m3u8 포함)")
                        if _fail_files:
                            st.warning("일부 곡은 공개 음원을 찾지 못해 건너뛰었습니다:\n- " + "\n- ".join(_fail_files[:10]))
                with bd_c2:
                    if st.button("📂 저장 폴더 열기", use_container_width=True, key="btn_open_batch_dir_curr"):
                        open_local_folder(st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR))

                _curr_mix_entries = (
                    [{"name": t["name"], "bpm": t.get("bpm")} for t in st.session_state.ai_mix_sequence]
                    if st.session_state.get("ai_mix_sequence")
                    else [{"name": f"{trk.get('artist', '')} - {trk.get('title', '')}"} for trk in tracks]
                )
                _render_mixset_builder_panel(pl.get("playlistTitle", "AI_Playlist"), _curr_mix_entries, "curr_ai", is_local_files=False)
            
            if st.session_state.get('analysis_msg'):
                if "⚠️" in st.session_state.analysis_msg: st.warning(st.session_state.analysis_msg)
                else: st.success(st.session_state.analysis_msg)
                st.session_state.analysis_msg = "" 

            if st.session_state.get('ai_mix_sequence'):
                st.markdown(f"<br><h4 style='color:{C_SUCCESS}; font-weight:800;'>🎛 클래식 조성 및 카멜롯 휠 하모닉 믹스 추천 플레이리스트 순서</h4>", unsafe_allow_html=True)
                mix_seq = st.session_state.ai_mix_sequence
                for idx, t in enumerate(mix_seq):
                    cues = t.get('cues', {"intro": {"bb": "1마디 1박", "t": "00:00"}, "build": {"bb": "17마디 1박", "t": "01:04"}, "drop": {"bb": "33마디 1박", "t": "02:08"}, "outro": {"bb": "81마디 1박", "t": "04:30"}})
                    if isinstance(cues.get('intro'), str): cues = {'intro': {'bb': cues['intro'], 't': cues['intro']}, 'build': {'bb': '분석중', 't': '00:00'}, 'drop': {'bb': cues['drop'], 't': cues['drop']}, 'outro': {'bb': cues['outro'], 't': cues['outro']}}
                    c_str = f"{t['key']} ({t['camelot']})" if t['camelot'] else t['key']

                    with st.container(border=True):
                        col_seq_info, col_seq_btns = st.columns([7, 3])
                        with col_seq_info:
                            st.markdown(f"<span style='color:{C_ACCENT}; font-weight:800; font-size:17px;'>#{idx+1} {t['name']}</span>", unsafe_allow_html=True)
                            st.markdown(f"<span style='color:{C_TEXT_MUTED}; font-weight:700; font-size:15px;'>[{t['bpm']} BPM | {c_str}]</span>", unsafe_allow_html=True)
                            st.markdown(f"""
                            <div style="margin-top: 8px; padding: 8px 12px; background-color: {C_BG_SEC}; border-radius: 6px; font-size: 14px; color: {C_TEXT_MUTED}; border-left: 2px solid {C_ACCENT}; line-height: 1.5;">
                            📍 <b>추천 큐 포인트 (마디/박자)</b><br>
                            <span style="color:{C_SUCCESS};">▶ Intro</span> {cues["intro"]["bb"]} ({cues["intro"]["t"]}) &nbsp;|&nbsp; 
                            <span style="color:{C_PURPLE};">📈 Build-up</span> {cues["build"]["bb"]} ({cues["build"]["t"]}) &nbsp;|&nbsp; 
                            <span style="color:{C_WARN};">🔥 Drop</span> {cues["drop"]["bb"]} ({cues["drop"]["t"]}) &nbsp;|&nbsp; 
                            <span style="color:{C_DANGER};">⏬ Outro</span> {cues["outro"]["bb"]} ({cues["outro"]["t"]})
                            </div>
                            """, unsafe_allow_html=True)
                            
                        with col_seq_btns:
                            st.markdown("<div style='height:4px;'></div>", unsafe_allow_html=True)
                            if st.button("▶ Play", key=f"mix_seq_play_{idx}", use_container_width=True):
                                with st.spinner("전체 곡 미리듣기 로딩 중..."):
                                    p_data, p_mime = resolve_ai_preview_stream(t['name'])
                                    if p_data:
                                        st.session_state.ai_active_preview = f"mix_{idx}"
                                        st.session_state.ai_preview_url = p_data
                                        st.session_state.ai_preview_mime = p_mime
                                        st.rerun()
                                    else:
                                        st.warning("미리듣기 연결에 실패했습니다.")
                                        
                            if st.button("🔎 검색/다운", key=f"mix_seq_search_{idx}", use_container_width=True):
                                with st.spinner("멀티 소스 검색 중..."):
                                    _cfg_s = _get_source_runtime_cfg()
                                    st.session_state.inline_search_target = f"curr_mix_{idx}"
                                    st.session_state.inline_search_results = search_all_sources(t['name'], enabled_sources=_cfg_s["search_sources"], runtime_cfg=_cfg_s)[:6]
                                    st.session_state.inline_dl_status = {}
                                st.rerun()
                        
                        if st.session_state.get('ai_active_preview') == f"mix_{idx}" and st.session_state.get('ai_preview_url'):
                            if st.session_state.get('ai_preview_mime'):
                                st.audio(st.session_state.ai_preview_url, format=st.session_state.ai_preview_mime, autoplay=True)
                            else:
                                st.audio(st.session_state.ai_preview_url, autoplay=True)
                            
                    render_inline_search_box(f"curr_mix_{idx}")
                    
                    if idx < len(mix_seq) - 1:
                        next_t = mix_seq[idx+1]
                        key_match = next_t['camelot'] in t['comp_keys']
                        bpm_diff = next_t['bpm'] - t['bpm']
                        bpm_str = f"+{bpm_diff}" if bpm_diff >= 0 else f"{bpm_diff}"
                        match_text = f"<span style='color:{C_SUCCESS}; font-weight:700;'>✨ Perfect Match (Key 호환)</span> &nbsp;|&nbsp; <span style='color:{C_TEXT_SUB};'>BPM {bpm_str}</span>" if key_match else f"<span style='color:{C_DANGER}; font-weight:700;'>⚠️ Key 불일치 (루프/효과음 믹싱 권장)</span> &nbsp;|&nbsp; <span style='color:{C_TEXT_SUB};'>BPM {bpm_str}</span>"
                        
                        next_cues = next_t.get('cues', {"intro": {"bb": "1마디 1박", "t": "00:00"}, "build": {"bb": "17마디 1박", "t": "01:04"}, "drop": {"bb": "33마디 1박", "t": "02:08"}, "outro": {"bb": "81마디 1박", "t": "04:30"}})
                        if isinstance(next_cues.get('intro'), str): next_cues = {'intro': {'bb': next_cues['intro']}, 'build': {'bb': '분석중'}, 'drop': {'bb': next_cues['drop']}, 'outro': {'bb': next_cues['outro']}}
                        
                        st.markdown(f"""
                        <div style="text-align:center; background-color:{C_BG_SEC}; border-radius:6px; padding:12px 0; margin: 6px 0; font-size:17px;">
                        ⬇️ {match_text}<br>
                        <div style="margin-top:12px; color:{C_TEXT_MAIN}; text-align:left; display:inline-block; line-height: 1.6;">
                        <div style="background-color:{C_BG_CARD}; padding:8px 14px; border-radius:6px; border:1px solid {C_BORDER}; margin-bottom: 6px;">
                        🎧 <b>Option 1 (Standard Blend):</b> 윗 곡 <span style="color:{C_DANGER};">[Outro / {cues["outro"]["bb"]}]</span> ➡️ 아래 곡 <span style="color:{C_SUCCESS};">[Intro / {next_cues["intro"]["bb"]}]</span> 매칭
                        </div>
                        <div style="background-color:{C_BG_CARD}; padding:8px 14px; border-radius:6px; border:1px solid {C_BORDER};">
                        🎧 <b>Option 2 (Drop/Slam Mix):</b> 윗 곡 <span style="color:{C_PURPLE};">[Build-up / {cues["build"]["bb"]}]</span> ➡️ 아래 곡 <span style="color:{C_WARN};">[Drop / {next_cues["drop"]["bb"]}]</span> 즉시 전환
                        </div>
                        </div>
                        </div>
                        """, unsafe_allow_html=True)
                st.markdown("<br>", unsafe_allow_html=True)

            st.markdown(f"<p style='color:{C_ACCENT}; font-weight:700; margin-top:20px; margin-bottom:10px;'>📋 개별 트랙 큐레이션 상세 (앨범 아트 포함)</p>", unsafe_allow_html=True)
            for idx, track in enumerate(tracks):
                search_query = f"{track.get('artist', '')} - {track.get('title', '')}"
                cover_html = f"<img src='{track['cover']}' width='60' height='60' style='border-radius:6px; object-fit:cover; margin-right: 14px; box-shadow: 0 2px 5px rgba(0,0,0,0.5);'>" if track.get('cover') else f"<div style='width:60px; height:60px; background:{C_BORDER}; border-radius:6px; margin-right:14px; display:inline-block;'></div>"
                
                st.markdown(f"""
                <div style="background-color:{C_BG_CARD}; border:1px solid {C_BORDER}; border-radius:8px; padding:12px 16px; margin-bottom:8px; display:flex; align-items:center;">
                    {cover_html}
                    <div>
                        <div style="color:{C_ACCENT}; font-weight:800; font-size:17px; margin-bottom:4px;">#{idx+1} {search_query}</div>
                        <div style="color:{C_TEXT_MUTED}; font-size:14px;">💡 {track.get('reason', '')}</div>
                    </div>
                </div>
                """, unsafe_allow_html=True)
                
                col_blank, col_play, col_action = st.columns([6.2, 1.8, 2.0])
                with col_play:
                    if st.button("▶ Play", key=f"ai_play_{idx}", use_container_width=True):
                        with st.spinner("전체 곡 미리듣기 로딩 중..."):
                            p_data, p_mime = resolve_ai_preview_stream(search_query)
                            if p_data:
                                st.session_state.ai_active_preview = f"curr_{idx}"
                                st.session_state.ai_preview_url = p_data
                                st.session_state.ai_preview_mime = p_mime
                                st.rerun()
                            else:
                                st.warning("미리듣기 연결에 실패했습니다.")
                with col_action:
                    if st.button("🔎 검색/다운", key=f"ai_track_search_{idx}", use_container_width=True):
                        with st.spinner("멀티 소스 검색 중..."):
                            _cfg_s = _get_source_runtime_cfg()
                            st.session_state.inline_search_target = f"curr_track_{idx}"
                            st.session_state.inline_search_results = search_all_sources(search_query, enabled_sources=_cfg_s["search_sources"], runtime_cfg=_cfg_s)[:6]
                            st.session_state.inline_dl_status = {}
                        st.rerun()
                        
                if st.session_state.get('ai_active_preview') == f"curr_{idx}" and st.session_state.get('ai_preview_url'):
                    if st.session_state.get('ai_preview_mime'):
                        st.audio(st.session_state.ai_preview_url, format=st.session_state.ai_preview_mime, autoplay=True)
                    else:
                        st.audio(st.session_state.ai_preview_url, autoplay=True)
                    
                render_inline_search_box(f"curr_track_{idx}")
                st.markdown(f"<hr style='margin: 12px 0; border: none; border-top: 1px solid {C_BORDER};'>", unsafe_allow_html=True)

        # AI 히스토리 백업 및 복원 영역
        st.markdown(f"<br><br><h4 style='color:{C_ACCENT}; font-weight:800; border-bottom:1px solid {C_BORDER}; padding-bottom:8px;'>📜 지난 AI 플레이리스트 기록 히스토리</h4>", unsafe_allow_html=True)
        with st.expander("💾 AI 히스토리 전체 백업 및 복원 (클라우드 데이터 유지용)"):
            c_hi_ex, c_hi_im = st.columns(2)
            with c_hi_ex:
                hi_json = json.dumps(st.session_state.ai_history, ensure_ascii=False, indent=4)
                st.download_button("📥 히스토리 전체 JSON 백업", data=hi_json, file_name="my_ai_history.json", mime="application/json", use_container_width=True)
            with c_hi_im:
                up_hi = st.file_uploader("📤 백업한 히스토리 JSON 불러오기", type=["json"], label_visibility="collapsed", key="upload_ai_hist_json")
                if up_hi:
                    try:
                        loaded_hi = json.load(up_hi)
                        if isinstance(loaded_hi, list):
                            st.session_state.ai_history = loaded_hi
                            save_ai_history(loaded_hi)
                            st.success("히스토리 복원 완료!")
                            st.rerun()
                    except Exception:
                        st.error("올바른 JSON 파일이 아닙니다.")

        if st.session_state.get('ai_history'):
            for h_idx, h_item in enumerate(st.session_state.ai_history):
                h_time = h_item.get("timestamp", "시간 미상")
                h_model = h_item.get("model", "")
                h_summary = h_item.get("request_summary", "")
                h_pl = h_item.get("playlist", {})
                h_title = h_pl.get("playlistTitle", "플레이리스트")
                h_tracks = h_pl.get("tracks", [])
                
                with st.expander(f"📁 [{h_time}] {h_title} ({len(h_tracks)}곡) - 엔진: {h_model}"):
                    col_h_btn1, col_h_btn2, col_del = st.columns([4.2, 4.2, 1.6])
                    
                    with col_h_btn1:
                        h_json_str = json.dumps(h_pl, ensure_ascii=False, indent=4)
                        h_safe_title = re.sub(r'[\\*?:"<>|/]', "", h_title).replace(' ', '_')
                        st.download_button(
                            label="📥 파일로 내보내기", 
                            data=h_json_str, 
                            file_name=f"history_{h_safe_title}.json", 
                            mime="application/json", 
                            key=f"hist_download_{h_idx}", 
                            use_container_width=True
                        )
                        
                    with col_h_btn2:
                        if not h_item.get('mix_sequence'):
                            if st.button("🎛️ 하모닉 믹스 분석 및 정렬", key=f"hist_mix_btn_{h_idx}", use_container_width=True):
                                with st.spinner("히스토리 곡들을 고속 병렬 분석 중입니다..."):
                                    analyzed_h_tracks = []
                                    h_prog = st.progress(0.0, text="고속 병렬 BPM · Key 분석 중...")
                                    h_track_names = [f"{trk.get('artist', '')} - {trk.get('title', '')}" for trk in h_tracks]
                                    
                                    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
                                        futures = [executor.submit(fetch_and_analyze_single_track, name, st.session_state.local_dir) for name in h_track_names]
                                        completed_h = 0
                                        for f in concurrent.futures.as_completed(futures):
                                            res = f.result()
                                            if res: analyzed_h_tracks.append(res)
                                            completed_h += 1
                                            h_prog.progress(completed_h / len(h_tracks), text=f"고속 병렬 분석 중... ({completed_h}/{len(h_tracks)}) 완료")
                                    
                                    h_prog.empty()
                                    if analyzed_h_tracks:
                                        h_item['mix_sequence'] = generate_mix_sequence(analyzed_h_tracks)
                                        save_ai_history(st.session_state.ai_history)
                                        missed_count = len(h_tracks) - len(analyzed_h_tracks)
                                        if missed_count > 0:
                                            st.warning(f"⚠️ {missed_count}곡은 유튜브 연령 제한 등으로 제외되었습니다.")
                                        st.success(f"✨ 총 {len(analyzed_h_tracks)}곡의 하모닉 믹스 정렬 완료!")
                                        st.rerun()
                                    else: st.error("음원 분석에 실패했습니다. 유튜브 연결 상태를 확인해주세요.")

                    with col_del:
                        if st.button("🗑️ 기록 삭제", key=f"hist_delete_{h_idx}", use_container_width=True):
                            st.session_state.ai_history.pop(h_idx)
                            save_ai_history(st.session_state.ai_history)
                            st.rerun()

                    if h_item.get('mix_sequence') or h_tracks:
                        if IS_DESKTOP:
                            _h_batch_order = (
                                [t["name"] for t in h_item["mix_sequence"]]
                                if h_item.get("mix_sequence")
                                else [f"{trk.get('artist', '')} - {trk.get('title', '')}" for trk in h_tracks]
                            )
                            _h_order_lbl = "하모닉 플레이 순서" if h_item.get("mix_sequence") else "큐레이션 순서"
                            if st.button(
                                f"📦 {_h_order_lbl}대로 전체 일괄 추출 (01_ ~ {len(_h_batch_order):02d}_ + M3U8)",
                                key=f"hist_batch_dl_{h_idx}",
                                use_container_width=True,
                            ):
                                _h_out, _h_ok, _h_fail = _batch_download_playlist_in_order(
                                    h_title,
                                    _h_batch_order,
                                    st.session_state.active_format,
                                    st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR),
                                )
                                st.success(f"✅ {len(_h_ok)}/{len(_h_batch_order)}곡 저장 완료! 폴더: `{_h_out}`")
                                if _h_fail:
                                    st.warning("건너뛴 곡:\n- " + "\n- ".join(_h_fail[:10]))
                            _h_mix_entries = (
                                [{"name": t["name"], "bpm": t.get("bpm")} for t in h_item["mix_sequence"]]
                                if h_item.get("mix_sequence")
                                else [{"name": f"{trk.get('artist', '')} - {trk.get('title', '')}"} for trk in h_tracks]
                            )
                            _render_mixset_builder_panel(h_title, _h_mix_entries, f"hist_{h_idx}", is_local_files=False)

                    if h_item.get('mix_sequence'):
                        st.markdown(f"<p style='color:{C_SUCCESS}; font-weight:700; margin-top:12px;'>🎛 하모닉 믹스 정렬 결과</p>", unsafe_allow_html=True)
                        for hm_idx, hm_t in enumerate(h_item['mix_sequence']):
                            hm_cstr = f"{hm_t['key']} ({hm_t['camelot']})" if hm_t['camelot'] else hm_t['key']
                            hm_cues = hm_t.get('cues', {"intro": {"bb": "1마디 1박", "t": "00:00"}, "build": {"bb": "17마디 1박", "t": "01:04"}, "drop": {"bb": "33마디 1박", "t": "02:08"}, "outro": {"bb": "81마디 1박", "t": "04:30"}})
                            if isinstance(hm_cues.get('intro'), str): hm_cues = {'intro': {'bb': hm_cues['intro']}, 'build': {'bb': '분석중'}, 'drop': {'bb': hm_cues['drop']}, 'outro': {'bb': hm_cues['outro']}}
                            
                            with st.container(border=True):
                                col_hm_info, col_hm_btn = st.columns([7, 3])
                                with col_hm_info:
                                    st.markdown(f"<span style='color:{C_ACCENT}; font-weight:700;'>#{hm_idx+1} {hm_t['name']}</span><br><span style='color:{C_TEXT_MUTED}; font-size:14px;'>[{hm_t['bpm']} BPM | {hm_cstr}]</span>", unsafe_allow_html=True)
                                    st.markdown(f"""
                                    <div style="margin-top: 8px; padding: 6px 10px; background-color: {C_BG_SEC}; border-radius: 6px; font-size: 13px; color: {C_TEXT_MUTED}; border-left: 2px solid {C_ACCENT}; line-height: 1.5;">
                                    <span style="color:{C_SUCCESS};">▶ Intro</span> {hm_cues["intro"]["bb"]} &nbsp;|&nbsp; <span style="color:{C_PURPLE};">📈 Build</span> {hm_cues["build"]["bb"]} &nbsp;|&nbsp; <span style="color:{C_WARN};">🔥 Drop</span> {hm_cues["drop"]["bb"]} &nbsp;|&nbsp; <span style="color:{C_DANGER};">⏬ Outro</span> {hm_cues["outro"]["bb"]}
                                    </div>
                                    """, unsafe_allow_html=True)
                                with col_hm_btn:
                                    if st.button("▶ Play", key=f"hm_play_{h_idx}_{hm_idx}", use_container_width=True):
                                        with st.spinner("전체 곡 미리듣기 로딩 중..."):
                                            p_data, p_mime = resolve_ai_preview_stream(hm_t['name'])
                                            if p_data:
                                                st.session_state.ai_active_preview = f"hm_{h_idx}_{hm_idx}"
                                                st.session_state.ai_preview_url = p_data
                                                st.session_state.ai_preview_mime = p_mime
                                                st.rerun()
                                            else:
                                                st.warning("미리듣기 연결에 실패했습니다.")
                                                
                                    if st.button("🔎 검색/다운", key=f"hm_search_{h_idx}_{hm_idx}", use_container_width=True):
                                        with st.spinner("멀티 소스 검색 중..."):
                                            _cfg_s = _get_source_runtime_cfg()
                                            st.session_state.inline_search_target = f"hist_mix_{h_idx}_{hm_idx}"
                                            st.session_state.inline_search_results = search_all_sources(hm_t['name'], enabled_sources=_cfg_s["search_sources"], runtime_cfg=_cfg_s)[:6]
                                            st.session_state.inline_dl_status = {}
                                        st.rerun()
                                
                                if st.session_state.get('ai_active_preview') == f"hm_{h_idx}_{hm_idx}" and st.session_state.get('ai_preview_url'):
                                    if st.session_state.get('ai_preview_mime'):
                                        st.audio(st.session_state.ai_preview_url, format=st.session_state.ai_preview_mime, autoplay=True)
                                    else:
                                        st.audio(st.session_state.ai_preview_url, autoplay=True)
                            
                            render_inline_search_box(f"hist_mix_{h_idx}_{hm_idx}")
                                    
                            if hm_idx < len(h_item['mix_sequence']) - 1:
                                next_h_t = h_item['mix_sequence'][hm_idx+1]
                                key_match = next_h_t['camelot'] in hm_t['comp_keys']
                                bpm_str = f"+{next_h_t['bpm'] - hm_t['bpm']}" if next_h_t['bpm'] - hm_t['bpm'] >= 0 else f"{next_h_t['bpm'] - hm_t['bpm']}"
                                match_text = f"<span style='color:{C_SUCCESS}; font-weight:700;'>✨ Perfect Match (Key 호환)</span> &nbsp;|&nbsp; <span style='color:{C_TEXT_SUB};'>BPM {bpm_str}</span>" if key_match else f"<span style='color:{C_DANGER}; font-weight:700;'>⚠️ Key 불일치 (루프/효과음 믹 권장)</span> &nbsp;|&nbsp; <span style='color:{C_TEXT_SUB};'>BPM {bpm_str}</span>"
                                
                                hm_next_cues = next_h_t.get('cues', {"intro": {"bb": "1마디 1박", "t": "00:00"}, "build": {"bb": "17마디 1박", "t": "01:04"}, "drop": {"bb": "33마디 1박", "t": "02:08"}, "outro": {"bb": "81마디 1박", "t": "04:30"}})
                                if isinstance(hm_next_cues.get('intro'), str): hm_next_cues = {'intro': {'bb': hm_next_cues['intro']}, 'build': {'bb': '분석중'}, 'drop': {'bb': hm_next_cues['drop']}, 'outro': {'bb': hm_next_cues['outro']}}
                                
                                st.markdown(f"""
                                <div style="text-align:center; background-color:{C_BG_SEC}; border-radius:6px; padding:10px 0; margin: 4px 0 12px 0; font-size:15px; border:1px solid {C_BORDER};">
                                ⬇ {match_text}<br>
                                <div style="margin-top:8px; color:{C_TEXT_MAIN}; display:inline-block; text-align:left; font-size:14px;">
                                🎧 <b>Option 1:</b> 윗 곡 <span style="color:{C_DANGER};">[Outro / {hm_cues["outro"]["bb"]}]</span> ➡️ 아래 곡 <span style="color:{C_SUCCESS};">[Intro / {hm_next_cues["intro"]["bb"]}]</span><br>
                                🎧 <b>Option 2:</b> 윗 곡 <span style="color:{C_PURPLE};">[Build-up / {hm_cues["build"]["bb"]}]</span> ➡️ 아래 곡 <span style="color:{C_WARN};">[Drop / {hm_next_cues["drop"]["bb"]}]</span>
                                </div>
                                </div>
                                """, unsafe_allow_html=True)

                    st.markdown(f"<p style='color:{C_TEXT_MUTED}; font-size:14px; margin-top:10px; margin-bottom:8px;'>요청 조건: {h_summary}</p>", unsafe_allow_html=True)
                    st.markdown(f"<p style='color:{C_TEXT_SUB}; font-size:15px; margin-bottom:14px;'>{h_pl.get('description', '')}</p>", unsafe_allow_html=True)
                    
                    for t_idx, trk in enumerate(h_tracks):
                        h_search_query = f"{trk.get('artist', '')} - {trk.get('title', '')}"
                        col_t_info, col_t_play, col_t_dl = st.columns([6.2, 1.8, 2.0])
                        with col_t_info:
                            st.markdown(f"<span style='color:{C_ACCENT}; font-weight:700;'>#{t_idx+1} {h_search_query}</span><br><span style='color:{C_TEXT_DARK}; font-size:13px;'>{trk.get('reason', '')}</span>", unsafe_allow_html=True)
                        with col_t_play:
                            if st.button("▶ Play", key=f"hist_play_{h_idx}_{t_idx}", use_container_width=True):
                                with st.spinner("전체 곡 미리듣기 로딩 중..."):
                                    p_data, p_mime = resolve_ai_preview_stream(h_search_query)
                                    if p_data:
                                        st.session_state.ai_active_preview = f"hist_{h_idx}_{t_idx}"
                                        st.session_state.ai_preview_url = p_data
                                        st.session_state.ai_preview_mime = p_mime
                                        st.rerun()
                                    else:
                                        st.warning("재생 가능한 음원을 찾지 못했습니다.")
                        with col_t_dl:
                            if st.button("🔎 검색/다운", key=f"hist_dl_{h_idx}_{t_idx}", use_container_width=True):
                                with st.spinner("멀티 소스 검색 중..."):
                                    _cfg_s = _get_source_runtime_cfg()
                                    st.session_state.inline_search_target = f"hist_track_{h_idx}_{t_idx}"
                                    st.session_state.inline_search_results = search_all_sources(h_search_query, enabled_sources=_cfg_s["search_sources"], runtime_cfg=_cfg_s)[:6]
                                    st.session_state.inline_dl_status = {}
                                st.rerun()
                                
                        if st.session_state.get('ai_active_preview') == f"hist_{h_idx}_{t_idx}" and st.session_state.get('ai_preview_url'):
                            if st.session_state.get('ai_preview_mime'):
                                st.audio(st.session_state.ai_preview_url, format=st.session_state.ai_preview_mime, autoplay=True)
                            else:
                                st.audio(st.session_state.ai_preview_url, autoplay=True)
                            
                        render_inline_search_box(f"hist_track_{h_idx}_{t_idx}")
                        st.markdown(f"<hr style='margin: 8px 0; border: none; border-top: 1px solid {C_BG_HOVER};'>", unsafe_allow_html=True)

elif st.session_state.current_view == "Tracklist":
    st.markdown("""<div class="bp-hero"><div class="bp-hero-kicker">YOUTUBE TRACKLIST EXTRACTOR</div><h3 class="bp-hero-title">🔗 Mixset Tracklist & Shazam Scanner</h3><p class="bp-hero-desc">DJ 믹스셋이나 페스티벌 영상의 유튜브 링크를 입력하면 챕터·설명·Shazam 오디오 스캔으로 수록곡을 자동 추출합니다.</p></div>""", unsafe_allow_html=True)
    yt_link = st.text_input("YouTube 영상 링크를 입력하세요", placeholder="https://www.youtube.com/watch?v=...", key="yt_tracklist_input")
    if st.button("🚀 트랙리스트 추출", use_container_width=True):
        if yt_link:
            with st.spinner("트랙리스트를 분석 중입니다..."):
                try:
                    info, _ = extract_ytdlp_resilient(
                        yt_link,
                        {'quiet': True, 'skip_download': True, 'source_address': '0.0.0.0'},
                        download=False,
                        runtime_cfg=_get_source_runtime_cfg(),
                    )
                    extracted = [ch.get('title') for ch in info['chapters']] if info.get('chapters') else ([m.strip() for m in re.findall(r'(?:(?:\d{1,2}:)?\d{1,2}:\d{2})\s*[-–—]?\s*(.+)', info.get('description', ''))] if info.get('description') else [])
                    if extracted:
                        st.session_state.extracted_tracks = extracted
                        st.rerun()
                    else: st.warning("트랙리스트를 찾을 수 없습니다.")
                except Exception as e: st.error(f"오류: {e}")
                    
    st.markdown(f"<br><p style='color:{C_TEXT_MUTED}; font-size:15px; margin-bottom:5px;'>💡 영상에 목록이 없나요? 유튜브 댓글이나 1001Tracklists에서 복사해 직접 붙여넣으세요.</p>", unsafe_allow_html=True)
    manual_text = st.text_area("텍스트", placeholder="00:00 Artist - Title\n03:30 Artist2 - Title2", label_visibility="collapsed", height=120)
    if st.button("📝 붙여넣은 텍스트에서 트랙 추출", use_container_width=True):
        if manual_text:
            extracted = []
            for line in manual_text.strip().split('\n'):
                if line.strip() and "http" not in line:
                    cleaned_line = re.sub(r'^\d+[\.\-\)][\s\-]*', '', line.strip())
                    cleaned_line = re.sub(r'\[?(?:(?:\d{1,2}:)?\d{1,2}:\d{2})\]?\s*[-–—]?\s*', '', cleaned_line).strip()
                    if cleaned_line:
                        extracted.append(cleaned_line)
            if extracted:
                st.session_state.extracted_tracks = extracted
                st.rerun()
            else: st.warning("유효한 트랙을 찾을 수 없습니다.")

    st.markdown(f"<br><p style='color:{C_TEXT_MUTED}; font-size:15px; margin-bottom:5px;'>🎧 텍스트마저 없다면? AI가 소리를 직접 듣고 찾아냅니다 (3~5분 소요).</p>", unsafe_allow_html=True)
    if st.button("🤖 AI 오디오 스캔 (Shazam) 실행", use_container_width=True):
        if not yt_link: st.warning("먼저 링크를 입력해주세요.")
        else:
            try:
                import shazamio, nest_asyncio
                nest_asyncio.apply()
                from shazamio import Shazam
                with st.spinner("AI 스캔 준비 중..."):
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".m4a") as tmp_audio: tmp_path = tmp_audio.name
                    _sh_info, _ = extract_ytdlp_resilient(
                        yt_link,
                        {'format': 'worstaudio/worst', 'outtmpl': tmp_path, 'quiet': True, 'source_address': '0.0.0.0'},
                        download=True,
                        runtime_cfg=_get_source_runtime_cfg(),
                    )
                    duration = (_sh_info or {}).get('duration', 3600)
                    async def scan_audio():
                        shazam, results, chunk = Shazam(), [], 180
                        scan_prog = st.progress(0.0, text="AI 스캔 시작...")
                        for i in range(int(duration // chunk) + 1):
                            snip_path = tmp_path + f"_{i}.mp3"
                            subprocess.run(['ffmpeg', '-y', '-i', tmp_path, '-ss', str(i*chunk), '-t', '15', '-c:a', 'libmp3lame', snip_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SUBPROCESS_FLAGS)
                            if os.path.exists(snip_path):
                                try:
                                    out = await (shazam.recognize_song(snip_path) if hasattr(shazam, 'recognize_song') else shazam.recognize(snip_path))
                                    if 'track' in out:
                                        t_name = f"{out['track'].get('subtitle', '')} - {out['track'].get('title', '')}".strip(" - ")
                                        if t_name and t_name not in results: results.append(t_name)
                                except: pass
                                try: os.remove(snip_path)
                                except: pass
                            scan_prog.progress(min(1.0, (i + 1) / (int(duration // chunk) + 1)), text=f"AI 스캔 중... ({len(results)}곡 발견)")
                        scan_prog.empty()
                        return results
                    
                    extracted_ai = asyncio.run(scan_audio())
                    try: os.remove(tmp_path)
                    except: pass
                    
                    if extracted_ai:
                        st.session_state.extracted_tracks = extracted_ai
                        st.rerun()
                    else: st.warning("인식된 곡이 없습니다.")
            except ImportError: st.error("`pip install shazamio nest_asyncio` 실행 필요.")

    if st.session_state.get('extracted_tracks'):
        st.markdown(f"<p style='color:{C_ACCENT}; font-weight:700; margin-top:20px; margin-bottom:10px;'>📋 추출된 트랙 리스트 ({len(st.session_state.extracted_tracks)}곡)</p>", unsafe_allow_html=True)
        for idx, track in enumerate(st.session_state.extracted_tracks):
            col_num, col_name, col_btn = st.columns([0.6, 7.4, 2])
            with col_num: st.markdown(f"<div style='color:{C_ACCENT}; font-weight:800; padding-top:10px; font-size:17px;'>{idx+1}</div>", unsafe_allow_html=True)
            with col_name: st.markdown(f"<div style='background-color:{C_BG_CARD}; border:1px solid {C_BORDER}; border-radius:8px; padding:10px 14px; color:{C_TEXT_MAIN}; font-weight:600; font-size:16px;'>{track}</div>", unsafe_allow_html=True)
            with col_btn:
                clean_track = re.sub(r'^(?:(?:\d{1,2}:)?\d{1,2}:\d{2})\s*[-–—]?\s*', '', track).strip()
                st.button("🔎 검색하기", key=f"search_track_{idx}", use_container_width=True, on_click=trigger_search, args=(clean_track,))

elif st.session_state.current_view in ["Search", "Bookmarks"]:
    is_split = st.session_state.current_view == "Search" and bool(st.session_state.get("soundeo_split"))

    _POOL_BADGE_COLORS = {
        "Beatport": "#01FF95",
        "Soundeo": "#00D4FF",
        "Traxsource": "#FF8C2E",
        "DJcity": "#B77BFF",
        "BPM Supreme": "#FF4D6D",
    }

    def _pool_badges_html(sources, pool_count=1):
        parts = []
        if pool_count >= 2:
            parts.append(
                f"<span style='display:inline-block; font-size:11px; font-weight:800; "
                f"color:#FFF; background:linear-gradient(90deg,#FF4D6D,#FF8C2E); "
                f"border-radius:4px; padding:1px 7px; margin-right:5px; vertical-align:middle;'>"
                f"🔥 {pool_count}개 풀 동시 인기</span>"
            )
        for src in (sources or []):
            col = _POOL_BADGE_COLORS.get(src, C_ACCENT)
            # In light mode, darken neon green slightly for crisp legibility
            txt_col = "#008A50" if (src == "Beatport" and st.session_state.app_theme == "Light") else (
                "#0284C7" if (src == "Soundeo" and st.session_state.app_theme == "Light") else col
            )
            parts.append(
                f"<span style='display:inline-block; font-size:11px; font-weight:800; "
                f"color:{txt_col}; background:{col}1C; border:1px solid {col}66; "
                f"border-radius:4px; padding:1px 6px; margin-right:4px; vertical-align:middle;'>{src}</span>"
            )
        return "".join(parts)

    def _find_best_full_audio_candidates(track_query):
        """Find ranked full-length candidates across all enabled Stage 1/2/3 sources for resilient fallback extraction."""
        cfg = _get_source_runtime_cfg()
        return find_ranked_candidates(
            track_query,
            enabled_sources=cfg.get("search_sources", DEFAULT_SEARCH_SOURCES),
            runtime_cfg=cfg,
            max_candidates=5,
        )

    @st.fragment
    def _render_search_right_pane(split_mode):
        if 'pending_search_query' in st.session_state:
            _pq_frag = st.session_state.pop('pending_search_query')
            st.session_state.search_mode = "track"
            st.session_state.search_input_value = _pq_frag
            st.session_state.search_query = _pq_frag
            st.session_state.auto_search = True

        if st.session_state.current_view == "Search":
            # 🔀 검색 모드 전환 바: 일반 곡·링크 검색 vs 장르 통합 검색 (DJ 풀)
            m_col1, m_col2 = st.columns(2, gap="small")
            is_pool_mode = st.session_state.get("search_mode", "track") == "genre_pool"
            with m_col1:
                if st.button(
                    "🔍 곡·링크 멀티 검색 (YT · SC · Bandcamp · Hearthis · 무손실)",
                    type="primary" if not is_pool_mode else "secondary",
                    use_container_width=True,
                    key="btn_search_mode_track",
                ):
                    st.session_state.search_mode = "track"
                    st.rerun(scope="fragment")
            with m_col2:
                if st.button(
                    "🎛️ 장르 통합 검색 (DJ 풀 · Beatport · Soundeo · BPM Supreme · DJcity)",
                    type="primary" if is_pool_mode else "secondary",
                    use_container_width=True,
                    key="btn_search_mode_genre_pool",
                ):
                    st.session_state.search_mode = "genre_pool"
                    st.rerun(scope="fragment")

            # ========================================================
            # 🎛️ 모드 B: 장르 통합 검색 (DJ 풀 Total Digging — 다중 장르 + BPM 필터)
            # ========================================================
            if is_pool_mode:
                if "pending_pool_genres_sync" in st.session_state:
                    _sync_gs = st.session_state.pop("pending_pool_genres_sync")
                    st.session_state.pool_selected_genres = list(_sync_gs)
                    st.session_state.pool_genres_multiselect = [g for g in _sync_gs if g in DIGGING_GENRE_OPTIONS]

                # 1) 다중 장르 선택 + 자유 입력(쉼표로 2개 이상 입력 가능) + 통합 디깅 실행 버튼
                with st.form(key="dj_pool_genre_form"):
                    fg_c1, fg_c2 = st.columns([7.8, 2.2] if not split_mode else [6.8, 3.2], vertical_alignment="center")
                    with fg_c1:
                        st.text_input(
                            "직접 장르 입력 (쉼표로 여러 장르 동시 입력 가능)",
                            value=st.session_state.get("pool_genre_query", ""),
                            label_visibility="collapsed",
                            placeholder="직접 입력 (쉼표로 2개 이상 가능 — 예: Disco House, Afro House 또는 디스코 하우스, 테크 하우스)",
                            autocomplete="off",
                            key="pool_genre_input",
                        )
                    with fg_c2:
                        pool_submit = st.form_submit_button("🎛️ 통합 디깅", type="primary", use_container_width=True)

                # 2) 다중 장르 드롭다운 + 검색 대상 DJ 풀 선택
                sel_row1, sel_row2 = st.columns([5.2, 4.8] if not split_mode else [1, 1], gap="small")
                with sel_row1:
                    picked_multi_genres = st.multiselect(
                        "다중 장르 선택 (2개 이상 동시 선택 가능)",
                        options=DIGGING_GENRE_OPTIONS,
                        default=[g for g in st.session_state.get("pool_selected_genres", []) if g in DIGGING_GENRE_OPTIONS],
                        key="pool_genres_multiselect",
                        placeholder="🎵 다중 장르 선택 (2개 이상 동시 선택 가능)...",
                        label_visibility="collapsed",
                    )
                    # Preserve custom/alias quick chips alongside multiselect options
                    _custom_only = [g for g in st.session_state.get("pool_selected_genres", []) if g not in DIGGING_GENRE_OPTIONS]
                    st.session_state.pool_selected_genres = list(dict.fromkeys(list(picked_multi_genres) + _custom_only))
                with sel_row2:
                    sel_pools = st.multiselect(
                        "검색 대상 DJ 풀",
                        options=TOTAL_DIGGING_POOLS,
                        default=st.session_state.get("pool_selected_sources", list(TOTAL_DIGGING_POOLS)),
                        key="pool_sources_multiselect",
                        label_visibility="collapsed",
                        placeholder="검색할 DJ 풀 선택 (기본: 전체 5개 풀)",
                    )
                    st.session_state.pool_selected_sources = sel_pools or list(TOTAL_DIGGING_POOLS)

                # 3) BPM 범위 검색 조건
                bpm_c1, bpm_c2 = st.columns([2.6, 7.4] if not split_mode else [3.8, 6.2], vertical_alignment="center")
                with bpm_c1:
                    use_bpm_filter = st.toggle(
                        "🎚️ BPM 조건 설정",
                        value=st.session_state.get("pool_use_bpm", False),
                        key="pool_use_bpm_toggle",
                        help="켜면 선택한 BPM 범위의 트랙만 필터링합니다 (Soundeo 서버 필터 + 타 풀 미리듣기 고속 BPM 측정).",
                    )
                    st.session_state.pool_use_bpm = use_bpm_filter
                with bpm_c2:
                    bpm_range_val = st.slider(
                        "BPM 범위",
                        min_value=60,
                        max_value=200,
                        value=st.session_state.get("pool_bpm_range", (118, 130)),
                        step=1,
                        disabled=not use_bpm_filter,
                        label_visibility="collapsed",
                        key="pool_bpm_slider",
                    )
                    st.session_state.pool_bpm_range = bpm_range_val
                    if use_bpm_filter:
                        st.caption(f"🎚️ 검색 BPM 범위: **{bpm_range_val[0]} ~ {bpm_range_val[1]} BPM**")

                # 4) 빠른 인기 장르 멀티 토글 버튼 (여러 개 클릭해 조합 가능!)
                cur_sel_low = {g.lower() for g in st.session_state.get("pool_selected_genres", [])}
                q_per_row = 5
                for r_start in range(0, len(QUICK_DIGGING_GENRES), q_per_row):
                    row_genres = QUICK_DIGGING_GENRES[r_start:r_start + q_per_row]
                    q_cols = st.columns(len(row_genres), gap="small")
                    for qc, g_lbl in zip(q_cols, row_genres):
                        with qc:
                            # Map chip label to DIGGING_GENRE_OPTIONS canonical if present
                            canon_lbl = next((opt for opt in DIGGING_GENRE_OPTIONS if opt.lower().startswith(g_lbl.lower())), g_lbl)
                            is_on = (g_lbl.lower() in cur_sel_low) or (canon_lbl.lower() in cur_sel_low)
                            btn_txt = f"✓ {g_lbl}" if is_on else g_lbl
                            if st.button(
                                btn_txt,
                                type="primary" if is_on else "secondary",
                                key=f"quick_dig_g_{g_lbl}",
                                help="클릭해 장르를 추가/해제 (2개 이상 동시 선택 후 [🎛️ 통합 디깅] 클릭!)",
                                use_container_width=True,
                            ):
                                next_list = [
                                    g for g in st.session_state.get("pool_selected_genres", [])
                                    if g.lower() not in (g_lbl.lower(), canon_lbl.lower())
                                ]
                                if not is_on:
                                    next_list.append(canon_lbl)
                                st.session_state.pending_pool_genres_sync = next_list
                                # If user just selected their first single genre with empty text box, auto-dig right away;
                                # if combining 2+ genres, also trigger dig immediately so results update live!
                                if next_list:
                                    st.session_state._trigger_pool_dig = True
                                st.rerun(scope="fragment")

                do_pool_dig = pool_submit or st.session_state.pop("_trigger_pool_dig", False)
                if do_pool_dig:
                    typed_raw = (st.session_state.get("pool_genre_input") or "").strip()
                    st.session_state.pool_genre_query = typed_raw
                    combined_genres = parse_genre_queries(
                        list(st.session_state.get("pool_selected_genres", [])) + parse_genre_queries(typed_raw)
                    )
                    if combined_genres:
                        st.session_state.pool_page = 1
                        st.session_state.pool_filter_source = "전체"
                        st.session_state.pool_active_preview = None
                        st.session_state.pool_preview_url = None
                        st.session_state.pool_dl_status = {}
                        st.session_state.pool_inline_target = None
                        active_bpm = st.session_state.pool_bpm_range if st.session_state.get("pool_use_bpm") else None
                        bpm_msg = f" · {active_bpm[0]}~{active_bpm[1]} BPM" if active_bpm else ""
                        g_summary = ", ".join(combined_genres)
                        with st.spinner(f"🎛️ [{g_summary}]{bpm_msg} 조건으로 {len(st.session_state.pool_selected_sources)}개 DJ 풀 병렬 통합 디깅 중..."):
                            st.session_state.pool_search_result = search_dj_pools_by_genre(
                                combined_genres,
                                selected_pools=st.session_state.pool_selected_sources,
                                limit_per_pool=25,
                                bpm_range=active_bpm,
                            )
                    else:
                        st.warning("검색할 장르를 1개 이상 선택하거나 직접 입력해주세요!")

                res = st.session_state.get("pool_search_result")
                if not res:
                    st.markdown(
                        f"<div style='margin-top:24px; padding:26px 22px; background:{C_BG_CARD}; "
                        f"border:1px solid {C_BORDER}; border-radius:12px; text-align:center;'>"
                        f"<div style='font-size:17px; font-weight:800; color:{C_ACCENT}; margin-bottom:8px;'>🎛️ DJ 풀 다중 장르 · BPM 통합 검색 (Total Digging)</div>"
                        f"<div style='font-size:14px; color:{C_TEXT_SUB}; line-height:1.7;'>"
                        f"<b>Beatport · Soundeo · Traxsource · DJcity · BPM Supreme</b>에서 <b>2개 이상 장르</b>와 <b>BPM 범위</b>를 동시에 검색합니다.<br>"
                        f"아래 인기 장르 버튼을 여러 개 클릭하거나, 입력창에 <b>Disco House, Afro House</b>처럼 쉼표로 입력해 통합 디깅해보세요!"
                        f"</div></div>",
                        unsafe_allow_html=True,
                    )
                    return

                # 검색 요약 + 동의어 매핑 안내 배너
                mp = res.get("mapping") or {}
                counts = res.get("counts") or {}
                all_pool_tracks = res.get("tracks") or []
                overlap_cnt = res.get("overlap_count", 0)
                elapsed_s = res.get("elapsed_sec", 0)
                res_bpm = res.get("bpm_range")

                map_parts = []
                if "Beatport" in counts:
                    map_parts.append(f"Beatport({', '.join(mp.get('beatport') or [])})")
                if "Soundeo" in counts:
                    sd_names = [n for _, n in (mp.get("soundeo") or [])] or [mp.get("query", "")]
                    map_parts.append(f"Soundeo({', '.join(sd_names)})")
                if "Traxsource" in counts:
                    map_parts.append(f"Traxsource({', '.join(mp.get('traxsource') or [])})")
                if "DJcity" in counts:
                    map_parts.append(f"DJcity({', '.join((mp.get('djcity') or [])[:2])})")
                if "BPM Supreme" in counts:
                    map_parts.append(f"BPM Supreme({', '.join((mp.get('bpmsupreme') or [])[:2])})")

                cnt_badges = " &nbsp;·&nbsp; ".join(f"<b>{p}</b> {c}곡" for p, c in counts.items())
                bpm_banner_txt = f" · <span style='color:{C_ACCENT}; font-weight:800;'>🎚️ {res_bpm[0]}~{res_bpm[1]} BPM</span>" if res_bpm else ""
                st.markdown(
                    f"<div style='margin:10px 0 8px 0; padding:10px 14px; background:{C_BG_CARD}; "
                    f"border:1px solid {C_BORDER}; border-left:3px solid {C_ACCENT}; border-radius:8px; font-size:12.5px; line-height:1.65;'>"
                    f"<div style='color:{C_TEXT_MAIN}; font-weight:700;'>"
                    f"🎛️ <b>{res.get('query')}</b>{bpm_banner_txt} 통합 결과: 총 <b>{len(all_pool_tracks)}곡</b> "
                    f"(<span style='color:{C_WARN}; font-weight:800;'>🔥 중복 인기 {overlap_cnt}곡</span> · ⏱ {elapsed_s}초) &nbsp;|&nbsp; {cnt_badges}"
                    f"</div>"
                    f"<div style='color:{C_TEXT_MUTED}; margin-top:3px;'>🎯 자동 동의어 매핑: {' · '.join(map_parts)}</div>"
                    f"</div>",
                    unsafe_allow_html=True,
                )

                # 결과 내 필터 바 (출처 필터 + 키워드 필터)
                f_opts = ["전체"]
                if overlap_cnt > 0:
                    f_opts.append(f"🔥 중복 인기곡 ({overlap_cnt})")
                for p in TOTAL_DIGGING_POOLS:
                    if p in counts:
                        f_opts.append(f"{p} ({counts[p]})")

                fc1, fc2 = st.columns([4.5, 5.5], gap="small")
                with fc1:
                    picked_filter = st.selectbox(
                        "출처 필터",
                        options=f_opts,
                        label_visibility="collapsed",
                        key="pool_source_filter_box",
                    )
                with fc2:
                    kw_filter = st.text_input(
                        "결과 내 검색",
                        placeholder="결과 내 아티스트·곡명·레이블 필터링...",
                        label_visibility="collapsed",
                        key="pool_kw_filter_box",
                    ).strip().lower()

                filtered_pool_tracks = []
                for tr in all_pool_tracks:
                    if picked_filter.startswith("🔥"):
                        if tr.get("pool_count", 1) < 2:
                            continue
                    elif picked_filter != "전체":
                        p_name_only = picked_filter.rsplit(" (", 1)[0]
                        if p_name_only not in (tr.get("sources") or []):
                            continue
                    if kw_filter:
                        hay = f"{tr.get('title', '')} {tr.get('label', '')} {tr.get('genre', '')}".lower()
                        if kw_filter not in hay:
                            continue
                    filtered_pool_tracks.append(tr)

                total_p = len(filtered_pool_tracks)
                if total_p == 0:
                    st.info("조건에 맞는 트랙이 없습니다. BPM 범위를 조금 넓히거나 다른 장르/필터를 선택해보세요.")
                    return

                p_per_page = 30
                p_total_pages = max(1, (total_p - 1) // p_per_page + 1)
                if st.session_state.pool_page > p_total_pages:
                    st.session_state.pool_page = p_total_pages
                p_start = (st.session_state.pool_page - 1) * p_per_page
                p_items = filtered_pool_tracks[p_start:p_start + p_per_page]
                # Ensure every track on the visible page has reliable iTunes cover & preview (cached)
                enrich_tracks_with_itunes_media(p_items, max_workers=12)

                st.markdown(
                    f"<div class='bp-sec-head'><span>DJ POOL DIGGING</span> ({total_p} TRACKS) · [{st.session_state.active_format} MODE]</div>",
                    unsafe_allow_html=True,
                )

                with st.container(border=True):
                    for loc_idx, tr in enumerate(p_items):
                        g_idx = p_start + loc_idx
                        t_title = tr.get("title", "Unknown")
                        p_key = f"pool_{g_idx}_{abs(hash(t_title)) % 1000000}"
                        badges_html = _pool_badges_html(tr.get("sources"), tr.get("pool_count", 1))
                        if tr.get("bpm"):
                            badges_html += (
                                f"<span style='display:inline-block; font-family:\"JetBrains Mono\",monospace; font-size:11px; font-weight:800; "
                                f"color:{C_TEXT_MAIN}; background:{C_BG_SEC}; border:1px solid {C_BORDER}; "
                                f"border-radius:4px; padding:1px 6px; margin-right:4px; vertical-align:middle;'>🎚️ {tr['bpm']} BPM</span>"
                            )
                        elif tr.get("bpm_range_tag"):
                            badges_html += (
                                f"<span style='display:inline-block; font-family:\"JetBrains Mono\",monospace; font-size:11px; font-weight:700; "
                                f"color:{C_TEXT_SUB}; background:{C_BG_SEC}; border:1px solid {C_BORDER}; "
                                f"border-radius:4px; padding:1px 6px; margin-right:4px; vertical-align:middle;'>🎚️ {tr['bpm_range_tag']}</span>"
                            )
                        meta_bits = [b for b in [tr.get("label"), tr.get("genre"), tr.get("release_date"), tr.get("duration_str")] if b]
                        meta_line = " · ".join(meta_bits) if meta_bits else " · ".join(tr.get("match_notes") or [])
                        cov_u = tr.get("cover_url") or ""
                        if "dzcdn.net" in cov_u:
                            cov_u = ""
                        primary_src = (tr.get("sources") or ["Beatport"])[0]
                        p_col = _POOL_BADGE_COLORS.get(primary_src, C_ACCENT)
                        fallback_tile = (
                            f"<div style='width:44px; height:44px; border-radius:7px; margin-right:10px; flex-shrink:0; "
                            f"background:linear-gradient(135deg, {p_col}33, {C_BG_SEC}); border:1px solid {p_col}66; "
                            f"display:flex; align-items:center; justify-content:center; font-size:18px;'>🎧</div>"
                        )
                        if cov_u:
                            cov_html = (
                                f"<div style='width:44px; height:44px; border-radius:7px; margin-right:10px; flex-shrink:0; "
                                f"background:linear-gradient(135deg, {p_col}33, {C_BG_SEC}); border:1px solid {C_BORDER}; "
                                f"overflow:hidden; display:flex; align-items:center; justify-content:center; font-size:18px;'>"
                                f"<img src='{cov_u}' referrerpolicy='no-referrer' "
                                f"onerror=\"this.style.display='none'; this.parentNode.innerHTML='🎧';\" "
                                f"style='width:44px; height:44px; object-fit:cover; display:block;' /></div>"
                            )
                        else:
                            cov_html = fallback_tile

                        if split_mode:
                            st.markdown(
                                f"<div style='display:flex; align-items:center; margin-bottom:5px;'>"
                                f"{cov_html}"
                                f"<div style='min-width:0;'>"
                                f"<div style='margin-bottom:2px;'>{badges_html}</div>"
                                f"<div style='color:{C_TEXT_MAIN}; font-weight:700; font-size:13.5px; word-break:break-word;'>{t_title}</div>"
                                f"<div style='color:{C_TEXT_DARK}; font-size:11.5px;'>{meta_line}</div>"
                                f"</div></div>",
                                unsafe_allow_html=True,
                            )
                            pb1, pb2, pb3, pb4 = st.columns([1.05, 0.7, 0.95, 1.4])
                        else:
                            c_pinfo, c_pact = st.columns([5.8, 4.2], vertical_alignment="center")
                            with c_pinfo:
                                st.markdown(
                                    f"<div style='display:flex; align-items:center;'>"
                                    f"{cov_html}"
                                    f"<div style='min-width:0;'>"
                                    f"<div style='margin-bottom:3px;'>{badges_html}</div>"
                                    f"<div style='color:{C_TEXT_MAIN}; font-weight:700; font-size:14.5px;'>{t_title}</div>"
                                    f"<div style='color:{C_TEXT_DARK}; font-size:12.5px;'>{meta_line}</div>"
                                    f"</div></div>",
                                    unsafe_allow_html=True,
                                )
                            with c_pact:
                                pb1, pb2, pb3, pb4 = st.columns([1.05, 0.65, 1.0, 1.45])

                        with pb1:
                            if st.button("▶ Play", key=f"p_play_{p_key}", help="즉시 미리듣기 (DJ 풀 샘플 우선 · YouTube 풀버전 폴백)", use_container_width=True):
                                direct_prev = tr.get("preview_url")
                                if direct_prev:
                                    st.session_state.pool_active_preview = p_key
                                    st.session_state.pool_preview_url = direct_prev
                                    st.session_state.pool_preview_mime = "audio/mpeg"
                                    st.rerun(scope="fragment")
                                else:
                                    with st.spinner("미리듣기 연결 중..."):
                                        p_data, p_mime = resolve_ai_preview_stream(t_title)
                                        if p_data:
                                            st.session_state.pool_active_preview = p_key
                                            st.session_state.pool_preview_url = p_data
                                            st.session_state.pool_preview_mime = p_mime
                                            st.rerun(scope="fragment")
                                        else:
                                            st.warning("미리듣기 스트림을 찾지 못했습니다.")
                        with pb2:
                            ready_art_map = st.session_state.setdefault("ready_art_downloads", {})
                            if p_key in ready_art_map:
                                a_info = ready_art_map[p_key]
                                st.download_button(
                                    label="🖼️",
                                    data=a_info["bytes"],
                                    file_name=a_info["filename"],
                                    mime="image/jpeg",
                                    key=f"p_save_art_{p_key}",
                                    help="아트워크 이미지(.jpg) 기기에 저장",
                                    use_container_width=True,
                                )
                            else:
                                if st.button("🖼️", key=f"p_art_{p_key}", help="고화질 아트워크(.jpg) 단독 저장", use_container_width=True):
                                    with st.spinner("아트워크 검색 중..."):
                                        art_b = _fetch_cover_art_bytes(t_title, {"title": t_title}, fallback_thumb_url=cov_u)
                                        if art_b:
                                            if IS_DESKTOP and st.session_state.get("desktop_direct_save", True):
                                                saved_art = _save_standalone_artwork_to_folder(
                                                    art_b, t_title, st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR)
                                                )
                                                st.session_state.pool_dl_status[p_key] = f"🖼️ 아트워크 저장 완료: {os.path.basename(saved_art)}"
                                            else:
                                                safe_art = re.sub(r'[\\*?:"<>|/]', "", str(t_title or "artwork")).strip() or "artwork"
                                                ready_art_map[p_key] = {"bytes": art_b, "filename": f"{safe_art}.jpg"}
                                                st.session_state.pool_dl_status[p_key] = "🖼️ 아트워크 준비 완료! 위 [🖼️] 버튼을 눌러 저장하세요"
                                        else:
                                            st.session_state.pool_dl_status[p_key] = "⚠️ 아트워크 이미지를 찾지 못했습니다."
                                        st.rerun(scope="fragment")
                        with pb3:
                            if st.button("🔎 후보", key=f"p_cands_{p_key}", help="YouTube/SoundCloud에서 원하는 리믹스·버전 직접 선택", use_container_width=True):
                                st.session_state.pending_search_query = t_title
                                st.rerun(scope="fragment")
                        with pb4:
                            active_f = st.session_state.active_format
                            if p_key in st.session_state.get("ready_downloads", {}):
                                f_info = st.session_state.ready_downloads[p_key]
                                st.download_button(
                                    label=f"💾 저장 ({active_f})",
                                    data=f_info["bytes"],
                                    file_name=f_info["filename"],
                                    mime=f_info["mime"],
                                    key=f"p_save_dl_{p_key}",
                                    use_container_width=True,
                                )
                            else:
                                if st.button(f"⬇ {active_f} 추출", key=f"p_dl_{p_key}", help=f"풀버전 자동 매칭 후 {active_f} + 아트워크 추출", use_container_width=True):
                                    st.session_state[f"_trig_pool_dl_{p_key}"] = True

                        pool_prog_slot = st.empty()
                        if st.session_state.get(f"_trig_pool_dl_{p_key}"):
                            st.session_state[f"_trig_pool_dl_{p_key}"] = False
                            active_f = st.session_state.active_format
                            target_codec = _format_to_codec(active_f)
                            dl_prog = pool_prog_slot.progress(0.02, text="🔎 멀티 소스(YT Music · SC · Bandcamp · 무손실) 자동 매칭 중...")
                            try:
                                best_cands = _find_best_full_audio_candidates(t_title)
                                if not best_cands:
                                    pool_prog_slot.empty()
                                    st.session_state.pool_dl_status[p_key] = "⚠️ 자동 매칭 실패 — [🔎 후보] 버튼으로 직접 검색해보세요."
                                    st.rerun(scope="fragment")
                                clean_t, final_file_path, det, art_bytes = _extract_with_candidate_fallback(
                                    best_cands, target_codec, active_f, f"pool_{p_key}", st.session_state.local_dir, dl_prog
                                )
                                badge_html = _format_analysis_badge(det)
                                if os.path.exists(final_file_path):
                                    if IS_DESKTOP and st.session_state.get("desktop_direct_save", True):
                                        saved_path = save_to_desktop_folder(
                                            final_file_path, clean_t, target_codec,
                                            st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR)
                                        )
                                        art_note = ""
                                        if st.session_state.get("save_artwork_file", False) and art_bytes:
                                            if _save_artwork_next_to_audio(art_bytes, saved_path):
                                                art_note = " + 🖼️JPG"
                                        saved_name = os.path.basename(saved_path)
                                        st.session_state.pool_dl_status[p_key] = (
                                            f"✅ 폴더 저장 완료: {saved_name}{art_note} | {badge_html}" if badge_html else f"✅ 폴더 저장 완료: {saved_name}{art_note}"
                                        )
                                    else:
                                        with open(final_file_path, "rb") as f_bytes:
                                            file_bytes_data = f_bytes.read()
                                        st.session_state.ready_downloads[p_key] = {
                                            "bytes": file_bytes_data,
                                            "filename": f"{clean_t}.{target_codec}",
                                            "mime": _codec_to_mime(target_codec),
                                        }
                                        if st.session_state.get("save_artwork_file", False) and art_bytes:
                                            st.session_state.setdefault("ready_art_downloads", {})[p_key] = {
                                                "bytes": art_bytes,
                                                "filename": f"{clean_t}.jpg",
                                            }
                                        try: os.remove(final_file_path)
                                        except Exception: pass
                                        st.session_state.pool_dl_status[p_key] = (
                                            f"✅ 준비 완료! 위 [💾 저장]을 누르세요 | {badge_html}" if badge_html else f"✅ 준비 완료: {clean_t}.{target_codec}"
                                        )
                                else:
                                    st.session_state.pool_dl_status[p_key] = "⚠️ 추출된 파일을 찾을 수 없습니다."
                                dl_prog.progress(1.0, text="✅ 완료!")
                                pool_prog_slot.empty()
                                st.rerun(scope="fragment")
                            except Exception as ex:
                                pool_prog_slot.empty()
                                st.session_state.pool_dl_status[p_key] = f"⚠️ 추출 실패 (원인: {str(ex)})"
                                st.rerun(scope="fragment")

                        if p_key in st.session_state.pool_dl_status:
                            s_text = st.session_state.pool_dl_status[p_key]
                            c_code = C_SUCCESS if "완료" in s_text else C_DANGER
                            st.markdown(f"<div style='color:{c_code}; font-size:13.5px; font-weight:700; margin-top:4px; text-align:right;'>{s_text}</div>", unsafe_allow_html=True)

                        if st.session_state.get("pool_active_preview") == p_key and st.session_state.get("pool_preview_url"):
                            if st.session_state.get("pool_preview_mime"):
                                st.audio(st.session_state.pool_preview_url, format=st.session_state.pool_preview_mime, autoplay=True)
                            else:
                                st.audio(st.session_state.pool_preview_url, autoplay=True)

                        if loc_idx < len(p_items) - 1:
                            st.markdown(f"<hr style='margin:8px 0; border:none; border-top:1px solid {C_BORDER};'>", unsafe_allow_html=True)

                if p_total_pages > 1:
                    st.markdown(f"<br><div style='text-align:center; color:{C_TEXT_DARK}; font-weight:600; font-size:15px; margin-bottom:6px;'>SELECT PAGE</div>", unsafe_allow_html=True)
                    p_cols = st.columns(min(p_total_pages, 10))
                    for p_num in range(1, min(p_total_pages, 10) + 1):
                        with p_cols[p_num - 1]:
                            if st.button(f"• {p_num} •" if p_num == st.session_state.pool_page else f"{p_num}", key=f"pool_pg_{p_num}", use_container_width=True):
                                if p_num != st.session_state.pool_page:
                                    st.session_state.pool_page = p_num
                                    st.rerun(scope="fragment")
                return

            if IS_DESKTOP:
                sc_form_col, sc_clip_col = st.columns(
                    [7.4, 2.6] if not split_mode else [6.4, 3.6],
                    vertical_alignment="center",
                )
            else:
                sc_form_col = st.container()
                sc_clip_col = None

            with sc_form_col:
                with st.form(key='search_form'):
                    user_input = st.text_input("Search", label_visibility="collapsed", placeholder="곡명, 아티스트 또는 YouTube · SoundCloud · Bandcamp · Hearthis · Deezer · Qobuz · Tidal 링크...", autocomplete="off", key="search_input_value")
                    submit_button = st.form_submit_button(label="Search")

            if sc_clip_col is not None:
                with sc_clip_col:
                    if st.button("📋 클립보드 바로 검색", type="primary", use_container_width=True, key="btn_clipboard_search", help="Soundeo 등에서 복사(Ctrl+C)한 곡 제목을 자동으로 정리해 즉시 검색합니다. (Soundeo 재생 유지)"):
                        clip_q = read_clipboard_track_query()
                        if clip_q:
                            st.session_state.pending_search_query = clip_q
                            st.rerun(scope="fragment")
                        else:
                            st.warning("클립보드에 복사된 텍스트가 없습니다.")

            # 멀티 음원 검색 소스 선택 바 (1~3단계 통합)
            sel_src_pills = st.pills(
                "검색 음원 소스",
                options=ALL_PUBLIC_SEARCH_SOURCES,
                selection_mode="multi",
                default=[s for s in st.session_state.get("search_sources", DEFAULT_SEARCH_SOURCES) if s in ALL_PUBLIC_SEARCH_SOURCES],
                key="search_sources_pills",
                label_visibility="collapsed",
            )
            if sel_src_pills is not None and list(sel_src_pills) != list(st.session_state.get("search_sources", DEFAULT_SEARCH_SOURCES)):
                st.session_state.search_sources = list(sel_src_pills) or list(DEFAULT_SEARCH_SOURCES)
                save_desktop_settings()

            _s3_badges = []
            _cur_s3_cfg = _get_source_runtime_cfg()
            if _cur_s3_cfg.get("slskd_enabled"):
                _s3_badges.append("⚡ Soulseek(slskd) 활성")
            if _cur_s3_cfg.get("deezer_enabled") and _cur_s3_cfg.get("deezer_arl"):
                _s3_badges.append("🟣 Deezer HiFi 활성")
            if _cur_s3_cfg.get("yt_cookies_file") or _cur_s3_cfg.get("yt_browser_cookies"):
                _c_lbl = "cookies.txt" if _cur_s3_cfg.get("yt_cookies_file") else _cur_s3_cfg.get("yt_browser_cookies")
                _s3_badges.append(f"🍪 쿠키 우회({_c_lbl})")
            if _s3_badges:
                st.caption(" · ".join(_s3_badges))

            do_search = submit_button or st.session_state.get('auto_search', False)
            if do_search:
                st.session_state.auto_search = False
                if st.session_state.search_input_value:
                    st.session_state.search_query = st.session_state.search_input_value
                    user_input = st.session_state.search_input_value.strip()
                    st.session_state.page = 1
                    st.session_state.download_queue = []
                    st.session_state.download_status = {}
                    cfg_search = _get_source_runtime_cfg()
                    active_sources = st.session_state.get("search_sources") or list(DEFAULT_SEARCH_SOURCES)
                    with st.spinner("멀티 소스에서 음원 검색 중... (YT · SC · Bandcamp · Hearthis · 무손실)"):
                        if user_input.startswith(("http://", "https://")):
                            _pool_q, _pool_name = extract_query_from_dj_pool_url(user_input)
                            if _pool_name:
                                if _pool_q:
                                    st.info(f"🔎 {_pool_name} 링크에서 곡명 자동 추출: **{_pool_q}** → 멀티 소스 음원 매칭 검색")
                                    filtered_entries = search_all_sources(_pool_q, enabled_sources=active_sources, runtime_cfg=cfg_search)
                                else:
                                    st.warning(f"{_pool_name} 목록/메인 주소에서는 개별 곡명을 추출할 수 없습니다. 개별 트랙 URL이나 곡명을 복사해 검색해주세요.")
                                    filtered_entries = []
                            else:
                                filtered_entries = fetch_direct_url(user_input)
                        else:
                            filtered_entries = search_all_sources(user_input, enabled_sources=active_sources, runtime_cfg=cfg_search)

                        st.session_state.search_results = filtered_entries
                        st.session_state.active_preview = None
                        st.session_state.preview_url = None
                        st.session_state.preview_mime = None
                else:
                    st.warning("Please enter a search query!")
        else:
            # 북마크 백업 및 복원 영역 (클라우드 초기화 대비)
            with st.expander("💾 북마크 백업 및 복원 (내 기기에 보관용)"):
                c_bm_ex, c_bm_im = st.columns(2)
                with c_bm_ex:
                    bm_json = json.dumps(st.session_state.bookmarks, ensure_ascii=False, indent=4)
                    st.download_button("📥 북마크 JSON 파일로 백업", data=bm_json, file_name="my_bookmarks.json", mime="application/json", use_container_width=True)
                with c_bm_im:
                    up_bm = st.file_uploader("📤 백업한 북마크 JSON 불러오기", type=["json"], label_visibility="collapsed")
                    if up_bm:
                        try:
                            loaded_bms = json.load(up_bm)
                            if isinstance(loaded_bms, list):
                                st.session_state.bookmarks = loaded_bms
                                save_bookmarks(loaded_bms)
                                st.success("북마크 복원 완료!")
                                st.rerun(scope="app")
                        except Exception:
                            st.error("올바른 JSON 파일이 아닙니다.")

        active_list = st.session_state.search_results if st.session_state.current_view == "Search" else st.session_state.bookmarks
        total_tracks = len(active_list)
        
        if total_tracks == 0:
            if st.session_state.current_view == "Bookmarks":
                st.markdown(f"<div style='text-align: center; color: {C_TEXT_DARK}; font-size:15px; font-weight:600; margin-top:20px;'>⭐ 저장된 북마크가 없습니다. 검색에서 원하는 곡을 Star 해보세요!</div>", unsafe_allow_html=True)
                
            quotes = [
                ("One good thing about music, when it hits you, you feel no pain.", "음악의 가장 좋은 점은, 창문 밖으로 내동댕이쳐져도 음악이 있다면 상처받지 않는다는 것이다.", "Bob Marley"),
                ("Without music, life would be a mistake.", "음악이 없다면, 삶은 하나의 오류일 것이다.", "Friedrich Nietzsche"),
                ("A DJ is someone who plays music, but a great DJ is someone who creates a journey.", "DJ는 음악을 트는 사람이지만, 위대한 DJ는 사람들을 새로운 여정으로 이끄는 사람이다.", "Tiësto"),
                ("I just want to make people dance.", "나는 그저 사람들을 춤추게 만들고 싶을 뿐이다.", "Avicii"),
                ("Music is the answer to your problems.", "음악은 당신이 가진 문제들의 해답이다.", "Frankie Knuckles"),
                ("Techno is everything you haven't imagined yet.", "테크노는 당신이 아직 상상하지 못한 모든 것이다.", "Jeff Mills"),
                ("Music is the universal language of mankind.", "음악은 인류의 보편적인 언어다.", "Henry Wadsworth Longfellow"),
                ("The music sounds better with you.", "음악은 당신과 함께할 때 훨씬 더 좋게 들린다.", "Stardust"),
                ("My job is to bring joy to people through music.", "내 직업은 음악을 통해 사람들에게 기쁨을 주는 것이다.", "Carl Cox"),
                ("Where words fail, music speaks.", "말이 소용없는 곳에서, 음악이 말하기 시작한다.", "Hans Christian Andersen")
            ]
            
            q_en, q_ko, a = random.choice(quotes)
            st.markdown(f'''
            <div style="display: flex; flex-direction: column; align-items: center; justify-content: center; height: 42vh; opacity: 0.72;">
                <div style="font-size: 20px; font-weight: 700; color: {C_TEXT_MUTED}; font-style: italic; text-align: center; max-width: 760px; word-break: keep-all; line-height: 1.5;">"{q_en}"</div>
                <div style="font-size: 15px; font-weight: 600; color: {C_TEXT_DARK}; text-align: center; margin-top: 12px; max-width: 760px; word-break: keep-all; line-height: 1.6;">{q_ko}</div>
                <div style="font-size: 14px; font-weight: 800; color: {C_ACCENT}; margin-top: 20px; letter-spacing: 1px;">— {a}</div>
            </div>
            ''', unsafe_allow_html=True)
            
        elif total_tracks > 0:
            items_per_page = 50
            total_pages = max(1, (total_tracks - 1) // items_per_page + 1)
            if st.session_state.page > total_pages: st.session_state.page = total_pages

            title_prefix = "SEARCH RESULTS" if st.session_state.current_view == "Search" else "BOOKMARKS"
            st.markdown(f"<div class='bp-sec-head'><span>{title_prefix}</span> ({total_tracks} TRACKS) · [{st.session_state.active_format} MODE]</div>", unsafe_allow_html=True)

            start_idx = (st.session_state.page - 1) * items_per_page
            end_idx = min(start_idx + items_per_page, total_tracks)
            page_items = active_list[start_idx:end_idx]

            with st.container(border=True):
                if not split_mode:
                    th_info, th_meta, th_act = st.columns([4, 3, 5])
                    th_info.markdown(f"<span style='color:{C_TEXT_DARK}; font-size:11px; font-weight:800; letter-spacing:0.08em;'>TRACK / UPLOADER</span>", unsafe_allow_html=True)
                    th_meta.markdown(f"<span style='color:{C_TEXT_DARK}; font-size:11px; font-weight:800; letter-spacing:0.08em;'>SIZE &nbsp;·&nbsp; QUALITY &nbsp;·&nbsp; LENGTH</span>", unsafe_allow_html=True)
                    th_act.markdown(f"<span style='color:{C_TEXT_DARK}; font-size:11px; font-weight:800; letter-spacing:0.08em;'>ACTIONS</span>", unsafe_allow_html=True)
                    st.markdown(f"<hr style='margin:6px 0 10px 0; border:none; border-top:1px solid {C_BORDER};'>", unsafe_allow_html=True)

                for local_i, video in enumerate(page_items):
                    i = start_idx + local_i
                    dl_key = f"{st.session_state.current_view}_{i}_{video.get('id', uuid.uuid4().hex[:6])}"
                    duration = video.get('duration')
                    time_str = f"{int(duration) // 60}:{int(duration) % 60:02d}" if duration else "미상"
                    size_str = _estimate_size_mb(duration, st.session_state.active_format)
                    platform = video.get('platform', 'Unknown')
                    platform_html, q_badge_html = _platform_badge_html(platform, video.get('quality_hint', ''))

                    if split_mode:
                        st.markdown(
                            f"<div style='margin-bottom:4px;'>{platform_html}"
                            f"<span style='color:{C_TEXT_MAIN}; font-weight:700; font-size:13.5px;'>{video.get('title')}</span>{q_badge_html} "
                            f"<span class='format-badge'>{st.session_state.active_format}</span><br>"
                            f"<span style='color:{C_TEXT_DARK}; font-size:12px; margin-left:24px;'>{video.get('uploader', '정보 없음')} · {time_str} · {size_str}</span></div>",
                            unsafe_allow_html=True,
                        )
                        b1, b2, b_art, b3 = st.columns([1.05, 0.72, 0.72, 1.55])
                    else:
                        col_info, col_meta, col_actions = st.columns([4, 3, 5])
                        with col_info:
                            st.markdown(f"{platform_html}<span style='color: {C_TEXT_MAIN}; font-weight: 600;'>{video.get('title')}</span>{q_badge_html} <span class='format-badge'>{st.session_state.active_format}</span>", unsafe_allow_html=True)
                            st.markdown(f"<span style='color: {C_TEXT_DARK}; font-size: 14px; margin-left: 26px;'>{video.get('uploader', '정보 없음')}</span>", unsafe_allow_html=True)
                        with col_meta:
                            m1, m2, m3 = st.columns(3)
                            with m1: st.markdown(f"<div class='meta-pill'>{size_str}</div>", unsafe_allow_html=True)
                            with m2: st.markdown(f"<div class='meta-pill'>{_format_quality_label(st.session_state.active_format)}</div>", unsafe_allow_html=True)
                            with m3: st.markdown(f"<div class='meta-pill'>{time_str}</div>", unsafe_allow_html=True)
                        with col_actions:
                            b1, b2, b_art, b3 = st.columns([1.15, 1.05, 0.65, 1.45])

                    with b1:
                        if st.button("▶ Play", key=f"preview_{dl_key}", help="Instant Preview", use_container_width=True):
                            with st.spinner("미리듣기 스트림 준비 중..."):
                                try:
                                    p_data, p_mime = resolve_playable_preview(video['url'], platform, track_item=video)
                                    if p_data:
                                        st.session_state.active_preview = i
                                        st.session_state.preview_url = p_data
                                        st.session_state.preview_mime = p_mime
                                        st.rerun(scope="fragment")
                                    else:
                                        st.warning("재생 가능한 스트림을 찾지 못했습니다.")
                                except Exception:
                                    st.warning("Preview unavailable.")
                    with b2:
                        is_bm = any(b['url'] == video['url'] for b in st.session_state.bookmarks)
                        if st.button("🌟" if (split_mode and is_bm) else ("⭐" if split_mode else ("🌟 Starred" if is_bm else "⭐ Star")), key=f"bm_{dl_key}", use_container_width=True):
                            if is_bm: st.session_state.bookmarks = [b for b in st.session_state.bookmarks if b['url'] != video['url']]
                            else: st.session_state.bookmarks.append(video)
                            save_bookmarks(st.session_state.bookmarks)
                            st.rerun(scope="fragment")
                    with b_art:
                        ready_art_map = st.session_state.setdefault("ready_art_downloads", {})
                        if dl_key in ready_art_map:
                            a_info = ready_art_map[dl_key]
                            st.download_button(
                                label="🖼️",
                                data=a_info["bytes"],
                                file_name=a_info["filename"],
                                mime="image/jpeg",
                                key=f"save_art_main_{dl_key}",
                                help="아트워크 이미지(.jpg) 기기에 저장",
                                use_container_width=True,
                            )
                        else:
                            if st.button("🖼️", key=f"art_{dl_key}", help="고화질 아트워크(.jpg) 다운로드", use_container_width=True):
                                with st.spinner("아트워크 검색 중..."):
                                    v_title_raw = video.get("title", "artwork")
                                    art_b = _fetch_cover_art_bytes(v_title_raw, video, fallback_thumb_url=video.get("thumbnail", ""))
                                    if art_b:
                                        if IS_DESKTOP and st.session_state.get("desktop_direct_save", True):
                                            saved_art = _save_standalone_artwork_to_folder(
                                                art_b, v_title_raw, st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR)
                                            )
                                            st.session_state.download_status[i] = f"🖼️ 아트워크 저장 완료: {os.path.basename(saved_art)}"
                                        else:
                                            safe_art = re.sub(r'[\\*?:"<>|/]', "", str(v_title_raw or "artwork")).strip() or "artwork"
                                            ready_art_map[dl_key] = {"bytes": art_b, "filename": f"{safe_art}.jpg"}
                                            st.session_state.download_status[i] = "🖼️ 아트워크 준비 완료! 위 [🖼️] 버튼을 눌러 저장하세요"
                                    else:
                                        st.session_state.download_status[i] = "⚠️ 아트워크 이미지를 찾지 못했습니다."
                                    st.rerun(scope="fragment")
                    with b3:
                        active_f = st.session_state.active_format
                        if dl_key in st.session_state.get('ready_downloads', {}):
                            f_info = st.session_state.ready_downloads[dl_key]
                            st.download_button(
                                label=f"💾 기기에 저장 ({active_f})",
                                data=f_info['bytes'],
                                file_name=f_info['filename'],
                                mime=f_info['mime'],
                                key=f"save_btn_main_{dl_key}",
                                use_container_width=True
                            )
                        else:
                            if st.button(f"⬇ {active_f} 추출", key=f"dl_{dl_key}", use_container_width=True):
                                st.session_state[f"_trig_main_dl_{dl_key}"] = True

                    main_prog_slot = st.empty()
                    if st.session_state.get(f"_trig_main_dl_{dl_key}"):
                        st.session_state[f"_trig_main_dl_{dl_key}"] = False
                        active_f = st.session_state.active_format
                        target_codec = _format_to_codec(active_f)
                        if i not in st.session_state.download_queue: st.session_state.download_queue.append(i)
                        dl_prog = main_prog_slot.progress(0.0, text="⏳ 오디오 추출 준비 중...")
                        try:
                            clean_t, final_file_path, det, art_bytes = _extract_audio_with_progress(
                                video, target_codec, active_f, f"main_{dl_key}", st.session_state.local_dir, dl_prog
                            )
                            badge_html = _format_analysis_badge(det)
                            if os.path.exists(final_file_path):
                                if IS_DESKTOP and st.session_state.get("desktop_direct_save", True):
                                    saved_path = save_to_desktop_folder(
                                        final_file_path, clean_t, target_codec,
                                        st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR)
                                    )
                                    art_note = ""
                                    if st.session_state.get("save_artwork_file", False) and art_bytes:
                                        if _save_artwork_next_to_audio(art_bytes, saved_path):
                                            art_note = " + 🖼️JPG"
                                    saved_name = os.path.basename(saved_path)
                                    st.session_state.download_status[i] = (
                                        f"✅ 폴더 저장 완료: {saved_name}{art_note} | {badge_html}" if badge_html else f"✅ 폴더 저장 완료: {saved_name}{art_note}"
                                    )
                                else:
                                    with open(final_file_path, "rb") as f_bytes:
                                        file_bytes_data = f_bytes.read()
                                    st.session_state.ready_downloads[dl_key] = {
                                        "bytes": file_bytes_data,
                                        "filename": f"{clean_t}.{target_codec}",
                                        "mime": _codec_to_mime(target_codec)
                                    }
                                    if st.session_state.get("save_artwork_file", False) and art_bytes:
                                        st.session_state.setdefault("ready_art_downloads", {})[dl_key] = {
                                            "bytes": art_bytes,
                                            "filename": f"{clean_t}.jpg"
                                        }
                                    try: os.remove(final_file_path)
                                    except: pass
                                    st.session_state.download_status[i] = (
                                        f"✅ 준비 완료! 아래 [💾 기기에 저장]을 누르세요 | {badge_html}" if badge_html else f"✅ 준비 완료: {clean_t}.{target_codec}"
                                    )
                            else:
                                st.session_state.download_status[i] = "⚠️ 추출된 파일을 찾을 수 없습니다."
                            dl_prog.progress(1.0, text="✅ 완료!")
                            main_prog_slot.empty()
                            st.rerun(scope="fragment")
                        except Exception as ex:
                            main_prog_slot.empty()
                            st.session_state.download_status[i] = f"⚠️ 추출 실패 (원인: {str(ex)})"
                            st.rerun(scope="fragment")

                    if i in st.session_state.download_status:
                        s_text = st.session_state.download_status[i]
                        c_code = C_SUCCESS if "완료" in s_text else (C_ACCENT_HOVER if "추출" in s_text else C_DANGER)
                        st.markdown(f"<div style='color: {c_code}; font-size: 14px; font-weight: 700; margin-top: 4px; text-align: right;'>{s_text}</div>", unsafe_allow_html=True)
                    if st.session_state.active_preview == i and st.session_state.preview_url:
                        if st.session_state.get("preview_mime"):
                            st.audio(st.session_state.preview_url, format=st.session_state.preview_mime, autoplay=True)
                        else:
                            st.audio(st.session_state.preview_url, autoplay=True)
                    if local_i < len(page_items) - 1:
                        st.markdown(f"<hr style='margin: 8px 0; border: none; border-top: 1px solid {C_BORDER};'>", unsafe_allow_html=True)

            if total_pages > 1:
                st.markdown(f"<br><div style='text-align: center; color: {C_TEXT_DARK}; font-weight: 600; font-size: 16px; margin-bottom: 6px;'>SELECT PAGE</div>", unsafe_allow_html=True)
                page_cols = st.columns(total_pages)
                for p in range(1, total_pages + 1):
                    with page_cols[p - 1]:
                        if st.button(f"• {p} •" if p == st.session_state.page else f"{p}", key=f"bp_{st.session_state.current_view}_{p}", use_container_width=True):
                            if p != st.session_state.page:
                                st.session_state.page = p
                                st.rerun(scope="fragment")

    if is_split:
        _SOUNDEO_GENRES = [
            ("", "🎛️ 전체 장르 (All Genres)"),
            ("95", "140 / Deep Dubstep / Grime"),
            ("102", "African"),
            ("89", "Afro House"),
            ("98", "Amapiano"),
            ("100", "Ambient / Experimental"),
            ("85", "Bass / Club"),
            ("91", "Bass House"),
            ("79", "Big Room"),
            ("101", "Brazilian Funk"),
            ("9", "Breaks / Breakbeat / UK Bass"),
            ("103", "Caribbean"),
            ("104", "Country"),
            ("39", "Dance / Pop"),
            ("12", "Deep House"),
            ("16", "DJ Tools"),
            ("63", "Downtempo"),
            ("1", "Drum & Bass"),
            ("18", "Dubstep"),
            ("94", "Electro (Classic / Detroit / Modern)"),
            ("17", "Electro House"),
            ("3", "Electronica"),
            ("40", "Funk / Soul / Disco"),
            ("81", "Funky House"),
            ("65", "Future House"),
            ("49", "Glitch Hop"),
            ("8", "Hard Dance / Hardcore"),
            ("2", "Hard Techno"),
            ("105", "Hip-Hop"),
            ("5", "House"),
            ("37", "Indie Dance"),
            ("112", "Indie Tech"),
            ("97", "Jackin House"),
            ("106", "Latin"),
            ("111", "Latin Electronic"),
            ("80", "Leftfield House & Techno"),
            ("90", "Melodic House & Techno"),
            ("14", "Minimal / Deep Tech"),
            ("50", "Nu Disco / Disco"),
            ("93", "Organic House"),
            ("107", "Pop"),
            ("15", "Progressive House"),
            ("13", "Psy-Trance"),
            ("108", "R&B"),
            ("41", "Reggae / Dancehall / Dub"),
            ("109", "Rock"),
            ("11", "Tech House"),
            ("6", "Techno (Peak Time / Driving)"),
            ("92", "Techno (Raw / Deep / Hypnotic)"),
            ("7", "Trance"),
            ("99", "Trance (Raw / Deep / Hypnotic)"),
            ("87", "Trap / Future Bass"),
            ("38", "Trap / Wave"),
            ("86", "UK Garage / Bassline"),
        ]
        _sd_id_to_lbl = {gid: lbl for gid, lbl in _SOUNDEO_GENRES}
        _sd_lbl_to_id = {lbl: gid for gid, lbl in _SOUNDEO_GENRES}
        _sd_labels = [lbl for _, lbl in _SOUNDEO_GENRES]

        _cur_sd_url = st.session_state.get("soundeo_url", "https://soundeo.com/")
        _parsed_sd = urllib.parse.urlparse(_cur_sd_url)
        _qs_sd = urllib.parse.parse_qs(_parsed_sd.query)
        _cur_is_tracks = "/list/tracks" in _parsed_sd.path
        _cur_is_avail = _cur_is_tracks and (_qs_sd.get("availableFilter", ["0"])[0] == "1")
        _cur_gid = _qs_sd.get("genreFilter", [""])[0] if _cur_is_tracks else ""
        _cur_genre_lbl = _sd_id_to_lbl.get(_cur_gid, _sd_labels[0])

        def _build_soundeo_tracks_url(avail_only: bool, genre_id: str) -> str:
            av = "1" if avail_only else "0"
            if genre_id:
                return f"https://soundeo.com/list/tracks?availableFilter={av}&genreFilter={genre_id}"
            return f"https://soundeo.com/list/tracks?availableFilter={av}"

        def _on_soundeo_genre_change():
            picked_lbl = st.session_state.get("sd_genre_picker", _sd_labels[0])
            picked_gid = _sd_lbl_to_id.get(picked_lbl, "")
            new_u = _build_soundeo_tracks_url(_cur_is_avail, picked_gid)
            st.session_state.soundeo_url = new_u
            st.session_state._sd_genre_synced_url = new_u

        split_left, split_right = st.columns([6.1, 3.9], gap="medium")
        with split_left:
            st.markdown("<div class='bp-sec-head' style='margin-top:0; margin-bottom:8px;'><span>SOUNDEO / WEB</span> LIVE DIGGING BROWSER · 무중단 재생</div>", unsafe_allow_html=True)
            sd_b1, sd_b2, sd_b3, sd_b4, sd_b5 = st.columns([0.95, 1.25, 1.2, 1.45, 1.35])
            if sd_b1.button("🏠 Home", key="sd_go_home", use_container_width=True):
                st.session_state.soundeo_url = "https://soundeo.com/"
                st.rerun()
            if sd_b2.button(
                "✅ Available",
                type="primary" if _cur_is_avail else "secondary",
                key="sd_go_avail",
                use_container_width=True,
                help="현재 선택한 장르에서 다운로드 가능한(Available) 트랙만 봅니다",
            ):
                st.session_state.soundeo_url = _build_soundeo_tracks_url(True, _cur_gid)
                st.rerun()
            if sd_b3.button(
                "🔥 All Tracks",
                type="primary" if (_cur_is_tracks and not _cur_is_avail) else "secondary",
                key="sd_go_top",
                use_container_width=True,
                help="현재 선택한 장르의 전체 트랙 리스트를 봅니다",
            ):
                st.session_state.soundeo_url = _build_soundeo_tracks_url(False, _cur_gid)
                st.rerun()
            if sd_b4.button("📋 URL 붙여넣기", key="sd_paste_url", use_container_width=True, help="복사한 크롬 북마크/사이트 주소를 바로 엽니다"):
                _pasted_u = normalize_browser_url(read_clipboard_raw())
                if _pasted_u:
                    st.session_state.soundeo_url = _pasted_u
                    st.rerun()
                else:
                    st.toast("클립보드에 웹 주소(URL)가 없습니다.")
            if sd_b5.button("🪟 크롬 50:50", key="sd_pop_dual", use_container_width=True, help="Soundeo 로그인·정식 다운로드가 필요할 때 실제 크롬 좌우 50:50 창으로 엽니다"):
                launch_side_by_side_soundeo(st.session_state.soundeo_url)
                st.session_state.soundeo_split = False
                st.rerun()

            if st.session_state.get("_sd_genre_synced_url") != st.session_state.soundeo_url:
                st.session_state.sd_genre_picker = _cur_genre_lbl
                st.session_state._sd_genre_synced_url = st.session_state.soundeo_url
            if st.session_state.get("_inline_url_synced") != st.session_state.soundeo_url:
                st.session_state.sd_inline_url_bar = st.session_state.soundeo_url
                st.session_state._inline_url_synced = st.session_state.soundeo_url

            g_col, u_bar1, u_bar2 = st.columns([3.5, 5.1, 1.4], vertical_alignment="center")
            with g_col:
                st.selectbox(
                    "Soundeo 장르",
                    options=_sd_labels,
                    label_visibility="collapsed",
                    key="sd_genre_picker",
                    on_change=_on_soundeo_genre_change,
                    help="Soundeo 공식 53개 장르 중 원하는 장르를 선택하면 해당 장르 트랙 리스트로 바로 이동합니다.",
                )
            with u_bar1:
                _typed_url = st.text_input(
                    "URL",
                    label_visibility="collapsed",
                    placeholder="크롬 북마크 주소 또는 사이트 URL 붙여넣기 (예: https://soundeo.com/...)",
                    key="sd_inline_url_bar",
                )
            with u_bar2:
                if st.button("이동", key="sd_go_typed_url", use_container_width=True):
                    _norm_t = normalize_browser_url(_typed_url)
                    if _norm_t:
                        st.session_state.soundeo_url = _norm_t
                        st.rerun()

            st.markdown(
                f"<div style='font-size:12px; color:{C_TEXT_MUTED}; margin:-4px 0 6px 2px;'>"
                f"💡 <b>Soundeo 로그인·정식 다운로드</b>는 <b>[🪟 크롬 50:50]</b> 버튼을 사용하세요 "
                f"(앱 내부 분할 화면은 크롬 보안 정책상 로그인 쿠키가 차단됩니다).</div>",
                unsafe_allow_html=True,
            )

            st.components.v1.iframe(st.session_state.soundeo_url, height=820, scrolling=True)
        with split_right:
            _render_search_right_pane(True)
    else:
        _render_search_right_pane(False)