import concurrent.futures
import json
import mimetypes
import os
import re
import socket
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

_MOBILE_DIR = os.path.dirname(os.path.abspath(__file__))
_ROOT_DIR = os.path.dirname(_MOBILE_DIR)
_STATIC_DIR = os.path.join(_MOBILE_DIR, "static")

if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from modules.ai_models import (
    clear_model_cache,
    fetch_live_gemini_models,
    fetch_live_groq_models,
    fetch_live_openrouter_models,
)
from modules.dj_charts import (
    ALL_DJ_GENRES,
    AVAILABLE_CHART_SOURCES,
    enforce_must_include_tracks,
    gather_live_dj_charts,
    parse_must_include_tracks,
    resolve_target_track_count,
)
from modules.storage import load_api_keys
from modules.view_academy import ACADEMY_CATEGORIES, CORE_SKILL_CHECKLIST, _search_dj_tutorial_videos, filter_dj_tutorial_videos

APP_VERSION = "2.9.0"


def _resolve_mobile_keys(payload):
    """Use keys sent from phone; when running on user's local PC desktop bridge, fallback to PC saved keys."""
    g = (payload.get("groq_key") or "").strip()
    m = (payload.get("gemini_key") or "").strip()
    o = (payload.get("openrouter_key") or "").strip()
    if os.environ.get("MUSIC_SEARCHER_DESKTOP") == "1" and (not g or not m or not o):
        try:
            pc_keys = load_api_keys()
            if not g:
                g = (pc_keys.get("groq") or "").strip()
            if not m:
                m = (pc_keys.get("gemini") or "").strip()
            if not o:
                o = (pc_keys.get("openrouter") or "").strip()
        except Exception:
            pass
    return g, m, o

_UA = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
}


def _tokens(text):
    return set(re.findall(r"[a-z0-9가-힣]{2,}", (text or "").lower()))


def _enrich_track_meta(trk):
    """Attach high-res cover art (iTunes) + instant 30s preview URL (Deezer) for mobile playback."""
    artist = (trk.get("artist") or "").strip()
    title = (trk.get("title") or "").strip()
    query = f"{artist} {title}".strip()
    trk["cover"] = ""
    trk["preview"] = ""
    trk["youtube_search_url"] = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(f"{artist} - {title}")
    if not query:
        return trk

    # 1. Deezer: instant 30s preview MP3 + cover
    try:
        clean_q = re.sub(r"\((?:extended|original|radio|club|vip|remix|edit)[^)]*\)", "", query, flags=re.I).strip()
        r = requests.get("https://api.deezer.com/search", params={"q": clean_q, "limit": 3}, timeout=4)
        if r.status_code == 200:
            q_toks = _tokens(clean_q)
            for item in r.json().get("data", []):
                cand = f"{(item.get('artist') or {}).get('name', '')} {item.get('title', '')}"
                if len(q_toks & _tokens(cand)) / max(1, len(q_toks)) >= 0.45:
                    if item.get("preview"):
                        trk["preview"] = item["preview"]
                    alb = item.get("album") or {}
                    trk["cover"] = alb.get("cover_medium") or alb.get("cover") or ""
                    if item.get("bpm"):
                        trk["bpm"] = item["bpm"]
                    break
    except Exception:
        pass

    # 2. Fallback cover from iTunes if Deezer had none
    if not trk["cover"]:
        try:
            q_str = urllib.parse.quote(query)
            ir = requests.get(f"https://itunes.apple.com/search?term={q_str}&entity=song&limit=1", timeout=3).json()
            if ir.get("resultCount", 0) > 0:
                trk["cover"] = ir["results"][0].get("artworkUrl100", "").replace("100x100bb", "300x300bb")
                if not trk["preview"] and ir["results"][0].get("previewUrl"):
                    trk["preview"] = ir["results"][0]["previewUrl"]
        except Exception:
            pass
    return trk


