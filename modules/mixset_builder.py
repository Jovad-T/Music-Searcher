import math
import os
import re
import subprocess
import tempfile
import uuid

import librosa
import numpy as np
from scipy.signal import butter, sosfiltfilt

from modules.storage import SUBPROCESS_FLAGS

SR = 44100


def _decode_audio_stereo(file_path, atempo_ratio=1.0, start_sec=None, duration_sec=None):
    """Decode audio via ffmpeg to float32 stereo (N, 2) at 44100Hz with optional high-quality atempo."""
    cmd = ["ffmpeg", "-y", "-v", "error"]
    if start_sec is not None and start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    cmd.extend(["-i", file_path])
    if duration_sec is not None and duration_sec > 0:
        cmd.extend(["-t", f"{duration_sec:.3f}"])

    filters = ["aresample=44100:async=1:first_pts=0"]
    if atempo_ratio and abs(atempo_ratio - 1.0) > 0.002:
        r = max(0.5, min(2.0, float(atempo_ratio)))
        filters.append(f"atempo={r:.5f}")

    cmd.extend([
        "-af", ",".join(filters),
        "-ac", "2", "-ar", str(SR),
        "-f", "f32le", "pipe:1",
    ])
    proc = subprocess.run(cmd, capture_output=True, creationflags=SUBPROCESS_FLAGS, timeout=90)
    if proc.returncode != 0 or not proc.stdout:
        return None
    raw = np.frombuffer(proc.stdout, dtype=np.float32)
    n_frames = len(raw) // 2
    if n_frames < SR * 5:
        return None
    return raw[: n_frames * 2].reshape((n_frames, 2)).copy()


def _trim_silence_stereo(y, threshold_db=-38.0):
    """Trim leading and trailing silence cleanly from stereo audio."""
    mono = np.mean(np.abs(y), axis=1)
    peak = float(np.max(mono)) if len(mono) else 0.0
    if peak < 1e-6:
        return y
    thresh = peak * (10.0 ** (threshold_db / 20.0))
    idx = np.where(mono > thresh)[0]
    if len(idx) < SR * 4:
        return y
    s = max(0, int(idx[0]) - int(0.05 * SR))
    e = min(len(y), int(idx[-1]) + int(0.15 * SR))
    return y[s:e]


def _normalize_rms(y, target_rms=0.175):
    """Match perceived club loudness across tracks with gentle soft-clip protection."""
    rms = float(np.sqrt(np.mean(y ** 2))) + 1e-8
    gain = min(3.5, max(0.25, target_rms / rms))
    out = y * gain
    peak = float(np.max(np.abs(out)))
    if peak > 0.96:
        out = out * (0.96 / peak)
    return out.astype(np.float32)


def _quick_bpm_and_first_beat(y):
    """Estimate BPM and locate strong beat grid points on stereo float32 audio."""
    try:
        mono = np.mean(y, axis=1)
        # Analyze middle 60s for rock-solid beat tempo
        mid_start = min(len(mono) // 4, max(0, len(mono) - SR * 60))
        seg = mono[mid_start : mid_start + SR * 60]
        seg_ds = librosa.resample(seg, orig_sr=SR, target_sr=22050)
        tempo, beats = librosa.beat.beat_track(y=seg_ds, sr=22050, trim=False)
        bpm = float(np.atleast_1d(tempo)[0])
        if bpm < 70:
            bpm *= 2.0
        elif bpm > 175:
            bpm /= 2.0
        if not (65.0 <= bpm <= 185.0):
            bpm = 124.0
        return round(bpm, 2)
    except Exception:
        return 124.0


def _find_nearest_beat_offset(y_segment, bpm):
    """Find the strongest rhythmic onset (kick/beat) near the start of a transition slice."""
    try:
        mono = np.mean(y_segment[: min(len(y_segment), SR * 6)], axis=1)
        seg_ds = librosa.resample(mono, orig_sr=SR, target_sr=22050)
        oenv = librosa.onset.onset_strength(y=seg_ds, sr=22050)
        _, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=22050, start_bpm=bpm, units="samples")
        if len(beats) > 0:
            return int(beats[0] * (SR / 22050.0))
    except Exception:
        pass
    return 0


