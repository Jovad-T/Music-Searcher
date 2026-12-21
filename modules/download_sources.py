"""Multi-source resilient search & audio download engine for Music Searcher.

Stage 1: Hardened YouTube / YouTube Music / SoundCloud (yt-dlp player_client fallback,
         JS runtime auto-detection, browser cookie & cookies.txt support, official Topic/VEVO support).
Stage 2: Additional public audio sources (Bandcamp, Hearthis.at, Mixcloud, Dailymotion, Bilibili).
Stage 3: Lossless / high-quality DJ sources (Soulseek via slskd REST API, Deezer HiFi/320k direct ARL,
         and streamrip CLI bridge for Qobuz / Tidal / Deezer URLs).
"""

import concurrent.futures
import hashlib
import html as _html
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import uuid

import requests
import yt_dlp

from modules.storage import SUBPROCESS_FLAGS

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
)
_HTTP_HEADERS = {"User-Agent": _USER_AGENT, "Accept-Language": "en-US,en;q=0.9,ko;q=0.8"}

AUDIO_FILE_EXTS = {".flac", ".aiff", ".aif", ".wav", ".mp3", ".m4a", ".alac", ".ogg", ".opus"}
LOSSLESS_EXTS = {".flac", ".aiff", ".aif", ".wav", ".alac"}

BROWSER_COOKIE_CHOICES = {
    "": "사용 안 함 (기본)",
    "chrome": "Google Chrome",
    "edge": "Microsoft Edge",
    "brave": "Brave",
    "firefox": "Firefox",
    "safari": "Safari (macOS)",
    "opera": "Opera",
    "vivaldi": "Vivaldi",
}

PLATFORM_COLORS = {
    "YouTube": "#FF3B30",
    "YouTube Music": "#FF2D55",
    "SoundCloud": "#FF8C2E",
    "Bandcamp": "#1DA0C3",
    "Hearthis": "#00D4FF",
    "Mixcloud": "#5000FF",
    "Dailymotion": "#00AEEF",
    "Bilibili": "#FB7299",
    "Soulseek": "#01FF95",
    "Deezer": "#A238FF",
    "Qobuz": "#0070F3",
    "Tidal": "#00FFFF",
}


def _track_tokens(text):
    return set(re.findall(r"[a-z0-9가-힣]{2,}", str(text or "").lower()))