def _search_tutorials_fast(query, limit=12):
    """Try yt-dlp flat search first; fallback to pure requests YouTube scraping if needed."""
    vids = _search_dj_tutorial_videos(query, limit=limit)
    if vids:
        return vids
    # Lightweight fallback using YouTube search HTML ytInitialData
    try:
        r = requests.get(
            "https://www.youtube.com/results",
            params={"search_query": query},
            headers=_UA,
            timeout=8,
        )
        m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", r.text)
        if m:
            data = json.loads(m.group(1))
            contents = (
                data.get("contents", {})
                .get("twoColumnSearchResultsRenderer", {})
                .get("primaryContents", {})
                .get("sectionListRenderer", {})
                .get("contents", [])
            )
            out = []
            for sec in contents:
                items = sec.get("itemSectionRenderer", {}).get("contents", [])
                for it in items:
                    vr = it.get("videoRenderer")
                    if not vr or not vr.get("videoId"):
                        continue
                    vid = vr["videoId"]
                    title = "".join(r_.get("text", "") for r_ in vr.get("title", {}).get("runs", []))
                    chan = "".join(r_.get("text", "") for r_ in vr.get("ownerText", {}).get("runs", []))
                    dur_txt = vr.get("lengthText", {}).get("simpleText", "")
                    out.append({
                        "id": vid,
                        "title": title or "DJ Tutorial",
                        "channel": chan or "YouTube",
                        "duration_text": dur_txt,
                        "url": f"https://www.youtube.com/watch?v={vid}",
                        "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                    })
                    if len(out) >= limit + 10:
                        break
            return filter_dj_tutorial_videos(out, query=query, limit=limit)
    except Exception:
        pass
    return []


def _call_llm_json(prompt_text, engine, model_id, groq_key, gemini_key, openrouter_key=""):
    """Call Groq, Gemini, or OpenRouter with 3-way automatic fallback, returning (parsed_json, used_engine_label)."""
    primary = engine if engine in ("Groq", "Gemini", "OpenRouter") else "Groq"
    queue = [primary] + [e for e in ("Groq", "Gemini", "OpenRouter") if e != primary]
    last_err = None

    for eng in queue:
        if eng == "Groq" and not groq_key:
            continue
        if eng == "Gemini" and not gemini_key:
            continue
        if eng == "OpenRouter" and not openrouter_key:
            continue

        use_model = model_id if eng == primary and model_id else None
        if not use_model:
            if eng == "Groq":
                gm, _, _, _ = fetch_live_groq_models(groq_key)
                use_model = next(iter(gm.values()), "openai/gpt-oss-120b")
            elif eng == "Gemini":
                mm, _, _, _ = fetch_live_gemini_models(gemini_key)
                use_model = next(iter(mm.values()), "gemini-2.5-flash")
            else:
                om, _, _, _ = fetch_live_openrouter_models(openrouter_key)
                use_model = next(iter(om.values()), "openrouter/free")

        try:
            raw_out = ""
            if eng == "Groq":
                from groq import Groq
                client = Groq(api_key=groq_key)
                comp = client.chat.completions.create(
                    model=use_model,
                    messages=[
                        {
                            "role": "system",
                            "content": (
                                "당신은 한국인 프로 DJ 큐레이터입니다. "
                                "JSON의 title과 artist는 원어 그대로 유지하고, "
                                "description과 모든 트랙의 reason은 반드시 자연스러운 한국어로만 작성하세요."
                            ),
                        },
                        {"role": "user", "content": prompt_text},
                    ],
                    temperature=0.7,
                    response_format={"type": "json_object"},
                )
                raw_out = comp.choices[0].message.content
            elif eng == "OpenRouter":
                or_r = requests.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {openrouter_key}",
                        "Content-Type": "application/json",
                        "HTTP-Referer": "https://music-searcher.vercel.app",
                        "X-Title": "Music Searcher DJ Mobile",
                    },
                    json={
                        "model": use_model,
                        "messages": [
                            {
                                "role": "system",
                                "content": (
                                    "당신은 한국인 프로 DJ 큐레이터입니다. 반드시 순수 JSON만 응답하고, "
                                    "title과 artist는 원어 그대로 유지하며 description과 모든 트랙의 reason은 자연스러운 한국어로만 작성하세요."
                                ),
                            },
                            {"role": "user", "content": prompt_text},
                        ],
                        "temperature": 0.7,
                    },
                    timeout=55,
                )
                if or_r.status_code != 200:
                    raise RuntimeError(f"OpenRouter HTTP {or_r.status_code}: {or_r.text[:180]}")
                raw_out = or_r.json()["choices"][0]["message"]["content"]
            else:
                try:
                    from google import genai
                    from google.genai import types
                    client = genai.Client(api_key=gemini_key)
                    resp = client.models.generate_content(
                        model=use_model,
                        contents=prompt_text,
                        config=types.GenerateContentConfig(response_mime_type="application/json"),
                    )
                    raw_out = resp.text
                except ImportError:
                    import google.generativeai as legacy_genai
                    legacy_genai.configure(api_key=gemini_key)
                    lm = legacy_genai.GenerativeModel(
                        model_name=use_model,
                        generation_config={"response_mime_type": "application/json"},
                    )
                    raw_out = lm.generate_content(prompt_text).text

            clean = (raw_out or "").strip()
            if clean.startswith("```json"):
                clean = clean[7:]
            if clean.startswith("```"):
                clean = clean[3:]
            if clean.endswith("```"):
                clean = clean[:-3]
            return json.loads(clean.strip()), f"{eng} ({use_model})"
        except Exception as ex:
            last_err = str(ex)
            continue

    raise RuntimeError(last_err or "AI 엔진 호출에 실패했습니다. API Key를 확인해주세요.")


