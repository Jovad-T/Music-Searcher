import json
import re
import urllib.parse
try:
    import streamlit as st
except ImportError:
    st = None
try:
    import yt_dlp
except ImportError:
    yt_dlp = None

from modules.storage import load_api_keys, read_json_store, write_json_store
from modules.ai_models import fetch_live_gemini_models, fetch_live_groq_models, fetch_live_openrouter_models

ACADEMY_CATEGORIES = {
    "🔀 Transition (트랜지션)": {
        "desc": "곡과 곡을 자연스럽게 연결하는 클럽 핵심 전환 테크닉",
        "presets": [
            ("EQ Bass Swap", "DJ EQ bass swap transition tutorial"),
            ("Echo Out", "DJ echo out transition tutorial"),
            ("Backspin", "DJ backspin transition tutorial"),
            ("Drop Swap", "DJ drop swap double drop transition tutorial"),
            ("BPM Change", "DJ transition big BPM change tutorial"),
            ("Loop Roll Out", "DJ loop roll transition tutorial"),
            ("Filter Fade", "DJ filter sweep transition tutorial"),
            ("Wordplay", "DJ wordplay transition tutorial"),
        ],
    },
    "💿 Scratch (스크래치)": {
        "desc": "턴테이블·CDJ·컨트롤러에서 쓰는 입문~고급 스크래치 기법",
        "presets": [
            ("Baby Scratch", "DJ baby scratch turntable tutorial"),
            ("Drop / Release", "DJ drop release scratch turntable tutorial"),
            ("Chirp Scratch", "DJ chirp scratch turntable tutorial"),
            ("Transformer", "DJ transformer scratch turntable tutorial"),
            ("Flare Scratch", "DJ 1 click flare scratch turntable tutorial"),
            ("Crab Scratch", "DJ crab scratch turntable tutorial"),
            ("Controller Scratch", "DJ controller jog wheel scratch tutorial"),
        ],
    },
    "🎛️ Effects / FX (이펙터)": {
        "desc": "Beat FX · Sound Color FX를 활용한 빌드업 및 공간감 연출",
        "presets": [
            ("Echo / Delay", "DJ echo delay FX tutorial Pioneer"),
            ("Reverb Build-up", "DJ reverb FX buildup transition tutorial"),
            ("Color FX Filter/Sweep", "Pioneer DJ sound color FX tutorial"),
            ("Spiral / Helix", "DJ spiral FX Pioneer DJM tutorial"),
            ("Trans / Gate", "DJ trans beat FX tutorial"),
            ("Slip Roll", "DJ slip roll FX tutorial"),
            ("FX Combos", "Pro DJ best FX combinations tutorial"),
        ],
    },
    "🎚️ EQ & Stems (EQ·스템 믹싱)": {
        "desc": "3밴드 EQ 밸런스, 카멜롯 하모닉 믹싱, 보컬 스템 매시업",
        "presets": [
            ("3-Band EQ Mixing", "DJ 3 band EQ mixing smooth tutorial"),
            ("Harmonic Mixing", "DJ harmonic mixing camelot wheel tutorial"),
            ("Stems Vocal Mashup", "DJ stems vocal acapella live mashup tutorial"),
            ("Phrase EQ Blending", "DJ long blend EQ house mixing tutorial"),
        ],
    },
    "🥁 Beatmatching & Phrasing": {
        "desc": "귀로 맞추는 비트매칭, 16/32마디 프레이징, 핫큐 활용",
        "presets": [
            ("Beatmatch by Ear", "DJ beatmatching by ear tutorial"),
            ("Phrasing 16/32 Bar", "DJ phrasing counting bars tutorial"),
            ("Hot Cue & Memory Cue", "Rekordbox hot cues memory cues DJ tutorial"),
            ("Beat Jump", "DJ beat jump phrasing trick tutorial"),
        ],
    },
    "🔁 Loops & Pads (루프·패드)": {
        "desc": "루프 빌드업, 톤 플레이, 라이브 매시업 퍼포먼스",
        "presets": [
            ("Loop Build-up", "DJ loop shortening buildup tutorial"),
            ("Active Loop", "Rekordbox active loop tutorial"),
            ("Tone Play", "DJ tone play hot cue tutorial"),
            ("Live Mashup", "DJ live mashup 2 decks tutorial"),
        ],
    },
    "🔥 장르별 DJ 믹싱": {
        "desc": "House · Tech House · Afro House · Hip-Hop · Techno 실전 믹싱",
        "presets": [
            ("House / Tech House", "Tech house DJ mixing transitions tutorial"),
            ("Afro House", "Afro house DJ mixing transitions tutorial"),
            ("Deep / Melodic House", "Melodic deep house DJ mixing tutorial"),
            ("Hip-Hop / Open Format", "Hip hop open format DJ transitions tutorial"),
            ("Techno Mixing", "Techno DJ 3 deck mixing tutorial"),
            ("Disco / Nu Disco", "Disco DJ beatmatching mixing tutorial"),
        ],
    },
    "💻 CDJ · Rekordbox 장비": {
        "desc": "클럽 표준 CDJ-3000/DJM-A9 세팅 및 Rekordbox USB 준비",
        "presets": [
            ("CDJ-3000 Guide", "Pioneer CDJ 3000 full club tutorial"),
            ("DJM-A9 / 900NXS2", "Pioneer DJM A9 900NXS2 mixer FX tutorial"),
            ("DDJ-FLX4 / FLX10", "Pioneer DDJ FLX4 FLX10 DJ tutorial"),
            ("Rekordbox USB Export", "Rekordbox USB export club CDJ settings tutorial"),
            ("Beatgrid Fix", "Rekordbox fix beatgrid dynamic BPM tutorial"),
        ],
    },
}