def get_ytdlp_js_opts():
    """Detect available JS runtime (deno > node > bun > qjs) for yt-dlp YouTube EJS solver."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    extra_bins = [
        os.path.join(base_dir, "bin"),
        os.path.join(base_dir, "build", "stage", "bin"),
    ]
    for rt_name, exe_names in (
        ("deno", ("deno", "deno.exe")),
        ("node", ("node", "node.exe")),
        ("bun", ("bun", "bun.exe")),
        ("quickjs", ("qjs", "qjs.exe")),
    ):
        found = shutil.which(exe_names[0])
        if not found:
            for bdir in extra_bins:
                for ex in exe_names:
                    cand = os.path.join(bdir, ex)
                    if os.path.isfile(cand):
                        found = cand
                        break
                if found:
                    break
        if found:
            return {
                "js_runtimes": {rt_name: {"path": found}},
                "remote_components": ["ejs:github"],
            }
    return {}


def get_ytdlp_cookie_opts(runtime_cfg=None):
    """Build yt-dlp cookie options from cookies.txt file or local browser."""
    cfg = runtime_cfg or {}
    cfile = str(cfg.get("yt_cookies_file") or "").strip()
    if cfile and os.path.isfile(cfile):
        return {"cookiefile": cfile}
    browser = str(cfg.get("yt_browser_cookies") or "").strip().lower()
    if browser in ("chrome", "edge", "brave", "firefox", "safari", "opera", "vivaldi"):
        return {"cookiesfrombrowser": (browser,)}
    return {}


def _is_cookie_error(err_text):
    low = str(err_text or "").lower()
    return any(
        tok in low
        for tok in (
            "could not copy",
            "cookie database",
            "dpapi",
            "failed to decrypt",
            "cookies",
            "permission denied",
            "sqlite",
            "keyring",
        )
    )


def detect_platform_from_url(url):
    u = str(url or "").lower()
    if "music.youtube.com" in u:
        return "YouTube Music"
    if "youtube.com" in u or "youtu.be" in u:
        return "YouTube"
    if "soundcloud.com" in u or "sndcdn.com" in u:
        return "SoundCloud"
    if "bandcamp.com" in u:
        return "Bandcamp"
    if "hearthis.at" in u:
        return "Hearthis"
    if "mixcloud.com" in u:
        return "Mixcloud"
    if "dailymotion.com" in u or "dai.ly" in u:
        return "Dailymotion"
    if "bilibili.com" in u or "b23.tv" in u:
        return "Bilibili"
    if "deezer.com" in u or "deezer.page.link" in u:
        return "Deezer"
    if "qobuz.com" in u:
        return "Qobuz"
    if "tidal.com" in u:
        return "Tidal"
    return "YouTube"


def build_youtube_attempts(base_opts, runtime_cfg=None, include_js=True):
    """Build ordered yt-dlp option dicts with correct `player_client` key and automatic fallback."""
    js_opts = get_ytdlp_js_opts() if include_js else {}
    cookie_opts = get_ytdlp_cookie_opts(runtime_cfg)
    attempts = []

    def _mk(extra, use_cookies=False, use_js=True):
        d = dict(base_opts)
        if use_js and js_opts:
            d.update(js_opts)
        if use_cookies and cookie_opts:
            d.update(cookie_opts)
        if extra:
            d.update(extra)
        return d

    if cookie_opts:
        # 1a. Authenticated default (uses yt-dlp's latest authed clients: tv_downgraded, web, web_music)
        attempts.append((True, _mk({}, use_cookies=True, use_js=True)))
        # 1b. Authenticated explicit fallback
        attempts.append((
            True,
            _mk({"extractor_args": {"youtube": {"player_client": ["tv_downgraded", "web_safari", "mweb"]}}}, use_cookies=True, use_js=True),
        ))

    # 2. Unauthenticated default (tv_samsung, visionos + JS runtime)
    attempts.append((False, _mk({}, use_cookies=False, use_js=True)))
    # 3. Unauthenticated multi-client fallback (avoids broken ios PO-token-only paths first)
    attempts.append((
        False,
        _mk({"extractor_args": {"youtube": {"player_client": ["tv_downgraded", "android_vr", "web_safari", "mweb"]}}}, use_cookies=False, use_js=True),
    ))
    # 4. Last-resort client set
    attempts.append((
        False,
        _mk({"extractor_args": {"youtube": {"player_client": ["android_vr", "tv", "ios", "web_embedded"]}}}, use_cookies=False, use_js=False),
    ))
    return attempts


def extract_ytdlp_resilient(url, base_opts, download=True, runtime_cfg=None):
    """Run yt-dlp extract_info with multi-client + cookie-error fallback."""
    platform = detect_platform_from_url(url)
    is_yt = platform in ("YouTube", "YouTube Music")
    cookie_opts = get_ytdlp_cookie_opts(runtime_cfg)

    if is_yt:
        attempts = build_youtube_attempts(base_opts, runtime_cfg=runtime_cfg, include_js=True)
    else:
        attempts = []
        if cookie_opts:
            d_auth = dict(base_opts)
            d_auth.update(cookie_opts)
            attempts.append((True, d_auth))
        attempts.append((False, dict(base_opts)))

    last_err = None
    skip_cookie_attempts = False
    for uses_cookie, opts in attempts:
        if uses_cookie and skip_cookie_attempts:
            continue
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=download)
                if not info:
                    continue
                if download and "entries" in info and info["entries"]:
                    info = info["entries"][0]
                fpath = ydl.prepare_filename(info) if download else None
                return info, fpath
        except Exception as ex:
            last_err = ex
            if uses_cookie and _is_cookie_error(ex):
                skip_cookie_attempts = True
            continue

    if last_err is not None:
        raise last_err
    raise RuntimeError("음원 스트림 정보를 가져오지 못했습니다.")


# ============================================================================
# STAGE 1 & STAGE 2: PUBLIC PLATFORM SEARCH ENGINES
# ============================================================================

def _normalize_yt_url(entry):
    u = entry.get("url") or entry.get("webpage_url") or ""
    vid = entry.get("id") or ""
    if u and not str(u).startswith("http"):
        return f"https://www.youtube.com/watch?v={u}"
    if not u and vid:
        return f"https://www.youtube.com/watch?v={vid}"
    return u


_SC_CLIENT_ID_CACHE = {"id": "", "ts": 0.0}


def _get_soundcloud_client_id(timeout=(2.5, 3.0)):
    """Fetch and cache SoundCloud public client_id rapidly (avoids yt-dlp's multi-minute JS bundle scan)."""
    now = time.time()
    if _SC_CLIENT_ID_CACHE["id"] and (now - _SC_CLIENT_ID_CACHE["ts"]) < 21600:
        return _SC_CLIENT_ID_CACHE["id"]
    try:
        r = requests.get("https://soundcloud.com/", headers=_HTTP_HEADERS, timeout=timeout)
        if r.status_code != 200:
            return ""
        scripts = re.findall(r'src="(https://a-v2\.sndcdn\.com/assets/[^"]+\.js)"', r.text)
        # client_id is almost always in the last few JS bundles; check reversed with short timeout
        for js_url in reversed(scripts[-6:]):
            try:
                jr = requests.get(js_url, headers=_HTTP_HEADERS, timeout=timeout)
                if jr.status_code != 200:
                    continue
                m = re.search(r'client_id\s*[:=]\s*["\']([a-zA-Z0-9]{20,40})["\']', jr.text)
                if m:
                    _SC_CLIENT_ID_CACHE["id"] = m.group(1)
                    _SC_CLIENT_ID_CACHE["ts"] = now
                    return m.group(1)
            except Exception:
                continue
    except Exception:
        pass
    return ""


def search_youtube(query, limit=10, include_official=True, runtime_cfg=None):
    opts = {
        "extract_flat": "in_playlist",
        "quiet": True,
        "geo_bypass": True,
        "nocheckcertificate": True,
        "source_address": "0.0.0.0",
        "retries": 0,
        "extractor_retries": 0,
        "socket_timeout": 5,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            res = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
    except Exception:
        return []

    out = []
    for e in (res or {}).get("entries") or []:
        if not e:
            continue
        url = _normalize_yt_url(e)
        dur = e.get("duration")
        uploader = str(e.get("uploader") or e.get("channel") or "YouTube")
        up_low = uploader.lower()
        is_official = up_low.endswith(" - topic") or "vevo" in up_low
        if not include_official and is_official:
            continue
        if not url or not dur or dur <= 0 or dur >= 900:
            continue
        vid = str(e.get("id") or "")
        out.append({
            "id": vid or uuid.uuid4().hex[:8],
            "title": e.get("title") or "Unknown",
            "uploader": uploader,
            "duration": dur,
            "url": url,
            "webpage_url": url,
            "thumbnail": e.get("thumbnail") or (f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if len(vid) == 11 else ""),
            "platform": "YouTube Music" if up_low.endswith(" - topic") else "YouTube",
            "quality_hint": "Official Audio" if is_official else "",
            "source_type": "ytdlp",
        })
    return out


def search_youtube_music(query, limit=8, runtime_cfg=None):
    """Search YouTube Music official songs (clean studio audio without MV intro/SFX)."""
    opts = {
        "extract_flat": "in_playlist",
        "quiet": True,
        "geo_bypass": True,
        "nocheckcertificate": True,
        "source_address": "0.0.0.0",
        "retries": 0,
        "extractor_retries": 0,
        "socket_timeout": 5,
        "playlistend": limit,
    }
    t_start = time.time()
    entries = []
    ytm_url = f"https://music.youtube.com/search?q={urllib.parse.quote(query)}#songs"
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            res = ydl.extract_info(ytm_url, download=False)
            entries = (res or {}).get("entries") or []
    except Exception:
        entries = []

    if not entries and (time.time() - t_start) < 2.5:
        # Fast fallback only if primary failed quickly
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                res = ydl.extract_info(f'ytsearch{limit}:{query} "Provided to YouTube"', download=False)
                entries = (res or {}).get("entries") or []
        except Exception:
            entries = []

    out = []
    for e in entries[:limit]:
        if not e:
            continue
        url = _normalize_yt_url(e)
        vid = str(e.get("id") or "")
        dur = e.get("duration")
        if not url or (dur is not None and (dur <= 0 or dur >= 900)):
            continue
        uploader = str(e.get("uploader") or e.get("channel") or e.get("artist") or "YouTube Music")
        out.append({
            "id": vid or uuid.uuid4().hex[:8],
            "title": e.get("title") or "Unknown",
            "uploader": uploader,
            "duration": dur,
            "url": url,
            "webpage_url": url,
            "thumbnail": e.get("thumbnail") or (f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if len(vid) == 11 else ""),
            "platform": "YouTube Music",
            "quality_hint": "YT Music Official",
            "source_type": "ytdlp",
        })
    return out


def search_soundcloud(query, limit=12, runtime_cfg=None):
    cookie_opts = get_ytdlp_cookie_opts(runtime_cfg)
    has_auth = bool(cookie_opts)

    # Fast path: direct SoundCloud API v2 with cached client_id (~0.5–1.5s instead of yt-dlp's slow bundle scan)
    cid = _get_soundcloud_client_id(timeout=(2.0, 2.5))
    if cid:
        try:
            r = requests.get(
                "https://api-v2.soundcloud.com/search/tracks",
                params={"q": query, "client_id": cid, "limit": limit, "offset": 0},
                headers=_HTTP_HEADERS,
                timeout=(2.0, 3.0),
            )
            if r.status_code == 401:
                _SC_CLIENT_ID_CACHE["id"] = ""
            elif r.status_code == 200:
                col = (r.json() or {}).get("collection") or []
                out = []
                for it in col:
                    if not isinstance(it, dict):
                        continue
                    url = str(it.get("permalink_url") or "").strip()
                    dur_ms = it.get("duration") or 0
                    dur = int(round(dur_ms / 1000.0)) if dur_ms else 0
                    if not url or dur <= 0 or dur >= 900:
                        continue
                    policy = str(it.get("policy") or "").upper()
                    if not has_auth and (policy == "SNIP" or (29 <= dur <= 31)):
                        continue
                    art = str(it.get("artwork_url") or "").replace("-large.", "-t500x500.")
                    uploader = str((it.get("user") or {}).get("username") or "SoundCloud")
                    out.append({
                        "id": str(it.get("id") or uuid.uuid4().hex[:8]),
                        "title": str(it.get("title") or "Unknown"),
                        "uploader": uploader,
                        "duration": dur,
                        "url": url,
                        "webpage_url": url,
                        "thumbnail": art,
                        "platform": "SoundCloud",
                        "quality_hint": "Go+ Auth" if has_auth else "",
                        "source_type": "ytdlp",
                    })
                return out
        except Exception:
            pass

    # Strict short-timeout yt-dlp fallback (never stalls for minutes)
    opts = {
        "extract_flat": "in_playlist",
        "quiet": True,
        "geo_bypass": True,
        "nocheckcertificate": True,
        "source_address": "0.0.0.0",
        "retries": 0,
        "extractor_retries": 0,
        "socket_timeout": 4,
    }
    entries = []
    for use_c in ([True, False] if has_auth else [False]):
        try:
            cur_opts = dict(opts)
            if use_c:
                cur_opts.update(cookie_opts)
            with yt_dlp.YoutubeDL(cur_opts) as ydl:
                res = ydl.extract_info(f"scsearch{limit}:{query}", download=False)
                entries = (res or {}).get("entries") or []
                break
        except Exception as ex:
            if use_c and _is_cookie_error(ex):
                continue
            if not use_c:
                return []

    out = []
    for e in entries:
        if not e:
            continue
        dur = e.get("duration")
        url = e.get("url") or e.get("webpage_url") or ""
        if not url or dur is None or dur <= 0 or dur >= 900:
            continue
        if not has_auth and 29 <= dur <= 31:
            continue
        out.append({
            "id": str(e.get("id") or uuid.uuid4().hex[:8]),
            "title": e.get("title") or "Unknown",
            "uploader": str(e.get("uploader") or "SoundCloud"),
            "duration": dur,
            "url": url,
            "webpage_url": url,
            "thumbnail": e.get("thumbnail") or "",
            "platform": "SoundCloud",
            "quality_hint": "Go+ Auth" if has_auth else "",
            "source_type": "ytdlp",
        })
    return out


def search_bandcamp(query, limit=8):
    """Search Bandcamp tracks (strong for House/Techno/Disco/Indie/Underground DJ releases)."""
    try:
        r = requests.get(
            "https://bandcamp.com/search",
            params={"q": query, "item_type": "t"},
            headers=_HTTP_HEADERS,
            timeout=(2.5, 3.0),
        )
        if r.status_code != 200:
            return []
        body = r.text
    except Exception:
        return []

    blocks = re.split(r'<li\s+class="searchresult\b', body)[1:]
    out = []
    seen = set()
    for blk in blocks:
        m_url = re.search(r'<div\s+class="itemurl"[^>]*>.*?<a[^>]+href="([^"]+)"', blk, flags=re.S)
        if not m_url:
            m_url = re.search(r'<div\s+class="heading"[^>]*>.*?<a[^>]+href="([^"]+)"', blk, flags=re.S)
        if not m_url:
            continue
        raw_url = _html.unescape(m_url.group(1)).split("?")[0].strip()
        if "/track/" not in raw_url or raw_url in seen:
            continue
        seen.add(raw_url)

        m_title = re.search(r'<div\s+class="heading"[^>]*>.*?<a[^>]*>(.*?)</a>', blk, flags=re.S)
        title = re.sub(r"<[^>]+>", "", _html.unescape(m_title.group(1))).strip() if m_title else ""
        m_sub = re.search(r'<div\s+class="subhead"[^>]*>(.*?)</div>', blk, flags=re.S)
        sub = re.sub(r"<[^>]+>", "", _html.unescape(m_sub.group(1))).strip() if m_sub else ""
        artist = ""
        m_by = re.search(r"\bby\s+(.+)$", sub, flags=re.I)
        if m_by:
            artist = m_by.group(1).strip()
        elif sub:
            artist = sub

        m_img = re.search(r'<div\s+class="art"[^>]*>.*?<img[^>]+src="([^"]+)"', blk, flags=re.S)
        thumb = _html.unescape(m_img.group(1)) if m_img else ""

        disp_title = f"{artist} - {title}" if (artist and title and artist.lower() not in title.lower()) else (title or raw_url)
        out.append({
            "id": hashlib.md5(raw_url.encode("utf-8")).hexdigest()[:10],
            "title": disp_title,
            "uploader": artist or "Bandcamp",
            "duration": None,
            "url": raw_url,
            "webpage_url": raw_url,
            "thumbnail": thumb,
            "platform": "Bandcamp",
            "quality_hint": "Bandcamp Stream",
            "source_type": "ytdlp",
        })
        if len(out) >= limit:
            break
    return out


def search_hearthis(query, limit=8):
    """Search Hearthis.at via public v2 JSON API (great for DJ remixes, bootlegs, club edits)."""
    try:
        r = requests.get(
            "https://api-v2.hearthis.at/search/",
            params={"t": query, "count": limit},
            headers=_HTTP_HEADERS,
            timeout=(2.5, 3.0),
        )
        if r.status_code != 200:
            return []
        items = r.json()
        if not isinstance(items, list):
            return []
    except Exception:
        return []

    out = []
    for it in items[:limit]:
        if not isinstance(it, dict):
            continue
        url = str(it.get("permalink_url") or "").strip()
        if not url:
            continue
        try:
            dur = int(float(it.get("duration") or 0))
        except Exception:
            dur = 0
        if dur <= 0 or dur >= 1200:
            continue
        user = (it.get("user") or {}).get("username") or "Hearthis"
        dl_url = str(it.get("download_url") or "").strip() if str(it.get("downloadable")) == "1" else ""
        stream_url = str(it.get("stream_url") or "").strip()
        bpm_txt = f" · {it['bpm']} BPM" if it.get("bpm") and str(it["bpm"]) not in ("0", "0.0") else ""
        out.append({
            "id": str(it.get("id") or uuid.uuid4().hex[:8]),
            "title": str(it.get("title") or "Unknown"),
            "uploader": str(user),
            "duration": dur,
            "url": url,
            "webpage_url": url,
            "thumbnail": str(it.get("artwork_url") or it.get("thumb") or ""),
            "platform": "Hearthis",
            "quality_hint": ("Free DL" if dl_url else "DJ Stream") + bpm_txt,
            "source_type": "direct_http" if (dl_url or stream_url) else "ytdlp",
            "direct_audio_url": dl_url or stream_url,
        })
    return out


def search_mixcloud(query, limit=6):
    """Search Mixcloud via public API (promos, radio edits, DJ sets)."""
    try:
        r = requests.get(
            "https://api.mixcloud.com/search/",
            params={"q": query, "type": "cloudcast", "limit": limit},
            headers=_HTTP_HEADERS,
            timeout=(2.5, 3.0),
        )
        if r.status_code != 200:
            return []
        data = (r.json() or {}).get("data") or []
    except Exception:
        return []

    out = []
    for it in data[:limit]:
        url = str(it.get("url") or "").strip()
        dur = it.get("audio_length") or 0
        if not url or dur <= 30 or dur > 7200:
            continue
        pics = it.get("pictures") or {}
        out.append({
            "id": hashlib.md5(url.encode("utf-8")).hexdigest()[:10],
            "title": str(it.get("name") or "Mixcloud Track"),
            "uploader": str((it.get("user") or {}).get("name") or "Mixcloud"),
            "duration": int(dur),
            "url": url,
            "webpage_url": url,
            "thumbnail": pics.get("large") or pics.get("medium") or "",
            "platform": "Mixcloud",
            "quality_hint": "Mixcloud",
            "source_type": "ytdlp",
        })
    return out


def search_dailymotion(query, limit=6):
    """Search Dailymotion via public API (often hosts tracks blocked on YouTube)."""
    try:
        r = requests.get(
            "https://api.dailymotion.com/videos",
            params={
                "search": query,
                "fields": "id,title,owner.screenname,duration,url,thumbnail_480_url",
                "limit": limit,
            },
            headers=_HTTP_HEADERS,
            timeout=(2.5, 3.0),
        )
        if r.status_code != 200:
            return []
        items = (r.json() or {}).get("list") or []
    except Exception:
        return []

    out = []
    for it in items[:limit]:
        dur = it.get("duration") or 0
        url = str(it.get("url") or "").strip()
        if not url or dur <= 30 or dur >= 900:
            continue
        out.append({
            "id": str(it.get("id") or uuid.uuid4().hex[:8]),
            "title": str(it.get("title") or "Unknown"),
            "uploader": str(it.get("owner.screenname") or "Dailymotion"),
            "duration": int(dur),
            "url": url,
            "webpage_url": url,
            "thumbnail": str(it.get("thumbnail_480_url") or ""),
            "platform": "Dailymotion",
            "quality_hint": "Dailymotion",
            "source_type": "ytdlp",
        })
    return out


def search_bilibili(query, limit=6):
    """Search Bilibili via yt-dlp bilisearch (great fallback for copyright/region-blocked tracks)."""
    opts = {
        "extract_flat": True,
        "quiet": True,
        "nocheckcertificate": True,
        "socket_timeout": 4,
        "retries": 0,
        "extractor_retries": 0,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            res = ydl.extract_info(f"bilisearch{limit}:{query}", download=False)
    except Exception:
        return []

    out = []
    for e in (res or {}).get("entries") or []:
        if not e:
            continue
        url = e.get("url") or e.get("webpage_url") or ""
        dur = e.get("duration")
        if not url or (dur is not None and (dur <= 30 or dur >= 900)):
            continue
        out.append({
            "id": str(e.get("id") or uuid.uuid4().hex[:8]),
            "title": str(e.get("title") or "Unknown"),
            "uploader": str(e.get("uploader") or "Bilibili"),
            "duration": dur,
            "url": url,
            "webpage_url": url,
            "thumbnail": str(e.get("thumbnail") or ""),
            "platform": "Bilibili",
            "quality_hint": "Bilibili",
            "source_type": "ytdlp",
        })
    return out


# ============================================================================
# STAGE 3A: SOULSEEK (slskd REST API) — TRUE LOSSLESS FLAC/AIFF/WAV/320K MP3
# ============================================================================

class SlskdClient:
    """Lightweight REST client for local slskd (Soulseek daemon)."""

    def __init__(self, base_url, api_key="", username="", password=""):
        self.base_url = str(base_url or "http://127.0.0.1:5030").strip().rstrip("/")
        if self.base_url and not self.base_url.startswith(("http://", "https://")):
            self.base_url = "http://" + self.base_url
        self.api_key = str(api_key or "").strip()
        self.username = str(username or "").strip()
        self.password = str(password or "").strip()
        self._jwt = None

    def _headers(self):
        h = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.api_key:
            h["X-API-Key"] = self.api_key
        elif self._jwt:
            h["Authorization"] = f"Bearer {self._jwt}"
        return h

    def _ensure_auth(self):
        if self.api_key or self._jwt:
            return
        if self.username and self.password:
            r = requests.post(
                f"{self.base_url}/api/v0/session",
                json={"username": self.username, "password": self.password},
                timeout=6,
            )
            if r.status_code == 200:
                self._jwt = (r.json() or {}).get("token")

    def test_connection(self):
        try:
            self._ensure_auth()
            r = requests.get(f"{self.base_url}/api/v0/server", headers=self._headers(), timeout=5)
            if r.status_code == 401:
                return False, "인증 실패 (API Key 또는 아이디/비밀번호를 확인하세요)", {}
            if r.status_code != 200:
                return False, f"slskd 응답 오류 (HTTP {r.status_code})", {}
            srv = r.json() or {}
            logged_in = bool(srv.get("isLoggedIn") or srv.get("isConnected"))
            state_txt = str(srv.get("state") or ("연결됨" if logged_in else "오프라인"))
            if logged_in:
                return True, f"Soulseek 연결 정상 ({state_txt})", srv
            return False, f"slskd 서버는 실행 중이나 Soulseek 미로그인 ({state_txt})", srv
        except Exception as ex:
            return False, f"slskd에 연결할 수 없습니다: {ex}", {}

    def get_configured_download_dir(self):
        try:
            self._ensure_auth()
            r = requests.get(f"{self.base_url}/api/v0/options", headers=self._headers(), timeout=4)
            if r.status_code == 200:
                dirs = (r.json() or {}).get("directories") or {}
                d = str(dirs.get("downloads") or "").strip()
                if d and os.path.isdir(d):
                    return d
        except Exception:
            pass
        return ""

    def search(self, query, timeout_sec=7.5, max_results=14):
        try:
            self._ensure_auth()
            sid = str(uuid.uuid4())
            r = requests.post(
                f"{self.base_url}/api/v0/searches",
                headers=self._headers(),
                json={"id": sid, "searchText": query},
                timeout=8,
            )
            if r.status_code not in (200, 201):
                return []
            resp_data = r.json() or {}
            sid = resp_data.get("id") or sid
        except Exception:
            return []

        deadline = time.time() + float(timeout_sec)
        responses = []
        try:
            while time.time() < deadline:
                time.sleep(0.75)
                try:
                    sr = requests.get(
                        f"{self.base_url}/api/v0/searches/{sid}/responses",
                        headers=self._headers(),
                        timeout=6,
                    )
                    if sr.status_code == 200:
                        responses = sr.json() or []
                        if len(responses) >= 18:
                            break
                except Exception:
                    break
        finally:
            try:
                requests.put(f"{self.base_url}/api/v0/searches/{sid}", headers=self._headers(), timeout=3)
                requests.delete(f"{self.base_url}/api/v0/searches/{sid}", headers=self._headers(), timeout=3)
            except Exception:
                pass

        q_toks = _track_tokens(query)
        ranked = []
        seen_keys = set()
        for peer in responses:
            username = str(peer.get("username") or "")
            has_slot = bool(peer.get("hasFreeUploadSlot"))
            speed = int(peer.get("uploadSpeed") or 0)
            q_len = int(peer.get("queueLength") or 0)
            for f in peer.get("files") or []:
                fname = str(f.get("filename") or "")
                if not fname or f.get("isLocked"):
                    continue
                base_name = fname.replace("\\", "/").split("/")[-1]
                ext = os.path.splitext(base_name)[1].lower()
                if ext not in AUDIO_FILE_EXTS:
                    continue
                size = int(f.get("size") or 0)
                if size < 500_000:
                    continue
                bitrate = int(f.get("bitRate") or 0)
                sample_rate = int(f.get("sampleRate") or 0)
                bit_depth = int(f.get("bitDepth") or 0)
                length = f.get("length") or None

                # Score: lossless > 320k MP3 > other + free slot + speed + relevance
                is_lossless = ext in LOSSLESS_EXTS
                q_score = 100 if is_lossless else (70 if bitrate >= 300 else (45 if bitrate >= 220 else 20))
                slot_score = 35 if has_slot else max(0, 15 - q_len)
                spd_score = min(25, speed / 40_000.0)
                rel = len(q_toks & _track_tokens(base_name)) / max(1, len(q_toks))
                total_score = q_score + slot_score + spd_score + rel * 40.0

                dedup_k = (base_name.lower(), ext, size // 100_000)
                if dedup_k in seen_keys:
                    continue
                seen_keys.add(dedup_k)

                ext_lbl = ext.lstrip(".").upper()
                if is_lossless:
                    detail = f"{bit_depth}bit/{sample_rate // 1000}k" if (bit_depth and sample_rate) else "Lossless"
                    q_hint = f"{ext_lbl} {detail}"
                elif bitrate:
                    q_hint = f"{ext_lbl} {bitrate}k"
                else:
                    q_hint = ext_lbl
                if has_slot:
                    q_hint += " ⚡"

                clean_disp = os.path.splitext(base_name)[0]
                ranked.append((
                    total_score,
                    {
                        "id": hashlib.md5(f"{username}:{fname}".encode("utf-8")).hexdigest()[:12],
                        "title": clean_disp,
                        "uploader": f"Soulseek · {username}",
                        "duration": int(length) if length else None,
                        "url": f"slskd://{urllib.parse.quote(username)}/{urllib.parse.quote(fname)}",
                        "webpage_url": "",
                        "thumbnail": "",
                        "platform": "Soulseek",
                        "quality_hint": q_hint,
                        "source_type": "slskd",
                        "slskd_meta": {
                            "username": username,
                            "filename": fname,
                            "basename": base_name,
                            "size": size,
                            "ext": ext,
                            "bitRate": bitrate,
                        },
                    },
                ))

        ranked.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in ranked[:max_results]]

    def _find_downloaded_file(self, slskd_meta, download_dir_hint):
        basename = slskd_meta["basename"]
        remote_parts = [p for p in slskd_meta["filename"].replace("\\", "/").split("/") if p]
        parent_folder = remote_parts[-2] if len(remote_parts) >= 2 else ""

        candidate_roots = []
        if download_dir_hint and os.path.isdir(download_dir_hint):
            candidate_roots.append(download_dir_hint)
        auto_dir = self.get_configured_download_dir()
        if auto_dir and auto_dir not in candidate_roots:
            candidate_roots.append(auto_dir)

        for root_dir in candidate_roots:
            # Fast exact checks first
            direct_cands = [
                os.path.join(root_dir, parent_folder, basename) if parent_folder else "",
                os.path.join(root_dir, basename),
            ]
            for dc in direct_cands:
                if dc and os.path.isfile(dc) and os.path.getsize(dc) > 10000:
                    return dc
            # Recursive fallback scan
            newest = None
            newest_mtime = -1
            for cur_root, _, files in os.walk(root_dir):
                for fn in files:
                    if fn.lower() == basename.lower():
                        full = os.path.join(cur_root, fn)
                        try:
                            mt = os.path.getmtime(full)
                            if mt > newest_mtime and os.path.getsize(full) > 10000:
                                newest = full
                                newest_mtime = mt
                        except OSError:
                            pass
            if newest:
                return newest
        return None

    def download_track(self, slskd_meta, download_dir_hint, out_dir, progress_cb=None, timeout_sec=180):
        self._ensure_auth()
        username = slskd_meta["username"]
        filename = slskd_meta["filename"]
        size = int(slskd_meta.get("size") or 0)
        enc_user = urllib.parse.quote(username, safe="")

        if progress_cb:
            progress_cb(0.08, f"⚡ Soulseek 피어({username})에 다운로드 요청 중...")

        r = requests.post(
            f"{self.base_url}/api/v0/transfers/downloads/{enc_user}",
            headers=self._headers(),
            json=[{"filename": filename, "size": size}],
            timeout=10,
        )
        if r.status_code not in (200, 201, 204):
            raise RuntimeError(f"Soulseek 다운로드 요청 실패 (HTTP {r.status_code})")

        deadline = time.time() + float(timeout_sec)
        while time.time() < deadline:
            time.sleep(1.0)
            tr = requests.get(
                f"{self.base_url}/api/v0/transfers/downloads/{enc_user}",
                headers=self._headers(),
                timeout=8,
            )
            if tr.status_code != 200:
                continue
            tdata = tr.json() or {}
            dirs = tdata.get("directories") or []
            matched = None
            for d in dirs:
                for f in d.get("files") or []:
                    if f.get("filename") == filename:
                        matched = f
                        break
                if matched:
                    break
            if not matched:
                continue

            state = str(matched.get("state") or "")
            pct = float(matched.get("percentComplete") or 0.0) / 100.0
            spd = float(matched.get("averageSpeed") or 0.0)
            spd_txt = f" · {spd / 1024:.0f} KB/s" if spd > 0 else ""

            if progress_cb:
                progress_cb(0.10 + min(0.55, pct * 0.55), f"⬇️ Soulseek 수신 중... {int(pct * 100)}%{spd_txt} ({state})")

            if "Completed, Succeeded" in state or (state.startswith("Completed") and "Succeeded" in state):
                src_path = self._find_downloaded_file(slskd_meta, download_dir_hint)
                if not src_path:
                    raise RuntimeError(
                        "Soulseek 수신은 완료되었으나 파일을 찾지 못했습니다. "
                        "설정에서 'slskd 다운로드 폴더 경로'를 slskd의 실제 downloads 폴더로 지정해주세요."
                    )
                os.makedirs(out_dir, exist_ok=True)
                ext = os.path.splitext(src_path)[1] or slskd_meta.get("ext") or ".flac"
                dest_tmp = os.path.join(out_dir, f"slskd_{uuid.uuid4().hex[:8]}{ext}")
                shutil.copy2(src_path, dest_tmp)
                stem = os.path.splitext(slskd_meta["basename"])[0]
                return dest_tmp, {"title": stem, "uploader": username, "platform": "Soulseek"}

            if any(bad in state for bad in ("Errored", "Rejected", "Cancelled", "TimedOut", "Aborted")):
                raise RuntimeError(f"Soulseek 전송 실패 ({state}) — 다른 피어를 선택해보세요.")

        raise RuntimeError("Soulseek 다운로드 대기 시간 초과 (피어 응답 지연 또는 대기열 과다)")


# ============================================================================
# STAGE 3B: DEEZER DIRECT ENGINE (HiFi FLAC / MP3 320kbps via User ARL Cookie)
# ============================================================================

def _deezer_blowfish_key(track_id):
    secret = "g4el58wc0zvf9na1"
    h = hashlib.md5(str(track_id).encode("utf-8")).hexdigest()
    return bytes(ord(h[i]) ^ ord(h[i + 16]) ^ ord(secret[i]) for i in range(16))


def _decrypt_deezer_chunk(chunk, bf_key):
    from cryptography.hazmat.primitives.ciphers import Cipher, modes
    try:
        from cryptography.hazmat.decrepit.ciphers.algorithms import Blowfish
    except ImportError:
        from cryptography.hazmat.primitives.ciphers.algorithms import Blowfish

    iv = b"\x00\x01\x02\x03\x04\x05\x06\x07"
    cipher = Cipher(Blowfish(bf_key), modes.CBC(iv))
    dec = cipher.decryptor()
    return dec.update(chunk) + dec.finalize()


class DeezerClient:
    """Direct Deezer HiFi (FLAC 16-bit 44.1kHz) & 320kbps MP3 downloader using user ARL cookie."""

    def __init__(self, arl):
        self.arl = str(arl or "").strip()
        self.session = requests.Session()
        self.session.headers.update(_HTTP_HEADERS)
        if self.arl:
            self.session.cookies.set("arl", self.arl, domain=".deezer.com")

    def _get_user_data(self):
        r = self.session.post(
            "https://www.deezer.com/ajax/gw-light.php",
            params={"method": "deezer.getUserData", "input": "3", "api_version": "1.0", "api_token": ""},
            json={},
            timeout=10,
        )
        r.raise_for_status()
        data = (r.json() or {}).get("results") or {}
        user = data.get("USER") or {}
        uid = user.get("USER_ID") or 0
        if not uid:
            raise RuntimeError("Deezer ARL 쿠키가 유효하지 않거나 만료되었습니다.")
        opts = user.get("OPTIONS") or {}
        return {
            "user_id": uid,
            "name": user.get("BLOG_NAME") or str(uid),
            "api_token": data.get("checkForm") or "",
            "license_token": opts.get("license_token") or "",
            "can_lossless": bool(opts.get("web_lossless") or opts.get("mobile_lossless")),
            "can_hq": bool(opts.get("web_hq") or opts.get("mobile_hq")),
        }

    def test_connection(self):
        if not self.arl:
            return False, "Deezer ARL 쿠키를 입력해주세요.", {}
        try:
            u = self._get_user_data()
            tier = "HiFi FLAC (16-bit/44.1kHz)" if u["can_lossless"] else ("HQ 320kbps MP3" if u["can_hq"] else "Standard 128kbps")
            return True, f"Deezer 로그인 정상 ({u['name']} · {tier})", u
        except Exception as ex:
            return False, f"Deezer 연결 실패: {ex}", {}

    @staticmethod
    def search(query, limit=10):
        try:
            r = requests.get(
                "https://api.deezer.com/search",
                params={"q": query, "limit": limit},
                headers=_HTTP_HEADERS,
                timeout=8,
            )
            if r.status_code != 200:
                return []
            items = (r.json() or {}).get("data") or []
        except Exception:
            return []

        out = []
        for it in items[:limit]:
            tid = str(it.get("id") or "")
            if not tid:
                continue
            artist = (it.get("artist") or {}).get("name") or ""
            title = it.get("title") or ""
            alb = it.get("album") or {}
            cover = alb.get("cover_xl") or alb.get("cover_big") or alb.get("cover_medium") or ""
            out.append({
                "id": tid,
                "title": f"{artist} - {title}".strip(" -"),
                "uploader": artist or "Deezer",
                "duration": int(it.get("duration") or 0) or None,
                "url": str(it.get("link") or f"https://www.deezer.com/track/{tid}"),
                "webpage_url": str(it.get("link") or f"https://www.deezer.com/track/{tid}"),
                "thumbnail": cover,
                "platform": "Deezer",
                "quality_hint": "FLAC / 320k",
                "source_type": "deezer",
                "deezer_id": tid,
            })
        return out

    def download_track(self, track_id, out_dir, prefer_lossless=True, progress_cb=None):
        if not self.arl:
            raise RuntimeError("Deezer 다운로드를 위해 설정에서 ARL 쿠키를 입력해주세요.")
        if progress_cb:
            progress_cb(0.06, "🟣 Deezer HiFi 서버 인증 중...")
        u = self._get_user_data()

        r_song = self.session.post(
            "https://www.deezer.com/ajax/gw-light.php",
            params={"method": "song.getData", "input": "3", "api_version": "1.0", "api_token": u["api_token"]},
            json={"sng_id": str(track_id)},
            timeout=10,
        )
        r_song.raise_for_status()
        sng = (r_song.json() or {}).get("results") or {}
        track_token = sng.get("TRACK_TOKEN")
        if not track_token:
            raise RuntimeError("Deezer 트랙 토큰을 가져오지 못했습니다.")

        fmts = (
            [{"cipher": "BF_CBC_STRIPE", "format": "FLAC"}, {"cipher": "BF_CBC_STRIPE", "format": "MP3_320"}, {"cipher": "BF_CBC_STRIPE", "format": "MP3_128"}]
            if prefer_lossless
            else [{"cipher": "BF_CBC_STRIPE", "format": "MP3_320"}, {"cipher": "BF_CBC_STRIPE", "format": "FLAC"}, {"cipher": "BF_CBC_STRIPE", "format": "MP3_128"}]
        )
        r_media = self.session.post(
            "https://media.deezer.com/v1/get_url",
            json={
                "license_token": u["license_token"],
                "media": [{"type": "FULL", "formats": fmts}],
                "track_tokens": [track_token],
            },
            timeout=12,
        )
        r_media.raise_for_status()
        mdata = (r_media.json() or {}).get("data") or []
        sources = (mdata[0].get("media") or []) if mdata else []
        if not sources or not sources[0].get("sources"):
            raise RuntimeError("Deezer에서 이 트랙의 스트림 URL을 제공하지 않습니다 (지역 제한 또는 계정 권한 확인).")

        chosen_fmt = str(sources[0].get("format") or "MP3_320").upper()
        media_url = sources[0]["sources"][0]["url"]
        ext = ".flac" if "FLAC" in chosen_fmt else ".mp3"

        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, f"deezer_{track_id}_{uuid.uuid4().hex[:6]}{ext}")
        bf_key = _deezer_blowfish_key(track_id)

        with self.session.get(media_url, stream=True, timeout=30) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            chunk_idx = 0
            buf = bytearray()
            with open(out_path, "wb") as wf:
                for raw in resp.iter_content(chunk_size=8192):
                    if not raw:
                        continue
                    buf.extend(raw)
                    downloaded += len(raw)
                    while len(buf) >= 2048:
                        block = bytes(buf[:2048])
                        del buf[:2048]
                        if chunk_idx % 3 == 0:
                            block = _decrypt_deezer_chunk(block, bf_key)
                        wf.write(block)
                        chunk_idx += 1
                    if progress_cb and total > 0:
                        pct = min(1.0, downloaded / total)
                        progress_cb(0.08 + pct * 0.56, f"⬇️ Deezer {chosen_fmt} 수신 중... {int(pct * 100)}%")
                if buf:
                    wf.write(bytes(buf))

        artist = sng.get("ART_NAME") or ""
        title = sng.get("SNG_TITLE") or ""
        alb_pic = sng.get("ALB_PICTURE") or ""
        thumb = f"https://e-cdns-images.dzcdn.net/images/cover/{alb_pic}/1000x1000-000000-80-0-0.jpg" if alb_pic else ""
        return out_path, {
            "artist": artist,
            "track": title,
            "title": f"{artist} - {title}".strip(" -"),
            "uploader": artist or "Deezer",
            "thumbnail": thumb,
            "platform": "Deezer",
        }


# ============================================================================
# STAGE 3C: STREAMRIP CLI BRIDGE (Qobuz / Tidal / Deezer URLs)
# ============================================================================

def is_streamrip_available():
    return shutil.which("rip") is not None


def download_via_streamrip(url, out_dir, progress_cb=None, timeout_sec=180):
    rip_exe = shutil.which("rip")
    if not rip_exe:
        raise RuntimeError("`streamrip` (`rip`) CLI가 설치되어 있지 않습니다. (`pip install streamrip` 후 `rip config open`으로 Qobuz/Tidal 계정 설정)")
    sub_dir = os.path.join(out_dir, f"rip_{uuid.uuid4().hex[:8]}")
    os.makedirs(sub_dir, exist_ok=True)
    if progress_cb:
        progress_cb(0.12, "💎 streamrip (Qobuz / Tidal) 무손실 음원 다운로드 중...")
    proc = subprocess.run(
        [rip_exe, "--folder", sub_dir, "--no-db", "url", url],
        capture_output=True,
        text=True,
        creationflags=SUBPROCESS_FLAGS,
        timeout=timeout_sec,
    )
    found = []
    for root, _, files in os.walk(sub_dir):
        for fn in files:
            if os.path.splitext(fn)[1].lower() in AUDIO_FILE_EXTS:
                found.append(os.path.join(root, fn))
    if not found:
        err_tail = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()[-220:]
        raise RuntimeError(f"streamrip 다운로드 실패: {err_tail or '계정/설정을 확인하세요'}")

    found.sort(key=lambda p: os.path.getsize(p), reverse=True)
    chosen = found[0]
    ext = os.path.splitext(chosen)[1]
    dest_tmp = os.path.join(out_dir, f"ripdl_{uuid.uuid4().hex[:8]}{ext}")
    shutil.copy2(chosen, dest_tmp)
    stem = os.path.splitext(os.path.basename(chosen))[0]
    shutil.rmtree(sub_dir, ignore_errors=True)
    return dest_tmp, {"title": stem, "uploader": detect_platform_from_url(url), "platform": detect_platform_from_url(url)}


# ============================================================================
# UNIFIED MULTI-SOURCE SEARCH, DIRECT URL & RESILIENT DOWNLOAD
# ============================================================================

def search_all_sources(query, enabled_sources=None, runtime_cfg=None, deadline_sec=None):
    """Search all enabled Stage 1/2/3 sources in parallel with a strict non-blocking global deadline."""
    cfg = runtime_cfg or {}
    sources = list(enabled_sources or ["YouTube", "YouTube Music", "SoundCloud", "Hearthis"])
    include_official = bool(cfg.get("yt_include_official", True))
    use_slskd = bool(cfg.get("slskd_enabled") and cfg.get("slskd_url"))
    max_wait = float(deadline_sec) if deadline_sec is not None else (7.5 if use_slskd else 5.5)

    ex = concurrent.futures.ThreadPoolExecutor(max_workers=8)
    tasks = {}
    buckets = {}
    try:
        if cfg.get("deezer_enabled") and cfg.get("deezer_arl"):
            tasks["Deezer"] = ex.submit(DeezerClient.search, query, 8)
        if use_slskd:
            client = SlskdClient(
                cfg.get("slskd_url"),
                api_key=cfg.get("slskd_api_key", ""),
                username=cfg.get("slskd_username", ""),
                password=cfg.get("slskd_password", ""),
            )
            tasks["Soulseek"] = ex.submit(client.search, query, 6.0, 12)
        if "YouTube Music" in sources:
            tasks["YouTube Music"] = ex.submit(search_youtube_music, query, 8, cfg)
        if "YouTube" in sources:
            tasks["YouTube"] = ex.submit(search_youtube, query, 10, include_official, cfg)
        if "SoundCloud" in sources:
            tasks["SoundCloud"] = ex.submit(search_soundcloud, query, 12, cfg)
        if "Bandcamp" in sources:
            tasks["Bandcamp"] = ex.submit(search_bandcamp, query, 8)
        if "Hearthis" in sources:
            tasks["Hearthis"] = ex.submit(search_hearthis, query, 8)
        if "Mixcloud" in sources:
            tasks["Mixcloud"] = ex.submit(search_mixcloud, query, 6)
        if "Dailymotion" in sources:
            tasks["Dailymotion"] = ex.submit(search_dailymotion, query, 6)
        if "Bilibili" in sources:
            tasks["Bilibili"] = ex.submit(search_bilibili, query, 6)

        done_futs, not_done_futs = concurrent.futures.wait(tasks.values(), timeout=max_wait)
        for fut in not_done_futs:
            fut.cancel()
        for name, fut in tasks.items():
            if fut in done_futs:
                try:
                    buckets[name] = fut.result(timeout=0) or []
                except Exception:
                    buckets[name] = []
            else:
                buckets[name] = []
    finally:
        # CRITICAL: wait=False so slow/hung remote servers NEVER block search results!
        ex.shutdown(wait=False, cancel_futures=True)

    # Priority order: Stage 3 Lossless first -> YT Music -> YouTube -> SoundCloud -> Stage 2 alternatives
    order = [
        "Soulseek",
        "Deezer",
        "YouTube Music",
        "YouTube",
        "SoundCloud",
        "Bandcamp",
        "Hearthis",
        "Mixcloud",
        "Dailymotion",
        "Bilibili",
    ]

    combined = []
    seen_yt_ids = set()
    seen_urls = set()

    # Keep top Stage 3 results right at top, then interleave remaining sources smoothly
    for s3 in ("Soulseek", "Deezer"):
        for item in buckets.get(s3, []):
            u = item.get("url") or ""
            if u and u not in seen_urls:
                seen_urls.add(u)
                combined.append(item)

    other_names = [n for n in order if n not in ("Soulseek", "Deezer") and buckets.get(n)]
    max_len = max((len(buckets[n]) for n in other_names), default=0)
    for idx in range(max_len):
        for name in other_names:
            arr = buckets[name]
            if idx >= len(arr):
                continue
            item = arr[idx]
            u = item.get("url") or ""
            vid = str(item.get("id") or "")
            if item.get("platform") in ("YouTube", "YouTube Music") and len(vid) == 11:
                if vid in seen_yt_ids:
                    continue
                seen_yt_ids.add(vid)
            if u and u in seen_urls:
                continue
            if u:
                seen_urls.add(u)
            combined.append(item)

    return combined


def fetch_direct_url_multi(url, runtime_cfg=None):
    """Resolve a direct URL from YouTube, SoundCloud, Bandcamp, Hearthis, Mixcloud, Dailymotion, Bilibili, Deezer, Qobuz, or Tidal."""
    cfg = runtime_cfg or {}
    platform = detect_platform_from_url(url)

    # Deezer direct track URL
    if platform == "Deezer":
        m = re.search(r"/track/(\d+)", url)
        if m:
            tid = m.group(1)
            try:
                r = requests.get(f"https://api.deezer.com/track/{tid}", headers=_HTTP_HEADERS, timeout=8)
                if r.status_code == 200:
                    it = r.json() or {}
                    artist = (it.get("artist") or {}).get("name") or ""
                    title = it.get("title") or f"Deezer Track {tid}"
                    alb = it.get("album") or {}
                    return [{
                        "id": tid,
                        "title": f"{artist} - {title}".strip(" -"),
                        "uploader": artist or "Deezer",
                        "duration": int(it.get("duration") or 0) or None,
                        "url": url,
                        "webpage_url": url,
                        "thumbnail": alb.get("cover_xl") or alb.get("cover_big") or "",
                        "platform": "Deezer",
                        "quality_hint": "FLAC / 320k",
                        "source_type": "deezer",
                        "deezer_id": tid,
                    }]
            except Exception:
                pass

    # Qobuz / Tidal direct URL (via streamrip CLI)
    if platform in ("Qobuz", "Tidal"):
        return [{
            "id": hashlib.md5(url.encode("utf-8")).hexdigest()[:10],
            "title": f"{platform} Lossless URL ({url.split('/')[-1][:40]})",
            "uploader": f"{platform} (streamrip)",
            "duration": None,
            "url": url,
            "webpage_url": url,
            "thumbnail": "",
            "platform": platform,
            "quality_hint": "Lossless CLI",
            "source_type": "streamrip",
        }]

    # All yt-dlp supported URLs (YouTube, YT Music, SoundCloud, Bandcamp, Hearthis, Mixcloud, Dailymotion, Bilibili, Vimeo, etc.)
    base_opts = {
        "extract_flat": "in_playlist",
        "quiet": True,
        "geo_bypass": True,
        "nocheckcertificate": True,
        "source_address": "0.0.0.0",
        "retries": 4,
        "socket_timeout": 20,
    }
    try:
        info, _ = extract_ytdlp_resilient(url, base_opts, download=False, runtime_cfg=cfg)
        if not info:
            return []
        if "entries" in info and info["entries"]:
            out = []
            for e in info["entries"]:
                if not e:
                    continue
                e_url = e.get("url") or e.get("webpage_url") or ""
                if platform in ("YouTube", "YouTube Music") and e_url and not str(e_url).startswith("http"):
                    e_url = f"https://www.youtube.com/watch?v={e_url}"
                out.append({
                    "id": str(e.get("id") or uuid.uuid4().hex[:8]),
                    "title": e.get("title") or "Unknown",
                    "uploader": str(e.get("uploader") or e.get("channel") or platform),
                    "duration": e.get("duration"),
                    "url": e_url,
                    "webpage_url": e_url,
                    "thumbnail": e.get("thumbnail") or "",
                    "platform": platform,
                    "quality_hint": "",
                    "source_type": "ytdlp",
                })
            return out
        return [{
            "id": str(info.get("id") or uuid.uuid4().hex[:8]),
            "title": info.get("title") or "Unknown",
            "uploader": str(info.get("uploader") or info.get("channel") or platform),
            "duration": info.get("duration"),
            "url": info.get("webpage_url") or url,
            "webpage_url": info.get("webpage_url") or url,
            "thumbnail": info.get("thumbnail") or "",
            "platform": platform,
            "quality_hint": "",
            "source_type": "ytdlp",
        }]
    except Exception:
        return []


def download_direct_http_audio(audio_url, out_dir, file_prefix, track_meta=None, progress_cb=None):
    """Download direct stream/download URL (e.g., Hearthis.at Free DL) with progress."""
    os.makedirs(out_dir, exist_ok=True)
    with requests.get(audio_url, headers=_HTTP_HEADERS, stream=True, timeout=30, allow_redirects=True) as resp:
        resp.raise_for_status()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        cdisp = resp.headers.get("Content-Disposition") or ""
        ext = ".mp3"
        m_fn = re.search(r'filename="?([^";]+)"?', cdisp)
        if m_fn:
            cand_ext = os.path.splitext(m_fn.group(1))[1].lower()
            if cand_ext in AUDIO_FILE_EXTS:
                ext = cand_ext
        elif "flac" in ctype:
            ext = ".flac"
        elif "wav" in ctype:
            ext = ".wav"
        elif "aiff" in ctype:
            ext = ".aiff"
        elif "mp4" in ctype or "aac" in ctype:
            ext = ".m4a"
        elif "ogg" in ctype or "opus" in ctype:
            ext = ".ogg"

        out_path = os.path.join(out_dir, f"{file_prefix}_{uuid.uuid4().hex[:6]}{ext}")
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        with open(out_path, "wb") as wf:
            for chunk in resp.iter_content(chunk_size=32768):
                if not chunk:
                    continue
                wf.write(chunk)
                done += len(chunk)
                if progress_cb and total > 0:
                    pct = min(1.0, done / total)
                    progress_cb(0.06 + pct * 0.58, f"⬇️ 직접 음원 다운로드 중... {int(pct * 100)}%")

    if not os.path.exists(out_path) or os.path.getsize(out_path) < 10000:
        raise RuntimeError("직접 음원 다운로드 파일이 비어 있습니다.")
    meta = dict(track_meta or {})
    meta.setdefault("title", file_prefix)
    return out_path, meta


def find_ranked_candidates(track_query, enabled_sources=None, runtime_cfg=None, max_candidates=6):
    """Return ordered fallback candidates for auto-matching (DJ Pool / AI Batch / Mixset)."""
    cfg = runtime_cfg or {}
    cands = search_all_sources(track_query, enabled_sources=enabled_sources, runtime_cfg=cfg)
    valid = []
    for c in cands:
        dur = c.get("duration")
        if c.get("source_type") in ("slskd", "deezer"):
            valid.append(c)
        elif c.get("url") and (dur is None or (60 <= dur <= 780)):
            valid.append(c)
        if len(valid) >= max_candidates:
            break
    return valid
