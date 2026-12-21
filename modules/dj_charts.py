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
    "BPM Supreme",
    "Deezer Dance",
    "Apple Dance",
]

TOTAL_DIGGING_POOLS = [
    "Beatport",
    "Soundeo",
    "Traxsource",
    "DJcity",
    "BPM Supreme",
]

QUICK_DIGGING_GENRES = [
    "Disco House",
    "Tech House",
    "Afro House",
    "Funky House",
    "Nu Disco",
    "Deep House",
    "Melodic Techno",
    "Hard Techno",
    "Hip-Hop",
    "Amapiano",
]

DIGGING_GENRE_OPTIONS = [
    "Disco House",
    "Funky House",
    "Jackin House",
    "Nu Disco / Disco",
    "House",
    "Tech House",
    "Afro House",
    "Deep House",
    "Soulful House",
    "Bass House",
    "Future House",
    "Progressive House",
    "Organic House",
    "Minimal / Deep Tech",
    "Melodic House & Techno",
    "Hard Techno",
    "Techno",
    "Indie Dance",
    "Trance",
    "Drum & Bass",
    "UK Garage / Bassline",
    "Dubstep / Bass",
    "Big Room / Mainstage",
    "Hip-Hop / Trap",
    "R&B",
    "Amapiano",
    "Afrobeats",
    "Latin / Reggaeton",
    "Dance / Pop",
    "Jersey Club / Breaks",
]

# Official Soundeo genreFilter IDs (aligned with Beatport/Soundeo taxonomy)
SOUNDEO_GENRE_IDS = {
    "140 / Deep Dubstep / Grime": "95",
    "African": "102",
    "Afro House": "89",
    "Amapiano": "98",
    "Ambient / Experimental": "100",
    "Bass / Club": "85",
    "Bass House": "91",
    "Big Room": "79",
    "Brazilian Funk": "101",
    "Breaks / Breakbeat / UK Bass": "9",
    "Caribbean": "103",
    "Country": "104",
    "Dance / Pop": "39",
    "Deep House": "12",
    "DJ Tools": "16",
    "Downtempo": "63",
    "Drum & Bass": "1",
    "Dubstep": "18",
    "Electro": "94",
    "Electro House": "17",
    "Electronica": "3",
    "Funk / Soul / Disco": "40",
    "Funky House": "81",
    "Future House": "65",
    "Glitch Hop": "49",
    "Hard Dance / Hardcore": "8",
    "Hard Techno": "2",
    "Hip-Hop": "105",
    "House": "5",
    "Indie Dance": "37",
    "Indie Tech": "112",
    "Jackin House": "97",
    "Latin": "106",
    "Latin Electronic": "111",
    "Leftfield House & Techno": "80",
    "Melodic House & Techno": "90",
    "Minimal / Deep Tech": "14",
    "Nu Disco / Disco": "50",
    "Organic House": "93",
    "Pop": "107",
    "Progressive House": "15",
    "Psy-Trance": "13",
    "R&B": "108",
    "Reggae / Dancehall / Dub": "41",
    "Rock": "109",
    "Tech House": "11",
    "Techno (Peak Time / Driving)": "6",
    "Techno (Raw / Deep / Hypnotic)": "92",
    "Trance": "7",
    "Trance (Raw / Deep / Hypnotic)": "99",
    "Trap / Future Bass": "87",
    "Trap / Wave": "38",
    "UK Garage / Bassline": "86",
}