CORE_SKILL_CHECKLIST = [
    ("Transition", "3밴드 EQ 베이스 스왑(Bass Swap) 자연스럽게 연결하기"),
    ("Transition", "Echo Out (1/2 또는 3/4박)으로 에너지 정리 및 BPM 전환하기"),
    ("Transition", "16/32마디 프레이징 맞춰 Intro ↔ Outro 블렌드하기"),
    ("Transition", "Loop Roll / Filter Sweep으로 드롭 직전 빌드업 전환하기"),
    ("Scratch", "Baby Scratch 박자에 맞춰 4마디 안정적으로 연주하기"),
    ("Scratch", "Drop / Release로 첫 박 정확하게 큐인(Cue-in)하기"),
    ("Scratch", "Chirp 또는 Transformer 스크래치 기본 패턴 익히기"),
    ("Effects", "Reverb + High-Pass Filter 조합으로 브레이크다운 공간감 만들기"),
    ("Effects", "Echo + Slip Roll 콤보로 클럽 피크타임 연출하기"),
    ("Mixing", "카멜롯 휠(±1, A↔B) 하모닉 키 호환 셋리스트 구성하기"),
    ("Mixing", "Stems(Vocal/Inst) 분리로 라이브 아카펠라 매시업 시도하기"),
    ("Gear", "Rekordbox USB 내보내기 및 CDJ-3000 기본 세팅 숙지하기"),
]


_NON_DJ_BLOCK_TERMS = (
    "beatbox", "beat box", "비트박스", "입소리", "소리 강좌", "liproll", "lip roll",
    "inward bass", "throat bass", "b-box", "swissbeatbox", "gbb",
    "scratch coding", "스크래치 코딩", "mit scratch", "코딩 강좌", "엔트리",
    "cat scratch", "고양이 스크래치", "car scratch", "흠집 제거", "기스 제거",
    "guitar lesson", "기타 강좌", "piano tutorial", "피아노 강좌", "ukulele",
)