def _split_low_high(stereo_seg, cutoff_hz=210.0):
    """Zero-phase Butterworth 200Hz split for clean DJ Bass Swap (zero phase cancellation)."""
    nyq = 0.5 * SR
    sos_lo = butter(4, cutoff_hz / nyq, btype="low", output="sos")
    sos_hi = butter(4, cutoff_hz / nyq, btype="high", output="sos")
    lo = np.column_stack([sosfiltfilt(sos_lo, stereo_seg[:, 0]), sosfiltfilt(sos_lo, stereo_seg[:, 1])])
    hi = np.column_stack([sosfiltfilt(sos_hi, stereo_seg[:, 0]), sosfiltfilt(sos_hi, stereo_seg[:, 1])])
    return lo.astype(np.float32), hi.astype(np.float32)


def _split_3band(stereo_seg, lo_hz=220.0, hi_hz=1850.0):
    """Zero-phase 3-band EQ split (Low / Mid / High) for Pioneer DJM-style Filter Sweep & Echo Out."""
    nyq = 0.5 * SR
    sos_lo = butter(4, lo_hz / nyq, btype="low", output="sos")
    sos_mid = butter(4, [lo_hz / nyq, hi_hz / nyq], btype="band", output="sos")
    sos_hi = butter(4, hi_hz / nyq, btype="high", output="sos")
    lo = np.column_stack([sosfiltfilt(sos_lo, stereo_seg[:, 0]), sosfiltfilt(sos_lo, stereo_seg[:, 1])])
    mid = np.column_stack([sosfiltfilt(sos_mid, stereo_seg[:, 0]), sosfiltfilt(sos_mid, stereo_seg[:, 1])])
    hi = np.column_stack([sosfiltfilt(sos_hi, stereo_seg[:, 0]), sosfiltfilt(sos_hi, stereo_seg[:, 1])])
    return lo.astype(np.float32), mid.astype(np.float32), hi.astype(np.float32)


def _soft_limit(y):
    return np.where(
        np.abs(y) > 0.92,
        np.sign(y) * (0.92 + 0.06 * np.tanh((np.abs(y) - 0.92) / 0.06)),
        y,
    ).astype(np.float32)


def _dj_bass_swap_blend(seg_a, seg_b):
    """Pro DJ 3-stage crossfade: fade in B mids/highs -> crisp midpoint Bass Swap -> fade out A mids/highs."""
    n = min(len(seg_a), len(seg_b))
    a = seg_a[:n]
    b = seg_b[:n]
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]

    try:
        a_lo, a_hi = _split_low_high(a, cutoff_hz=210.0)
        b_lo, b_hi = _split_low_high(b, cutoff_hz=210.0)

        hi_a_gain = np.cos(0.5 * math.pi * np.clip((t - 0.15) / 0.85, 0.0, 1.0))
        hi_b_gain = np.sin(0.5 * math.pi * np.clip(t / 0.70, 0.0, 1.0))

        swap_curve = np.clip((t - 0.45) / 0.10, 0.0, 1.0)
        lo_a_gain = np.cos(0.5 * math.pi * swap_curve)
        lo_b_gain = np.sin(0.5 * math.pi * swap_curve)

        blended = (a_lo * lo_a_gain) + (b_lo * lo_b_gain) + (a_hi * hi_a_gain) + (b_hi * hi_b_gain)
    except Exception:
        blended = a * np.cos(0.5 * math.pi * t) + b * np.sin(0.5 * math.pi * t)

    return _soft_limit(blended)


def _dj_filter_sweep_blend(seg_a, seg_b):
    """Pioneer DJM Sound Color FX High-Pass Sweep on outgoing A + smooth Bass Swap into incoming B."""
    n = min(len(seg_a), len(seg_b))
    a = seg_a[:n]
    b = seg_b[:n]
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]

    try:
        a_lo, a_mid, a_hi = _split_3band(a, lo_hz=220.0, hi_hz=1850.0)
        b_lo, b_mid, b_hi = _split_3band(b, lo_hz=220.0, hi_hz=1850.0)

        # Progressive HPF sweep on outgoing track A: Low exits first -> Mid exits -> airy High tail exits last
        a_lo_g = np.cos(0.5 * math.pi * np.clip(t / 0.46, 0.0, 1.0))
        a_mid_g = np.cos(0.5 * math.pi * np.clip((t - 0.25) / 0.55, 0.0, 1.0))
        # Subtle high-band resonance sheen as HPF sweeps up, then smooth exit
        a_hi_g = (1.0 + 0.18 * np.sin(math.pi * np.clip((t - 0.20) / 0.65, 0.0, 1.0))) * np.cos(
            0.5 * math.pi * np.clip((t - 0.48) / 0.52, 0.0, 1.0)
        )

        # Incoming track B: mids/highs glide in early, bass punches in cleanly right as A's low clears
        b_lo_g = np.sin(0.5 * math.pi * np.clip((t - 0.42) / 0.14, 0.0, 1.0))
        b_mid_g = np.sin(0.5 * math.pi * np.clip(t / 0.62, 0.0, 1.0))
        b_hi_g = np.sin(0.5 * math.pi * np.clip(t / 0.55, 0.0, 1.0))

        blended = (
            a_lo * a_lo_g + a_mid * a_mid_g + a_hi * a_hi_g
            + b_lo * b_lo_g + b_mid * b_mid_g + b_hi * b_hi_g
        )
    except Exception:
        return _dj_bass_swap_blend(seg_a, seg_b)

    return _soft_limit(blended)


