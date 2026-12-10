import os
import re
import tempfile
import streamlit as st

from modules.audio_tools import (
    VIDEO_EXTS,
    detect_viral_highlights,
    extract_audio_preview_snippet,
    fmt_mmss,
    render_viral_clip,
)
from modules.storage import (
    DEFAULT_CLIPS_SAVE_DIR,
    IS_DESKTOP,
    load_state_dict,
    open_local_folder,
    pick_local_file_dialog,
)


def render_clips_view(p):
    st.markdown(
        """
        <div class="bp-hero">
            <div class="bp-hero-kicker">DJ SETS INTO VIRAL-READY CLIPS</div>
            <h3 class="bp-hero-title">🎬 AI Drop Detector & 9:16 Reels / Shorts Studio</h3>
            <p class="bp-hero-desc">긴 DJ 믹스셋(오디오/영상)에서 에너지 피크와 드롭 구간을 자동 탐지하고, 인스타그램 릴스 · 틱톡 · 쇼츠용 9:16 세로 영상(MP4)으로 바로 렌더링합니다.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    profile = load_state_dict("dj_profile", "dj_profile", defaults={"dj_name": "DJ"})

    if "clips_pending_path" in st.session_state:
        st.session_state.clips_local_path_input = st.session_state.pop("clips_pending_path")
    elif "clips_local_path_input" not in st.session_state:
        st.session_state.clips_local_path_input = st.session_state.get("clips_local_path", "")

    c_src1, c_src2 = st.columns([1.1, 1.1])
    with c_src1:
        uploaded_set = st.file_uploader(
            "🎧 DJ 믹스셋 파일 업로드 (MP3 / WAV / FLAC / AIFF / M4A / MP4 / MOV)",
            type=["mp3", "wav", "flac", "aiff", "aif", "m4a", "mp4", "mov", "mkv", "webm"],
            key="clips_file_uploader",
        )
    with c_src2:
        p_in_col, p_btn_col = st.columns([3.4, 1.4])
        with p_in_col:
            local_set_path = st.text_input(
                "또는 로컬 대용량 믹스셋 파일 선택 (권장)",
                placeholder=r"예: C:\Users\...\Downloads\My_Club_Set.mp3",
                key="clips_local_path_input",
            )
        with p_btn_col:
            st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
            if st.button("📂 파일 찾아보기", use_container_width=True, key="btn_clips_browse"):
                init_d = os.path.dirname(local_set_path.strip()) if local_set_path.strip() else os.path.join(os.path.expanduser("~"), "Downloads")
                picked = pick_local_file_dialog(init_d, title="DJ 믹스셋 오디오/영상 파일 선택")
                if picked:
                    st.session_state.clips_local_path = picked
                    st.session_state.clips_pending_path = picked
                    st.rerun()
        if local_set_path != st.session_state.get("clips_local_path", ""):
            st.session_state.clips_local_path = local_set_path

    # Resolve active source file
    active_src = None
    active_name = ""
    if local_set_path.strip() and os.path.isfile(local_set_path.strip()):
        active_src = local_set_path.strip()
        active_name = os.path.splitext(os.path.basename(active_src))[0]
    elif uploaded_set is not None:
        up_key = f"{uploaded_set.name}:{uploaded_set.size}"
        if st.session_state.get("clips_tmp_key") != up_key or not os.path.exists(st.session_state.get("clips_tmp_path", "")):
            ext = os.path.splitext(uploaded_set.name)[1] or ".mp3"
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                tmp.write(uploaded_set.getvalue())
                st.session_state.clips_tmp_path = tmp.name
                st.session_state.clips_tmp_key = up_key
        active_src = st.session_state.clips_tmp_path
        active_name = os.path.splitext(uploaded_set.name)[0]

    st.markdown("<div class='bp-sec-head'><span>CLIP</span> CONFIGURATION</div>", unsafe_allow_html=True)
    o1, o2, o3, o4 = st.columns([2.2, 2.8, 2.2, 2.8])
    with o1:
        clip_dur = st.selectbox("클립 길이", [15, 30, 45, 60], index=1, format_func=lambda x: f"{x}초 (Reels/Shorts)", key="clips_dur_sel")
    with o2:
        dj_label = st.text_input("표시할 DJ 이름", value=profile.get("dj_name") or "DJ", key="clips_dj_name")
    with o3:
        set_label = st.text_input("클립 타이틀", value=active_name or "Live Club Set", key="clips_set_title")
    with o4:
        is_video_src = bool(active_src and os.path.splitext(active_src)[1].lower() in VIDEO_EXTS)
        style_options = (
            {"video_crop": "🎥 원본 영상 9:16 세로 크롭 + 오버레이", "waveform": "🌊 Beatport 네온 웨이브폼 (9:16)", "spectrum": "📊 네온 스펙트럼 이퀄라이저 (9:16)"}
            if is_video_src
            else {"waveform": "🌊 Beatport 네온 웨이브폼 (9:16)", "spectrum": "📊 네온 스펙트럼 이퀄라이저 (9:16)"}
        )
        style_key = st.selectbox("비주얼 스타일", list(style_options.keys()), format_func=lambda k: style_options[k], key="clips_style_sel")

    if st.button("⚡ AI 드롭 / 하이라이트 구간 자동 탐지", type="primary", use_container_width=True, key="btn_detect_clips"):
        if not active_src:
            st.warning("먼저 DJ 믹스셋 파일을 업로드하거나 로컬 경로를 입력해 주세요.")
        else:
            with st.spinner("오디오 에너지 파형과 드롭 전환 구간을 분석 중입니다..."):
                try:
                    picks, total_sec, rms_curve = detect_viral_highlights(active_src, clip_duration=clip_dur, top_n=4)
                    st.session_state.clips_detected = picks
                    st.session_state.clips_total_sec = total_sec
                    st.session_state.clips_rms_curve = rms_curve
                    st.session_state.clips_src_analyzed = active_src
                    st.session_state.clips_preview_bytes = {}
                    st.success(f"총 길이 {fmt_mmss(total_sec)}에서 바이럴 추천 하이라이트 {len(picks)}개 구간을 찾았습니다!")
                except Exception as ex:
                    st.error(f"분석 실패: {ex}")

    if st.session_state.get("clips_detected") and st.session_state.get("clips_src_analyzed") == active_src:
        rms_curve = st.session_state.get("clips_rms_curve", [])
        if rms_curve:
            # Downsample energy chart for crisp display
            step = max(1, len(rms_curve) // 180)
            st.markdown("<div class='bp-sec-head'><span>ENERGY</span> TIMELINE</div>", unsafe_allow_html=True)
            st.area_chart(rms_curve[::step], height=140, color=p["ACCENT"])

        st.markdown("<div class='bp-sec-head'><span>TOP VIRAL</span> DROP MOMENTS</div>", unsafe_allow_html=True)
        picks = st.session_state.clips_detected
        total_sec = float(st.session_state.get("clips_total_sec") or 60.0)

        for idx, pk in enumerate(picks):
            with st.container(border=True):
                c_info, c_slider, c_act1, c_act2 = st.columns([2.6, 3.2, 2.0, 2.2])
                with c_info:
                    st.markdown(
                        f"<div style='font-weight:800; color:{p['ACCENT']}; font-size:13px; letter-spacing:0.06em;'>"
                        f"#{pk['rank']} · {pk['tag'].upper()} · ENERGY {pk['score']}%</div>"
                        f"<div style='font-family:\"JetBrains Mono\",monospace; color:{p['TEXT_MAIN']}; font-size:16px; font-weight:800; margin-top:4px;'>"
                        f"{pk['label']}</div>",
                        unsafe_allow_html=True,
                    )
                with c_slider:
                    max_start = max(1, int(total_sec - clip_dur))
                    adj_start = st.slider(
                        "시작 지점 미세 조정 (초)",
                        min_value=0,
                        max_value=max_start,
                        value=min(pk["start"], max_start),
                        key=f"clip_start_adj_{idx}",
                    )
                    st.caption(f"선택 구간: {fmt_mmss(adj_start)} – {fmt_mmss(adj_start + clip_dur)}")
                with c_act1:
                    st.markdown("<div style='height:14px;'></div>", unsafe_allow_html=True)
                    if st.button("🎧 구간 듣기", key=f"clip_audition_{idx}", use_container_width=True):
                        with st.spinner("구간 추출 중..."):
                            try:
                                b = extract_audio_preview_snippet(active_src, adj_start, min(clip_dur, 30))
                                st.session_state.clips_preview_bytes[idx] = b
                            except Exception as ex:
                                st.error(f"미리듣기 실패: {ex}")
                with c_act2:
                    st.markdown("<div style='height:14px;'></div>", unsafe_allow_html=True)
                    if st.button("🎬 9:16 MP4 생성", type="primary", key=f"clip_render_{idx}", use_container_width=True):
                        safe_title = re.sub(r'[\\*?:"<>|/]', "", set_label or "DJ_Clip").strip().replace(" ", "_")
                        out_dir = os.path.join(st.session_state.get("desktop_save_dir", DEFAULT_CLIPS_SAVE_DIR), "Clips") if IS_DESKTOP else tempfile.gettempdir()
                        os.makedirs(out_dir, exist_ok=True)
                        out_file = os.path.join(out_dir, f"{safe_title}_clip{pk['rank']}_{adj_start}s.mp4")
                        with st.spinner("9:16 릴스/쇼츠 영상(1080×1920) 렌더링 중... (10~25초 소요)"):
                            try:
                                render_viral_clip(
                                    active_src,
                                    start_sec=adj_start,
                                    duration_sec=clip_dur,
                                    output_path=out_file,
                                    title_text=set_label,
                                    dj_name=dj_label,
                                    style=style_key,
                                )
                                st.session_state.clips_last_rendered = out_file
                                st.success(f"렌더링 완료: {os.path.basename(out_file)}")
                            except Exception as ex:
                                st.error(f"렌더링 실패: {ex}")

                if idx in st.session_state.get("clips_preview_bytes", {}):
                    st.audio(st.session_state.clips_preview_bytes[idx], format="audio/mp3")

    last_clip = st.session_state.get("clips_last_rendered")
    if last_clip and os.path.exists(last_clip):
        st.markdown("<div class='bp-sec-head'><span>RENDERED</span> 9:16 VIRAL CLIP PREVIEW</div>", unsafe_allow_html=True)
        cv1, cv2 = st.columns([1.1, 1.9])
        with cv1:
            st.video(last_clip)
        with cv2:
            st.markdown(f"**저장 경로**: `{last_clip}`")
            with open(last_clip, "rb") as vf:
                st.download_button(
                    "💾 9:16 MP4 기기에 저장",
                    data=vf.read(),
                    file_name=os.path.basename(last_clip),
                    mime="video/mp4",
                    use_container_width=True,
                    key="btn_dl_rendered_clip",
                )
            if IS_DESKTOP:
                if st.button("📂 클립 폴더 열기", use_container_width=True, key="btn_open_clips_dir"):
                    open_local_folder(os.path.dirname(last_clip))