_DJ_RELEVANCE_TERMS = (
    "dj", "디제", "turntable", "턴테이블", "turntablism", "crossfader", "크로스페이더",
    "rekordbox", "레코드박스", "serato", "세라토", "pioneer", "파이오니어", "alphatheta",
    "cdj", "ddj", "xdj", "djm", "flx", "traktor", "vinyl", "바이닐", "jog wheel",
    "controller", "컨트롤러", "mixing", "믹싱", "transition", "트랜지션", "beatmatch",
    "crossfader", "carlo", "club ready", "digital dj", "dj tlm", "dj angelo",
    "dj shortee", "qbert", "beat junkies", "beatjunkies", "ellaskins", "phil harris",
)


def filter_dj_tutorial_videos(videos, query="", limit=12):
    """Remove off-topic results (e.g., beatbox crab scratch, kids Scratch coding) and prioritize real DJ tutorials."""
    q_low = (query or "").lower()
    stop_w = {"dj", "tutorial", "beginner", "turntable", "디제잉", "강의", "강좌", "how", "to"}
    topic_tokens = [w for w in re.findall(r"[a-z0-9가-힣]{3,}", q_low) if w not in stop_w]
    kept = []
    for idx, v in enumerate(videos or []):
        title_low = (v.get("title") or "").lower()
        hay = f"{title_low} {(v.get('channel') or '').lower()}"
        if any(term in hay and term not in q_low for term in _NON_DJ_BLOCK_TERMS):
            continue
        dj_hits = min(3, sum(1 for kw in _DJ_RELEVANCE_TERMS if kw in hay))
        topic_hits = sum(2 for tk in topic_tokens if tk in title_low)
        kept.append((topic_hits + dj_hits, -idx, v))
    kept.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [v for _, _, v in kept[:limit]]


