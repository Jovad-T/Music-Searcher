import os
from collections import Counter
import streamlit as st

from modules.audio_tools import (
    export_m3u,
    export_rekordbox_xml,
    fmt_mmss,
    get_compatible_keys,
    is_keynet_available,
    parse_rekordbox_xml_metadata,
    scan_music_folder,
)
from modules.storage import (
    DEFAULT_DESKTOP_SAVE_DIR,
    list_available_drives,
    list_subfolders_info,
    load_state_dict,
    open_local_folder,
    pick_local_folder_dialog,
    save_state_dict,
)
from modules.theme import camelot_badge_html


def _set_library_dir(new_path, lib_store):
    if new_path and os.path.isdir(new_path):
        st.session_state.lib_pending_dir = new_path
        lib_store["folder"] = new_path
        save_state_dict("library_store", "library_index", lib_store)
        st.rerun()


def render_library_view(p):
    st.markdown(
        """
        <div class="bp-hero">
            <div class="bp-hero-kicker">MUSIC LIBRARY ORGANIZER</div>
            <h3 class="bp-hero-title">🗂️ Pro Crate & Harmonic Library Manager</h3>
            <p class="bp-hero-desc">Windows 탐색기처럼 폴더·드라이브를 자유롭게 이동해 BPM · Camelot Key · 에너지를 스캔하고, Rekordbox XML / M3U 크레이트로 내보낼 수 있습니다.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    lib_store = load_state_dict(
        "library_store",
        "library_index",
        defaults={
            "folder": st.session_state.get("desktop_save_dir", DEFAULT_DESKTOP_SAVE_DIR),
            "cache": {},
            "tracks": [],
        },
    )

    # Apply pending directory change before rendering text_input widget
    if "lib_pending_dir" in st.session_state:
        st.session_state.lib_folder_input = st.session_state.pop("lib_pending_dir")
    elif "lib_folder_input" not in st.session_state:
        st.session_state.lib_folder_input = lib_store.get("folder") or DEFAULT_DESKTOP_SAVE_DIR

    c_dir, c_browse, c_scan, c_open = st.columns([5.0, 1.7, 1.9, 1.4])
    with c_dir:
        folder_input = st.text_input(
            "스캔할 로컬 음원 폴더 경로",
            key="lib_folder_input",
            placeholder=r"예: C:\Users\...\Music 또는 D:\DJ_USB",
        )
    with c_browse:
        st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
        if st.button("📂 폴더 찾아보기", use_container_width=True, key="btn_lib_browse", help="Windows 탐색기 창에서 폴더 선택"):
            chosen = pick_local_folder_dialog(folder_input.strip(), title="스캔할 음원 폴더를 선택하세요")
            if chosen:
                _set_library_dir(chosen, lib_store)
    with c_scan:
        st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
        do_scan = st.button("⚡ 폴더 스캔 / 분석", type="primary", use_container_width=True, key="btn_lib_scan")
    with c_open:
        st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
        if st.button("↗ 탐색기 열기", use_container_width=True, key="btn_lib_open"):
            open_local_folder(folder_input.strip() or DEFAULT_DESKTOP_SAVE_DIR)

    # In-app Windows Explorer Style Folder Navigator
    cur_dir = folder_input.strip()
    if not os.path.isdir(cur_dir):
        cur_dir = os.path.expanduser("~")

    with st.expander("🧭 앱 내 폴더 탐색기 (드라이브 · 상위/하위 폴더 이동)", expanded=True):
        home = os.path.expanduser("~")
        quick_places = [
            ("⬆️ 상위 폴더", os.path.dirname(cur_dir.rstrip("\\/")) or cur_dir),
            ("🎵 음악", os.path.join(home, "Music")),
            ("⬇️ 다운로드", os.path.join(home, "Downloads")),
            ("🖥️ 바탕화면", os.path.join(home, "Desktop")),
            ("📄 문서", os.path.join(home, "Documents")),
        ]
        drives = list_available_drives()
        q_cols = st.columns(len(quick_places) + len(drives))
        for i_q, (q_lbl, q_path) in enumerate(quick_places):
            with q_cols[i_q]:
                if st.button(q_lbl, key=f"lib_quick_{i_q}", use_container_width=True, disabled=not os.path.isdir(q_path)):
                    _set_library_dir(q_path, lib_store)
        for i_d, drv in enumerate(drives):
            with q_cols[len(quick_places) + i_d]:
                is_cur_drv = cur_dir.upper().startswith(drv.upper())
                if st.button(f"💽 {drv[:2]}", key=f"lib_drv_{drv[0]}", type="primary" if is_cur_drv else "secondary", use_container_width=True):
                    _set_library_dir(drv, lib_store)

        subfolders = list_subfolders_info(cur_dir)
        if subfolders:
            st.caption(f"현재 위치 하위 폴더 ({len(subfolders)}개) — 클릭하면 해당 폴더로 이동합니다:")
            cols_per_row = 4
            shown = subfolders[:32]
            for row_start in range(0, len(shown), cols_per_row):
                row_items = shown[row_start : row_start + cols_per_row]
                r_cols = st.columns(cols_per_row)
                for col, sub in zip(r_cols, row_items):
                    with col:
                        cnt_txt = f" ({sub['audio_count']}곡)" if sub["audio_count"] > 0 else ""
                        short_name = sub["name"] if len(sub["name"]) <= 20 else sub["name"][:18] + "…"
                        if st.button(f"📁 {short_name}{cnt_txt}", key=f"lib_sub_{row_start}_{sub['name']}", use_container_width=True, help=sub["path"]):
                            _set_library_dir(sub["path"], lib_store)
            if len(subfolders) > 32:
                st.caption(f"외 {len(subfolders) - 32}개 폴더가 더 있습니다. [📂 폴더 찾아보기]로 탐색기 창에서 바로 선택할 수 있습니다.")
        else:
            st.caption("이 폴더 아래에는 하위 폴더가 없습니다. 바로 [⚡ 폴더 스캔 / 분석]을 누르거나 [⬆️ 상위 폴더]로 이동하세요.")

    opt_c1, opt_c2, opt_c3 = st.columns([2.8, 2.2, 5.0])
    with opt_c1:
        prefer_tags = st.toggle("🏷️ 파일 내장 태그(Rekordbox/Beatport) 우선", value=True, key="lib_prefer_tags")
    with opt_c2:
        force_rescan = st.checkbox("🔄 캐시 무시 재분석", value=False, key="lib_force_rescan")
    with opt_c3:
        ai_badge = "🧠 KeyNet ONNX 딥러닝 엔진 활성 (GiantSteps EDM)" if is_keynet_available() else "🎼 Harmonic CQT DSP 엔진 활성"
        st.markdown(f"<div style='text-align:right; color:{p['ACCENT']}; font-size:12px; font-weight:700; padding-top:6px;'>{ai_badge}</div>", unsafe_allow_html=True)

    if do_scan:
        target = folder_input.strip()
        if not target or not os.path.isdir(target):
            st.error("유효한 로컬 폴더 경로를 입력해 주세요.")
        else:
            prog = st.progress(0.0, text="음원 파일을 검색 중...")
            tracks, new_cache = scan_music_folder(
                target,
                existing_cache=lib_store.get("cache", {}),
                progress_cb=lambda pct, msg: prog.progress(min(1.0, pct), text=msg),
                prefer_tags=prefer_tags,
                force_rescan=force_rescan,
            )
            prog.empty()
            lib_store["folder"] = target
            lib_store["tracks"] = tracks
            lib_store["cache"] = new_cache
            save_state_dict("library_store", "library_index", lib_store)
            st.success(f"스캔 완료! 총 {len(tracks)}개 트랙이 인덱싱되었습니다.")

    with st.expander("🔄 Rekordbox XML 불러오기 (Rekordbox BPM · Key 100% 동기화)", expanded=False):
        rb_up = st.file_uploader("Rekordbox에서 내보낸 XML 파일 업로드 (File > Export Collection in xml format)", type=["xml"], key="lib_rb_xml_up")
        if rb_up is not None and st.button("⚡ Rekordbox BPM · Key 동기화 적용", type="primary", key="btn_apply_rb_xml"):
            try:
                by_path, by_name = parse_rekordbox_xml_metadata(rb_up.getvalue())
                matched = 0
                for tr in lib_store.get("tracks", []):
                    np_key = os.path.normcase(os.path.normpath(tr.get("path", "")))
                    fn_key = os.path.basename(np_key).lower()
                    hit = by_path.get(np_key) or by_name.get(fn_key)
                    if hit:
                        if hit.get("bpm"):
                            tr["bpm"] = hit["bpm"]
                            tr["bpm_source"] = "Rekordbox"
                            tr["bpm_stable"] = True
                        if hit.get("camelot"):
                            tr["key"] = hit["key"]
                            tr["camelot"] = hit["camelot"]
                            tr["key_conf"] = 100
                            tr["alt_camelot"] = ""
                            tr["key_source"] = "Rekordbox"
                        lib_store["cache"][tr["path"]] = tr
                        matched += 1
                save_state_dict("library_store", "library_index", lib_store)
                st.success(f"Rekordbox XML 동기화 완료! ({matched}개 트랙 반영)")
                st.rerun()
            except Exception as ex:
                st.error(f"Rekordbox XML 파싱 실패: {ex}")

    tracks = lib_store.get("tracks", [])
    if not tracks:
        st.info("아직 스캔된 로컬 트랙이 없습니다. 음원이 들어있는 폴더 경로를 입력하고 [⚡ 폴더 스캔 / 분석]을 눌러주세요.")
        return

    # KPI Row
    bpms = [t["bpm"] for t in tracks if t.get("bpm")]
    keys = [t["camelot"] for t in tracks if t.get("camelot") and t["camelot"] != "-"]
    top_key = Counter(keys).most_common(1)[0][0] if keys else "-"
    total_dur = sum(float(t.get("duration") or 0) for t in tracks)
    avg_bpm = int(round(sum(bpms) / len(bpms))) if bpms else 0

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            f"<div class='bp-kpi'><div class='bp-kpi-label'>TOTAL TRACKS</div>"
            f"<div class='bp-kpi-val'>{len(tracks)}</div>"
            f"<div class='bp-kpi-sub'>총 재생시간 {fmt_mmss(total_dur)}</div></div>",
            unsafe_allow_html=True,
        )
    with k2:
        st.markdown(
            f"<div class='bp-kpi'><div class='bp-kpi-label'>AVG BPM</div>"
            f"<div class='bp-kpi-val'>{avg_bpm}</div>"
            f"<div class='bp-kpi-sub'>범위 {min(bpms) if bpms else 0} – {max(bpms) if bpms else 0} BPM</div></div>",
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            f"<div class='bp-kpi'><div class='bp-kpi-label'>DOMINANT KEY</div>"
            f"<div class='bp-kpi-val'>{top_key}</div>"
            f"<div class='bp-kpi-sub'>Camelot Wheel</div></div>",
            unsafe_allow_html=True,
        )
    with k4:
        # Duplicate check by normalized title
        norm_counts = Counter(f"{t.get('artist','').lower()}|{t.get('title','').lower()}" for t in tracks)
        dup_count = sum(c - 1 for c in norm_counts.values() if c > 1)
        st.markdown(
            f"<div class='bp-kpi'><div class='bp-kpi-label'>DUPLICATES</div>"
            f"<div class='bp-kpi-val'>{dup_count}</div>"
            f"<div class='bp-kpi-sub'>{'정리 필요' if dup_count else '중복 없음 ✓'}</div></div>",
            unsafe_allow_html=True,
        )

    st.markdown("<div class='bp-sec-head'><span>FILTER</span> & HARMONIC CRATE BUILDER</div>", unsafe_allow_html=True)

    f1, f2, f3, f4 = st.columns([3.0, 2.6, 2.2, 2.2])
    with f1:
        kw = st.text_input("트랙 / 아티스트 검색", placeholder="제목, 아티스트, 파일명...", key="lib_filter_kw").strip().lower()
    with f2:
        min_b = int(min(bpms)) if bpms else 60
        max_b = int(round(max(bpms) + 0.5)) if bpms else 180
        if min_b >= max_b:
            max_b = min_b + 10
        bpm_rng = st.slider("BPM 범위", min_value=max(50, min_b - 5), max_value=min(220, max_b + 5), value=(min_b, max_b), key="lib_bpm_slider")
    with f3:
        all_keys = ["전체"] + sorted(set(keys), key=lambda k: (int(k[:-1]), k[-1]) if k[:-1].isdigit() else (99, k))
        sel_key = st.selectbox("기준 Camelot Key", all_keys, key="lib_key_sel")
    with f4:
        st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
        harmonic_only = st.toggle("호환 키 포함 (±1 / A↔B)", value=True, key="lib_harmonic_toggle")

    allowed_keys = None
    if sel_key != "전체":
        allowed_keys = set(get_compatible_keys(sel_key)) if harmonic_only else {sel_key}

    filtered = []
    for t in tracks:
        if kw and kw not in f"{t.get('artist','')} {t.get('title','')} {t.get('filename','')}".lower():
            continue
        tbpm = t.get("bpm") or 0
        if tbpm and not (bpm_rng[0] <= tbpm <= bpm_rng[1]):
            continue
        if allowed_keys is not None and t.get("camelot") not in allowed_keys:
            continue
        filtered.append(t)

    # Sort & Export Bar
    s1, s2, s3, s4 = st.columns([2.4, 2.8, 2.4, 2.4])
    with s1:
        sort_by = st.selectbox("정렬 기준", ["BPM 오름차순", "BPM 내림차순", "Key (Camelot)", "에너지 높은순", "제목순"], key="lib_sort_by")
    with s2:
        crate_name = st.text_input("내보낼 크레이트 이름", value="MusicSearcher Crate", key="lib_crate_name")

    if sort_by == "BPM 오름차순":
        filtered.sort(key=lambda x: (x.get("bpm") or 999, x.get("camelot") or ""))
    elif sort_by == "BPM 내림차순":
        filtered.sort(key=lambda x: -(x.get("bpm") or 0))
    elif sort_by == "Key (Camelot)":
        filtered.sort(key=lambda x: (int(x["camelot"][:-1]) if x.get("camelot", "")[:-1].isdigit() else 99, x.get("camelot", ""), x.get("bpm") or 0))
    elif sort_by == "에너지 높은순":
        filtered.sort(key=lambda x: -(x.get("energy") or 0))
    else:
        filtered.sort(key=lambda x: x.get("title", "").lower())

    with s3:
        st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
        st.download_button(
            "📥 Rekordbox XML 내보내기",
            data=export_rekordbox_xml(filtered, crate_name.strip() or "MusicSearcher Crate"),
            file_name="rekordbox_crate.xml",
            mime="application/xml",
            use_container_width=True,
            key="btn_export_rb_xml",
        )
    with s4:
        st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
        st.download_button(
            "📥 M3U 플레이리스트 내보내기",
            data=export_m3u(filtered),
            file_name="crate_playlist.m3u",
            mime="audio/x-mpegurl",
            use_container_width=True,
            key="btn_export_m3u",
        )

    st.markdown(f"<div class='bp-sec-head'><span>CRATE TRACKS</span> ({len(filtered)} / {len(tracks)})</div>", unsafe_allow_html=True)

    with st.container(border=True):
        # Beatport Table Header
        h1, h2, h3, h4, h5, h6 = st.columns([0.5, 4.3, 1.1, 1.5, 1.1, 1.5])
        h1.markdown(f"<span style='color:{p['TEXT_DARK']}; font-size:11px; font-weight:800;'>#</span>", unsafe_allow_html=True)
        h2.markdown(f"<span style='color:{p['TEXT_DARK']}; font-size:11px; font-weight:800;'>TITLE / ARTIST</span>", unsafe_allow_html=True)
        h3.markdown(f"<span style='color:{p['TEXT_DARK']}; font-size:11px; font-weight:800;'>BPM</span>", unsafe_allow_html=True)
        h4.markdown(f"<span style='color:{p['TEXT_DARK']}; font-size:11px; font-weight:800;'>KEY</span>", unsafe_allow_html=True)
        h5.markdown(f"<span style='color:{p['TEXT_DARK']}; font-size:11px; font-weight:800;'>ENERGY</span>", unsafe_allow_html=True)
        h6.markdown(f"<span style='color:{p['TEXT_DARK']}; font-size:11px; font-weight:800;'>PLAY</span>", unsafe_allow_html=True)
        st.markdown(f"<hr style='margin:6px 0 8px 0; border:none; border-top:1px solid {p['BORDER']};'>", unsafe_allow_html=True)

        for idx, t in enumerate(filtered[:120]):
            r1, r2, r3, r4, r5, r6 = st.columns([0.5, 4.3, 1.1, 1.5, 1.1, 1.5])
            with r1:
                st.markdown(f"<div style='font-family:\"JetBrains Mono\",monospace; color:{p['TEXT_DARK']}; font-size:12px; padding-top:8px;'>{idx+1:02d}</div>", unsafe_allow_html=True)
            with r2:
                st.markdown(
                    f"<div style='font-weight:700; color:{p['TEXT_MAIN']}; font-size:14px; line-height:1.25;'>{t.get('title','')}"
                    f"<span class='format-badge'>{t.get('ext','')}</span></div>"
                    f"<div style='color:{p['TEXT_MUTED']}; font-size:12px;'>{t.get('artist','')} · {fmt_mmss(t.get('duration'))} · {t.get('size_mb',0)} MB</div>",
                    unsafe_allow_html=True,
                )
            with r3:
                tb = t.get("bpm")
                b_txt = f"{tb:.1f}" if isinstance(tb, float) else (str(tb) if tb else "-")
                drift_mark = "" if t.get("bpm_stable", True) else " ~"
                st.markdown(f"<div class='meta-pill'>{b_txt}{drift_mark}</div>", unsafe_allow_html=True)
            with r4:
                conf = t.get("key_conf")
                alt = t.get("alt_camelot")
                sub_k = f"<div style='font-size:10px; color:{p['TEXT_DARK']}; margin-top:2px;'>{t.get('key_source','')} {f'{conf}%' if conf else ''}{f' · {alt}' if alt else ''}</div>"
                st.markdown(f"<div style='padding-top:2px;'>{camelot_badge_html(t.get('camelot'), t.get('key'))}{sub_k}</div>", unsafe_allow_html=True)
            with r5:
                e_lvl = int(t.get("energy") or 5)
                bars = "▮" * min(5, max(1, (e_lvl + 1) // 2))
                st.markdown(
                    f"<div style='padding-top:6px; font-family:\"JetBrains Mono\",monospace; font-size:12px; color:{p['ACCENT']}; font-weight:800;'>{bars} <span style='color:{p['TEXT_MUTED']};'>{e_lvl}/10</span></div>",
                    unsafe_allow_html=True,
                )
            with r6:
                if st.button("▶ 미리듣기", key=f"lib_play_{idx}", use_container_width=True):
                    st.session_state.lib_preview_path = t.get("path")
            if st.session_state.get("lib_preview_path") == t.get("path") and os.path.exists(t.get("path", "")):
                st.audio(t["path"], autoplay=True)
            if idx < min(len(filtered), 120) - 1:
                st.markdown(f"<hr style='margin:6px 0; border:none; border-top:1px solid {p['BORDER']}66;'>", unsafe_allow_html=True)
