import concurrent.futures
import html
import re
import time
import requests

_UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
}
_CHART_CACHE = {}
_CACHE_TTL_SEC = 900  # 15 minutes

AVAILABLE_CHART_SOURCES = [
    "Beatport",
    "DJcity",
    "Soundeo",
    "Traxsource",
    "Deezer Dance",
    "Apple Dance",
]

ALL_DJ_GENRES = [
    # 🔥 Peak-Time / Club Energy
    "🔥 Club Bangers (피크타임 뱅어)",
    "Festival / Big Room Bangers",
    # 🎧 Beatport & Soundeo Official Electronic / Club Genres
    "House",
    "Tech House",
    "Deep House",
    "Afro House",
    "Bass House",
    "Electro House",
    "Future House / Bounce",
    "Funky House",
    "Jackin House",
    "Soulful House",
    "Slap House",
    "Latin House / Guaracha",
    "Melodic House & Techno",
    "Organic House / Downtempo",
    "Progressive House",
    "Minimal / Deep Tech",
    "Indie Dance",
    "Nu Disco / Disco",
    "Dance / Pop",
    "Mainstage / Big Room",
    "Electro (Classic / Detroit / Modern)",
    "Techno (Peak Time / Driving)",
    "Techno (Raw / Deep / Hypnotic)",
    "Hard Techno",
    "Hard Dance / Hardcore / Neo Rave",
    "Hardstyle",
    "Trance (Main Floor)",
    "Trance (Raw / Deep / Hypnotic)",
    "Psy-Trance",
    "Drum & Bass",
    "UK Garage / Bassline",
    "Breaks / Breakbeat / UK Bass",
    "Bass Club",
    "Dubstep / Riddim",
    "140 / Deep Dubstep / Grime",
    "Trap / Future Bass",
    "Electronica",
    "Ambient / Experimental",
    "DJ Tools / Acapellas",
    # 🎛️ DJcity & BPM Supreme Open-Format / Urban / Latin Genres
    "Hip Hop",
    "Trap",
    "R&B",
    "Pop / Top 40",
    "K-Pop",
    "Latin / Reggaeton",
    "Moombahton",
    "Dancehall / Reggae",
    "Afrobeats",
    "Amapiano",
    "Jersey Club",
    "Baltimore / Philly Club",
    "Baile Funk",
    "Dembow",
    "Salsa / Bachata / Merengue",
    "Cumbia",
    "Throwbacks / Classics (80s·90s·00s)",
    "Disco / Funk / Soul",
    "Rock / Alternative / Indie",
    "Country",
    "Mashups / Bootlegs / Redrums",
    # ☕ Lounge / Chill / General
    "Jazz (재즈)",
    "Bossa Nova",
    "City Pop",
    "Lo-Fi / Chillhop",
    "Synthwave / Retro",
    "Acoustic / Folk",
    "Classical (클래식)",
    "OST / 영화·드라마 음악",
    "Piano Solo",
]


def _cache_get(key):
    item = _CHART_CACHE.get(key)
    if item and (time.time() - item["ts"]) < _CACHE_TTL_SEC:
        return item["data"]
    return None


def _cache_set(key, data):
    _CHART_CACHE[key] = {"ts": time.time(), "data": data}


def fetch_soundeo_top_tracks(limit=35):
    """Fetch live trending club tracks directly from Soundeo (/list/tracks + home)."""
    ck = f"soundeo:{limit}"
    cached = _cache_get(ck)
    if cached is not None:
        return cached

    tracks = []
    seen = set()
    for url in ("https://soundeo.com/list/tracks", "https://soundeo.com/"):
        try:
            r = requests.get(url, headers=_UA, timeout=8)
            if r.status_code != 200:
                continue
            matches = re.findall(r'href="/track/[^"]+"[^>]*>([^<]{4,140})<', r.text)
            for raw in matches:
                title = html.unescape(raw).strip()
                title = re.sub(r"\s+", " ", title)
                key = title.lower()
                if " - " in title and key not in seen:
                    seen.add(key)
                    tracks.append({"track": title, "source": "Soundeo"})
                    if len(tracks) >= limit:
                        break
        except Exception:
            continue
        if len(tracks) >= limit:
            break

    _cache_set(ck, tracks)
    return tracks