# Cross-pool genre synonym & tag mapping (handles English + Korean DJ terminology)
_GENRE_SYNONYM_RULES = [
    {
        "canonical": "Disco House",
        "aliases": ["disco house", "디스코 하우스", "디스코하우스", "french house", "프렌치 하우스"],
        "beatport": ["Funky House", "Nu Disco"],
        "traxsource": ["Jackin House", "Nu Disco", "Soulful House"],
        "soundeo": [("81", "Funky House"), ("50", "Nu Disco / Disco")],
        "djcity": ["Disco", "House", "Funky House"],
        "bpmsupreme": ["Disco", "House", "Nu Disco"],
    },
    {
        "canonical": "Funky House",
        "aliases": ["funky house", "펑키 하우스", "펑키하우스"],
        "beatport": ["Funky House", "Jackin House"],
        "traxsource": ["Jackin House", "Soulful House", "House"],
        "soundeo": [("81", "Funky House"), ("97", "Jackin House")],
        "djcity": ["Funky House", "House"],
        "bpmsupreme": ["Funky House", "House"],
    },
    {
        "canonical": "Jackin House",
        "aliases": ["jackin house", "jackin", "재킨 하우스", "재킨하우스"],
        "beatport": ["Jackin House", "Funky House"],
        "traxsource": ["Jackin House", "House"],
        "soundeo": [("97", "Jackin House"), ("81", "Funky House")],
        "djcity": ["House"],
        "bpmsupreme": ["House"],
    },
    {
        "canonical": "Nu Disco / Disco",
        "aliases": ["nu disco", "nu-disco", "disco", "누디스코", "누 디스코", "디스코", "italo disco"],
        "beatport": ["Nu Disco", "Funky House"],
        "traxsource": ["Nu Disco", "Indie Dance"],
        "soundeo": [("50", "Nu Disco / Disco"), ("40", "Funk / Soul / Disco")],
        "djcity": ["Disco", "Nu Disco", "Funk"],
        "bpmsupreme": ["Disco", "Funk", "House"],
    },
    {
        "canonical": "Tech House",
        "aliases": ["tech house", "테크 하우스", "테크하우스"],
        "beatport": ["Tech House"],
        "traxsource": ["Tech House", "House"],
        "soundeo": [("11", "Tech House"), ("14", "Minimal / Deep Tech")],
        "djcity": ["Tech House", "House"],
        "bpmsupreme": ["Tech House", "House"],
    },
    {
        "canonical": "Afro House",
        "aliases": ["afro house", "아프로 하우스", "아프로하우스"],
        "beatport": ["Afro House"],
        "traxsource": ["Afro House", "Soulful House"],
        "soundeo": [("89", "Afro House"), ("102", "African")],
        "djcity": ["Afro House", "Afrobeats"],
        "bpmsupreme": ["Afro House", "Afrobeats"],
    },
    {
        "canonical": "Deep House",
        "aliases": ["deep house", "딥 하우스", "딥하우스"],
        "beatport": ["Deep House"],
        "traxsource": ["Deep House", "Soulful House"],
        "soundeo": [("12", "Deep House"), ("93", "Organic House")],
        "djcity": ["Deep House", "House"],
        "bpmsupreme": ["Deep House", "House"],
    },
    {
        "canonical": "Soulful House",
        "aliases": ["soulful house", "소울풀 하우스", "소울풀하우스", "vocal house"],
        "beatport": ["House", "Deep House"],
        "traxsource": ["Soulful House", "Deep House"],
        "soundeo": [("5", "House"), ("12", "Deep House")],
        "djcity": ["House", "Soulful"],
        "bpmsupreme": ["House", "R&B"],
    },
    {
        "canonical": "Bass House",
        "aliases": ["bass house", "베이스 하우스", "베이스하우스"],
        "beatport": ["Bass House", "Electro House"],
        "traxsource": ["House", "Tech House"],
        "soundeo": [("91", "Bass House"), ("85", "Bass / Club")],
        "djcity": ["Bass House", "House"],
        "bpmsupreme": ["Bass House", "EDM"],
    },
    {
        "canonical": "Future House",
        "aliases": ["future house", "퓨처 하우스", "퓨처하우스", "future bounce"],
        "beatport": ["Future House", "Mainstage"],
        "traxsource": ["House"],
        "soundeo": [("65", "Future House"), ("39", "Dance / Pop")],
        "djcity": ["Future House", "Dance"],
        "bpmsupreme": ["Future House", "EDM"],
    },
    {
        "canonical": "Progressive House",
        "aliases": ["progressive house", "프로그레시브 하우스", "프로그레시브"],
        "beatport": ["Progressive House", "Melodic House"],
        "traxsource": ["Progressive House", "Deep House"],
        "soundeo": [("15", "Progressive House"), ("90", "Melodic House & Techno")],
        "djcity": ["Progressive House", "House"],
        "bpmsupreme": ["Progressive House", "EDM"],
    },
    {
        "canonical": "Organic House",
        "aliases": ["organic house", "오가닉 하우스", "downtempo", "다운템포"],
        "beatport": ["Organic House", "Deep House"],
        "traxsource": ["Deep House", "Afro House"],
        "soundeo": [("93", "Organic House"), ("63", "Downtempo")],
        "djcity": ["Organic House", "Deep House"],
        "bpmsupreme": ["Deep House"],
    },
    {
        "canonical": "Minimal / Deep Tech",
        "aliases": ["minimal", "deep tech", "미니멀", "딥테크", "minimal house"],
        "beatport": ["Minimal", "Tech House"],
        "traxsource": ["Minimal", "Tech House"],
        "soundeo": [("14", "Minimal / Deep Tech"), ("11", "Tech House")],
        "djcity": ["Tech House"],
        "bpmsupreme": ["Tech House"],
    },
    {
        "canonical": "Melodic House & Techno",
        "aliases": ["melodic techno", "melodic house", "멜로딕 테크노", "멜로딕 하우스", "멜로딕"],
        "beatport": ["Melodic House", "Techno"],
        "traxsource": ["Progressive House", "Deep House"],
        "soundeo": [("90", "Melodic House & Techno"), ("15", "Progressive House")],
        "djcity": ["Melodic Techno", "Techno"],
        "bpmsupreme": ["Techno", "House"],
    },
    {
        "canonical": "Hard Techno",
        "aliases": ["hard techno", "하드 테크노", "하드테크노", "industrial techno", "schranz"],
        "beatport": ["Hard Techno", "Techno"],
        "traxsource": ["Techno"],
        "soundeo": [("2", "Hard Techno"), ("8", "Hard Dance / Hardcore")],
        "djcity": ["Hard Techno", "Techno"],
        "bpmsupreme": ["Techno", "EDM"],
    },
    {
        "canonical": "Techno",
        "aliases": ["techno", "테크노", "peak time techno", "raw techno", "hypnotic techno"],
        "beatport": ["Techno", "Hard Techno"],
        "traxsource": ["Techno", "Tech House"],
        "soundeo": [("6", "Techno (Peak Time / Driving)"), ("92", "Techno (Raw / Deep / Hypnotic)")],
        "djcity": ["Techno"],
        "bpmsupreme": ["Techno"],
    },
    {
        "canonical": "Indie Dance",
        "aliases": ["indie dance", "인디 댄스", "인디댄스", "dark disco"],
        "beatport": ["Indie Dance", "Nu Disco"],
        "traxsource": ["Indie Dance", "Nu Disco"],
        "soundeo": [("37", "Indie Dance"), ("50", "Nu Disco / Disco")],
        "djcity": ["Indie Dance", "House"],
        "bpmsupreme": ["Dance", "House"],
    },
    {
        "canonical": "House",
        "aliases": ["house", "하우스", "classic house", "club house"],
        "beatport": ["House", "Tech House"],
        "traxsource": ["House", "Soulful House"],
        "soundeo": [("5", "House"), ("81", "Funky House")],
        "djcity": ["House"],
        "bpmsupreme": ["House"],
    },
    {
        "canonical": "Trance",
        "aliases": ["trance", "트랜스", "psytrance", "psy-trance", "싸이트랜스", "uplifting trance"],
        "beatport": ["Trance", "Psy-Trance"],
        "traxsource": ["Progressive House"],
        "soundeo": [("7", "Trance"), ("13", "Psy-Trance")],
        "djcity": ["Trance", "EDM"],
        "bpmsupreme": ["Trance", "EDM"],
    },
    {
        "canonical": "Drum & Bass",
        "aliases": ["drum & bass", "drum and bass", "dnb", "d&b", "드럼앤베이스", "드럼 앤 베이스", "jungle"],
        "beatport": ["Drum & Bass"],
        "traxsource": ["Drum & Bass"],
        "soundeo": [("1", "Drum & Bass")],
        "djcity": ["Drum & Bass", "Electronic"],
        "bpmsupreme": ["Drum & Bass", "EDM"],
    },
    {
        "canonical": "UK Garage / Bassline",
        "aliases": ["uk garage", "ukg", "garage", "speed garage", "bassline", "개러지", "uk 개러지"],
        "beatport": ["UK Garage", "Bass"],
        "traxsource": ["Garage", "House"],
        "soundeo": [("86", "UK Garage / Bassline"), ("9", "Breaks / Breakbeat / UK Bass")],
        "djcity": ["UK Garage", "House"],
        "bpmsupreme": ["UK Garage", "House"],
    },
    {
        "canonical": "Dubstep / Bass",
        "aliases": ["dubstep", "덥스텝", "riddim", "140", "grime"],
        "beatport": ["Dubstep", "140"],
        "traxsource": ["Bass"],
        "soundeo": [("18", "Dubstep"), ("95", "140 / Deep Dubstep / Grime")],
        "djcity": ["Dubstep", "Bass"],
        "bpmsupreme": ["Dubstep", "EDM"],
    },
    {
        "canonical": "Big Room / Mainstage",
        "aliases": ["big room", "mainstage", "edm", "festival", "빅룸", "메인스테이지", "페스티벌"],
        "beatport": ["Mainstage", "Big Room"],
        "traxsource": ["House"],
        "soundeo": [("79", "Big Room"), ("17", "Electro House")],
        "djcity": ["EDM", "Dance"],
        "bpmsupreme": ["EDM", "Big Room"],
    },
    {
        "canonical": "Hip-Hop / Trap",
        "aliases": ["hip-hop", "hip hop", "hiphop", "힙합", "trap", "트랩", "rap", "랩"],
        "beatport": ["Trap", "Hip-Hop"],
        "traxsource": ["Hip Hop"],
        "soundeo": [("105", "Hip-Hop"), ("87", "Trap / Future Bass")],
        "djcity": ["Hip-Hop", "Trap"],
        "bpmsupreme": ["Hip-Hop", "Trap"],
    },
    {
        "canonical": "R&B",
        "aliases": ["r&b", "rnb", "알앤비", "soul", "소울"],
        "beatport": ["R&B", "Dance"],
        "traxsource": ["Soulful House", "R&B"],
        "soundeo": [("108", "R&B"), ("40", "Funk / Soul / Disco")],
        "djcity": ["R&B", "Hip-Hop"],
        "bpmsupreme": ["R&B", "Hip-Hop"],
    },
    {
        "canonical": "Amapiano",
        "aliases": ["amapiano", "아마피아노"],
        "beatport": ["Amapiano", "Afro House"],
        "traxsource": ["Amapiano", "Afro House"],
        "soundeo": [("98", "Amapiano"), ("89", "Afro House")],
        "djcity": ["Amapiano", "Afrobeats"],
        "bpmsupreme": ["Amapiano", "Afrobeats"],
    },
    {
        "canonical": "Afrobeats",
        "aliases": ["afrobeats", "afrobeat", "아프로비츠", "아프로비트"],
        "beatport": ["Afro House", "Dance"],
        "traxsource": ["Afro House"],
        "soundeo": [("102", "African"), ("89", "Afro House")],
        "djcity": ["Afrobeats", "Dancehall"],
        "bpmsupreme": ["Afrobeats", "Hip-Hop"],
    },
    {
        "canonical": "Latin / Reggaeton",
        "aliases": ["latin", "reggaeton", "라틴", "레게톤", "latin house", "guaracha", "baile funk", "dembow"],
        "beatport": ["Latin", "Tech House"],
        "traxsource": ["Latin", "Afro House"],
        "soundeo": [("106", "Latin"), ("111", "Latin Electronic")],
        "djcity": ["Latin", "Reggaeton"],
        "bpmsupreme": ["Latin", "Reggaeton"],
    },
    {
        "canonical": "Dance / Pop",
        "aliases": ["pop", "dance", "top 40", "팝", "댄스", "댄스팝", "k-pop", "kpop", "케이팝"],
        "beatport": ["Dance / Pop", "Mainstage"],
        "traxsource": ["House", "Nu Disco"],
        "soundeo": [("39", "Dance / Pop"), ("107", "Pop")],
        "djcity": ["Pop", "Dance"],
        "bpmsupreme": ["Pop", "Top 40", "Dance"],
    },
    {
        "canonical": "Jersey Club / Breaks",
        "aliases": ["jersey club", "저지클럽", "저지 클럽", "breaks", "breakbeat", "브레이크비트"],
        "beatport": ["Breaks", "Bass"],
        "traxsource": ["Breaks"],
        "soundeo": [("9", "Breaks / Breakbeat / UK Bass"), ("85", "Bass / Club")],
        "djcity": ["Jersey Club", "Club"],
        "bpmsupreme": ["Jersey Club", "Club"],
    },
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
    gw = _genre_keyword(genres)
    queries = ["Traxsource"]
    if gw:
        queries.insert(0, f"Traxsource {gw}")
    return fetch_deezer_pool_playlist("Traxsource", queries, ["traxsource"], limit=limit)


def fetch_bpmsupreme_tracks(genres=None, limit=25):
    gw = _genre_keyword(genres)
    queries = ["BPM Supreme"]
    if gw:
        queries.insert(0, f"BPM Supreme {gw}")
    return fetch_deezer_pool_playlist("BPM Supreme", queries, ["bpm supreme", "bpmsupreme"], limit=limit)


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
            elif src == "BPM Supreme":
                tasks[src] = ex.submit(fetch_bpmsupreme_tracks, selected_genres, 25)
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


# =========================================================================
# 🎛️ Total DJ Pool Genre Digging Engine (Beatport · Soundeo · Traxsource · DJcity · BPM Supreme)
# =========================================================================

def resolve_genre_mapping(genre_query):
    """Map a user-entered genre (English or Korean) into pool-specific genres/tags."""
    raw = re.sub(r"\(.*?\)", "", str(genre_query or "")).strip()
    raw = re.sub(r"^[^\w가-힣]+", "", raw).strip()
    low = raw.lower()
    if not low:
        return {
            "canonical": "House",
            "query": "House",
            "beatport": ["Top 100", "House"],
            "traxsource": ["House", "Soulful House"],
            "soundeo": [("5", "House")],
            "djcity": ["House"],
            "bpmsupreme": ["House"],
        }

    # 1. Exact alias match first
    for rule in _GENRE_SYNONYM_RULES:
        for alias in rule["aliases"]:
            if low == alias:
                return {**rule, "query": raw}

    # 2. Substring match (longest alias wins, e.g. 'disco house' beats 'house')
    best_rule = None
    best_len = 0
    for rule in _GENRE_SYNONYM_RULES:
        for alias in rule["aliases"]:
            if alias in low or (len(low) >= 4 and low in alias):
                if len(alias) > best_len:
                    best_len = len(alias)
                    best_rule = rule
    if best_rule:
        return {**best_rule, "query": raw}

    # 3. Direct match against Soundeo's 53 official genre names
    sd_matches = []
    for gname, gid in SOUNDEO_GENRE_IDS.items():
        if low in gname.lower() or any(tok in gname.lower() for tok in re.findall(r"[a-z0-9]{3,}", low)):
            sd_matches.append((gid, gname))
            if len(sd_matches) >= 2:
                break

    clean_en = re.sub(r"[^a-zA-Z0-9\s&/\-]", "", raw).strip() or raw
    return {
        "canonical": raw,
        "query": raw,
        "beatport": [clean_en],
        "traxsource": [clean_en],
        "soundeo": sd_matches,
        "djcity": [clean_en],
        "bpmsupreme": [clean_en],
    }


def _canonical_track_key(track_title):
    """Normalize 'Artist - Track (Original Mix)' into a cross-pool deduplication key."""
    s = str(track_title or "").lower()
    s = html.unescape(s)
    # Strip mix qualifiers so '(Original Mix)' on Soundeo merges with 'Title' on Beatport/Deezer
    s = re.sub(
        r"\((?:original|extended|radio|club|dub|main|clean|dirty|intro|outro|short|full|vip|edit|version|mix)[^)]*\)",
        " ",
        s,
        flags=re.I,
    )
    s = re.sub(r"\[[^\]]*\]", " ", s)
    s = re.sub(r"\b(?:feat\.?|ft\.?|featuring)\b", " ", s, flags=re.I)
    s = re.sub(r"[^a-z0-9가-힣]+", " ", s)
    tokens = sorted(set(t for t in s.split() if len(t) >= 2))
    if not tokens:
        return re.sub(r"\s+", " ", s).strip()
    return " ".join(tokens[:10])


def _parse_duration_sec(time_str):
    if not time_str:
        return None
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", str(time_str))
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def _fmt_duration(sec):
    if not sec or sec <= 0:
        return ""
    return f"{int(sec) // 60}:{int(sec) % 60:02d}"


def _parse_soundeo_trackitems(page_html, default_genre="", limit=35):
    """Parse rich track metadata from Soundeo HTML trackitem blocks."""
    tracks = []
    seen = set()
    # Split on <div class="trackitem"
    chunks = re.split(r'<div\s+class="trackitem"[^>]*>', page_html)
    for chunk in chunks[1:]:
        block = chunk[:2600]
        m_link = re.search(r'href="(/track/[^"]+)"[^>]*>([^<]{4,180})</a>', block)
        if not m_link:
            continue
        rel_url = m_link.group(1).strip()
        full_title = re.sub(r"\s+", " ", html.unescape(m_link.group(2))).strip()
        if " - " not in full_title:
            continue
        dedup_k = full_title.lower()
        if dedup_k in seen:
            continue
        seen.add(dedup_k)

        artist_p, title_p = full_title.split(" - ", 1)
        m_prev = re.search(r'data-track-url="([^"]+)"', block)
        m_cov = re.search(r'<img[^>]+src="(https?://[^"]+)"', block)
        m_time = re.search(r"<time>([^<]+)</time>", block)
        m_label = re.search(r'<i>by</i>\s*<a[^>]*>([^<]+)</a>', block)
        m_date = re.search(r'<i>at</i>\s*(?:<span[^>]*>)?(\d{4}-\d{2}-\d{2})', block)
        m_genre = re.search(r'<i>in</i>\s*<a[^>]*>([^<]+)</a>', block)

        dur_str = m_time.group(1).strip() if m_time else ""
        cover_u = html.unescape(m_cov.group(1)) if m_cov else ""
        # Upgrade tiny 50px Soundeo cover thumbnails when pattern matches
        if cover_u and "-50.jpg" in cover_u:
            cover_u = cover_u.replace("-50.jpg", "-500.jpg")

        tracks.append({
            "title": full_title,
            "artist": artist_p.strip(),
            "track_name": title_p.strip(),
            "source": "Soundeo",
            "sources": ["Soundeo"],
            "source_urls": {"Soundeo": f"https://soundeo.com{rel_url}"},
            "preview_url": html.unescape(m_prev.group(1)) if m_prev else "",
            "cover_url": cover_u,
            "label": html.unescape(m_label.group(1)).strip() if m_label else "",
            "release_date": m_date.group(1).strip() if m_date else "",
            "genre": html.unescape(m_genre.group(1)).strip() if m_genre else default_genre,
            "duration": _parse_duration_sec(dur_str),
            "duration_str": dur_str,
            "match_note": f"Soundeo · {html.unescape(m_genre.group(1)).strip() if m_genre else default_genre}".strip(" ·"),
            "is_genre_exact": True,
        })
        if len(tracks) >= limit:
            break
    return tracks


def parse_genre_queries(genre_input):
    """Split a string ('Disco House, Tech House') or list into clean unique genre strings."""
    if not genre_input:
        return []
    raw_list = genre_input if isinstance(genre_input, (list, tuple, set)) else [str(genre_input)]
    out = []
    seen = set()
    for item in raw_list:
        for part in re.split(r"[,+;\n]+", str(item or "")):
            g = part.strip()
            if not g:
                continue
            k = g.lower()
            if k not in seen:
                seen.add(k)
                out.append(g)
    return out


def resolve_multi_genre_mapping(genre_inputs):
    """Merge pool-specific mappings for 1 or more genres in balanced round-robin order."""
    genres = parse_genre_queries(genre_inputs)
    if not genres:
        return resolve_genre_mapping("")
    if len(genres) == 1:
        mp = resolve_genre_mapping(genres[0])
        mp["genres"] = [genres[0]]
        return mp

    singles = [resolve_genre_mapping(g) for g in genres]
    merged = {
        "canonical": " + ".join(dict.fromkeys(m["canonical"] for m in singles)),
        "query": ", ".join(genres),
        "genres": genres,
        "beatport": [],
        "traxsource": [],
        "soundeo": [],
        "djcity": [],
        "bpmsupreme": [],
    }
    for key in ("beatport", "traxsource", "djcity", "bpmsupreme"):
        seen = set()
        max_n = max((len(m.get(key) or []) for m in singles), default=0)
        for idx in range(max_n):
            for m in singles:
                vals = m.get(key) or []
                if idx < len(vals):
                    v = vals[idx]
                    if v.lower() not in seen:
                        seen.add(v.lower())
                        merged[key].append(v)

    seen_sd = set()
    max_sd = max((len(m.get("soundeo") or []) for m in singles), default=0)
    for idx in range(max_sd):
        for m in singles:
            vals = m.get("soundeo") or []
            if idx < len(vals):
                gid, gname = vals[idx]
                if gid not in seen_sd:
                    seen_sd.add(gid)
                    merged["soundeo"].append((gid, gname))
    return merged


_ITUNES_META_CACHE = {}
_BPM_EST_CACHE = {}


def _clean_query_for_itunes(title):
    s = html.unescape(str(title or ""))
    s = re.sub(
        r"\((?:original|extended|radio|club|dub|main|clean|dirty|intro|outro|short|full|edit|version|mix|rework|remix)[^)]*\)",
        " ",
        s,
        flags=re.I,
    )
    s = re.sub(r"\[[^\]]*\]", " ", s)
    s = re.sub(r"\b(?:feat\.?|ft\.?|featuring)\b", " ", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" -|")
    return s


def _lookup_itunes_track_meta(title):
    """Look up reliable Apple/iTunes album art (is1-ssl.mzstatic.com) and 30s preview URL."""
    q = _clean_query_for_itunes(title)
    if not q:
        return {"cover_url": "", "preview_url": ""}
    ck = q.lower()
    if ck in _ITUNES_META_CACHE:
        return _ITUNES_META_CACHE[ck]

    q_toks = _norm_toks(q)
    best = {"cover_url": "", "preview_url": ""}
    try:
        r = requests.get(
            "https://itunes.apple.com/search",
            params={"term": q[:110], "entity": "song", "limit": 5},
            timeout=5,
        )
        if r.status_code == 200:
            best_score = 0.0
            for item in (r.json() or {}).get("results") or []:
                art100 = item.get("artworkUrl100") or ""
                prev = item.get("previewUrl") or ""
                if not art100 and not prev:
                    continue
                cand = f"{item.get('artistName', '')} {item.get('trackName', '')}"
                c_toks = _norm_toks(cand)
                if not q_toks or not c_toks:
                    continue
                overlap = len(q_toks & c_toks)
                ratio = overlap / max(1, min(len(q_toks), len(c_toks)))
                if overlap >= 2 and ratio >= 0.45 and ratio > best_score:
                    best_score = ratio
                    best = {
                        "cover_url": art100.replace("100x100bb", "300x300bb") if art100 else "",
                        "preview_url": prev,
                    }
    except Exception:
        pass

    _ITUNES_META_CACHE[ck] = best
    return best


def enrich_tracks_with_itunes_media(tracks, max_workers=12):
    """Fill missing/unreachable covers & preview URLs in parallel via Apple iTunes (mzstatic.com)."""
    if not tracks:
        return tracks
    targets = []
    for tr in tracks:
        cov = str(tr.get("cover_url") or "")
        prev = str(tr.get("preview_url") or "")
        need_cov = (not cov) or ("dzcdn.net" in cov)
        need_prev = (not prev) or ("dzcdn.net" in prev)
        if need_cov or need_prev:
            targets.append(tr)
    if not targets:
        return tracks

    def _work(tr):
        meta = _lookup_itunes_track_meta(tr.get("title", ""))
        cov = str(tr.get("cover_url") or "")
        prev = str(tr.get("preview_url") or "")
        if (not cov or "dzcdn.net" in cov):
            tr["cover_url"] = meta.get("cover_url") or ""
        if (not prev or "dzcdn.net" in prev):
            tr["preview_url"] = meta.get("preview_url") or ""
        return tr

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(max_workers, len(targets))) as ex:
        list(ex.map(_work, targets))
    return tracks