def _call_llm_text(prompt_text, groq_key, gemini_key, openrouter_key=""):
    if groq_key:
        try:
            from groq import Groq
            gm, _, _, _ = fetch_live_groq_models(groq_key)
            top_g = next(iter(gm.values()), "openai/gpt-oss-120b")
            client = Groq(api_key=groq_key)
            comp = client.chat.completions.create(
                model=top_g,
                messages=[
                    {"role": "system", "content": "당신은 15년 경력의 한국인 프로 클럽 DJ 강사입니다. 반드시 자연스러운 한국어로 답하세요."},
                    {"role": "user", "content": prompt_text},
                ],
                temperature=0.6,
            )
            return comp.choices[0].message.content, f"Groq ({top_g})"
        except Exception:
            pass
    if gemini_key:
        try:
            mm, _, _, _ = fetch_live_gemini_models(gemini_key)
            top_m = next(iter(mm.values()), "gemini-2.5-flash")
            try:
                from google import genai
                client = genai.Client(api_key=gemini_key)
                resp = client.models.generate_content(model=top_m, contents=prompt_text)
                return resp.text, f"Gemini ({top_m})"
            except ImportError:
                import google.generativeai as legacy_genai
                legacy_genai.configure(api_key=gemini_key)
                lm = legacy_genai.GenerativeModel(model_name=top_m)
                return lm.generate_content(prompt_text).text, f"Gemini ({top_m})"
        except Exception:
            pass
    if openrouter_key:
        om, _, _, _ = fetch_live_openrouter_models(openrouter_key)
        top_o = next(iter(om.values()), "openrouter/free")
        r = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {openrouter_key}", "Content-Type": "application/json"},
            json={
                "model": top_o,
                "messages": [
                    {"role": "system", "content": "당신은 15년 경력의 한국인 프로 클럽 DJ 강사입니다. 반드시 자연스러운 한국어로 답하세요."},
                    {"role": "user", "content": prompt_text},
                ],
                "temperature": 0.6,
            },
            timeout=45,
        )
        if r.status_code == 200:
            return r.json()["choices"][0]["message"]["content"], f"OpenRouter ({top_o})"
    raise RuntimeError("설정 탭에서 Groq, Gemini, OpenRouter API Key 중 하나를 먼저 입력해주세요.")