def fetch_deezer_pool_playlist(pool_name, queries, title_keywords, limit=30):
    """Fetch live Beatport / DJcity / Traxsource chart playlists via Deezer public JSON API."""
    ck = f"dzpool:{pool_name}:{'|'.join(queries)}:{limit}"
    cached = _cache_get(ck)
    if cached is not None:
        return cached

    tracks = []
    seen = set()
    matched_playlists = []
    seen_pl_ids = set()

    for q in queries:
        try:
            r = requests.get(
                "https://api.deezer.com/search/playlist",
                params={"q": q, "limit": 8},
                timeout=6,
            )
            if r.status_code != 200:
                continue
            for pl in r.json().get("data", []):
                pid = pl.get("id")
                ptitle = (pl.get("title") or "").lower()
                nb = pl.get("nb_tracks") or 0
                if not pid or pid in seen_pl_ids or nb < 15:
                    continue
                if any(kw in ptitle for kw in title_keywords):
                    seen_pl_ids.add(pid)
                    matched_playlists.append(pl)
        except Exception:
            continue

    # Prefer newest active playlists (higher Deezer playlist IDs are created/updated more recently)
    matched_playlists.sort(key=lambda p: (min(p.get("nb_tracks", 0), 150) >= 30, p.get("id", 0)), reverse=True)

    for pl in matched_playlists[:2]:
        try:
            tr_r = requests.get(
                f"https://api.deezer.com/playlist/{pl['id']}/tracks",
                params={"limit": min(limit, 40)},
                timeout=6,
            )
            if tr_r.status_code != 200:
                continue
            for item in tr_r.json().get("data", []):
                artist = (item.get("artist") or {}).get("name", "").strip()
                title = (item.get("title") or "").strip()
                if artist and title:
                    full = f"{artist} - {title}"
                    k = full.lower()
                    if k not in seen:
                        seen.add(k)
                        tracks.append({"track": full, "source": pool_name})
                        if len(tracks) >= limit:
                            break
        except Exception:
            continue
        if len(tracks) >= limit:
            break

    _cache_set(ck, tracks)
    return tracks


def _genre_keyword(genres):
    if not genres:
        return ""
    g0 = re.sub(r"\(.*?\)", "", str(genres[0])).strip()
    g0 = re.sub(r"^[^\w가-힣]+", "", g0).strip()
    low = g0.lower()
    if "banger" in low or "big room" in low or "mainstage" in low:
        return "Mainstage" if ("big room" in low or "mainstage" in low) else "Top 100"
    if "throwback" in low or "classic" in low:
        return "Classics"
    if "mashup" in low or "bootleg" in low:
        return "Club Remix"
    if "dj tools" in low or "acapella" in low:
        return "Acapella"
    primary = g0.split("/")[0].strip()
    return primary.replace("&", "and")


def fetch_beatport_tracks(genres=None, limit=30):
    gw = _genre_keyword(genres)
    queries = ["Beatport Top 100"]
    if gw:
        queries.insert(0, f"Beatport {gw}")
    return fetch_deezer_pool_playlist("Beatport", queries, ["beatport"], limit=limit)


def fetch_djcity_tracks(genres=None, limit=30):
    gw = _genre_keyword(genres)
    queries = ["DJcity"]
    if gw:
        queries.append(f"DJcity {gw}")
    return fetch_deezer_pool_playlist("DJcity", queries, ["djcity", "dj city"], limit=limit)


def fetch_traxsource_tracks(genres=None, limit=25):
    return fetch_deezer_pool_playlist("Traxsource", ["Traxsource"], ["traxsource"], limit=limit)


def fetch_deezer_dj_charts(genres=None, limit=25):
    """Fetch live Deezer Dance/Electro/Hip-Hop/Pop official chart tracks."""
    g_text = " ".join(genres or []).lower()
    chart_ids = [113, 106]  # Dance + Electro default
    if any(k in g_text for k in ("hip hop", "trap", "r&b", "hip")):
        chart_ids = [116, 165, 113]
    elif any(k in g_text for k in ("pop", "k-pop", "mainstream", "disco")):
        chart_ids = [132, 113]
    elif any(k in g_text for k in ("jazz", "bossa", "lofi")):
        chart_ids = [129, 106]

    ck = f"deezer:{','.join(map(str, chart_ids))}:{limit}"
    cached = _cache_get(ck)
    if cached is not None:
        return cached

    tracks = []
    seen = set()
    for cid in chart_ids:
        try:
            r = requests.get(f"https://api.deezer.com/chart/{cid}/tracks", params={"limit": 25}, timeout=6)
            if r.status_code != 200:
                continue
            for item in r.json().get("data", []):
                artist = (item.get("artist") or {}).get("name", "").strip()
                title = (item.get("title") or "").strip()
                if artist and title:
                    full = f"{artist} - {title}"
                    if full.lower() not in seen:
                        seen.add(full.lower())
                        tracks.append({"track": full, "source": "Deezer Dance"})
                        if len(tracks) >= limit:
                            break
        except Exception:
            continue
        if len(tracks) >= limit:
            break

    _cache_set(ck, tracks)
    return tracks


