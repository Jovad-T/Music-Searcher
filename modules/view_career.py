import base64
import csv
import datetime
import html
import io
import json
import uuid
import streamlit as st

from modules.ai_client import analyze_images_with_gemini, generate_ai_text
from modules.storage import (
    load_state_dict,
    load_state_list,
    save_state_dict,
    save_state_list,
)

DEFAULT_DJ_PROFILE = {
    "dj_name": "",
    "tagline": "House · Melodic Techno · Club Energy",
    "city": "Seoul, South Korea",
    "genres": "House, Tech House, Melodic Techno",
    "bio": "",
    "notable_gigs": "",
    "soundcloud_url": "",
    "instagram_url": "",
    "youtube_url": "",
    "booking_email": "",
    "booking_contact": "",
    "tech_rider": ["2x Pioneer CDJ-3000", "1x Pioneer DJM-A9", "Booth Monitors (Left/Right)"],
    "photo_b64": "",
    "photo_mime": "image/jpeg",
}


def _build_epk_html(prof):
    esc = lambda s: html.escape(str(s or ""))
    dj_name = esc(prof.get("dj_name") or "YOUR DJ NAME")
    tagline = esc(prof.get("tagline"))
    city = esc(prof.get("city"))
    genres = esc(prof.get("genres"))
    bio_html = esc(prof.get("bio") or "Bio를 입력해 주세요.").replace("\n", "<br>")
    gigs_lines = [g.strip() for g in str(prof.get("notable_gigs") or "").splitlines() if g.strip()]
    gigs_html = "".join(f"<li>{esc(g)}</li>" for g in gigs_lines) or "<li>주요 공연 이력을 추가하세요.</li>"
    rider_html = "".join(f"<span class='chip'>{esc(r)}</span>" for r in (prof.get("tech_rider") or []))

    links = []
    for label, key in [("SoundCloud", "soundcloud_url"), ("Instagram", "instagram_url"), ("YouTube", "youtube_url")]:
        val = str(prof.get(key) or "").strip()
        if val:
            links.append(f"<a class='link-btn' href='{esc(val)}' target='_blank'>{label} ↗</a>")
    links_html = "".join(links) or "<span style='color:#8E96A4;'>링크 미등록</span>"

    photo_b64 = prof.get("photo_b64") or ""
    photo_mime = prof.get("photo_mime") or "image/jpeg"
    if photo_b64:
        avatar_html = f"<img src='data:{photo_mime};base64,{photo_b64}' alt='{dj_name}' class='hero-photo'/>"
    else:
        avatar_html = "<div class='hero-photo placeholder'>PRESS PHOTO</div>"

    email = esc(prof.get("booking_email") or "-")
    contact = esc(prof.get("booking_contact") or "-")

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{dj_name} — Official Electronic Press Kit (EPK)</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800;900&family=JetBrains+Mono:wght@600;700&display=swap');
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 36px 20px;
    background: #0B0C0E; color: #F8FAFC;
    font-family: 'Inter', 'Malgun Gothic', sans-serif;
  }}
  .page {{
    max-width: 960px; margin: 0 auto;
    background: #13161C; border: 1px solid #242A36; border-radius: 12px;
    overflow: hidden;
  }}
  .hero {{
    display: grid; grid-template-columns: 260px 1fr; gap: 28px;
    padding: 36px; border-bottom: 1px solid #242A36;
    background: radial-gradient(circle at 0% 0%, rgba(1,255,149,0.16), transparent 55%), #13161C;
    align-items: center;
  }}
  .hero-photo {{
    width: 260px; height: 260px; object-fit: cover; border-radius: 10px;
    border: 2px solid #01FF95;
  }}
  .hero-photo.placeholder {{
    display: flex; align-items: center; justify-content: center;
    background: #0B0C0E; color: #64748B; font-weight: 800; letter-spacing: 0.12em;
  }}
  .kicker {{
    font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 700;
    color: #01FF95; letter-spacing: 0.16em; text-transform: uppercase; margin-bottom: 8px;
  }}
  h1 {{
    margin: 0 0 8px 0; font-size: 42px; font-weight: 900; letter-spacing: -0.02em;
  }}
  .tagline {{ font-size: 16px; color: #CBD5E1; margin-bottom: 14px; font-weight: 600; }}
  .meta {{ font-size: 13px; color: #94A3B8; margin-bottom: 18px; }}
  .links {{ display: flex; flex-wrap: wrap; gap: 10px; }}
  .link-btn {{
    text-decoration: none; font-size: 13px; font-weight: 800; color: #06110B;
    background: #01FF95; padding: 8px 14px; border-radius: 6px;
  }}
  .body {{ padding: 32px 36px; display: grid; grid-template-columns: 1.4fr 1fr; gap: 28px; }}
  .sec-title {{
    font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 700;
    letter-spacing: 0.14em; text-transform: uppercase; color: #01FF95;
    border-bottom: 1px solid #242A36; padding-bottom: 8px; margin: 0 0 14px 0;
  }}
  .bio {{ font-size: 14.5px; line-height: 1.75; color: #E2E8F0; }}
  ul {{ margin: 0; padding-left: 18px; color: #CBD5E1; line-height: 1.8; font-size: 14px; }}
  .chip {{
    display: inline-block; font-family: 'JetBrains Mono', monospace;
    font-size: 12px; font-weight: 700; color: #01FF95;
    background: rgba(1,255,149,0.1); border: 1px solid rgba(1,255,149,0.4);
    border-radius: 5px; padding: 5px 10px; margin: 0 6px 8px 0;
  }}
  .booking-box {{
    margin-top: 22px; padding: 16px 18px; border-radius: 8px;
    background: #0B0C0E; border: 1px solid #242A36; border-left: 3px solid #01FF95;
    font-size: 14px; line-height: 1.7;
  }}
  .footer {{
    padding: 16px 36px; border-top: 1px solid #242A36;
    font-size: 11px; color: #64748B; text-align: right; letter-spacing: 0.1em;
  }}
  @media (max-width: 760px) {{
    .hero, .body {{ grid-template-columns: 1fr; }}
    .hero-photo {{ width: 100%; height: 300px; }}
  }}
  @media print {{
    body {{ background: #0B0C0E !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; padding: 0; }}
    .page {{ border: none; border-radius: 0; }}
  }}
</style>
</head>
<body>
  <div class="page">
    <div class="hero">
      {avatar_html}
      <div>
        <div class="kicker">OFFICIAL ELECTRONIC PRESS KIT</div>
        <h1>{dj_name}</h1>
        <div class="tagline">{tagline}</div>
        <div class="meta">📍 {city} &nbsp;·&nbsp; 🎧 {genres}</div>
        <div class="links">{links_html}</div>
      </div>
    </div>
    <div class="body">
      <div>
        <div class="sec-title">ARTIST BIOGRAPHY</div>
        <div class="bio">{bio_html}</div>
        <div class="booking-box">
          <div style="font-weight:800; color:#01FF95; margin-bottom:4px;">BOOKINGS & MANAGEMENT</div>
          <div>Email: <b>{email}</b></div>
          <div>Contact: <b>{contact}</b></div>
        </div>
      </div>
      <div>
        <div class="sec-title">NOTABLE PERFORMANCES</div>
        <ul>{gigs_html}</ul>
        <div class="sec-title" style="margin-top:26px;">TECHNICAL RIDER</div>
        <div>{rider_html}</div>
      </div>
    </div>
    <div class="footer">GENERATED WITH MUSIC SEARCHER · PRO DJ SUITE</div>
  </div>
</body>
</html>"""


def _render_gigs_tab(p):
    gigs = load_state_list("dj_gigs", "dj_gigs")
    today = datetime.date.today()

    upcoming = []
    confirmed_rev = 0
    unpaid_rev = 0
    done_cnt = 0

    for g in gigs:
        try:
            g_date = datetime.date.fromisoformat(g.get("date", ""))
        except Exception:
            g_date = None
        fee = int(g.get("fee") or 0)
        status = g.get("status", "문의")
        pay = g.get("payment", "미정산")

        if status in ("확정", "협의중", "문의") and g_date and g_date >= today:
            upcoming.append((g_date, g))
        if status in ("확정", "완료"):
            confirmed_rev += fee
            if pay != "정산완료":
                unpaid_rev += fee
        if status == "완료":
            done_cnt += 1

    upcoming.sort(key=lambda x: x[0])
    next_dday = f"D-{(upcoming[0][0] - today).days}" if upcoming else "-"
    next_venue = upcoming[0][1].get("venue", "") if upcoming else "예정된 공연 없음"

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f"<div class='bp-kpi'><div class='bp-kpi-label'>UPCOMING GIGS</div>"
        f"<div class='bp-kpi-val'>{len(upcoming)}</div>"
        f"<div class='bp-kpi-sub'>다음 공연 {next_dday} · {next_venue[:14]}</div></div>",
        unsafe_allow_html=True,
    )
    k2.markdown(
        f"<div class='bp-kpi'><div class='bp-kpi-label'>CONFIRMED REVENUE</div>"
        f"<div class='bp-kpi-val'>₩{confirmed_rev:,}</div>"
        f"<div class='bp-kpi-sub'>확정 + 완료 합계</div></div>",
        unsafe_allow_html=True,
    )
    k3.markdown(
        f"<div class='bp-kpi'><div class='bp-kpi-label'>PENDING PAYMENT</div>"
        f"<div class='bp-kpi-val' style='color:{p['WARN'] if unpaid_rev else p['ACCENT']};'>₩{unpaid_rev:,}</div>"
        f"<div class='bp-kpi-sub'>{'미정산 금액 확인 필요' if unpaid_rev else '모두 정산 완료 ✓'}</div></div>",
        unsafe_allow_html=True,
    )
    k4.markdown(
        f"<div class='bp-kpi'><div class='bp-kpi-label'>COMPLETED SHOWS</div>"
        f"<div class='bp-kpi-val'>{done_cnt}</div>"
        f"<div class='bp-kpi-sub'>전체 등록 {len(gigs)}건</div></div>",
        unsafe_allow_html=True,
    )

    st.markdown("<div class='bp-sec-head'><span>ADD</span> NEW GIG / BOOKING</div>", unsafe_allow_html=True)
    with st.expander("➕ 새 공연 / 부킹 일정 등록하기", expanded=(len(gigs) == 0)):
        c1, c2, c3, c4 = st.columns([1.8, 2.6, 1.8, 1.8])
        with c1:
            g_date_in = st.date_input("공연 날짜", value=today + datetime.timedelta(days=7), key="gig_in_date")
        with c2:
            g_venue = st.text_input("베뉴 / 클럽 / 페스티벌명", placeholder="예: Club Faust / Itaewon", key="gig_in_venue")
        with c3:
            g_slot = st.text_input("타임슬롯", placeholder="예: 01:00 - 02:30", key="gig_in_slot")
        with c4:
            g_fee = st.number_input("개런티 (원)", min_value=0, step=50000, value=300000, key="gig_in_fee")

        c5, c6, c7, c8 = st.columns([1.8, 1.8, 2.4, 2.0])
        with c5:
            g_status = st.selectbox("진행 상태", ["문의", "협의중", "확정", "완료", "취소"], index=2, key="gig_in_status")
        with c6:
            g_pay = st.selectbox("정산 상태", ["미정산", "선금완료", "정산완료"], key="gig_in_pay")
        with c7:
            g_contact = st.text_input("담당자 / 연락처", placeholder="프로모터 이름 · 연락처", key="gig_in_contact")
        with c8:
            g_note = st.text_input("메모 (장비/게스트/드레스코드)", placeholder="CDJ-3000, 게스트 3인", key="gig_in_note")

        if st.button("💾 공연 일정 저장", type="primary", use_container_width=True, key="btn_save_gig"):
            if not g_venue.strip():
                st.warning("베뉴/이벤트명을 입력해 주세요.")
            else:
                gigs.append(
                    {
                        "id": uuid.uuid4().hex[:8],
                        "date": g_date_in.isoformat(),
                        "venue": g_venue.strip(),
                        "slot": g_slot.strip(),
                        "fee": int(g_fee),
                        "status": g_status,
                        "payment": g_pay,
                        "contact": g_contact.strip(),
                        "note": g_note.strip(),
                    }
                )
                gigs.sort(key=lambda x: x.get("date", ""), reverse=True)
                save_state_list("dj_gigs", "dj_gigs", gigs)
                st.success("공연 일정이 저장되었습니다!")
                st.rerun()

    if gigs:
        fc1, fc2 = st.columns([3, 1.5])
        with fc1:
            st_filter = st.multiselect("상태 필터", ["문의", "협의중", "확정", "완료", "취소"], default=["문의", "협의중", "확정", "완료"], key="gig_status_filter")
        with fc2:
            csv_buf = io.StringIO()
            writer = csv.DictWriter(csv_buf, fieldnames=["date", "venue", "slot", "fee", "status", "payment", "contact", "note"])
            writer.writeheader()
            for g in gigs:
                writer.writerow({k: g.get(k, "") for k in writer.fieldnames})
            st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
            st.download_button("📥 CSV 내보내기", data=csv_buf.getvalue().encode("utf-8-sig"), file_name="dj_gigs_bookings.csv", mime="text/csv", use_container_width=True)

        status_color = {"확정": p["ACCENT"], "완료": p["CYAN"], "협의중": p["WARN"], "문의": p["PURPLE"], "취소": p["DANGER"]}
        for idx, g in enumerate(gigs):
            if st_filter and g.get("status") not in st_filter:
                continue
            sc = status_color.get(g.get("status"), p["TEXT_MUTED"])
            with st.container(border=True):
                gc1, gc2, gc3, gc4, gc5 = st.columns([3.4, 1.6, 1.8, 1.8, 1.0])
                with gc1:
                    st.markdown(
                        f"<div style='font-family:\"JetBrains Mono\",monospace; font-size:12px; color:{sc}; font-weight:800;'>"
                        f"{g.get('date','')} · {g.get('slot') or '시간 미정'} · [{g.get('status','')}]</div>"
                        f"<div style='font-size:16px; font-weight:800; color:{p['TEXT_MAIN']}; margin-top:2px;'>{g.get('venue','')}</div>"
                        f"<div style='font-size:12px; color:{p['TEXT_MUTED']};'>👤 {g.get('contact') or '-'} &nbsp;|&nbsp; 📝 {g.get('note') or '-'}</div>",
                        unsafe_allow_html=True,
                    )
                with gc2:
                    st.markdown(
                        f"<div class='meta-pill' style='margin-top:8px;'>₩{int(g.get('fee') or 0):,}</div>",
                        unsafe_allow_html=True,
                    )
                with gc3:
                    new_st = st.selectbox(
                        "상태",
                        ["문의", "협의중", "확정", "완료", "취소"],
                        index=["문의", "협의중", "확정", "완료", "취소"].index(g.get("status", "확정")),
                        key=f"gig_st_upd_{g['id']}",
                        label_visibility="collapsed",
                    )
                with gc4:
                    new_pay = st.selectbox(
                        "정산",
                        ["미정산", "선금완료", "정산완료"],
                        index=["미정산", "선금완료", "정산완료"].index(g.get("payment", "미정산")),
                        key=f"gig_pay_upd_{g['id']}",
                        label_visibility="collapsed",
                    )
                if new_st != g.get("status") or new_pay != g.get("payment"):
                    g["status"] = new_st
                    g["payment"] = new_pay
                    save_state_list("dj_gigs", "dj_gigs", gigs)
                    st.rerun()
                with gc5:
                    if st.button("🗑️", key=f"gig_del_{g['id']}", use_container_width=True, help="삭제"):
                        gigs = [item for item in gigs if item["id"] != g["id"]]
                        save_state_list("dj_gigs", "dj_gigs", gigs)
                        st.rerun()


def _render_booking_pitches_tab(p):
    prof = load_state_dict("dj_profile", "dj_profile", defaults=DEFAULT_DJ_PROFILE)
    history = load_state_list("pitch_history", "pitch_history")

    st.markdown("<div class='bp-sec-head'><span>AI PERSONALIZED</span> BOOKING PITCH GENERATOR</div>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns([2.2, 2.2, 1.6])
    with c1:
        dj_name = st.text_input("내 DJ 활동명", value=prof.get("dj_name", ""), placeholder="예: DJ NOVA", key="pitch_dj_name")
        target_venue = st.text_input("타겟 클럽 / 페스티벌 / 프로모터", placeholder="예: Club Cakeshop / World DJ Festival", key="pitch_venue")
    with c2:
        genres = st.text_input("주력 장르 / 사운드", value=prof.get("genres", ""), placeholder="예: UK Garage, Tech House", key="pitch_genres")
        event_vibe = st.text_input("타겟 베뉴 분위기 / 어필 포인트", placeholder="예: 새벽 피크타임, 언더그라운드 그루브, 관객 300명", key="pitch_vibe")
    with c3:
        channel = st.selectbox("발송 채널", ["공식 부킹 이메일", "Instagram DM (짧고 임팩트)", "후속 팔로업 메시지"], key="pitch_channel")
        lang = st.selectbox("작성 언어", ["한국어", "English", "한/영 동시 작성"], key="pitch_lang")

    extra_links = st.text_input(
        "첨부할 대표 믹스 / SNS 링크",
        value=" | ".join(x for x in [prof.get("soundcloud_url"), prof.get("instagram_url")] if x),
        placeholder="SoundCloud / YouTube / Instagram 링크",
        key="pitch_links",
    )
    highlights = st.text_area(
        "내 핵심 경력 / 차별점",
        value=prof.get("notable_gigs") or prof.get("bio") or "",
        placeholder="예: 이태원/홍대 주요 클럽 레지던트, SoundCloud 누적 5만 재생, 자체 릴스 평균 조회수 2만+",
        height=85,
        key="pitch_highlights",
    )

    if st.button("✨ 맞춤형 부킹 피치 생성", type="primary", use_container_width=True, key="btn_gen_pitch"):
        if not target_venue.strip():
            st.warning("타겟 베뉴/클럽/페스티벌 이름을 입력해 주세요.")
        else:
            prompt = f"""당신은 글로벌 클럽과 페스티벌 부킹을 성사시키는 최정상급 DJ 에이전트입니다.
아래 DJ 정보와 타겟 베뉴 정보를 바탕으로 실제 프로모터가 답장하고 싶어지는 세련되고 간결한 부킹 제안을 작성하세요.
- DJ명: {dj_name or 'DJ'}
- 주력 장르: {genres}
- 타겟 베뉴/이벤트: {target_venue}
- 베뉴 분위기/포인트: {event_vibe}
- 발송 채널: {channel}
- 작성 언어: {lang}
- 핵심 경력/강점: {highlights}
- 대표 링크: {extra_links}

반드시 아래 JSON 형식으로만 응답하세요:
{{
  "subject": "이메일 제목 (DM일 경우 첫 줄 후킹 문구)",
  "pitch_body": "실제 바로 복사해서 보낼 수 있는 완성된 본문",
  "follow_up": "3~5일 뒤 답장이 없을 때 보낼 자연스러운 팔로업 메시지",
  "tips": ["프로모터 응답률을 높이는 실전 팁 1", "팁 2", "팁 3"]
}}"""
            with st.spinner("AI 에이전트가 맞춤형 부킹 피치를 작성 중입니다..."):
                res, used, err = generate_ai_text(prompt, prefer_engine="Gemini", expect_json=True)
            if err:
                st.error(err)
            else:
                entry = {
                    "id": uuid.uuid4().hex[:8],
                    "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "venue": target_venue.strip(),
                    "channel": channel,
                    "lang": lang,
                    "model": used,
                    "result": res,
                }
                history.insert(0, entry)
                history = history[:20]
                save_state_list("pitch_history", "pitch_history", history)
                st.session_state.latest_pitch = entry
                st.success(f"생성 완료 ({used})")

    active_pitch = st.session_state.get("latest_pitch") or (history[0] if history else None)
    if active_pitch:
        r = active_pitch.get("result", {})
        with st.container(border=True):
            st.markdown(f"<div class='bp-sec-head'><span>GENERATED PITCH</span> · {active_pitch.get('venue','')} ({active_pitch.get('channel','')})</div>", unsafe_allow_html=True)
            st.markdown("**제목 / 오프닝 훅**")
            st.code(r.get("subject", ""), language="text")
            st.markdown("**본문 (복사해서 바로 발송)**")
            st.code(r.get("pitch_body", ""), language="text")
            st.markdown("**팔로업 메시지 (3~5일 뒤)**")
            st.code(r.get("follow_up", ""), language="text")
            if r.get("tips"):
                st.markdown("**💡 응답률 높이는 팁**")
                for tip in r["tips"]:
                    st.markdown(f"- {tip}")

    if len(history) > 1:
        with st.expander(f"📜 지난 부킹 피치 히스토리 ({len(history)}건)"):
            for h_item in history:
                st.markdown(f"**[{h_item.get('timestamp')}] {h_item.get('venue')}** ({h_item.get('channel')} · {h_item.get('lang')})")
                st.code(h_item.get("result", {}).get("pitch_body", ""), language="text")


def _render_epk_tab(p):
    prof = load_state_dict("dj_profile", "dj_profile", defaults=DEFAULT_DJ_PROFILE)

    st.markdown("<div class='bp-sec-head'><span>ELECTRONIC PRESS KIT</span> BUILDER</div>", unsafe_allow_html=True)
    col_edit, col_prev = st.columns([1.15, 1.0])

    with col_edit:
        e1, e2 = st.columns(2)
        with e1:
            dj_name = st.text_input("DJ 활동명", value=prof.get("dj_name", ""), placeholder="예: DJ KANE", key="epk_dj_name")
            city = st.text_input("활동 도시", value=prof.get("city", ""), key="epk_city")
        with e2:
            tagline = st.text_input("한 줄 슬로건 / 태그라인", value=prof.get("tagline", ""), key="epk_tagline")
            genres = st.text_input("주력 장르", value=prof.get("genres", ""), key="epk_genres")

        bio = st.text_area("아티스트 바이오 (Bio)", value=prof.get("bio", ""), height=110, placeholder="음악적 배경, 플레이 스타일, 대표 성과 등을 자유롭게 적어주세요.", key="epk_bio")
        if st.button("✨ AI로 프로페셔널 바이오 다듬기", key="btn_polish_bio", use_container_width=True):
            prompt = f"""DJ Electronic Press Kit(EPK)에 들어갈 세련되고 신뢰감 있는 아티스트 바이오를 한국어로 2문단(약 250~350자) 작성해 주세요. 과장되지 않으면서도 클럽/페스티벌 프로모터에게 강한 인상을 주는 Beatport/Resident Advisor 스타일로 써주세요.
- DJ명: {dj_name or 'DJ'}
- 도시: {city}
- 장르: {genres}
- 슬로건: {tagline}
- 초안/키워드: {bio or '에너지 넘치는 하우스/테크노 클럽 셋'}"""
            with st.spinner("AI가 바이오를 다듬는 중..."):
                polished, used, err = generate_ai_text(prompt, prefer_engine="Gemini", expect_json=False)
            if err:
                st.error(err)
            else:
                prof["bio"] = polished
                prof["dj_name"] = dj_name
                prof["city"] = city
                prof["tagline"] = tagline
                prof["genres"] = genres
                save_state_dict("dj_profile", "dj_profile", prof)
                st.success(f"바이오 업데이트 완료 ({used})")
                st.rerun()

        notable_gigs = st.text_area("주요 공연 / 레지던시 이력 (한 줄에 하나씩)", value=prof.get("notable_gigs", ""), height=90, placeholder="Club Faust Seoul (Resident)\nWorld DJ Festival 2026\nBoiler Room Afterparty", key="epk_gigs")

        l1, l2, l3 = st.columns(3)
        with l1:
            sc_url = st.text_input("SoundCloud", value=prof.get("soundcloud_url", ""), key="epk_sc")
        with l2:
            ig_url = st.text_input("Instagram", value=prof.get("instagram_url", ""), key="epk_ig")
        with l3:
            yt_url = st.text_input("YouTube", value=prof.get("youtube_url", ""), key="epk_yt")

        b1, b2 = st.columns(2)
        with b1:
            bk_email = st.text_input("부킹 이메일", value=prof.get("booking_email", ""), placeholder="booking@mydj.com", key="epk_email")
        with b2:
            bk_contact = st.text_input("매니지먼트 / 연락처", value=prof.get("booking_contact", ""), placeholder="@handle / 010-...", key="epk_contact")

        rider_presets = [
            "2x Pioneer CDJ-3000", "3x Pioneer CDJ-3000", "4x Pioneer CDJ-3000",
            "1x Pioneer DJM-A9", "1x Pioneer DJM-900NXS2", "1x Allen & Heath Xone:96",
            "Booth Monitors (Left/Right)", "Pro DJ Link Ethernet Hub", "1x Wired Shure SM58 Mic",
        ]
        saved_rider = [r for r in (prof.get("tech_rider") or []) if r in rider_presets]
        rider = st.multiselect("테크니컬 라이더 (요청 장비)", rider_presets, default=saved_rider, key="epk_rider")

        photo_up = st.file_uploader("프레스 프로필 사진 업로드 (JPG / PNG)", type=["jpg", "jpeg", "png", "webp"], key="epk_photo_up")
        photo_b64 = prof.get("photo_b64", "")
        photo_mime = prof.get("photo_mime", "image/jpeg")
        if photo_up is not None:
            photo_b64 = base64.b64encode(photo_up.getvalue()).decode("ascii")
            photo_mime = photo_up.type or "image/jpeg"

        if st.button("💾 EPK 프로필 저장", type="primary", use_container_width=True, key="btn_save_epk"):
            updated = {
                "dj_name": dj_name.strip(),
                "tagline": tagline.strip(),
                "city": city.strip(),
                "genres": genres.strip(),
                "bio": bio.strip(),
                "notable_gigs": notable_gigs.strip(),
                "soundcloud_url": sc_url.strip(),
                "instagram_url": ig_url.strip(),
                "youtube_url": yt_url.strip(),
                "booking_email": bk_email.strip(),
                "booking_contact": bk_contact.strip(),
                "tech_rider": rider,
                "photo_b64": photo_b64,
                "photo_mime": photo_mime,
            }
            save_state_dict("dj_profile", "dj_profile", updated)
            st.success("EPK 프로필이 저장되었습니다!")
            st.rerun()

    live_prof = {
        "dj_name": dj_name.strip() or prof.get("dj_name") or "YOUR DJ NAME",
        "tagline": tagline.strip(),
        "city": city.strip(),
        "genres": genres.strip(),
        "bio": bio.strip(),
        "notable_gigs": notable_gigs.strip(),
        "soundcloud_url": sc_url.strip(),
        "instagram_url": ig_url.strip(),
        "youtube_url": yt_url.strip(),
        "booking_email": bk_email.strip(),
        "booking_contact": bk_contact.strip(),
        "tech_rider": rider,
        "photo_b64": photo_b64,
        "photo_mime": photo_mime,
    }
    epk_html = _build_epk_html(live_prof)

    with col_prev:
        st.markdown(f"<div style='font-size:12px; font-weight:800; color:{p['ACCENT']}; letter-spacing:0.1em; margin-bottom:8px;'>LIVE EPK PREVIEW</div>", unsafe_allow_html=True)
        st.components.v1.html(epk_html, height=620, scrolling=True)
        safe_fn = (live_prof["dj_name"] or "DJ").replace(" ", "_")
        st.download_button(
            "📥 프로 EPK 파일 내보내기 (HTML / 브라우저에서 Ctrl+P → PDF 저장)",
            data=epk_html.encode("utf-8"),
            file_name=f"{safe_fn}_EPK.html",
            mime="text/html",
            type="primary",
            use_container_width=True,
            key="btn_dl_epk_html",
        )


def _render_calendar_tab(p):
    prof = load_state_dict("dj_profile", "dj_profile", defaults=DEFAULT_DJ_PROFILE)
    gigs = load_state_list("dj_gigs", "dj_gigs")
    cal_store = load_state_dict("content_calendar", "content_calendar", defaults={"goal": "", "items": []})

    today = datetime.date.today()
    upcoming_txt = ", ".join(
        f"{g['date']} {g['venue']}"
        for g in gigs
        if g.get("status") in ("확정", "협의중") and g.get("date", "") >= today.isoformat()
    )

    st.markdown("<div class='bp-sec-head'><span>WEEKLY</span> CONTENT CALENDAR</div>", unsafe_allow_html=True)
    c1, c2, c3 = st.columns([2.6, 2.6, 2.0])
    with c1:
        goal = st.selectbox(
            "이번 주 핵심 목표",
            ["DJ 셋 바이럴 & 팔로워 성장", "다가오는 공연 홍보 & 관객 유입", "클럽/페스티벌 부킹 문의 유도", "신곡/믹스셋 릴리즈 프로모션"],
            key="cal_goal_sel",
        )
    with c2:
        platforms = st.multiselect(
            "집중 채널",
            ["Instagram Reels", "Instagram Story", "TikTok", "YouTube Shorts", "Threads"],
            default=["Instagram Reels", "Instagram Story", "TikTok"],
            key="cal_platforms",
        )
    with c3:
        tone = st.selectbox("콘텐츠 톤", ["트렌디·클럽 에너지", "프로페셔널·디깅/테크닉", "친근·비하인드 스토리"], key="cal_tone")

    extra_ctx = st.text_input(
        "이번 주 반영할 공연 / 음원 / 이슈 (Gigs 일정 자동 연동)",
        value=upcoming_txt,
        placeholder="예: 토요일 이태원 클럽 공연, 새 테크하우스 믹스셋 업로드 예정",
        key="cal_extra_ctx",
    )

    if st.button("🗓️ 이번 주 7일 콘텐츠 캘린더 AI 생성", type="primary", use_container_width=True, key="btn_gen_calendar"):
        prompt = f"""당신은 글로벌 DJ 마케팅 디렉터입니다. 아래 조건에 맞춰 월요일~일요일(7일) 실전 콘텐츠 캘린더를 한국어로 기획하세요.
- DJ명: {prof.get('dj_name') or 'DJ'}
- 장르: {prof.get('genres') or 'House / Electronic'}
- 목표: {goal}
- 채널: {', '.join(platforms) if platforms else 'Instagram Reels, Story'}
- 톤: {tone}
- 이번 주 일정/소재: {extra_ctx or '주말 클럽 셋 및 디깅 트랙 공유'}

반드시 아래 JSON 형식으로만 응답하세요:
{{
  "weekly_theme": "이번 주 콘텐츠 핵심 전략 1문장",
  "days": [
    {{
      "day": "월요일",
      "platform": "Instagram Reels",
      "format": "30초 드롭 클립",
      "title": "콘텐츠 제목",
      "hook": "처음 3초 자막/오프닝 훅",
      "shoot_guide": "촬영 및 편집 가이드 1~2문장",
      "caption": "게시물 캡션 초안",
      "hashtags": "#DJ #HouseMusic ...",
      "best_time": "20:00",
      "done": false
    }}
  ]
}}"""
        with st.spinner("7일 맞춤형 DJ 콘텐츠 캘린더를 기획 중입니다..."):
            res, used, err = generate_ai_text(prompt, prefer_engine="Gemini", expect_json=True)
        if err:
            st.error(err)
        else:
            days = res.get("days", [])
            for d in days:
                d["done"] = False
            cal_store = {
                "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                "goal": goal,
                "weekly_theme": res.get("weekly_theme", ""),
                "model": used,
                "items": days,
            }
            save_state_dict("content_calendar", "content_calendar", cal_store)
            st.success(f"7일 캘린더 생성 완료 ({used})")
            st.rerun()

    items = cal_store.get("items", [])
    if items:
        done_cnt = sum(1 for x in items if x.get("done"))
        st.markdown(
            f"<div class='ai-box' style='padding:12px 16px;'>"
            f"<b style='color:{p['ACCENT']};'>🎯 {cal_store.get('weekly_theme','')}</b> &nbsp;·&nbsp; "
            f"<span style='color:{p['TEXT_MUTED']}; font-size:13px;'>완료 {done_cnt}/{len(items)} · 생성 {cal_store.get('generated_at','')}</span>"
            f"</div>",
            unsafe_allow_html=True,
        )
        changed = False
        md_lines = [f"# Weekly DJ Content Calendar ({cal_store.get('generated_at','')})", f"> {cal_store.get('weekly_theme','')}\n"]
        for idx, item in enumerate(items):
            md_lines.append(
                f"## {item.get('day','')} — {item.get('title','')} ({item.get('platform','')} / {item.get('best_time','')})\n"
                f"- **3초 훅**: {item.get('hook','')}\n"
                f"- **가이드**: {item.get('shoot_guide','')}\n"
                f"- **캡션**: {item.get('caption','')}\n"
                f"- **해시태그**: {item.get('hashtags','')}\n"
            )
            with st.container(border=True):
                cc1, cc2 = st.columns([0.7, 9.3])
                with cc1:
                    checked = st.checkbox("완료", value=bool(item.get("done")), key=f"cal_done_{idx}", label_visibility="collapsed")
                    if checked != bool(item.get("done")):
                        item["done"] = checked
                        changed = True
                with cc2:
                    strike = "text-decoration:line-through; opacity:0.55;" if item.get("done") else ""
                    st.markdown(
                        f"<div style='{strike}'>"
                        f"<span style='font-family:\"JetBrains Mono\",monospace; color:{p['ACCENT']}; font-weight:800; font-size:12px;'>"
                        f"{item.get('day','')} · {item.get('platform','')} · {item.get('format','')} · ⏰ {item.get('best_time','')}</span>"
                        f"<div style='font-size:16px; font-weight:800; color:{p['TEXT_MAIN']}; margin:3px 0 6px 0;'>{item.get('title','')}</div>"
                        f"<div style='font-size:13px; color:{p['TEXT_SUB']}; margin-bottom:4px;'>⚡ <b>3초 훅:</b> {item.get('hook','')}</div>"
                        f"<div style='font-size:13px; color:{p['TEXT_MUTED']}; margin-bottom:4px;'>🎥 <b>가이드:</b> {item.get('shoot_guide','')}</div>"
                        f"<div style='font-size:13px; color:{p['TEXT_SUB']};'>✍️ <b>캡션:</b> {item.get('caption','')}</div>"
                        f"<div style='font-size:12px; color:{p['CYAN']}; margin-top:4px;'>{item.get('hashtags','')}</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
        if changed:
            save_state_dict("content_calendar", "content_calendar", cal_store)
            st.rerun()

        st.download_button(
            "📥 주간 콘텐츠 캘린더 Markdown 내보내기",
            data="\n".join(md_lines).encode("utf-8"),
            file_name="dj_weekly_content_calendar.md",
            mime="text/markdown",
            use_container_width=True,
        )


def _render_instagram_tab(p):
    reports = load_state_list("ig_reports", "ig_reports")
    prof = load_state_dict("dj_profile", "dj_profile", defaults=DEFAULT_DJ_PROFILE)

    st.markdown("<div class='bp-sec-head'><span>INSTAGRAM</span> GROWTH & PROFILE ANALYSIS</div>", unsafe_allow_html=True)
    mode = st.radio(
        "분석 방식 선택",
        ["📈 수치 & 프로필 정밀 진단 (Groq / Gemini)", "📸 프로필·인사이트 스크린샷 AI 비전 진단 (Gemini Vision)"],
        horizontal=True,
        key="ig_analysis_mode",
    )

    if "수치" in mode:
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            ig_handle = st.text_input("인스타그램 아이디", value=prof.get("instagram_url", "").split("/")[-1] if prof.get("instagram_url") else "", placeholder="@dj_handle", key="ig_handle")
            followers = st.number_input("팔로워 수", min_value=1, value=1500, step=100, key="ig_followers")
        with c2:
            avg_views = st.number_input("릴스 평균 조회수", min_value=0, value=2400, step=100, key="ig_views")
            avg_likes = st.number_input("게시물 평균 좋아요", min_value=0, value=120, step=10, key="ig_likes")
        with c3:
            avg_saves = st.number_input("평균 저장(Save) 수", min_value=0, value=25, step=5, key="ig_saves")
            avg_comments = st.number_input("평균 댓글/공유 수", min_value=0, value=15, step=5, key="ig_comments")
        with c4:
            posts_week = st.selectbox("주간 업로드 빈도", ["주 1회 미만", "주 1~2회", "주 3~4회", "주 5회 이상"], index=1, key="ig_freq")
            ig_goal = st.selectbox("핵심 목표", ["클럽/페스티벌 부킹 문의 증가", "릴스 바이럴 & 팔로워 폭발", "팬덤/저장률 강화"], key="ig_goal")

        bio_txt = st.text_area("현재 인스타 프로필 바이오 문구", placeholder="예: Seoul based DJ | House & Techno | Booking: DM", height=75, key="ig_bio_txt")

        eng_rate = ((avg_likes + avg_comments + avg_saves) / max(1, followers)) * 100.0
        view_ratio = (avg_views / max(1, followers)) * 100.0
        save_rate = (avg_saves / max(1, avg_views)) * 100.0 if avg_views > 0 else 0.0

        m1, m2, m3 = st.columns(3)
        m1.markdown(
            f"<div class='bp-kpi'><div class='bp-kpi-label'>ENGAGEMENT RATE</div>"
            f"<div class='bp-kpi-val'>{eng_rate:.2f}%</div>"
            f"<div class='bp-kpi-sub'>{'우수 (5%+)' if eng_rate >= 5 else ('보통 (2~5%)' if eng_rate >= 2 else '개선 필요 (<2%)')}</div></div>",
            unsafe_allow_html=True,
        )
        m2.markdown(
            f"<div class='bp-kpi'><div class='bp-kpi-label'>REELS REACH RATIO</div>"
            f"<div class='bp-kpi-val'>{view_ratio:.0f}%</div>"
            f"<div class='bp-kpi-sub'>팔로워 대비 릴스 도달 배율</div></div>",
            unsafe_allow_html=True,
        )
        m3.markdown(
            f"<div class='bp-kpi'><div class='bp-kpi-label'>SAVE RATE</div>"
            f"<div class='bp-kpi-val'>{save_rate:.2f}%</div>"
            f"<div class='bp-kpi-sub'>알고리즘 핵심 지표 (2%+ 권장)</div></div>",
            unsafe_allow_html=True,
        )

        if st.button("🔍 AI 인스타그램 계정 정밀 진단 실행", type="primary", use_container_width=True, key="btn_run_ig_num"):
            prompt = f"""당신은 일렉트로닉 뮤직/DJ 전문 소셜미디어 전략가입니다. 아래 DJ의 인스타그램 지표를 분석해 한국어로 구체적인 진단 리포트를 작성하세요.
- 계정: {ig_handle or '미입력'}
- 장르: {prof.get('genres') or 'Electronic / DJ'}
- 현재 바이오: {bio_txt or '미입력'}
- 팔로워: {followers:,}명
- 릴스 평균 조회수: {avg_views:,} (팔로워 대비 {view_ratio:.0f}%)
- 평균 좋아요: {avg_likes:,}, 저장: {avg_saves:,}, 댓글/공유: {avg_comments:,}
- 참여율(ER): {eng_rate:.2f}%, 저장률: {save_rate:.2f}%
- 업로드 빈도: {posts_week}
- 목표: {ig_goal}

다음 구조로 명확하고 실전적인 마크다운 리포트를 작성하세요:
1. **계정 종합 점수 (100점 만점) & 핵심 진단**
2. **바이오 즉시 개선안 (복사해서 바로 쓸 수 있는 버전 2개)**
3. **릴스 조회수·저장률을 올리는 구체적 포맷 3가지**
4. **이번 주 바로 실행할 액션 플랜 체크리스트 5개**"""
            with st.spinner("AI가 인스타그램 지표와 바이오를 진단 중입니다..."):
                out, used, err = generate_ai_text(prompt, prefer_engine="Gemini", expect_json=False)
            if err:
                st.error(err)
            else:
                rep = {
                    "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "type": f"수치 진단 ({ig_handle or 'IG'})",
                    "model": used,
                    "content": out,
                }
                reports.insert(0, rep)
                reports = reports[:10]
                save_state_list("ig_reports", "ig_reports", reports)
                st.session_state.latest_ig_report = rep
                st.success(f"진단 완료 ({used})")
    else:
        st.caption("인스타그램 프로필 화면, 릴스 피드 그리드, 또는 인사이트 스크린샷(최대 4장)을 올리면 Gemini 비전 AI가 브랜딩·썸네일·바이오·지표를 한 번에 진단합니다.")
        shots = st.file_uploader(
            "인스타그램 스크린샷 업로드 (PNG / JPG)",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            key="ig_shot_uploader",
        )
        shot_note = st.text_input("추가 질문/고민 (선택)", placeholder="예: 릴스 조회수가 1,000회에서 멈추는 이유와 피드 통일성 피드백", key="ig_shot_note")

        if st.button("📸 스크린샷 AI 비전 진단 실행", type="primary", use_container_width=True, key="btn_run_ig_vision"):
            if not shots:
                st.warning("최소 1장 이상의 스크린샷을 업로드해 주세요.")
            else:
                img_pairs = [(f.getvalue(), f.type or "image/png") for f in shots[:4]]
                v_prompt = f"""당신은 글로벌 DJ 브랜딩 및 인스타그램 성장 전문가입니다.
첨부된 인스타그램 프로필/피드/인사이트 스크린샷을 세밀하게 분석해 한국어로 전문 진단 리포트를 작성해 주세요.
- DJ 장르: {prof.get('genres') or 'Electronic / Club DJ'}
- 사용자 추가 고민: {shot_note or '전반적인 브랜딩, 바이오 전환율, 릴스 썸네일 및 성장 전략'}

다음 섹션으로 구체적으로 작성하세요:
1. **비주얼 브랜딩 & 첫인상 점수 (100점 만점)**
2. **바이오/하이라이트/링크 개선 포인트 (바로 적용할 문구 예시 포함)**
3. **피드 그리드 & 릴스 커버(후킹) 진단**
4. **화면 속 인사이트 수치 기반 성장 전략 & 즉시 실행 액션 5가지**"""
                with st.spinner("Gemini Vision이 스크린샷을 정밀 분석 중입니다..."):
                    out, used, err = analyze_images_with_gemini(v_prompt, img_pairs)
                if err:
                    st.error(err)
                else:
                    rep = {
                        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                        "type": f"스크린샷 비전 진단 ({len(img_pairs)}장)",
                        "model": used,
                        "content": out,
                    }
                    reports.insert(0, rep)
                    reports = reports[:10]
                    save_state_list("ig_reports", "ig_reports", reports)
                    st.session_state.latest_ig_report = rep
                    st.success(f"비전 분석 완료 ({used})")

    active_rep = st.session_state.get("latest_ig_report") or (reports[0] if reports else None)
    if active_rep:
        with st.container(border=True):
            st.markdown(f"<div class='bp-sec-head'><span>AI REPORT</span> · {active_rep.get('type','')} ({active_rep.get('timestamp','')})</div>", unsafe_allow_html=True)
            st.markdown(active_rep.get("content", ""))


def render_career_view(p):
    st.markdown(
        """
        <div class="bp-hero">
            <div class="bp-hero-kicker">DJ CAREER & GROWTH SUITE</div>
            <h3 class="bp-hero-title">💼 Gigs · Booking Pitches · Pro EPK · Content & Instagram</h3>
            <p class="bp-hero-desc">공연 일정·정산 관리부터 AI 맞춤형 부킹 피치, 프로 EPK 문서 생성, 주간 콘텐츠 캘린더, 인스타그램 진단까지 DJ 커리어 툴을 한 곳에서 관리하세요.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    t_gigs, t_pitch, t_epk, t_cal, t_ig = st.tabs(
        [
            "📅 Gigs & Bookings",
            "✉️ Booking Pitches",
            "🪪 Pro EPK",
            "🗓️ Content Calendar",
            "📊 Instagram Analysis",
        ]
    )

    with t_gigs:
        _render_gigs_tab(p)
    with t_pitch:
        _render_booking_pitches_tab(p)
    with t_epk:
        _render_epk_tab(p)
    with t_cal:
        _render_calendar_tab(p)
    with t_ig:
        _render_instagram_tab(p)