def _dj_echo_out_blend(seg_a, seg_b, bpm=126.0):
    """BPM-synced 1/2-beat Beat FX Echo Out on outgoing A over crisp incoming B entrance."""
    n = min(len(seg_a), len(seg_b))
    a = seg_a[:n]
    b = seg_b[:n]
    t = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]

    try:
        # High-pass the echo wet send (> 280Hz) so bass never muddies the rhythmic echo tails
        a_lo, a_hi = _split_low_high(a, cutoff_hz=280.0)
        b_lo, b_hi = _split_low_high(b, cutoff_hz=210.0)

        # Dry A cuts cleanly around 38%->48% while sending a clean rhythmic burst into the 1/2-beat delay line
        dry_gate = np.cos(0.5 * math.pi * np.clip((t - 0.34) / 0.14, 0.0, 1.0))
        dry_a = a_lo * np.cos(0.5 * math.pi * np.clip((t - 0.28) / 0.14, 0.0, 1.0)) + a_hi * dry_gate

        # Echo send pulse right before the cut (20%..44%) fed through 4 BPM-locked 1/2-beat taps
        send_env = np.sin(math.pi * np.clip((t - 0.18) / 0.28, 0.0, 1.0))
        wet_src = a_hi * send_env
        beat_sec = 60.0 / max(75.0, min(180.0, float(bpm or 126.0)))
        delay_s = max(int(0.15 * SR), int(0.5 * beat_sec * SR))  # 1/2-beat club echo

        echo_buf = np.zeros_like(a_hi)
        fb = 0.56
        for tap in range(1, 6):
            shift = delay_s * tap
            if shift >= n:
                break
            echo_buf[shift:] += wet_src[: n - shift] * (fb ** tap)

        # Fade echo tail cleanly by end of transition
        echo_buf *= np.cos(0.5 * math.pi * np.clip((t - 0.72) / 0.28, 0.0, 1.0))

        # Track B enters decisively right as Track A echoes out
        b_hi_g = np.sin(0.5 * math.pi * np.clip((t - 0.22) / 0.30, 0.0, 1.0))
        b_lo_g = np.sin(0.5 * math.pi * np.clip((t - 0.38) / 0.12, 0.0, 1.0))
        blended = dry_a + echo_buf + (b_lo * b_lo_g) + (b_hi * b_hi_g)
    except Exception:
        return _dj_bass_swap_blend(seg_a, seg_b)

    return _soft_limit(blended)


def _apply_dj_transition(seg_a, seg_b, mode, bpm):
    if mode == "filter_sweep":
        return _dj_filter_sweep_blend(seg_a, seg_b), "Filter Sweep"
    if mode == "echo_out":
        return _dj_echo_out_blend(seg_a, seg_b, bpm=bpm), "Echo Out"
    return _dj_bass_swap_blend(seg_a, seg_b), "EQ Bass Swap"