def fetch_apple_dance_chart(limit=20):
    """Fetch live Apple Music Dance Top Songs RSS feed."""
    ck = f"apple_dance:{limit}"
    cached = _cache_get(ck)
    if cached is not None:
        return cached

    tracks = []
    try:
        r = requests.get("https://itunes.apple.com/us/rss/topsongs/limit=40/genre=17/json", timeout=6)
        if r.status_code == 200:
            for entry in r.json().get("feed", {}).get("entry", []):
                artist = (entry.get("im:artist") or {}).get("label", "").strip()
                name = (entry.get("im:name") or {}).get("label", "").strip()
                if artist and name:
                    tracks.append({"track": f"{artist} - {name}", "source": "Apple Dance"})
                    if len(tracks) >= limit:
                        break
    except Exception:
        pass

    _cache_set(ck, tracks)
    return tracks


def gather_live_dj_charts(selected_sources, selected_genres=None):
    """Fetch live trending tracks across selected DJ pools/charts in parallel."""
    if not selected_sources:
        return [], {}

    tasks = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for src in selected_sources:
            if src == "Soundeo":
                tasks[src] = ex.submit(fetch_soundeo_top_tracks, 35)
            elif src == "Beatport":
                tasks[src] = ex.submit(fetch_beatport_tracks, selected_genres, 30)
            elif src == "DJcity":
                tasks[src] = ex.submit(fetch_djcity_tracks, selected_genres, 30)
            elif src == "Traxsource":
                tasks[src] = ex.submit(fetch_traxsource_tracks, selected_genres, 25)
            elif src == "Deezer Dance":
                tasks[src] = ex.submit(fetch_deezer_dj_charts, selected_genres, 25)
            elif src == "Apple Dance":
                tasks[src] = ex.submit(fetch_apple_dance_chart, 20)

        all_tracks = []
        counts = {}
        seen = set()
        for src, fut in tasks.items():
            try:
                items = fut.result(timeout=15) or []
            except Exception:
                items = []
            counts[src] = len(items)
            for it in items:
                k = it["track"].lower()
                if k not in seen:
                    seen.add(k)
                    all_tracks.append(it)

    return all_tracks, counts


def extract_query_from_dj_pool_url(url):
    """Extract a clean 'Artist - Track' search query from Beatport/Soundeo/DJcity/BPM Supreme/Traxsource URLs
    so Music Searcher can find official public uploads on YouTube & SoundCloud (without bypassing any paywalls)."""
    import urllib.parse

    low = (url or "").strip().lower()
    pool_hosts = {
        "beatport.com": "Beatport",
        "soundeo.com": "Soundeo",
        "djcity.com": "DJcity",
        "bpmsupreme.com": "BPM Supreme",
        "traxsource.com": "Traxsource",
        "junodownload.com": "Juno Download",
        "1001tracklists.com": "1001Tracklists",
    }
    matched_pool = None
    for host, label in pool_hosts.items():
        if host in low:
            matched_pool = label
            break
    if not matched_pool:
        return None, None

    # 1. For openly readable public pages (e.g. Soundeo track pages), read the <title> tag cleanly
    if matched_pool == "Soundeo":
        try:
            r = requests.get(url, headers=_UA, timeout=6)
            if r.status_code == 200:
                m = re.search(r"<title[^>]*>(.*?)</title>", r.text, flags=re.I | re.S)
                if m:
                    t = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()
                    t = re.sub(r"\s*[|»\-–—]\s*Soundeo.*$", "", t, flags=re.I).strip()
                    if t and len(t) >= 4:
                        return t, matched_pool
        except Exception:
            pass

    # 2. Pure URL slug extraction (instant, works for Beatport/DJcity/BPM Supreme/Traxsource URLs without network)
    parsed = urllib.parse.urlparse(url)
    segs = [urllib.parse.unquote(s) for s in parsed.path.split("/") if s.strip()]
    skip_words = {"track", "tracks", "release", "releases", "digital", "title", "music", "audio", "song", "genre", "chart", "charts", "list"}
    candidates = []
    for seg in segs:
        clean_s = re.sub(r"\.(html?|php|aspx)$", "", seg, flags=re.I)
        if clean_s.lower() in skip_words or clean_s.isdigit():
            continue
        clean_s = re.sub(r"[-_]\d{5,}$", "", clean_s)
        clean_s = re.sub(r"[-_]+", " ", clean_s).strip()
        if len(clean_s) >= 3:
            candidates.append(clean_s)

    if candidates:
        # Longest descriptive path segment is usually the track title / artist-title slug
        best_q = max(candidates, key=len)
        return best_q, matched_pool

    return None, matched_pool