def _estimate_bpm_from_preview_url(preview_url):
    """Ultra-fast lock-free BPM estimation (~50ms total) from a 30s preview stream via ffmpeg + NumPy kick-envelope autocorrelation."""
    if not preview_url or "dzcdn.net" in preview_url:
        return None
    if preview_url in _BPM_EST_CACHE:
        return _BPM_EST_CACHE[preview_url]

    bpm_val = None
    try:
        import subprocess
        import numpy as np
        from modules.storage import SUBPROCESS_FLAGS

        r = requests.get(preview_url, headers=_UA, timeout=4)
        if r.status_code != 200 or len(r.content) < 8000:
            _BPM_EST_CACHE[preview_url] = None
            return None

        # Isolate kick/bass rhythm band (40-260Hz) at 8kHz mono for fast, rock-solid DJ BPM detection
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-i", "pipe:0",
            "-ss", "3", "-t", "14",
            "-af", "highpass=f=40,lowpass=f=260",
            "-ac", "1", "-ar", "8000",
            "-f", "f32le", "pipe:1",
        ]
        proc = subprocess.run(
            cmd,
            input=r.content,
            capture_output=True,
            creationflags=SUBPROCESS_FLAGS,
            timeout=6,
        )
        if proc.returncode == 0 and proc.stdout and len(proc.stdout) >= 8000 * 4 * 4:
            y = np.frombuffer(proc.stdout, dtype=np.float32)
            hop = 80  # 10ms hop -> 100 Hz envelope rate
            n_frames = len(y) // hop
            if n_frames >= 300:
                frames = y[:n_frames * hop].reshape(n_frames, hop)
                rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
                onset = np.maximum(0.0, np.diff(rms, prepend=rms[0]))
                onset = onset - np.mean(onset)
                if np.std(onset) > 1e-6:
                    n_fft = 1 << int(np.ceil(np.log2(len(onset) * 2)))
                    spec = np.fft.rfft(onset, n=n_fft)
                    ac = np.fft.irfft(spec * np.conj(spec), n=n_fft)[:len(onset)]
                    if ac[0] > 0:
                        ac = ac / ac[0]
                    # Evaluate candidate lags for 70..178 BPM with harmonic reinforcement (2x, 3x beat period)
                    lag_min = 33  # ~181 BPM
                    lag_max = min(86, len(ac) // 3 - 1)  # ~70 BPM
                    if lag_max > lag_min + 4:
                        lags = np.arange(lag_min, lag_max + 1)
                        scores = ac[lags] + 0.55 * ac[2 * lags] + 0.25 * ac[3 * lags]
                        # Gentle DJ tempo prior centered around 124 BPM
                        cand_bpms = 6000.0 / lags
                        prior = 1.0 + 0.12 * np.exp(-0.5 * ((cand_bpms - 124.0) / 28.0) ** 2)
                        scores = scores * prior
                        best_i = int(np.argmax(scores))
                        best_lag = float(lags[best_i])
                        # Parabolic peak refinement
                        if 0 < best_i < len(scores) - 1:
                            y0, y1, y2 = scores[best_i - 1], scores[best_i], scores[best_i + 1]
                            denom = (y0 - 2.0 * y1 + y2)
                            if abs(denom) > 1e-9:
                                best_lag += 0.5 * (y0 - y2) / denom
                        raw_bpm = 6000.0 / best_lag
                        if 65 <= raw_bpm <= 185:
                            bpm_val = int(round(raw_bpm))
    except Exception:
        bpm_val = None

    _BPM_EST_CACHE[preview_url] = bpm_val
    return bpm_val


def _bpm_matches_range(bpm, min_bpm, max_bpm):
    if not bpm:
        return False
    for cand in (bpm, bpm * 2.0, bpm / 2.0):
        if (min_bpm - 1.5) <= cand <= (max_bpm + 1.5):
            return int(round(cand))
    return False


def _fetch_soundeo_genre_dig(mapping, limit=30, bpm_range=None):
    """Fetch genre tracks directly from Soundeo (official genreFilter IDs + native bpmFilter + searchFilter fallback)."""
    sd_genres = mapping.get("soundeo") or []
    query_txt = mapping.get("query") or mapping.get("canonical") or ""
    bpm_str = f"{int(bpm_range[0])},{int(bpm_range[1])}" if bpm_range else ""
    ck = f"dig:soundeo:{sd_genres}:{query_txt.lower()}:{bpm_str}:{limit}"
    cached = _cache_get(ck)
    if cached is not None:
        return cached

    per_bucket = []
    if sd_genres:
        max_sd = min(6, max(2, len(mapping.get("genres") or [1]) * 2))
        chosen_sd = sd_genres[:max_sd]
        per_limit = max(10, (limit // max(1, len(chosen_sd))) + 6)
        for gid, gname in chosen_sd:
            try:
                params = {"availableFilter": "0", "genreFilter": gid}
                if bpm_str:
                    params["bpmFilter"] = bpm_str
                r = requests.get("https://soundeo.com/list/tracks", params=params, headers=_UA, timeout=9)
                if r.status_code == 200 and "trackitem" in r.text:
                    items = _parse_soundeo_trackitems(r.text, default_genre=gname, limit=per_limit)
                    if items:
                        if bpm_range:
                            for it in items:
                                it["bpm_verified"] = True
                                it["bpm_range_tag"] = f"{int(bpm_range[0])}-{int(bpm_range[1])} BPM"
                        per_bucket.append(items)
            except Exception:
                continue

    # Fallback to Soundeo searchFilter if no genre ID matched or returned empty
    if not per_bucket and query_txt:
        try:
            params = {"availableFilter": "0", "searchFilter": (mapping.get("genres") or [query_txt])[0]}
            if bpm_str:
                params["bpmFilter"] = bpm_str
            r = requests.get(
                "https://soundeo.com/list/tracks",
                params=params,
                headers=_UA,
                timeout=9,
            )
            if r.status_code == 200 and "trackitem" in r.text:
                items = _parse_soundeo_trackitems(r.text, default_genre=query_txt, limit=limit)
                if items:
                    if bpm_range:
                        for it in items:
                            it["bpm_verified"] = True
                            it["bpm_range_tag"] = f"{int(bpm_range[0])}-{int(bpm_range[1])} BPM"
                    per_bucket.append(items)
        except Exception:
            pass

    # Interleave buckets evenly so multi-genre selections are balanced
    out = []
    seen = set()
    max_len = max((len(b) for b in per_bucket), default=0)
    for idx in range(max_len):
        for b in per_bucket:
            if idx < len(b):
                it = b[idx]
                k = it["title"].lower()
                if k not in seen:
                    seen.add(k)
                    out.append(it)
                    if len(out) >= limit:
                        break
        if len(out) >= limit:
            break

    _cache_set(ck, out)
    return out


def _fetch_deezer_pool_dig(pool_name, pool_title_tokens, genre_terms, limit=25, fallback_general=True, max_playlists=2):
    """Fetch rich DJ pool chart tracks via Deezer public catalog (Beatport / Traxsource / DJcity / BPM Supreme)."""
    clean_terms = [t.strip() for t in (genre_terms or []) if t and str(t).strip()]
    ck = f"dig:dz2:{pool_name}:{'|'.join(clean_terms).lower()}:{limit}:{max_playlists}"
    cached = _cache_get(ck)
    if cached is not None:
        return cached

    matched_playlists = []
    seen_pl_ids = set()

    # Phase 1: Genre-specific pool chart playlists across all requested genres
    for gterm in clean_terms[:max(3, max_playlists + 1)]:
        q = f"{pool_name} {gterm}".strip()
        g_toks = _norm_toks(gterm)
        try:
            r = requests.get(
                "https://api.deezer.com/search/playlist",
                params={"q": q, "limit": 10},
                timeout=6,
            )
            if r.status_code != 200:
                continue
            for pl in r.json().get("data", []):
                pid = pl.get("id")
                ptitle = (pl.get("title") or "").strip()
                plow = ptitle.lower()
                nb = pl.get("nb_tracks") or 0
                if not pid or pid in seen_pl_ids or nb < 10:
                    continue
                if not any(pt in plow for pt in pool_title_tokens):
                    continue
                p_toks = _norm_toks(ptitle)
                genre_hit = bool(g_toks & p_toks)
                seen_pl_ids.add(pid)
                matched_playlists.append({
                    "id": pid,
                    "title": ptitle,
                    "nb": nb,
                    "genre_hit": genre_hit,
                    "matched_genre": gterm,
                })
        except Exception:
            continue

    # Phase 2: Fallback to active general pool charts (e.g. DJcity / BPM Supreme / Beatport Top 100)
    used_general = False
    if fallback_general and not any(p["genre_hit"] for p in matched_playlists):
        used_general = True
        gen_queries = [f"{pool_name} Top 100", pool_name] if pool_name in ("Beatport", "Traxsource") else [pool_name]
        for gq in gen_queries:
            try:
                r = requests.get(
                    "https://api.deezer.com/search/playlist",
                    params={"q": gq, "limit": 8},
                    timeout=6,
                )
                if r.status_code != 200:
                    continue
                for pl in r.json().get("data", []):
                    pid = pl.get("id")
                    ptitle = (pl.get("title") or "").strip()
                    plow = ptitle.lower()
                    nb = pl.get("nb_tracks") or 0
                    if not pid or pid in seen_pl_ids or nb < 15:
                        continue
                    if any(pt in plow for pt in pool_title_tokens):
                        seen_pl_ids.add(pid)
                        matched_playlists.append({
                            "id": pid,
                            "title": ptitle,
                            "nb": nb,
                            "genre_hit": False,
                            "matched_genre": clean_terms[0] if clean_terms else "",
                        })
            except Exception:
                continue

    # Rank: exact genre match first, reasonable chart size (20..350), newest playlist ID first
    matched_playlists.sort(
        key=lambda p: (
            p["genre_hit"],
            20 <= p["nb"] <= 350,
            p["id"],
        ),
        reverse=True,
    )

    tracks = []
    seen = set()
    # Pull from up to max_playlists distinct matched genres for full multi-genre coverage
    chosen_pls = []
    seen_genres = set()
    for p in matched_playlists:
        if p["genre_hit"] and p["matched_genre"] not in seen_genres:
            chosen_pls.append(p)
            seen_genres.add(p["matched_genre"])
            if len(chosen_pls) >= max_playlists:
                break
    if not chosen_pls:
        chosen_pls = matched_playlists[:max_playlists]

    per_pl_limit = max(12, (limit // max(1, len(chosen_pls))) + 6)
    per_bucket = []
    for pl in chosen_pls:
        bucket = []
        try:
            tr_r = requests.get(
                f"https://api.deezer.com/playlist/{pl['id']}/tracks",
                params={"limit": min(per_pl_limit, 40)},
                timeout=6,
            )
            if tr_r.status_code != 200:
                continue
            for item in tr_r.json().get("data", []):
                artist = (item.get("artist") or {}).get("name", "").strip()
                title = (item.get("title") or "").strip()
                if not artist or not title:
                    continue
                full = f"{artist} - {title}"
                k = full.lower()
                if k in seen:
                    continue
                seen.add(k)
                alb = item.get("album") or {}
                # Note: dzcdn.net is blocked on some networks (e.g. KR); leave cover/preview empty for iTunes enrichment
                raw_cov = alb.get("cover_xl") or alb.get("cover_big") or alb.get("cover_medium") or ""
                safe_cov = "" if "dzcdn.net" in raw_cov else raw_cov
                raw_prev = item.get("preview") or ""
                safe_prev = "" if "dzcdn.net" in raw_prev else raw_prev
                dur = item.get("duration") or None
                pl_note = pl["title"] if len(pl["title"]) <= 38 else (pl["title"][:35] + "...")
                if used_general and not pl["genre_hit"]:
                    pl_note = f"{pl_note} (전체 트렌드)"
                bucket.append({
                    "title": full,
                    "artist": artist,
                    "track_name": title,
                    "source": pool_name,
                    "sources": [pool_name],
                    "source_urls": {pool_name: item.get("link") or ""},
                    "preview_url": safe_prev,
                    "cover_url": safe_cov,
                    "label": alb.get("title") or "",
                    "release_date": "",
                    "genre": pl["matched_genre"] or (clean_terms[0] if clean_terms else ""),
                    "duration": dur,
                    "duration_str": _fmt_duration(dur),
                    "match_note": pl_note,
                    "is_genre_exact": bool(pl["genre_hit"]),
                })
                if len(bucket) >= per_pl_limit:
                    break
        except Exception:
            continue
        if bucket:
            per_bucket.append(bucket)

    max_len = max((len(b) for b in per_bucket), default=0)
    for idx in range(max_len):
        for b in per_bucket:
            if idx < len(b):
                tracks.append(b[idx])
                if len(tracks) >= limit:
                    break
        if len(tracks) >= limit:
            break

    _cache_set(ck, tracks)
    return tracks


def _fetch_djcity_news_tracks(genre_terms, limit=12):
    """Supplement DJcity with genre-relevant track posts from DJcity's public RSS feed."""
    g_toks = set()
    for t in (genre_terms or []):
        g_toks |= _norm_toks(t)
    ck = f"dig:djcity_rss:{'|'.join(sorted(g_toks))}:{limit}"
    cached = _cache_get(ck)
    if cached is not None:
        return cached

    out = []
    seen = set()
    try:
        r = requests.get("https://news.djcity.com/feed/", headers=_UA, timeout=7)
        if r.status_code == 200:
            items = re.findall(r"<item>(.*?)</item>", r.text, flags=re.S)
            for blk in items:
                m_t = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", blk, flags=re.S)
                m_l = re.search(r"<link>(.*?)</link>", blk, flags=re.S)
                if not m_t:
                    continue
                raw_t = html.unescape(re.sub(r"<[^>]+>", "", m_t.group(1))).strip()
                cats = " ".join(re.findall(r"<category>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</category>", blk, flags=re.S)).lower()
                # Match 'Artist - Track' style releases/edits mentioned in DJcity feed
                if " - " not in raw_t or len(raw_t) > 110:
                    continue
                if g_toks and not (g_toks & (_norm_toks(raw_t) | _norm_toks(cats))):
                    continue
                k = raw_t.lower()
                if k in seen:
                    continue
                seen.add(k)
                a_p, t_p = raw_t.split(" - ", 1)
                out.append({
                    "title": raw_t,
                    "artist": a_p.strip(),
                    "track_name": t_p.strip(),
                    "source": "DJcity",
                    "sources": ["DJcity"],
                    "source_urls": {"DJcity": (m_l.group(1).strip() if m_l else "")},
                    "preview_url": "",
                    "cover_url": "",
                    "label": "DJcity News/Chart",
                    "release_date": "",
                    "genre": (genre_terms[0] if genre_terms else ""),
                    "duration": None,
                    "duration_str": "",
                    "match_note": "DJcity 피드",
                    "is_genre_exact": True,
                })
                if len(out) >= limit:
                    break
    except Exception:
        pass

    _cache_set(ck, out)
    return out


def search_dj_pools_by_genre(genre_query, selected_pools=None, limit_per_pool=24, bpm_range=None):
    """Run parallel multi-pool, multi-genre digging across Beatport, Soundeo, Traxsource, DJcity, and BPM Supreme.
    Supports 2+ simultaneous genres, synonym mapping, reliable iTunes covers/previews, and BPM range filtering."""
    t0 = time.time()
    pools = [p for p in (selected_pools or TOTAL_DIGGING_POOLS) if p in TOTAL_DIGGING_POOLS]
    if not pools:
        pools = list(TOTAL_DIGGING_POOLS)

    genres_list = parse_genre_queries(genre_query)
    mapping = resolve_multi_genre_mapping(genres_list)
    display_query = ", ".join(genres_list) if genres_list else str(genre_query or "")
    bpm_key = f"{int(bpm_range[0])}-{int(bpm_range[1])}" if bpm_range else "all"
    cache_key = f"total_dig2:{mapping['canonical'].lower()}:{display_query.lower()}:{','.join(sorted(pools))}:{limit_per_pool}:{bpm_key}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    max_pls = min(5, max(2, len(genres_list) * 2))
    tasks = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for p in pools:
            if p == "Soundeo":
                tasks[p] = ex.submit(_fetch_soundeo_genre_dig, mapping, limit_per_pool, bpm_range)
            elif p == "Beatport":
                tasks[p] = ex.submit(_fetch_deezer_pool_dig, "Beatport", ["beatport"], mapping.get("beatport"), limit_per_pool, True, max_pls)
            elif p == "Traxsource":
                tasks[p] = ex.submit(_fetch_deezer_pool_dig, "Traxsource", ["traxsource"], mapping.get("traxsource"), limit_per_pool, True, max_pls)
            elif p == "DJcity":
                tasks[p] = ex.submit(_fetch_deezer_pool_dig, "DJcity", ["djcity", "dj city"], mapping.get("djcity"), limit_per_pool, True, max_pls)
                tasks["_djcity_rss"] = ex.submit(_fetch_djcity_news_tracks, mapping.get("djcity"), 8)
            elif p == "BPM Supreme":
                tasks[p] = ex.submit(_fetch_deezer_pool_dig, "BPM Supreme", ["bpm supreme", "bpmsupreme"], mapping.get("bpmsupreme"), limit_per_pool, True, max_pls)

        pool_results = {}
        for p in pools:
            try:
                items = list(tasks[p].result(timeout=16) or [])
            except Exception:
                items = []
            if p == "DJcity" and "_djcity_rss" in tasks:
                try:
                    rss_items = tasks["_djcity_rss"].result(timeout=8) or []
                    if rss_items:
                        items = rss_items + items
                except Exception:
                    pass
            pool_results[p] = items

    # Interleave across selected pools so every pool gets fair visibility before merging
    interleaved = []
    max_len = max((len(v) for v in pool_results.values()), default=0)
    for idx in range(max_len):
        for p in pools:
            lst = pool_results.get(p) or []
            if idx < len(lst):
                interleaved.append(lst[idx])

    # Cross-pool deduplication & metadata merge
    merged_by_key = {}
    ordered_keys = []
    for item in interleaved:
        ckey = _canonical_track_key(item.get("title", ""))
        if not ckey:
            continue
        if ckey not in merged_by_key:
            entry = dict(item)
            entry["sources"] = list(item.get("sources") or [item.get("source", "")])
            entry["source_urls"] = dict(item.get("source_urls") or {})
            entry["match_notes"] = [item["match_note"]] if item.get("match_note") else []
            merged_by_key[ckey] = entry
            ordered_keys.append(ckey)
        else:
            existing = merged_by_key[ckey]
            for s in (item.get("sources") or [item.get("source", "")]):
                if s and s not in existing["sources"]:
                    existing["sources"].append(s)
            for s_k, s_u in (item.get("source_urls") or {}).items():
                if s_u and s_k not in existing["source_urls"]:
                    existing["source_urls"][s_k] = s_u
            if item.get("match_note") and item["match_note"] not in existing["match_notes"]:
                existing["match_notes"].append(item["match_note"])
            if not existing.get("preview_url") and item.get("preview_url"):
                existing["preview_url"] = item["preview_url"]
            if not existing.get("cover_url") and item.get("cover_url"):
                existing["cover_url"] = item["cover_url"]
            if not existing.get("label") and item.get("label"):
                existing["label"] = item["label"]
            if not existing.get("release_date") and item.get("release_date"):
                existing["release_date"] = item["release_date"]
            if not existing.get("duration") and item.get("duration"):
                existing["duration"] = item["duration"]
                existing["duration_str"] = item.get("duration_str", "")
            if item.get("is_genre_exact"):
                existing["is_genre_exact"] = True
            if item.get("bpm_verified"):
                existing["bpm_verified"] = True
            if item.get("bpm_range_tag") and not existing.get("bpm_range_tag"):
                existing["bpm_range_tag"] = item["bpm_range_tag"]

    merged_tracks = []
    for pos, ckey in enumerate(ordered_keys):
        entry = merged_by_key[ckey]
        entry["pool_count"] = len(entry["sources"])
        entry["_order"] = pos
        merged_tracks.append(entry)

    # Sort: multi-pool hits first, then genre-exact tracks above general-trend fallbacks
    merged_tracks.sort(key=lambda x: (-x["pool_count"], 0 if x.get("is_genre_exact", True) else 1, x["_order"]))
    for entry in merged_tracks:
        entry.pop("_order", None)

    # If BPM filter is active: Soundeo tracks are already server-filtered; verify other pools via preview BPM in parallel
    if bpm_range:
        bmin, bmax = int(bpm_range[0]), int(bpm_range[1])
        need_check = [t for t in merged_tracks if not t.get("bpm_verified")][:36]
        if need_check:
            enrich_tracks_with_itunes_media(need_check, max_workers=12)

            def _check_one(tr):
                p_url = tr.get("preview_url") or ""
                est = _estimate_bpm_from_preview_url(p_url)
                if est:
                    matched_bpm = _bpm_matches_range(est, bmin, bmax)
                    if matched_bpm:
                        tr["bpm"] = matched_bpm
                        tr["bpm_verified"] = True
                    else:
                        tr["bpm"] = est
                        tr["bpm_verified"] = False
                return tr

            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
                list(ex.map(_check_one, need_check))

        merged_tracks = [t for t in merged_tracks if t.get("bpm_verified")]
    else:
        # Enrich the first page (35 tracks) immediately with fast, reachable iTunes covers & previews
        enrich_tracks_with_itunes_media(merged_tracks[:35], max_workers=12)

    # Compute final per-pool counts matching displayed results
    counts = {p: 0 for p in pools}
    for t in merged_tracks:
        for s in (t.get("sources") or []):
            if s in counts:
                counts[s] += 1

    overlap_count = sum(1 for t in merged_tracks if t["pool_count"] >= 2)
    result = {
        "query": display_query,
        "genres": genres_list,
        "bpm_range": tuple(bpm_range) if bpm_range else None,
        "mapping": mapping,
        "tracks": merged_tracks,
        "counts": counts,
        "overlap_count": overlap_count,
        "elapsed_sec": round(time.time() - t0, 2),
    }
    _cache_set(cache_key, result)
    return result