def get_lan_ip():
    """Return the PC's primary Wi-Fi/LAN IPv4 address for mobile QR connection."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


class MobileRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return  # quiet clean logs

    def _send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _serve_file(self, filename, content_type=None):
        fpath = os.path.join(_STATIC_DIR, filename)
        if not os.path.isfile(fpath):
            self.send_error(404, "Not Found")
            return
        with open(fpath, "rb") as f:
            data = f.read()
        ctype = content_type or mimetypes.guess_type(fpath)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if filename.endswith((".png", ".ico")):
            self.send_header("Cache-Control", "public, max-age=86400")
        else:
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _resolved_path(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        if "__route" in qs and qs["__route"]:
            return qs["__route"][0]
        return parsed.path

    def do_GET(self):
        path = self._resolved_path()
        if path in ("/", "/index.html"):
            return self._serve_file("index.html", "text/html; charset=utf-8")
        if path == "/manifest.json":
            return self._serve_file("manifest.json", "application/manifest+json; charset=utf-8")
        if path == "/sw.js":
            return self._serve_file("sw.js", "application/javascript; charset=utf-8")
        if path == "/icon-192.png":
            return self._serve_file("icon-192.png", "image/png")
        if path == "/icon-512.png":
            return self._serve_file("icon-512.png", "image/png")
        if path == "/health":
            return self._send_json({"ok": True, "version": APP_VERSION})
        if path == "/api/config":
            return self._send_json({
                "version": APP_VERSION,
                "genres": ALL_DJ_GENRES,
                "chart_sources": AVAILABLE_CHART_SOURCES,
                "academy_categories": ACADEMY_CATEGORIES,
                "skill_checklist": [{"category": c, "label": l} for c, l in CORE_SKILL_CHECKLIST],
            })
        self.send_error(404, "Not Found")

    def do_POST(self):
        path = self._resolved_path()
        try:
            payload = self._read_json()
        except Exception:
            return self._send_json({"error": "잘못된 요청 형식입니다."}, 400)

        try:
            if path == "/api/models":
                groq_key, gemini_key, or_key = _resolve_mobile_keys(payload)
                force = bool(payload.get("force"))
                if force:
                    clear_model_cache()
                gm, gl, gc, gs = fetch_live_groq_models(groq_key, force_refresh=force)
                mm, ml, mc, ms = fetch_live_gemini_models(gemini_key, force_refresh=force)
                om, ol, oc, osync = fetch_live_openrouter_models(or_key, force_refresh=force)
                return self._send_json({
                    "groq": {"models": [{"label": k, "id": v} for k, v in gm.items()], "live": gl, "count": gc, "synced": gs},
                    "gemini": {"models": [{"label": k, "id": v} for k, v in mm.items()], "live": ml, "count": mc, "synced": ms},
                    "openrouter": {"models": [{"label": k, "id": v} for k, v in om.items()], "live": ol, "count": oc, "synced": osync},
                })

            if path == "/api/charts":
                sources = payload.get("sources") or ["Beatport", "DJcity", "Soundeo"]
                genres = payload.get("genres") or []
                tracks, counts = gather_live_dj_charts(sources, genres)
                return self._send_json({"tracks": tracks[:80], "counts": counts, "total": len(tracks)})

            if path == "/api/playlist/generate":
                groq_key, gemini_key, or_key = _resolve_mobile_keys(payload)
                if not groq_key and not gemini_key and not or_key:
                    return self._send_json({"error": "설정 탭에서 Groq, Gemini 또는 OpenRouter API Key를 먼저 입력해주세요."}, 400)

                engine = payload.get("engine") or "Groq"
                model_id = (payload.get("model") or "").strip()
                genres = payload.get("genres") or []
                user_prompt = (payload.get("prompt") or "").strip()
                must_include_raw = (payload.get("must_include") or "").strip()
                target_minutes = int(payload.get("target_minutes") or 0)
                must_tracks = parse_must_include_tracks(must_include_raw)
                track_count, effective_mins = resolve_target_track_count(
                    int(payload.get("count") or 10), target_minutes, user_prompt
                )
                if len(must_tracks) > track_count:
                    track_count = len(must_tracks)
                chart_sources = payload.get("chart_sources") or []
                chart_ratio = max(0, min(100, int(payload.get("chart_ratio") if payload.get("chart_ratio") is not None else 50)))

                live_chart_context = ""
                chart_counts = {}
                if chart_sources and chart_ratio > 0:
                    live_tracks, chart_counts = gather_live_dj_charts(chart_sources, genres)
                    if live_tracks:
                        by_src = {}
                        for it in live_tracks:
                            by_src.setdefault(it["source"], []).append(it)
                        interleaved = []
                        max_len = max(len(v) for v in by_src.values())
                        for i in range(max_len):
                            for sn in chart_sources:
                                arr = by_src.get(sn, [])
                                if i < len(arr):
                                    interleaved.append(arr[i])
                                if len(interleaved) >= 70:
                                    break
                            if len(interleaved) >= 70:
                                break
                        rem_slots = max(0, track_count - len(must_tracks))
                        target_cnt = max(0, min(rem_slots, round(rem_slots * chart_ratio / 100)))
                        pool_lines = "\n".join(f"  - [{it['source']}] {it['track']}" for it in interleaved)
                        live_chart_context = (
                            f"\n[실시간 DJ 차트 인기 트랙 풀 ({', '.join(chart_sources)})]\n"
                            f"- 필수 포함 희망곡을 모두 넣은 뒤 남은 {rem_slots}곡 중 약 {target_cnt}곡은 아래 실시간 인기 차트에서 요청된 장르·분위기에 가장 잘 맞는 곡을 우선 반영하세요.\n"
                            f"- 차트에서 선택한 곡은 reason 맨 앞에 `[Beatport 인기]`, `[DJcity 인기]`, `[Soundeo 인기]` 등 출처 태그를 꼭 표기하세요.\n"
                            f"{pool_lines}"
                        )

                genre_line = f"- 지정 장르: {', '.join(genres)}" if genres else "- 장르: 요청 분위기에 최적화된 장르"
                if any("banger" in g.lower() for g in genres):
                    genre_line += "\n- [Banger 스타일]: 드롭 임팩트가 강렬하고 피크타임 관객이 즉각 반응하는 고에너지 클럽 뱅어 위주로 선곡하세요."
                if effective_mins > 0:
                    genre_line += f"\n- 목표 플레이 타임: 약 {effective_mins}분 분량 (정확히 {track_count}곡 구성)"
                must_line = ""
                if must_tracks:
                    mlines = "\n".join(f"  * {m['raw']}" for m in must_tracks)
                    must_line = (
                        f"\n[최우선 절대 조건 — 필수 포함 희망곡 ({len(must_tracks)}곡, 단 1곡도 누락 금지!)]\n"
                        f"- 아래 곡들은 반드시 전체 {track_count}곡 안에 전부 포함하고 reason 맨 앞에 `[필수 희망곡]`을 붙이세요.\n{mlines}"
                    )
                req_line = f"- 세부 분위기/조건: {user_prompt}" if user_prompt else ""

                prompt_text = (
                    f"당신은 전 세계 클럽과 페스티벌 트렌드를 꿰뚫고 있는 한국인 프로 DJ이자 음악 큐레이터입니다.\n"
                    f"다음 조건, 필수 포함 희망곡, 그리고 실시간 DJ 차트 트렌드를 바탕으로 DJ 셋 흐름(오프닝→빌드업→피크→마무리)에 맞게 정확히 {track_count}곡의 플레이리스트를 구성하세요.\n"
                    f"{must_line}\n"
                    f"[선곡 기준]\n{genre_line}\n{req_line}\n{live_chart_context}\n"
                    f"[언어 규칙 — 필수]\n"
                    f"- title과 artist는 정확한 검색을 위해 원어(영어/원곡 표기 그대로)로 작성하세요.\n"
                    f"- description과 모든 트랙의 reason은 반드시 자연스러운 한국어로만 작성하세요. (영어 문장 금지!)\n"
                    f"[출력 형식 — 순수 JSON만 응답]\n"
                    f'{{ "playlistTitle": "감성적인 플레이리스트 제목", "description": "선곡 테마 설명 (한국어 2~3문장)", '
                    f'"tracks": [ {{ "title": "원어 곡 제목", "artist": "원어 아티스트명", "reason": "한국어 선곡 이유 1문장 (출처/[필수 희망곡] 태그 포함)" }} ] }}'
                )

                parsed, used_model = _call_llm_json(prompt_text, engine, model_id, groq_key, gemini_key, or_key)
                tracks = enforce_must_include_tracks(parsed.get("tracks") or [], must_tracks, track_count)
                with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
                    tracks = list(ex.map(_enrich_track_meta, tracks))
                parsed["tracks"] = tracks
                return self._send_json({
                    "playlist": parsed,
                    "model": used_model,
                    "chart_counts": chart_counts,
                })

            if path == "/api/academy/search":
                q = (payload.get("query") or "").strip()
                gear = (payload.get("gear") or "전체 (All)").strip()
                lang = (payload.get("lang") or "global").strip()
                if not q:
                    return self._send_json({"error": "검색어를 입력해주세요."}, 400)
                full_q = q
                if gear and gear != "전체 (All)":
                    gkw = gear.split("/")[0].strip()
                    if gkw.lower() not in full_q.lower():
                        full_q = f"{full_q} {gkw}"
                if lang == "ko":
                    full_q = f"{full_q} 디제잉 강의 강좌"
                elif lang == "en" and "tutorial" not in full_q.lower():
                    full_q = f"{full_q} DJ tutorial"
                elif not any(w in full_q.lower() for w in ("dj", "디제", "tutorial", "강의", "스크래치", "트랜지션")):
                    full_q = f"DJ {full_q} tutorial"

                vids = _search_tutorials_fast(full_q, limit=12)
                return self._send_json({"query": full_q, "videos": vids})

            if path == "/api/academy/guide":
                topic = (payload.get("topic") or "").strip()
                gear = (payload.get("gear") or "전체 (All)").strip()
                groq_key, gemini_key, or_key = _resolve_mobile_keys(payload)
                if not topic:
                    return self._send_json({"error": "테크닉 주제가 비어 있습니다."}, 400)
                prompt = (
                    f"당신은 15년 경력의 한국인 프로 클럽 DJ 강사입니다.\n"
                    f"주제: '{topic}' (장비 기준: {gear})\n"
                    f"아래 4개 항목으로 모바일에서 읽기 편하게 간결한 한국어 연습 가이드를 작성해주세요:\n"
                    f"1. 핵심 원리 & 쓰는 타이밍 (2~3줄)\n"
                    f"2. 장비/노브 기본 세팅 (EQ, FX Beat, Level, Crossfader 커브 등)\n"
                    f"3. 단계별 실전 조작 (1 → 2 → 3 → 4단계, 몇 마디/몇 박 기준)\n"
                    f"4. 초보자가 자주 하는 실수 & 프로 팁 (2가지)"
                )
                body, used_m = _call_llm_text(prompt, groq_key, gemini_key, or_key)
                return self._send_json({"topic": topic, "guide": body, "model": used_m})

            return self._send_json({"error": "알 수 없는 API 경로입니다."}, 404)
        except Exception as ex:
            return self._send_json({"error": str(ex)}, 500)


_EMBEDDED_SERVER = None
_EMBEDDED_PORT = 8502


def ensure_embedded_mobile_server(port=8502):
    """Start the mobile PWA server in a daemon thread alongside the PC desktop app."""
    global _EMBEDDED_SERVER, _EMBEDDED_PORT
    if _EMBEDDED_SERVER is not None:
        return True, get_lan_ip(), _EMBEDDED_PORT
    for p in range(port, port + 10):
        try:
            srv = ThreadingHTTPServer(("0.0.0.0", p), MobileRequestHandler)
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            _EMBEDDED_SERVER = srv
            _EMBEDDED_PORT = p
            return True, get_lan_ip(), p
        except OSError:
            continue
    return False, get_lan_ip(), port


def main():
    port = int(os.environ.get("PORT") or os.environ.get("MOBILE_PORT") or "8502")
    host = os.environ.get("HOST") or "0.0.0.0"
    srv = ThreadingHTTPServer((host, port), MobileRequestHandler)
    print(f"Music Searcher Mobile PWA v{APP_VERSION} running on http://{host}:{port} (LAN: http://{get_lan_ip()}:{port})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