def _search_dj_tutorial_videos(query, limit=12):
    """Search YouTube for DJ technique tutorial videos cleanly without downloading."""
    if yt_dlp is None:
        return []
    search_q = query.strip()
    fetch_n = max(limit + 10, 20)
    opts = {
        "extract_flat": "in_playlist",
        "quiet": True,
        "geo_bypass": True,
        "nocheckcertificate": True,
        "retries": 3,
        "socket_timeout": 15,
        "source_address": "0.0.0.0",
        "extractor_args": {"youtube": {"client": ["web", "ios", "android"]}},
    }
    videos = []
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            res = ydl.extract_info(f"ytsearch{fetch_n}:{search_q}", download=False)
            for e in (res or {}).get("entries", []):
                if not e:
                    continue
                vid_id = e.get("id") or ""
                url = e.get("url") or e.get("webpage_url") or ""
                if url and not url.startswith("http"):
                    url = f"https://www.youtube.com/watch?v={url}"
                elif not url and vid_id:
                    url = f"https://www.youtube.com/watch?v={vid_id}"
                if not url:
                    continue
                thumb = e.get("thumbnail") or (f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg" if vid_id else "")
                videos.append({
                    "id": vid_id or url,
                    "title": e.get("title") or "Untitled Tutorial",
                    "channel": e.get("channel") or e.get("uploader") or "YouTube",
                    "duration": e.get("duration") or 0,
                    "view_count": e.get("view_count") or 0,
                    "url": url,
                    "thumbnail": thumb,
                })
    except Exception:
        pass
    return filter_dj_tutorial_videos(videos, query=query, limit=limit)


def _extract_youtube_id(raw):
    s = str(raw or "").strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", s):
        return s
    m = re.search(r"(?:v=|youtu\.be/|embed/|shorts/)([A-Za-z0-9_-]{11})", s)
    return m.group(1) if m else ""


def _fmt_dur(sec):
    if not sec:
        return "-"
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _fmt_views(cnt):
    if not cnt:
        return ""
    if cnt >= 1_000_000:
        return f"{cnt / 1_000_000:.1f}M views"
    if cnt >= 1_000:
        return f"{cnt / 1_000:.1f}K views"
    return f"{cnt} views"


def _generate_ai_technique_guide(topic, gear_name):
    """Generate a concise Korean step-by-step DJ practice guide using saved Groq or Gemini API key."""
    keys = load_api_keys()
    groq_key = (keys.get("groq") or "").strip()
    gemini_key = (keys.get("gemini") or "").strip()
    or_key = (keys.get("openrouter") or "").strip()
    if not groq_key and not gemini_key and not or_key:
        return None, "🛠️ 상단 [설정 / API]에서 Groq, Gemini, 또는 OpenRouter API Key를 저장하면 AI 연습 코치 가이드를 생성할 수 있습니다."

    prompt = (
        f"당신은 15년 경력의 한국인 프로 클럽 DJ 강사입니다.\n"
        f"주제: '{topic}' (장비 기준: {gear_name})\n"
        f"아래 4개 항목으로 실전 연습 가이드를 명확하고 간결한 한국어 마크다운으로 작성해주세요:\n"
        f"1. **핵심 원리 & 쓰는 타이밍** (2~3줄)\n"
        f"2. **장비/노브 기본 세팅** (EQ, FX Beat, Level, Crossfader 커브 등)\n"
        f"3. **단계별 실전 조작 (1 → 2 → 3 → 4단계)** (몇 마디/몇 박에서 어떻게 움직이는지 구체적으로)\n"
        f"4. **초보자가 자주 하는 실수 & 프로 팁** (2가지)"
    )

    if groq_key:
        try:
            from groq import Groq
            g_models, _, _, _ = fetch_live_groq_models(groq_key)
            top_groq = next(iter(g_models.values()), "llama-3.3-70b-versatile")
            client = Groq(api_key=groq_key)
            comp = client.chat.completions.create(
                model=top_groq,
                messages=[
                    {"role": "system", "content": "당신은 친절하고 실전적인 한국인 프로 DJ 강사입니다. 반드시 한국어로 답하세요."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.6,
            )
            return comp.choices[0].message.content, None
        except Exception:
            pass

    if gemini_key:
        try:
            gm_models, _, _, _ = fetch_live_gemini_models(gemini_key)
            top_gemini = next(iter(gm_models.values()), "gemini-2.5-flash")
            try:
                from google import genai
                client = genai.Client(api_key=gemini_key)
                resp = client.models.generate_content(model=top_gemini, contents=prompt)
                return resp.text, None
            except ImportError:
                import google.generativeai as legacy_genai
                legacy_genai.configure(api_key=gemini_key)
                m = legacy_genai.GenerativeModel(model_name=top_gemini)
                return m.generate_content(prompt).text, None
        except Exception as ex:
            return None, f"AI 가이드 생성 실패: {ex}"

    if or_key:
        try:
            import requests as _req
            om, _, _, _ = fetch_live_openrouter_models(or_key)
            top_o = next(iter(om.values()), "openrouter/free")
            r = _req.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {or_key}", "Content-Type": "application/json"},
                json={
                    "model": top_o,
                    "messages": [
                        {"role": "system", "content": "당신은 친절하고 실전적인 한국인 프로 DJ 강사입니다. 반드시 한국어로 답하세요."},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.6,
                },
                timeout=45,
            )
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"], None
        except Exception as ex:
            return None, f"OpenRouter 가이드 생성 실패: {ex}"

    return None, "AI 엔진 호출에 실패했습니다."


def _load_saved_tutorials():
    if "academy_saved" not in st.session_state:
        st.session_state.academy_saved = read_json_store("academy_saved", [])
    return st.session_state.academy_saved


def _save_saved_tutorials(items):
    st.session_state.academy_saved = items
    write_json_store("academy_saved", items)


def _load_skill_progress():
    if "academy_skills" not in st.session_state:
        st.session_state.academy_skills = read_json_store("academy_skills", {})
    return st.session_state.academy_skills


def _save_skill_progress(data):
    st.session_state.academy_skills = data
    write_json_store("academy_skills", data)


def render_academy_view(p):
    st.markdown(
        """
        <div class="bp-hero">
            <div class="bp-hero-kicker">PRO DJ TECHNIQUE &amp; VIDEO ACADEMY</div>
            <h3 class="bp-hero-title">🎓 DJing 테크닉 마스터 &amp; 튜토리얼 영상 검색</h3>
            <p class="bp-hero-desc">Transition · Scratch · Effects(FX) · EQ · Phrasing · CDJ/Rekordbox 튜토리얼 영상을 바로 검색해 앱 안에서 즉시 시청하고 연습 진도를 관리하세요.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if "academy_cat" not in st.session_state:
        st.session_state.academy_cat = list(ACADEMY_CATEGORIES.keys())[0]
    if "academy_query" not in st.session_state:
        st.session_state.academy_query = ""
    if "academy_results" not in st.session_state:
        st.session_state.academy_results = []
    if "academy_active_video" not in st.session_state:
        st.session_state.academy_active_video = None
    if "academy_ai_guide" not in st.session_state:
        st.session_state.academy_ai_guide = None

    saved_list = _load_saved_tutorials()
    skill_prog = _load_skill_progress()

    tab_search, tab_tracker = st.tabs([
        "🎬 테크닉 영상 검색 & 바로 시청",
        f"📚 내 연습 보관함 ({len(saved_list)}) & 스킬 체크리스트",
    ])

    with tab_search:
        # 1. Category Selector & Filters
        f1, f2, f3 = st.columns([4.4, 2.8, 2.8])
        with f1:
            selected_cat = st.selectbox(
                "🎯 학습할 테크닉 카테고리",
                list(ACADEMY_CATEGORIES.keys()),
                index=list(ACADEMY_CATEGORIES.keys()).index(st.session_state.academy_cat),
                key="academy_cat_select",
            )
            st.session_state.academy_cat = selected_cat
        with f2:
            gear_choice = st.selectbox(
                "🎛️ 장비 / 소프트웨어 필터",
                ["전체 (All)", "Pioneer CDJ / DJM", "DDJ-FLX4 / FLX10", "Rekordbox", "Serato DJ", "Turntable / DVS"],
                key="academy_gear_filter",
            )
        with f3:
            lang_choice = st.selectbox(
                "🌐 강의 언어 우선순위",
                ["🌐 글로벌 + 한국어", "🇰🇷 한국어 강의 우선", "🇺🇸 영어 프로 강의 (Crossfader/Carlo 등)"],
                key="academy_lang_filter",
            )

        cat_meta = ACADEMY_CATEGORIES[selected_cat]
        st.caption(f"💡 {cat_meta['desc']} — 아래 세부 테크닉을 누르면 즉시 튜토리얼 영상을 검색합니다.")

        # 2. One-click sub-technique preset buttons
        presets = cat_meta["presets"]
        preset_cols = st.columns(min(4, len(presets)))
        triggered_query = None
        for idx, (label, base_q) in enumerate(presets):
            with preset_cols[idx % len(preset_cols)]:
                if st.button(f"▶ {label}", key=f"acad_pre_{selected_cat}_{idx}", use_container_width=True):
                    triggered_query = base_q
                    st.session_state.academy_topic_label = label

        # 3. Free keyword search bar + AI Coach button
        st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)
        s_col1, s_col2, s_col3 = st.columns([6.0, 1.8, 2.2])
        with s_col1:
            manual_q = st.text_input(
                "테크닉 검색어",
                value=st.session_state.get("academy_query_input_val", ""),
                label_visibility="collapsed",
                placeholder="직접 검색: 예) echo out transition, 베이비 스크래치, 하우스 트랜지션, CDJ 3000...",
                key="academy_manual_input",
            )
        with s_col2:
            if st.button("🔎 영상 검색", type="primary", use_container_width=True, key="btn_acad_search"):
                if manual_q.strip():
                    triggered_query = manual_q.strip()
                    st.session_state.academy_topic_label = manual_q.strip()
                else:
                    st.warning("검색할 DJ 테크닉을 입력하거나 위 프리셋 버튼을 눌러주세요.")
        with s_col3:
            if st.button("🤖 AI 연습 가이드", use_container_width=True, key="btn_acad_ai_guide", help="현재 선택된 테크닉의 단계별 조작법을 한국어로 정리해줍니다."):
                topic_for_ai = (manual_q.strip() if manual_q.strip() else st.session_state.get("academy_topic_label") or selected_cat)
                with st.spinner(f"🤖 '{topic_for_ai}' 실전 연습 가이드 작성 중..."):
                    g_text, g_err = _generate_ai_technique_guide(topic_for_ai, gear_choice)
                if g_text:
                    st.session_state.academy_ai_guide = {"topic": topic_for_ai, "body": g_text}
                else:
                    st.warning(g_err)

        # Execute YouTube tutorial search
        if triggered_query:
            full_q = triggered_query
            if gear_choice != "전체 (All)":
                gear_kw = gear_choice.split("/")[0].strip()
                if gear_kw.lower() not in full_q.lower():
                    full_q = f"{full_q} {gear_kw}"
            if "한국어" in lang_choice and "글로벌" not in lang_choice:
                full_q = f"{full_q} 디제잉 강의 강좌"
            elif "영어" in lang_choice:
                if "tutorial" not in full_q.lower():
                    full_q = f"{full_q} DJ tutorial"
            elif not any(w in full_q.lower() for w in ("dj", "디제", "tutorial", "강의", "스크래치", "트랜지션")):
                full_q = f"DJ {full_q} tutorial"

            st.session_state.academy_query = full_q
            st.session_state.academy_query_input_val = triggered_query
            with st.spinner(f"🎬 YouTube에서 '{full_q}' DJ 튜토리얼 검색 중..."):
                vids = _search_dj_tutorial_videos(full_q, limit=12)
            st.session_state.academy_results = vids
            if vids:
                st.session_state.academy_active_video = vids[0]
            else:
                st.session_state.academy_active_video = None

        # 4. Active In-App Video Player (Widescreen, instant playback + speed control inside YouTube player)
        active_vid = st.session_state.get("academy_active_video")
        if active_vid:
            st.markdown(f"<div class='bp-sec-head'><span>NOW WATCHING</span> · {active_vid['title']}</div>", unsafe_allow_html=True)
            vp_left, vp_right = st.columns([6.6, 3.4], gap="medium")
            with vp_left:
                vid_id = _extract_youtube_id(active_vid.get("id")) or _extract_youtube_id(active_vid.get("url"))
                if vid_id:
                    embed_url = f"https://www.youtube.com/embed/{vid_id}?rel=0&modestbranding=1&playsinline=1"
                    st.markdown(
                        f"""
                        <div style="position:relative; width:100%; aspect-ratio:16/9; border-radius:8px; overflow:hidden; background:#000;">
                            <iframe
                                src="{embed_url}"
                                title="YouTube DJ Tutorial Player"
                                style="position:absolute; inset:0; width:100%; height:100%; border:0;"
                                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                                referrerpolicy="strict-origin-when-cross-origin"
                                allowfullscreen
                            ></iframe>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    st.video(active_vid["url"])
            with vp_right:
                with st.container(border=True):
                    st.markdown(f"<div style='color:{p['ACCENT']}; font-weight:800; font-size:15px; line-height:1.4; margin-bottom:6px;'>{active_vid['title']}</div>", unsafe_allow_html=True)
                    st.caption(f"📺 {active_vid['channel']}  ·  ⏱ {_fmt_dur(active_vid.get('duration'))}  ·  {_fmt_views(active_vid.get('view_count'))}")
                    st.caption("💡 팁: 영상 우측 하단 톱니바퀴(⚙️)에서 재생 속도를 **0.5x / 0.75x**로 낮추면 손동작·노브 타이밍을 정확히 따라 연습할 수 있습니다.")

                    is_saved_now = any(x["url"] == active_vid["url"] for x in saved_list)
                    if st.button(
                        "🌟 연습 보관함에 저장됨 (해제)" if is_saved_now else "⭐ 내 연습 보관함에 저장",
                        type="secondary" if is_saved_now else "primary",
                        use_container_width=True,
                        key="btn_save_active_vid",
                    ):
                        if is_saved_now:
                            saved_list = [x for x in saved_list if x["url"] != active_vid["url"]]
                        else:
                            saved_list.insert(0, {
                                **active_vid,
                                "category": st.session_state.academy_cat,
                                "status": "📌 연습 예정",
                                "note": "",
                            })
                        _save_saved_tutorials(saved_list)
                        st.rerun()

                    if st.button("🤖 이 영상 주제 AI 핵심 연습법 요약", use_container_width=True, key="btn_ai_this_vid"):
                        with st.spinner("🤖 AI 핵심 연습 가이드 작성 중..."):
                            g_text, g_err = _generate_ai_technique_guide(active_vid["title"], gear_choice)
                        if g_text:
                            st.session_state.academy_ai_guide = {"topic": active_vid["title"], "body": g_text}
                            st.rerun()
                        else:
                            st.warning(g_err)

                    st.link_button("↗ YouTube 새 창에서 열기", active_vid["url"], use_container_width=True)

        # 5. AI Practice Coach Card (if generated)
        if st.session_state.get("academy_ai_guide"):
            guide = st.session_state.academy_ai_guide
            with st.expander(f"🤖 AI 프로 DJ 연습 코치 — {guide['topic']}", expanded=True):
                st.markdown(guide["body"])

        # 6. Search Results Grid
        results = st.session_state.get("academy_results", [])
        if results:
            st.markdown(f"<div class='bp-sec-head'><span>TUTORIAL RESULTS</span> ({len(results)} VIDEOS) · {st.session_state.academy_query}</div>", unsafe_allow_html=True)
            grid_cols = st.columns(3, gap="medium")
            for idx, v in enumerate(results):
                with grid_cols[idx % 3]:
                    with st.container(border=True):
                        if v.get("thumbnail"):
                            st.image(v["thumbnail"], use_container_width=True)
                        st.markdown(
                            f"<div style='color:{p['TEXT_MAIN']}; font-weight:700; font-size:13.5px; line-height:1.35; min-height:38px; margin-bottom:4px;'>{v['title'][:72]}</div>",
                            unsafe_allow_html=True,
                        )
                        st.caption(f"📺 {v['channel']} · ⏱ {_fmt_dur(v.get('duration'))} · {_fmt_views(v.get('view_count'))}")
                        cb1, cb2 = st.columns([6.5, 3.5])
                        with cb1:
                            is_curr = active_vid and active_vid["url"] == v["url"]
                            if st.button(
                                "▶ 시청 중" if is_curr else "▶ 바로 시청",
                                type="primary" if is_curr else "secondary",
                                key=f"acad_watch_{idx}_{v['id']}",
                                use_container_width=True,
                            ):
                                st.session_state.academy_active_video = v
                                st.rerun()
                        with cb2:
                            already_s = any(x["url"] == v["url"] for x in saved_list)
                            if st.button("🌟" if already_s else "⭐", key=f"acad_star_{idx}_{v['id']}", use_container_width=True, help="연습 보관함에 저장"):
                                if already_s:
                                    saved_list = [x for x in saved_list if x["url"] != v["url"]]
                                else:
                                    saved_list.insert(0, {
                                        **v,
                                        "category": st.session_state.academy_cat,
                                        "status": "📌 연습 예정",
                                        "note": "",
                                    })
                                _save_saved_tutorials(saved_list)
                                st.rerun()
        elif not active_vid:
            st.info("👆 위에서 배우고 싶은 테크닉 버튼(예: `EQ Bass Swap`, `Echo Out`, `Baby Scratch`, `Reverb Build-up`)을 누르거나 원하는 키워드를 검색하면 바로 영상을 시청할 수 있습니다.")

    with tab_tracker:
        # Progress KPI
        done_cnt = sum(1 for _, sk in CORE_SKILL_CHECKLIST if skill_prog.get(sk))
        total_sk = len(CORE_SKILL_CHECKLIST)
        st.markdown(f"<div class='bp-sec-head' style='margin-top:0;'><span>PRO DJ SKILL CHECKLIST</span> ({done_cnt} / {total_sk} MASTERED)</div>", unsafe_allow_html=True)
        st.progress(done_cnt / max(1, total_sk), text=f"핵심 DJ 스킬 마스터 진행률: {int(done_cnt / max(1, total_sk) * 100)}% ({done_cnt}/{total_sk})")

        sk_cols = st.columns(2, gap="medium")
        changed_sk = False
        for i, (sk_cat, sk_label) in enumerate(CORE_SKILL_CHECKLIST):
            with sk_cols[i % 2]:
                val = st.checkbox(f"[{sk_cat}] {sk_label}", value=bool(skill_prog.get(sk_label, False)), key=f"sk_chk_{i}")
                if val != bool(skill_prog.get(sk_label, False)):
                    skill_prog[sk_label] = val
                    changed_sk = True
        if changed_sk:
            _save_skill_progress(skill_prog)
            st.rerun()

        st.markdown(f"<div class='bp-sec-head'><span>SAVED TUTORIALS</span> ({len(saved_list)} VIDEOS)</div>", unsafe_allow_html=True)
        if not saved_list:
            st.info("아직 저장된 연습 영상이 없습니다. [🎬 테크닉 영상 검색 & 바로 시청] 탭에서 마음에 드는 강의를 ⭐ 저장해 보세요!")
        else:
            status_opts = ["📌 연습 예정", "🔥 연습 중", "✅ 마스터 완료"]
            for s_idx, item in enumerate(saved_list):
                with st.container(border=True):
                    sc1, sc2, sc3 = st.columns([2.2, 5.3, 2.5], gap="medium")
                    with sc1:
                        if item.get("thumbnail"):
                            st.image(item["thumbnail"], use_container_width=True)
                    with sc2:
                        st.markdown(f"<div style='color:{p['ACCENT']}; font-weight:800; font-size:15px;'>{item['title']}</div>", unsafe_allow_html=True)
                        st.caption(f"{item.get('category', '')} · 📺 {item.get('channel', '')} · ⏱ {_fmt_dur(item.get('duration'))}")
                        cur_st = item.get("status", "📌 연습 예정")
                        new_st = st.selectbox(
                            "연습 상태",
                            status_opts,
                            index=status_opts.index(cur_st) if cur_st in status_opts else 0,
                            key=f"acad_st_{s_idx}_{item['id']}",
                            label_visibility="collapsed",
                        )
                        new_note = st.text_input(
                            "연습 메모",
                            value=item.get("note", ""),
                            placeholder="예: Echo 1/2박, Level 12시, 16마디에서 페이더 내리기...",
                            key=f"acad_note_{s_idx}_{item['id']}",
                            label_visibility="collapsed",
                        )
                        if new_st != cur_st or new_note != item.get("note", ""):
                            saved_list[s_idx]["status"] = new_st
                            saved_list[s_idx]["note"] = new_note
                            _save_saved_tutorials(saved_list)
                    with sc3:
                        if st.button("▶ 바로 시청", type="primary", key=f"acad_play_saved_{s_idx}", use_container_width=True):
                            st.session_state.academy_active_video = item
                            st.rerun()
                        st.link_button("↗ YouTube", item["url"], use_container_width=True)
                        if st.button("🗑️ 삭제", key=f"acad_del_saved_{s_idx}", use_container_width=True):
                            saved_list.pop(s_idx)
                            _save_saved_tutorials(saved_list)
                            st.rerun()
                if st.session_state.get("academy_active_video") and st.session_state.academy_active_video["url"] == item["url"]:
                    st.video(item["url"])