def parse_must_include_tracks(raw_text):
    """Parse user-entered must-include tracks (one per line, supports 'Artist - Title' or 'Title')."""
    if not raw_text or not str(raw_text).strip():
        return []
    out = []
    seen = set()
    for raw_ln in str(raw_text).splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        ln = re.sub(r"^\s*(?:\d+[\.\)\-:]|[-•*▪▶])\s*", "", ln).strip()
        if len(ln) < 2:
            continue
        key = ln.lower()
        if key in seen:
            continue
        seen.add(key)
        if " - " in ln:
            artist, title = ln.split(" - ", 1)
            out.append({"artist": artist.strip(), "title": title.strip(), "raw": ln})
        elif " – " in ln:
            artist, title = ln.split(" – ", 1)
            out.append({"artist": artist.strip(), "title": title.strip(), "raw": ln})
        else:
            out.append({"artist": "", "title": ln, "raw": ln})
    return out


def resolve_target_track_count(base_count, target_minutes=0, user_prompt=""):
    """Compute realistic DJ mixset track count from explicit target_minutes or Korean/English duration in prompt."""
    mins = int(target_minutes or 0)
    if mins <= 0 and user_prompt:
        txt = str(user_prompt)
        m_hm = re.search(r"(\d+)\s*시간\s*(\d+)\s*분", txt)
        m_h = re.search(r"(\d+(?:\.\d+)?)\s*(?:시간|hours?|hrs?)", txt, flags=re.I)
        m_m = re.search(r"(\d+)\s*(?:분|mins?|minutes?)", txt, flags=re.I)
        if m_hm:
            mins = int(m_hm.group(1)) * 60 + int(m_hm.group(2))
        elif m_h:
            mins = int(round(float(m_h.group(1)) * 60))
        elif m_m:
            mins = int(m_m.group(1))
    if mins > 0:
        # Club DJ blending averages ~3.0 minutes per track after 16-beat transitions
        est = max(4, min(40, int(round(mins / 3.0))))
        return est, mins
    return max(4, min(40, int(base_count or 10))), 0


def _norm_toks(s):
    return set(re.findall(r"[a-z0-9가-힣]{2,}", (s or "").lower()))


def enforce_must_include_tracks(tracks, must_tracks, target_count):
    """Guarantee 100% of user's must-include tracks appear in the final AI playlist."""
    if not must_tracks:
        return tracks
    result = list(tracks or [])
    matched_indices = set()
    missing = []

    for mt in must_tracks:
        m_toks = _norm_toks(mt["raw"])
        t_toks = _norm_toks(mt["title"])
        found_idx = None
        for idx, tr in enumerate(result):
            cand = f"{tr.get('artist', '')} {tr.get('title', '')}"
            c_toks = _norm_toks(cand)
            if m_toks and len(m_toks & c_toks) / len(m_toks) >= 0.6:
                found_idx = idx
                break
            if t_toks and len(t_toks & c_toks) / len(t_toks) >= 0.75:
                found_idx = idx
                break
        if found_idx is not None:
            matched_indices.add(found_idx)
            r_txt = result[found_idx].get("reason") or ""
            if "필수 희망곡" not in r_txt:
                result[found_idx]["reason"] = f"[필수 희망곡] {r_txt}".strip()
        else:
            missing.append({
                "title": mt["title"] or mt["raw"],
                "artist": mt["artist"] or "Various",
                "reason": "[필수 희망곡] 요청하신 필수 포함 트랙입니다.",
            })

    if missing:
        # Spread missing tracks cleanly at the front/early slots and trim non-mandatory extras if over target_count
        final_len = max(int(target_count or len(result)), len(must_tracks))
        non_mand = [tr for idx, tr in enumerate(result) if idx not in matched_indices]
        mand = [tr for idx, tr in enumerate(result) if idx in matched_indices]
        keep_extra = max(0, final_len - len(mand) - len(missing))
        # Interleave mandatory tracks naturally instead of dumping all at the end
        combined = missing + mand + non_mand[:keep_extra]
        return combined

    return result