def _fmt_timestamp(sec):
    sec = max(0, int(round(sec)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def build_dj_mixset_mp3(
    track_items,
    output_mp3_path,
    style="club_full",
    overlap_beats=16,
    master_bpm=None,
    transition_mode="auto_pro",
    progress_cb=None,
):
    """
    Build a seamless, beatmatched DJ Mixset MP3 (320kbps CBR) + timestamp tracklist.

    transition_mode:
      - "auto_pro": Smart DJ mix (Echo Out on big BPM jump or every 4th track; alternates EQ Bass Swap & Filter Sweep)
      - "eq_swap": Classic 200Hz 3-band EQ Bass Swap
      - "filter_sweep": Pioneer DJM-style High-Pass Filter Sweep + Bass Swap
      - "echo_out": BPM-synced 1/2-beat Echo Out delay transition
    """
    valid_items = [it for it in track_items if it.get("path") and os.path.exists(it["path"])]
    if not valid_items:
        raise ValueError("믹스셋을 생성할 유효한 음원 파일이 없습니다.")

    os.makedirs(os.path.dirname(os.path.abspath(output_mp3_path)), exist_ok=True)
    total = len(valid_items)

    # Stream PCM chunks directly into a temp raw file (keeps RAM usage low even for 1-hour 25-track sets!)
    raw_pcm_path = output_mp3_path + f".{uuid.uuid4().hex[:6]}.f32"
    timestamps = []
    written_samples = 0
    prev_tail = None
    prev_bpm = None

    try:
        with open(raw_pcm_path, "wb") as pcm_out:
            for idx, item in enumerate(valid_items):
                t_name = item.get("name") or os.path.basename(item["path"])
                if progress_cb:
                    progress_cb(
                        0.05 + 0.80 * (idx / total),
                        f"🎚️ [{idx + 1}/{total}] 비트매칭 & EQ 베이스 스왑 믹싱 중: {t_name}",
                    )

                # Step 1: Quick decode or BPM lookup
                orig_bpm = float(item.get("bpm") or 0)
                if orig_bpm < 60 or orig_bpm > 200:
                    y_probe = _decode_audio_stereo(item["path"], start_sec=15.0, duration_sec=65.0)
                    if y_probe is None:
                        y_probe = _decode_audio_stereo(item["path"])
                    if y_probe is None:
                        continue
                    orig_bpm = _quick_bpm_and_first_beat(y_probe)

                # Step 2: Determine target tempo ratio (keep natural pitch within ±8% club range)
                target_bpm = orig_bpm
                if master_bpm and 70 <= float(master_bpm) <= 185:
                    ratio = float(master_bpm) / orig_bpm
                    if 0.88 <= ratio <= 1.14:
                        target_bpm = float(master_bpm)
                elif prev_bpm:
                    ratio = prev_bpm / orig_bpm
                    if 0.92 <= ratio <= 1.08:
                        # Smoothly bridge 60% toward previous BPM so energy evolves naturally
                        target_bpm = orig_bpm * (1.0 + (ratio - 1.0) * 0.65)

                atempo = target_bpm / orig_bpm

                # Step 3: Decode track (full or highlight slice)
                if style == "highlight":
                    # Grab the energetic core (~105s starting ~18s in if track is long)
                    y_full = _decode_audio_stereo(item["path"], atempo_ratio=atempo)
                    if y_full is None:
                        continue
                    y_full = _trim_silence_stereo(y_full)
                    if len(y_full) > SR * 125:
                        start_s = min(int(SR * 22), len(y_full) - SR * 105)
                        y = y_full[start_s : start_s + SR * 105]
                    else:
                        y = y_full
                else:
                    y = _decode_audio_stereo(item["path"], atempo_ratio=atempo)
                    if y is None:
                        continue
                    y = _trim_silence_stereo(y)

                y = _normalize_rms(y)

                # Compute overlap duration in samples based on beats (e.g. 16 beats @ 126 BPM ≈ 7.62s)
                beat_sec = 60.0 / max(75.0, min(180.0, target_bpm))
                ov_sec = max(3.0, min(18.0, overlap_beats * beat_sec))
                ov_samples = int(ov_sec * SR)

                # Keep overlap at most 28% of track length so short tracks stay intact
                max_ov = int(len(y) * 0.28)
                if prev_tail is not None:
                    actual_ov = min(len(prev_tail), max_ov, ov_samples)
                    if actual_ov >= SR * 2:
                        # Beat-phase align incoming track B slightly (up to 1 beat) for tighter kick lock
                        b_shift = _find_nearest_beat_offset(y, target_bpm)
                        max_shift = int(beat_sec * SR)
                        if 0 < b_shift <= max_shift and (len(y) - b_shift) > actual_ov + SR * 4:
                            y = y[b_shift:]

                        # Write any non-overlapping portion of previous tail first
                        if len(prev_tail) > actual_ov:
                            pre = prev_tail[: len(prev_tail) - actual_ov]
                            pcm_out.write(pre.tobytes())
                            written_samples += len(pre)
                            a_ov = prev_tail[len(prev_tail) - actual_ov :]
                        else:
                            a_ov = prev_tail

                        # Choose transition FX (smart auto_pro or user-selected mode)
                        if transition_mode == "auto_pro":
                            bpm_gap = abs(orig_bpm - (prev_bpm or orig_bpm)) / max(1.0, prev_bpm or orig_bpm)
                            if bpm_gap > 0.065 or (idx % 4 == 0):
                                chosen_fx = "echo_out"
                            elif idx % 2 == 1:
                                chosen_fx = "eq_swap"
                            else:
                                chosen_fx = "filter_sweep"
                        else:
                            chosen_fx = transition_mode

                        blended, fx_label = _apply_dj_transition(a_ov, y[:actual_ov], chosen_fx, target_bpm)

                        # Record exact entry timestamp + transition FX used
                        timestamps.append({
                            "index": len(timestamps) + 1,
                            "time": _fmt_timestamp(written_samples / SR),
                            "name": t_name,
                            "bpm": round(target_bpm, 1),
                            "fx": fx_label,
                        })

                        pcm_out.write(blended.tobytes())
                        written_samples += len(blended)
                        y_body = y[actual_ov:]
                    else:
                        pcm_out.write(prev_tail.tobytes())
                        written_samples += len(prev_tail)
                        timestamps.append({
                            "index": len(timestamps) + 1,
                            "time": _fmt_timestamp(written_samples / SR),
                            "name": t_name,
                            "bpm": round(target_bpm, 1),
                        })
                        y_body = y
                else:
                    # First track: gentle 0.15s fade-in
                    fi = min(int(0.15 * SR), len(y))
                    y[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
                    timestamps.append({
                        "index": 1,
                        "time": "00:00",
                        "name": t_name,
                        "bpm": round(target_bpm, 1),
                    })
                    y_body = y

                # Hold the tail of the current track for blending into the next track (except on last track)
                if idx < total - 1 and len(y_body) > ov_samples + SR * 4:
                    head = y_body[:-ov_samples]
                    pcm_out.write(head.tobytes())
                    written_samples += len(head)
                    prev_tail = y_body[-ov_samples:].copy()
                else:
                    if idx == total - 1:
                        # Last track: smooth 2.5s club fade-out
                        fo = min(int(2.5 * SR), len(y_body))
                        y_body[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
                    pcm_out.write(y_body.tobytes())
                    written_samples += len(y_body)
                    prev_tail = None

                prev_bpm = target_bpm

            if prev_tail is not None:
                fo = min(int(2.5 * SR), len(prev_tail))
                prev_tail[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]
                pcm_out.write(prev_tail.tobytes())
                written_samples += len(prev_tail)

        if written_samples < SR * 5:
            raise RuntimeError("믹스셋 오디오 데이터가 비어 있습니다.")

        if progress_cb:
            progress_cb(0.90, "🎛️ 최종 320kbps CBR 마스터 믹스셋 MP3 인코딩 중...")

        title_tag = os.path.splitext(os.path.basename(output_mp3_path))[0]
        enc_cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", raw_pcm_path,
            "-codec:a", "libmp3lame", "-b:a", "320k",
            "-write_xing", "0", "-id3v2_version", "3",
            "-metadata", f"title={title_tag}",
            "-metadata", "artist=Music Searcher AI DJ Mixset",
            output_mp3_path,
        ]
        proc = subprocess.run(enc_cmd, capture_output=True, creationflags=SUBPROCESS_FLAGS, timeout=300)
        if proc.returncode != 0 or not os.path.exists(output_mp3_path):
            raise RuntimeError("MP3 인코딩에 실패했습니다: " + (proc.stderr.decode("utf-8", errors="ignore")[:300]))

        # Write YouTube/SoundCloud/Mixcloud-ready timestamp tracklist
        tracklist_path = os.path.splitext(output_mp3_path)[0] + "_Tracklist.txt"
        tl_lines = [f"🎧 {title_tag} (Total: {_fmt_timestamp(written_samples / SR)})", "=" * 56]
        for ts in timestamps:
            fx_tag = f"  ({ts['fx']})" if ts.get("fx") else ""
            tl_lines.append(f"{ts['time']}  {ts['name']}  [{ts['bpm']} BPM]{fx_tag}")
        with open(tracklist_path, "w", encoding="utf-8") as tf:
            tf.write("\n".join(tl_lines) + "\n")

        if progress_cb:
            progress_cb(1.0, f"✅ DJ 믹스셋 생성 완료! (총 길이 {_fmt_timestamp(written_samples / SR)})")

        return {
            "mp3_path": output_mp3_path,
            "tracklist_path": tracklist_path,
            "duration_sec": written_samples / SR,
            "duration_str": _fmt_timestamp(written_samples / SR),
            "timestamps": timestamps,
        }
    finally:
        if os.path.exists(raw_pcm_path):
            try:
                os.remove(raw_pcm_path)
            except Exception:
                pass
