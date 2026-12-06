import json
import os
import re
import subprocess
import tempfile
import urllib.parse
import xml.etree.ElementTree as ET
import numpy as np
import librosa
import requests
from PIL import Image, ImageDraw, ImageFont

from modules.storage import SUBPROCESS_FLAGS

AUDIO_EXTS = {".mp3", ".flac", ".wav", ".m4a", ".aiff", ".aif", ".ogg"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}

CAMELOT_MAP = {
    "C": ("8B", "5A"), "C#": ("3B", "12A"), "D": ("10B", "7A"), "D#": ("5B", "2A"),
    "E": ("12B", "9A"), "F": ("7B", "4A"), "F#": ("2B", "11A"), "G": ("9B", "6A"),
    "G#": ("4B", "1A"), "A": ("11B", "8A"), "A#": ("6B", "3A"), "B": ("1B", "10A"),
}
# Index 0..11 = 1A..12A (minor), 12..23 = 1B..12B (major) — matches MusicalKeyCNN/KeyNet exactly
CAMELOT_INDEX_TO_INFO = [
    ("1A", "Abm"), ("2A", "Ebm"), ("3A", "Bbm"), ("4A", "Fm"),
    ("5A", "Cm"),  ("6A", "Gm"),  ("7A", "Dm"),  ("8A", "Am"),
    ("9A", "Em"),  ("10A", "Bm"), ("11A", "F#m"), ("12A", "C#m"),
    ("1B", "B"),   ("2B", "F#"),  ("3B", "Db"),  ("4B", "Ab"),
    ("5B", "Eb"),  ("6B", "Bb"),  ("7B", "F"),   ("8B", "C"),
    ("9B", "G"),   ("10B", "D"),  ("11B", "A"),  ("12B", "E"),
]
CAMELOT_TO_IDX = {cam: i for i, (cam, _) in enumerate(CAMELOT_INDEX_TO_INFO)}
KEY_NAME_TO_CAMELOT = {}
for _cam, _rb in CAMELOT_INDEX_TO_INFO:
    KEY_NAME_TO_CAMELOT[_cam.upper()] = (_rb, _cam)
    KEY_NAME_TO_CAMELOT[_rb.upper()] = (_rb, _cam)
# Common enharmonic & Rekordbox/Beatport synonyms
_SYNONYMS = {
    "G#M": ("Abm", "1A"), "D#M": ("Ebm", "2A"), "A#M": ("Bbm", "3A"),
    "GBM": ("F#m", "11A"), "DBM": ("C#m", "12A"), "C#": ("Db", "3B"),
    "G#": ("Ab", "4B"), "D#": ("Eb", "5B"), "A#": ("Bb", "6B"), "GB": ("F#", "2B"),
    "AB MINOR": ("Abm", "1A"), "EB MINOR": ("Ebm", "2A"), "BB MINOR": ("Bbm", "3A"),
    "F MINOR": ("Fm", "4A"), "C MINOR": ("Cm", "5A"), "G MINOR": ("Gm", "6A"),
    "D MINOR": ("Dm", "7A"), "A MINOR": ("Am", "8A"), "E MINOR": ("Em", "9A"),
    "B MINOR": ("Bm", "10A"), "F# MINOR": ("F#m", "11A"), "C# MINOR": ("C#m", "12A"),
    "B MAJOR": ("B", "1B"), "F# MAJOR": ("F#", "2B"), "DB MAJOR": ("Db", "3B"),
    "AB MAJOR": ("Ab", "4B"), "EB MAJOR": ("Eb", "5B"), "BB MAJOR": ("Bb", "6B"),
    "F MAJOR": ("F", "7B"), "C MAJOR": ("C", "8B"), "G MAJOR": ("G", "9B"),
    "D MAJOR": ("D", "10B"), "A MAJOR": ("A", "11B"), "E MAJOR": ("E", "12B"),
}
KEY_NAME_TO_CAMELOT.update(_SYNONYMS)

# Ensemble key profiles: Sha'ath (EDM/KeyFinder), Temperley (Pop/Club), Krumhansl (Classical)
SHAATH_MAJ = np.array([6.6, 2.0, 3.5, 2.3, 4.6, 4.0, 2.5, 5.2, 2.4, 3.7, 2.3, 3.4])
SHAATH_MIN = np.array([6.5, 2.7, 3.5, 5.4, 2.6, 3.5, 2.5, 5.2, 4.0, 2.7, 4.3, 3.2])
TEMP_MAJ = np.array([5.0, 2.0, 3.5, 2.0, 4.5, 4.0, 2.0, 4.5, 2.0, 3.5, 1.5, 4.0])
TEMP_MIN = np.array([5.0, 2.0, 3.5, 4.5, 2.0, 4.0, 2.0, 4.5, 3.5, 2.0, 1.5, 4.0])
MAJ_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MIN_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
PITCHES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

_KEYNET_SESSION = None
_KEYNET_TRIED = False


def _get_keynet_session():
    """Lazy-load KeyNet ONNX session (GiantSteps EDM CNN, ~1.85MB)."""
    global _KEYNET_SESSION, _KEYNET_TRIED
    if _KEYNET_TRIED:
        return _KEYNET_SESSION
    _KEYNET_TRIED = True
    try:
        import onnxruntime as ort

        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        candidates = [
            os.path.join(base_dir, "models", "keynet.onnx"),
            os.path.join(os.getcwd(), "models", "keynet.onnx"),
        ]
        model_path = next((p for p in candidates if os.path.isfile(p)), None)
        if model_path:
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 2
            opts.inter_op_num_threads = 1
            _KEYNET_SESSION = ort.InferenceSession(
                model_path, sess_options=opts, providers=["CPUExecutionProvider"]
            )
    except Exception:
        _KEYNET_SESSION = None
    return _KEYNET_SESSION


def is_keynet_available():
    return _get_keynet_session() is not None


def fmt_mmss(seconds):
    sec = max(0, int(round(seconds or 0)))
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def normalize_key_string(raw_key):
    """Convert any key string (e.g., '8A', 'Am', 'F# minor', '08A', 'G#m') to (rb_key, camelot)."""
    if not raw_key:
        return None, None
    s = str(raw_key).strip().upper()
    s = re.sub(r"^0(\d[AB])$", r"\1", s)
    s = s.replace("MIN", "M").replace("MAJ", "").strip()
    if s in KEY_NAME_TO_CAMELOT:
        return KEY_NAME_TO_CAMELOT[s]
    s_raw = str(raw_key).strip().upper()
    if s_raw in KEY_NAME_TO_CAMELOT:
        return KEY_NAME_TO_CAMELOT[s_raw]
    return None, None


def get_compatible_keys(camelot):
    match = re.match(r"(\d+)([AB])", str(camelot or "").upper())
    if not match:
        return []
    num = int(match.group(1))
    letter = match.group(2)
    return [
        f"{num}{letter}",
        f"{num - 1 if num > 1 else 12}{letter}",
        f"{num + 1 if num < 12 else 1}{letter}",
        f"{num}{'B' if letter == 'A' else 'A'}",
    ]


def _build_dynamic_cues(bpm, duration_sec):
    dur = float(duration_sec or 210.0)
    bar_sec = (60.0 / max(60.0, float(bpm or 120.0))) * 4.0

    def _mk(target_sec):
        t = max(0.0, min(dur, target_sec))
        bar = max(1, int(round(t / bar_sec)) + 1)
        return {"bb": f"{bar}마디 1박", "t": fmt_mmss(t)}

    return {
        "intro": _mk(0.0),
        "build": _mk(dur * 0.22),
        "drop": _mk(dur * 0.36),
        "outro": _mk(dur * 0.80),
    }


def _fast_decode_mono_pcm(file_path, sr=11025, offset_sec=0.0, duration_sec=35.0):
    """Decode only the needed window via ffmpeg into float32 mono PCM."""
    cmd = ["ffmpeg", "-v", "error"]
    if offset_sec > 0:
        cmd.extend(["-ss", f"{offset_sec:.2f}"])
    cmd.extend(["-i", file_path])
    if duration_sec and duration_sec > 0:
        cmd.extend(["-t", f"{duration_sec:.2f}"])
    cmd.extend(["-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"])
    proc = subprocess.run(cmd, capture_output=True, creationflags=SUBPROCESS_FLAGS, timeout=35)
    if proc.returncode == 0 and proc.stdout:
        return np.frombuffer(proc.stdout, dtype=np.float32)
    return None


def probe_audio_tags(file_path):
    """Read duration and any existing TBPM/TKEY/initialkey tags via ffprobe."""
    try:
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:format_tags",
            "-of", "json", file_path,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, creationflags=SUBPROCESS_FLAGS, timeout=15)
        data = json.loads(res.stdout or "{}")
        fmt = data.get("format", {})
        dur = float(fmt.get("duration") or 0.0)
        tags = {k.lower(): str(v).strip() for k, v in (fmt.get("tags") or {}).items()}

        tag_bpm = None
        for bk in ("tbpm", "bpm", "tmpo"):
            if bk in tags and tags[bk]:
                try:
                    val = float(re.findall(r"\d+(?:\.\d+)?", tags[bk])[0])
                    if 50.0 <= val <= 220.0:
                        tag_bpm = round(val, 1)
                        break
                except Exception:
                    pass

        tag_key, tag_cam = None, None
        for kk in ("tkey", "initialkey", "initial_key", "key"):
            if kk in tags and tags[kk]:
                rb, cam = normalize_key_string(tags[kk])
                if cam:
                    tag_key, tag_cam = rb, cam
                    break

        return dur, tag_bpm, tag_key, tag_cam
    except Exception:
        return 0.0, None, None, None


def lookup_deezer_bpm(track_query):
    """Query public Deezer API (no key required) for studio BPM reference to eliminate octave errors."""
    if not track_query or len(track_query.strip()) < 3:
        return None
    clean_q = re.sub(r"\[.*?\]|\(.*?\)|official\s*(video|audio|mv)|lyrics|hd|4k|audio", "", track_query, flags=re.I)
    clean_q = re.sub(r"\s+", " ", clean_q).strip()
    if not clean_q:
        return None
    try:
        resp = requests.get(
            "https://api.deezer.com/search",
            params={"q": clean_q, "limit": 3},
            timeout=2.2,
        )
        if resp.status_code != 200:
            return None
        for item in resp.json().get("data", []):
            tid = item.get("id")
            if not tid:
                continue
            detail = requests.get(f"https://api.deezer.com/track/{tid}", timeout=2.0)
            if detail.status_code == 200:
                bpm_val = float(detail.json().get("bpm") or 0)
                if 55.0 <= bpm_val <= 210.0:
                    return round(bpm_val, 1)
    except Exception:
        pass
    return None


def _pick_highest_energy_window(y, sr, window_sec=35.0):
    win_samples = int(window_sec * sr)
    if len(y) <= win_samples:
        return y
    sec_bins = len(y) // sr
    if sec_bins <= int(window_sec):
        return y[:win_samples]
    rms_sec = np.sqrt(np.mean(y[: sec_bins * sr].reshape(sec_bins, sr) ** 2, axis=1) + 1e-12)
    win_int = int(window_sec)
    energy_sum = np.convolve(rms_sec, np.ones(win_int), mode="valid")
    best_sec = int(np.argmax(energy_sum))
    return y[best_sec * sr : (best_sec + win_int) * sr]


def _estimate_segment_bpm_precise(y_seg, sr):
    """High-resolution kick-weighted autocorrelation tempogram with parabolic peak interpolation."""
    hop = 128  # ~86.13 fps at 11025 Hz -> ~0.15 BPM raw resolution, <0.03 BPM interpolated
    S_mel = librosa.feature.melspectrogram(
        y=y_seg, sr=sr, n_fft=1024, hop_length=hop, n_mels=48, fmin=35, fmax=sr // 2
    )
    S_db = librosa.power_to_db(S_mel, ref=np.max)
    kick_onset = librosa.onset.onset_strength(S=S_db[:12, :], sr=sr, hop_length=hop)
    full_onset = librosa.onset.onset_strength(S=S_db, sr=sr, hop_length=hop)

    k_max = float(np.max(kick_onset)) + 1e-9
    f_max = float(np.max(full_onset)) + 1e-9
    env = 0.65 * (kick_onset / k_max) + 0.35 * (full_onset / f_max)
    env = env - np.mean(env)

    # Autocorrelation across lags corresponding to 68..178 BPM
    fps = sr / float(hop)
    min_lag = max(10, int(np.floor(60.0 * fps / 178.0)))
    max_lag = min(len(env) // 2, int(np.ceil(60.0 * fps / 68.0)))
    if max_lag <= min_lag + 3:
        return 120.0

    # Fast FFT autocorrelation
    n_fft = 1 << int(np.ceil(np.log2(len(env) * 2)))
    spec = np.fft.rfft(env, n=n_fft)
    ac = np.fft.irfft(spec * np.conj(spec), n=n_fft)[: max_lag + 2]
    ac = ac / (ac[0] + 1e-9)

    # Harmonic comb scoring (checks lag, 2*lag, 3*lag + gentle DJ log-normal prior around 124 BPM)
    lags = np.arange(min_lag, max_lag + 1)
    bpms = 60.0 * fps / lags
    scores = np.zeros(len(lags), dtype=np.float64)
    for idx_l, lag in enumerate(lags):
        s = ac[lag]
        if lag * 2 < len(ac):
            s += 0.50 * ac[lag * 2]
        if lag * 3 < len(ac):
            s += 0.25 * ac[lag * 3]
        # Gentle prior favoring typical DJ tempo range (85..155 BPM) to discourage spurious sub-harmonics
        prior = np.exp(-0.5 * ((np.log2(bpms[idx_l] / 122.0)) / 0.55) ** 2)
        scores[idx_l] = s * (0.78 + 0.22 * prior)

    best_i = int(np.argmax(scores))
    best_lag = float(lags[best_i])

    # Parabolic peak interpolation for sub-frame precision
    if 0 < best_i < len(scores) - 1:
        y0, y1, y2 = scores[best_i - 1], scores[best_i], scores[best_i + 1]
        denom = (y0 - 2.0 * y1 + y2)
        if abs(denom) > 1e-12:
            delta = 0.5 * (y0 - y2) / denom
            if abs(delta) < 0.75:
                best_lag += delta

    bpm = 60.0 * fps / best_lag
    if bpm < 75.0 and bpm * 2.0 <= 170.0:
        bpm *= 2.0
    elif bpm > 170.0 and bpm / 2.0 >= 75.0:
        bpm /= 2.0
    return float(bpm)


def _estimate_dj_bpm_consensus(y_full, sr, deezer_bpm=None):
    """3-segment consensus constant-grid BPM (Rekordbox Normal-mode style) + stability check."""
    total_sec = len(y_full) / float(sr)
    if total_sec < 35.0:
        seg_bpms = [_estimate_segment_bpm_precise(y_full, sr)]
    else:
        seg_len = min(28.0, total_sec * 0.42)
        starts = [
            int(0.08 * total_sec * sr),
            int(max(0.0, (0.50 * total_sec - seg_len / 2.0)) * sr),
            int(max(0.0, (0.92 * total_sec - seg_len)) * sr),
        ]
        win_n = int(seg_len * sr)
        seg_bpms = []
        for st_i in starts:
            seg = y_full[st_i : min(len(y_full), st_i + win_n)]
            if len(seg) >= sr * 8:
                # Skip silent segments
                if float(np.sqrt(np.mean(seg ** 2))) > 0.008:
                    seg_bpms.append(_estimate_segment_bpm_precise(seg, sr))
        if not seg_bpms:
            seg_bpms = [_estimate_segment_bpm_precise(y_full, sr)]

    # Normalize half/double outliers across segments to median octave
    med_raw = float(np.median(seg_bpms))
    aligned = []
    for b in seg_bpms:
        if abs(b * 2.0 - med_raw) < abs(b - med_raw):
            aligned.append(b * 2.0)
        elif abs(b / 2.0 - med_raw) < abs(b - med_raw):
            aligned.append(b / 2.0)
        else:
            aligned.append(b)

    bpm = float(np.median(aligned))
    drift = float(max(aligned) - min(aligned)) if len(aligned) >= 2 else 0.0
    is_stable = drift <= 1.35
    source = "Audio 3-Seg"

    # Cross-check with Deezer official studio BPM when available
    if deezer_bpm:
        if abs(bpm * 2.0 - deezer_bpm) <= 3.0 and deezer_bpm <= 178.0:
            bpm *= 2.0
            source = "Audio+Deezer"
        elif abs(bpm / 2.0 - deezer_bpm) <= 3.0 and deezer_bpm >= 70.0:
            bpm /= 2.0
            source = "Audio+Deezer"
        if abs(bpm - deezer_bpm) <= 1.25:
            bpm = float(deezer_bpm)
            source = "Audio+Deezer"

    # Snap near-integer quantized studio tempos (e.g., 127.93 -> 128.0) when stable
    nearest_int = round(bpm)
    if is_stable and abs(bpm - nearest_int) <= 0.14:
        bpm = float(nearest_int)
    else:
        bpm = round(bpm, 1)

    return bpm, is_stable, round(drift, 2), source


def _dsp_key_probabilities(y_core, sr):
    """Return 24-class probability distribution ordered 1A..12A, 1B..12B using tuning-corrected harmonic CQT + bass."""
    tuning = float(librosa.estimate_tuning(y=y_core, sr=sr, bins_per_octave=12))
    C_mag = np.abs(
        librosa.cqt(
            y=y_core,
            sr=sr,
            hop_length=512,
            fmin=librosa.note_to_hz("C1"),
            n_bins=72,
            bins_per_octave=12,
            tuning=tuning,
        )
    )
    H_mag, _ = librosa.decompose.hpss(C_mag, kernel_size=17)
    H_energy = H_mag ** 1.5

    chroma_full = np.zeros(12, dtype=np.float64)
    for b in range(H_energy.shape[0]):
        chroma_full[b % 12] += float(np.median(H_energy[b]) + 0.6 * np.mean(H_energy[b]))

    chroma_bass = np.zeros(12, dtype=np.float64)
    for b in range(min(24, H_energy.shape[0])):
        chroma_bass[b % 12] += float(np.median(H_energy[b]) + 0.6 * np.mean(H_energy[b]))

    chroma_full = chroma_full / (np.sum(chroma_full) + 1e-9)
    chroma_bass = chroma_bass / (np.sum(chroma_bass) + 1e-9)
    chroma_vec = 0.72 * chroma_full + 0.28 * chroma_bass

    def _corr(a, b):
        val = np.corrcoef(a, b)[0, 1]
        return float(val) if np.isfinite(val) else -1.0

    scores_24 = np.full(24, -1.0, dtype=np.float64)
    for i, pitch in enumerate(PITCHES):
        maj_cam, min_cam = CAMELOT_MAP[pitch]
        s_maj = (
            0.50 * _corr(chroma_vec, np.roll(SHAATH_MAJ, i))
            + 0.30 * _corr(chroma_vec, np.roll(TEMP_MAJ, i))
            + 0.20 * _corr(chroma_vec, np.roll(MAJ_PROFILE, i))
            + 0.12 * float(chroma_bass[i])
        )
        s_min = (
            0.50 * _corr(chroma_vec, np.roll(SHAATH_MIN, i))
            + 0.30 * _corr(chroma_vec, np.roll(TEMP_MIN, i))
            + 0.20 * _corr(chroma_vec, np.roll(MIN_PROFILE, i))
            + 0.12 * float(chroma_bass[i])
        )
        scores_24[CAMELOT_TO_IDX[maj_cam]] = s_maj
        scores_24[CAMELOT_TO_IDX[min_cam]] = s_min

    # Convert correlation scores into sharp softmax probabilities
    logits = (scores_24 - np.max(scores_24)) * 9.0
    ex = np.exp(logits)
    return ex / (np.sum(ex) + 1e-12)


def _keynet_onnx_probabilities(file_path, offset_sec=0.0, duration_sec=60.0):
    """Run MusicalKeyCNN (KeyNet ONNX, GiantSteps EDM) returning 24-class probabilities (1A..12A, 1B..12B)."""
    sess = _get_keynet_session()
    if sess is None:
        return None
    try:
        sr = 44100
        y44 = _fast_decode_mono_pcm(file_path, sr=sr, offset_sec=offset_sec, duration_sec=duration_sec)
        if y44 is None or len(y44) < sr * 4:
            return None
        cqt = librosa.cqt(y44, sr=sr, hop_length=8820, n_bins=105, bins_per_octave=24, fmin=65)
        spec = np.log1p(np.abs(cqt))
        if spec.shape[1] > 4:
            spec = spec[:, :-2]
        inp = spec[None, None, :, :].astype(np.float32)
        logits = sess.run(None, {"input": inp})[0][0].astype(np.float64)
        ex = np.exp(logits - np.max(logits))
        return ex / (np.sum(ex) + 1e-12)
    except Exception:
        return None


def _estimate_dj_key_camelot(y_core, sr, file_path=None, offset_sec=0.0):
    """Ensemble KeyNet ONNX Deep Learning (65%) + Harmonic-CQT DSP (35%) with confidence & 2nd candidate."""
    p_dsp = _dsp_key_probabilities(y_core, sr)
    p_cnn = _keynet_onnx_probabilities(file_path, offset_sec=offset_sec, duration_sec=60.0) if file_path else None

    if p_cnn is not None:
        probs = 0.65 * p_cnn + 0.35 * p_dsp
        key_src = "KeyNet AI"
    else:
        probs = p_dsp
        key_src = "Harmonic DSP"

    top2 = np.argsort(probs)[::-1][:2]
    cam1, rb1 = CAMELOT_INDEX_TO_INFO[int(top2[0])]
    cam2, rb2 = CAMELOT_INDEX_TO_INFO[int(top2[1])]
    conf = int(round(min(99.0, max(35.0, float(probs[top2[0]]) * 100.0))))
    return rb1, cam1, conf, cam2, key_src


def analyze_track_detailed(file_path, track_query=None, prefer_tags=False):
    """Full Rekordbox-grade DJ track analysis: 3-seg decimal BPM, KeyNet ONNX + DSP key, Deezer & tag support."""
    try:
        dur_probe, tag_bpm, tag_key, tag_cam = probe_audio_tags(file_path)
        if prefer_tags and tag_bpm and tag_cam:
            return {
                "bpm": tag_bpm,
                "bpm_stable": True,
                "bpm_drift": 0.0,
                "bpm_source": "Tag",
                "key": tag_key,
                "camelot": tag_cam,
                "key_conf": 100,
                "alt_camelot": "",
                "key_source": "Tag",
                "cues": _build_dynamic_cues(tag_bpm, dur_probe or 210.0),
                "duration": dur_probe or 210.0,
            }

        sr = 11025
        duration_sec = dur_probe
        offset_sec = min(35.0, duration_sec * 0.12) if duration_sec > 50.0 else 0.0
        scan_dur = min(100.0, max(40.0, duration_sec * 0.76)) if duration_sec > 0 else 90.0

        y_slice = _fast_decode_mono_pcm(file_path, sr=sr, offset_sec=offset_sec, duration_sec=scan_dur)
        if y_slice is None or len(y_slice) < sr * 2:
            y_slice, sr = librosa.load(file_path, sr=sr, mono=True, offset=offset_sec, duration=scan_dur)
        if not duration_sec or duration_sec <= 0.5:
            duration_sec = float(len(y_slice) / float(sr))
        if duration_sec <= 0.5 or len(y_slice) < sr:
            return None

        deezer_bpm = lookup_deezer_bpm(track_query) if track_query else None

        if prefer_tags and tag_bpm:
            bpm, is_stable, drift, bpm_src = tag_bpm, True, 0.0, "Tag"
        else:
            bpm, is_stable, drift, bpm_src = _estimate_dj_bpm_consensus(y_slice, sr, deezer_bpm=deezer_bpm)

        if prefer_tags and tag_cam:
            rb_key, camelot, key_conf, alt_cam, key_src = tag_key, tag_cam, 100, "", "Tag"
        else:
            y_core = _pick_highest_energy_window(y_slice, sr, window_sec=35.0)
            rb_key, camelot, key_conf, alt_cam, key_src = _estimate_dj_key_camelot(
                y_core, sr, file_path=file_path, offset_sec=offset_sec
            )

        cues = _build_dynamic_cues(bpm, duration_sec)
        return {
            "bpm": bpm,
            "bpm_stable": is_stable,
            "bpm_drift": drift,
            "bpm_source": bpm_src,
            "key": rb_key,
            "camelot": camelot,
            "key_conf": key_conf,
            "alt_camelot": alt_cam,
            "key_source": key_src,
            "cues": cues,
            "duration": duration_sec,
        }
    except Exception:
        return None


def analyze_track_pro(file_path, track_query=None):
    """Backward-compatible wrapper returning (bpm, rb_key, camelot, cues, duration_sec)."""
    res = analyze_track_detailed(file_path, track_query=track_query, prefer_tags=False)
    if not res:
        return None, None, None, None, None
    return res["bpm"], res["key"], res["camelot"], res["cues"], res["duration"]


def compute_track_energy_level(file_path):
    """Fast DJ energy level (1-10) using ffmpeg partial decode."""
    try:
        sr = 8000
        y = _fast_decode_mono_pcm(file_path, sr=sr, offset_sec=20.0, duration_sec=25.0)
        if y is None or len(y) < sr:
            y = _fast_decode_mono_pcm(file_path, sr=sr, offset_sec=0.0, duration_sec=25.0)
        if y is None or len(y) < sr:
            return 5
        rms = float(np.sqrt(np.mean(y ** 2) + 1e-12))
        onset = float(np.mean(librosa.onset.onset_strength(y=y, sr=sr, hop_length=256)))
        score = min(10.0, max(1.0, (rms * 28.0) + (onset * 1.8)))
        return int(round(score))
    except Exception:
        return 5


def parse_artist_title(filename):
    stem = os.path.splitext(os.path.basename(filename))[0]
    stem = re.sub(r"^\d+[\.\-\s]+", "", stem).strip()
    if " - " in stem:
        artist, title = stem.split(" - ", 1)
        return artist.strip(), title.strip()
    return "Unknown Artist", stem


def parse_rekordbox_xml_metadata(xml_bytes):
    """Parse an exported Rekordbox XML file into lookup dicts keyed by normalized path and filename."""
    by_path = {}
    by_name = {}
    root = ET.fromstring(xml_bytes)
    for trk in root.findall(".//COLLECTION/TRACK"):
        loc = trk.attrib.get("Location", "")
        if loc:
            parsed = urllib.parse.unquote(loc)
            parsed = re.sub(r"^file://localhost/", "", parsed, flags=re.I)
            norm_path = os.path.normcase(os.path.normpath(parsed))
            fname = os.path.basename(norm_path).lower()
        else:
            norm_path, fname = "", ""

        try:
            bpm_val = round(float(trk.attrib.get("AverageBpm") or 0), 1)
        except Exception:
            bpm_val = 0.0
        rb_key, cam = normalize_key_string(trk.attrib.get("Tonality", ""))

        info = {
            "bpm": bpm_val if bpm_val >= 50.0 else None,
            "key": rb_key,
            "camelot": cam,
            "artist": trk.attrib.get("Artist", ""),
            "title": trk.attrib.get("Name", ""),
        }
        if norm_path:
            by_path[norm_path] = info
        if fname:
            by_name[fname] = info
    return by_path, by_name


def scan_music_folder(folder_path, existing_cache=None, progress_cb=None, prefer_tags=True, force_rescan=False):
    """Recursively scan local folder for audio files, with Rekordbox/ID3 tag priority and KeyNet AI."""
    if not folder_path or not os.path.isdir(folder_path):
        return [], {}

    cache = {} if force_rescan else dict(existing_cache or {})
    found_files = []
    for root, _, files in os.walk(folder_path):
        for fname in files:
            if os.path.splitext(fname)[1].lower() in AUDIO_EXTS:
                found_files.append(os.path.join(root, fname))

    found_files.sort()
    tracks = []
    new_cache = {}
    total = max(1, len(found_files))

    for idx, fpath in enumerate(found_files):
        try:
            st_stat = os.stat(fpath)
            sig = f"v3:{st_stat.st_mtime_ns}:{st_stat.st_size}:{int(prefer_tags)}"
        except OSError:
            continue

        cached = cache.get(fpath)
        if cached and cached.get("sig") == sig:
            entry = dict(cached)
        else:
            artist, title = parse_artist_title(fpath)
            det = analyze_track_detailed(fpath, track_query=None, prefer_tags=prefer_tags)
            energy = compute_track_energy_level(fpath)
            entry = {
                "path": fpath,
                "filename": os.path.basename(fpath),
                "ext": os.path.splitext(fpath)[1].lstrip(".").upper(),
                "artist": artist,
                "title": title,
                "bpm": det["bpm"] if det else 0,
                "bpm_stable": det["bpm_stable"] if det else True,
                "bpm_source": det["bpm_source"] if det else "-",
                "key": det["key"] if det else "-",
                "camelot": det["camelot"] if det else "-",
                "key_conf": det["key_conf"] if det else 0,
                "alt_camelot": det["alt_camelot"] if det else "",
                "key_source": det["key_source"] if det else "-",
                "duration": round(det["duration"], 1) if det else 0.0,
                "energy": energy,
                "size_mb": round(st_stat.st_size / (1024 * 1024), 2),
                "sig": sig,
            }

        tracks.append(entry)
        new_cache[fpath] = entry
        if progress_cb:
            progress_cb((idx + 1) / total, f"스캔 중 ({idx + 1}/{len(found_files)}): {os.path.basename(fpath)}")

    return tracks, new_cache


def export_m3u(tracks):
    lines = ["#EXTM3U"]
    for t in tracks:
        dur = int(round(t.get("duration") or 0))
        lines.append(f"#EXTINF:{dur},{t.get('artist', '')} - {t.get('title', '')}")
        lines.append(t.get("path", ""))
    return "\n".join(lines)


def export_rekordbox_xml(tracks, playlist_name="MusicSearcher Crate"):
    root = ET.Element("DJ_PLAYLISTS", Version="1.0.0")
    ET.SubElement(root, "PRODUCT", Name="Music Searcher", Version="2.0.0", Company="Jovad-T")
    coll = ET.SubElement(root, "COLLECTION", Entries=str(len(tracks)))

    for idx, t in enumerate(tracks, start=1):
        fpath = str(t.get("path", "")).replace("\\", "/")
        loc = "file://localhost/" + urllib.parse.quote(fpath, safe="/:")
        ET.SubElement(
            coll,
            "TRACK",
            TrackID=str(idx),
            Name=str(t.get("title", "")),
            Artist=str(t.get("artist", "")),
            Kind=f"{t.get('ext', 'MP3')} File",
            TotalTime=str(int(round(t.get("duration") or 0))),
            AverageBpm=f"{float(t.get('bpm') or 0):.2f}",
            Tonality=str(t.get("camelot") or t.get("key") or ""),
            Location=loc,
        )

    playlists = ET.SubElement(root, "PLAYLISTS")
    root_node = ET.SubElement(playlists, "NODE", Type="0", Name="ROOT", Count="1")
    pl_node = ET.SubElement(
        root_node, "NODE", Name=playlist_name, Type="1", KeyType="0", Entries=str(len(tracks))
    )
    for idx in range(1, len(tracks) + 1):
        ET.SubElement(pl_node, "TRACK", Key=str(idx))

    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def probe_media_duration(file_path):
    try:
        cmd = [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", file_path,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, creationflags=SUBPROCESS_FLAGS, timeout=20)
        val = float((res.stdout or "").strip())
        if val > 0:
            return val
    except Exception:
        pass
    return 0.0


def detect_viral_highlights(file_path, clip_duration=30, top_n=4):
    """Fast-decode DJ set audio via ffmpeg and locate top non-overlapping high-energy drop clips."""
    sr = 8000
    cmd = [
        "ffmpeg", "-v", "error", "-i", file_path,
        "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, creationflags=SUBPROCESS_FLAGS, timeout=180)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError("오디오 스트림을 디코딩하지 못했습니다. 파일 형식을 확인해 주세요.")

    y = np.frombuffer(proc.stdout, dtype=np.float32)
    total_sec = len(y) / float(sr)
    if total_sec < 5.0:
        raise RuntimeError("오디오 길이가 너무 짧습니다 (최소 5초 이상 필요).")

    clip_len = min(float(clip_duration), max(5.0, total_sec))
    sec_bins = max(1, int(total_sec))
    trimmed = y[: sec_bins * sr].reshape(sec_bins, sr)
    rms = np.sqrt(np.mean(trimmed ** 2, axis=1) + 1e-12)

    rms_smooth = np.convolve(rms, np.ones(3) / 3.0, mode="same")
    diff = np.maximum(0.0, np.diff(rms_smooth, prepend=rms_smooth[0]))

    rms_norm = rms_smooth / (np.max(rms_smooth) + 1e-9)
    diff_norm = diff / (np.max(diff) + 1e-9)
    frame_score = 0.72 * rms_norm + 0.28 * diff_norm

    win = max(1, int(round(clip_len)))
    if sec_bins <= win:
        return [
            {
                "rank": 1,
                "start": 0,
                "end": int(round(total_sec)),
                "label": f"00:00 – {fmt_mmss(total_sec)}",
                "score": 100,
                "tag": "Full Highlight",
            }
        ], total_sec, rms_norm.tolist()

    window_scores = np.convolve(frame_score, np.ones(win) / win, mode="valid")
    drop_bonus = np.zeros_like(window_scores)
    lead = max(1, win // 3)
    for i in range(len(window_scores)):
        drop_bonus[i] = float(np.max(diff_norm[i : min(sec_bins, i + lead)]))
    combined = 0.75 * window_scores + 0.25 * drop_bonus

    order = np.argsort(combined)[::-1]
    max_s = float(np.max(combined)) + 1e-9
    min_gap = max(10, int(win * 0.85))

    picks = []
    for idx in order:
        start_s = int(idx)
        if all(abs(start_s - p["start"]) >= min_gap for p in picks):
            pct = int(round((float(combined[idx]) / max_s) * 100))
            end_s = min(int(total_sec), start_s + win)
            tag = "Peak Drop" if len(picks) == 0 else ("High Energy" if pct >= 85 else "Groove Moment")
            picks.append(
                {
                    "rank": len(picks) + 1,
                    "start": start_s,
                    "end": end_s,
                    "label": f"{fmt_mmss(start_s)} – {fmt_mmss(end_s)}",
                    "score": pct,
                    "tag": tag,
                }
            )
            if len(picks) >= top_n:
                break

    return picks, total_sec, rms_norm.tolist()


def extract_audio_preview_snippet(src_path, start_sec, duration_sec):
    """Extract a quick MP3 byte snippet for instant in-app auditioning."""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp:
        out_path = tmp.name
    try:
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-ss", str(max(0, float(start_sec))),
            "-i", src_path,
            "-t", str(max(3, float(duration_sec))),
            "-vn", "-c:a", "libmp3lame", "-b:a", "128k",
            out_path,
        ]
        subprocess.run(cmd, check=True, creationflags=SUBPROCESS_FLAGS, timeout=60)
        with open(out_path, "rb") as f:
            return f.read()
    finally:
        try:
            os.remove(out_path)
        except Exception:
            pass


def _load_font(size, bold=True):
    candidates = (
        [
            r"C:\Windows\Fonts\malgunbd.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\malgun.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arial.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _create_vertical_overlay_png(out_png, dj_name, title_text, time_label, is_video_bg=False):
    w, h = 1080, 1920
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if is_video_bg:
        for y in range(320):
            alpha = int(190 * (1.0 - y / 320.0))
            draw.line([(0, y), (w, y)], fill=(8, 10, 14, alpha))
        for y in range(h - 520, h):
            alpha = int(225 * ((y - (h - 520)) / 520.0))
            draw.line([(0, y), (w, y)], fill=(8, 10, 14, alpha))
    else:
        draw.rounded_rectangle(
            [54, 72, w - 54, h - 72],
            radius=28,
            outline=(1, 255, 149, 90),
            width=3,
        )
        draw.line([(96, 620), (w - 96, 620)], fill=(35, 42, 56, 200), width=2)
        draw.line([(96, 1280), (w - 96, 1280)], fill=(35, 42, 56, 200), width=2)

    pill_box = [96, 140, 440, 204]
    draw.rounded_rectangle(pill_box, radius=10, fill=(1, 255, 149, 36), outline=(1, 255, 149, 220), width=2)
    f_badge = _load_font(28, bold=True)
    draw.text((126, 155), "LIVE DJ SET CLIP", fill=(1, 255, 149, 255), font=f_badge)

    if time_label:
        f_time = _load_font(28, bold=True)
        draw.text((w - 310, 155), time_label, fill=(180, 192, 210, 230), font=f_time)

    f_dj = _load_font(44, bold=True)
    f_title = _load_font(62, bold=True)
    f_sub = _load_font(28, bold=False)

    clean_dj = (dj_name or "DJ SET").strip()[:36]
    clean_title = (title_text or "Highlight Clip").strip()[:48]

    title_lines = [clean_title]
    if len(clean_title) > 22:
        split_at = clean_title.rfind(" ", 0, 24)
        if split_at <= 8:
            split_at = 22
        title_lines = [clean_title[:split_at].strip(), clean_title[split_at:].strip()]

    base_y = 1410
    draw.text((96, base_y), clean_dj.upper(), fill=(1, 255, 149, 255), font=f_dj)
    cur_y = base_y + 68
    for line in title_lines[:2]:
        draw.text((96, cur_y), line, fill=(248, 250, 252, 255), font=f_title)
        cur_y += 76

    draw.text((96, h - 165), "MUSIC SEARCHER  ·  PRO DJ SUITE", fill=(130, 144, 165, 220), font=f_sub)
    img.save(out_png, "PNG")


def render_viral_clip(
    src_path,
    start_sec,
    duration_sec,
    output_path,
    title_text="DJ Set Highlight",
    dj_name="DJ",
    style="waveform",
):
    """Render a 1080x1920 9:16 Reels/TikTok/Shorts ready MP4 clip using ffmpeg + Pillow overlay."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    ext = os.path.splitext(src_path)[1].lower()
    is_video = ext in VIDEO_EXTS
    use_video_bg = is_video and style == "video_crop"

    time_label = f"{fmt_mmss(start_sec)} – {fmt_mmss(start_sec + duration_sec)}"
    with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp_png:
        overlay_png = tmp_png.name

    try:
        _create_vertical_overlay_png(overlay_png, dj_name, title_text, time_label, is_video_bg=use_video_bg)

        fade_out_st = max(0.0, float(duration_sec) - 1.2)
        af = f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_st:.2f}:d=1.2"

        if use_video_bg:
            filter_complex = (
                "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,setsar=1[bg];"
                "[bg][1:v]overlay=0:0:format=auto[vout]"
            )
            cmd = [
                "ffmpeg", "-y", "-v", "error",
                "-ss", str(max(0.0, float(start_sec))),
                "-t", str(float(duration_sec)),
                "-i", src_path,
                "-i", overlay_png,
                "-filter_complex", filter_complex,
                "-map", "[vout]", "-map", "0:a:0",
                "-af", af,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                "-pix_fmt", "yuv420p", "-r", "30",
                "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart",
                "-shortest",
                output_path,
            ]
        else:
            if style == "spectrum":
                viz = (
                    "[0:a]showfreqs=s=920x460:mode=bar:ascale=log:fscale=log:"
                    "colors=0x01FF95|0x00D4FF,format=rgba[viz]"
                )
            else:
                viz = (
                    "[0:a]showwaves=s=920x460:mode=cline:rate=30:"
                    "colors=0x01FF95|0x00D4FF,format=rgba[viz]"
                )
            filter_complex = (
                f"color=c=#0B0E14:s=1080x1920:r=30:d={float(duration_sec):.2f}[bg];"
                f"{viz};"
                "[bg][viz]overlay=(W-w)/2:(H-h)/2-20:shortest=1[v1];"
                "[v1][1:v]overlay=0:0:format=auto[vout]"
            )
            cmd = [
                "ffmpeg", "-y", "-v", "error",
                "-ss", str(max(0.0, float(start_sec))),
                "-t", str(float(duration_sec)),
                "-i", src_path,
                "-loop", "1", "-t", str(float(duration_sec)), "-i", overlay_png,
                "-filter_complex", filter_complex,
                "-map", "[vout]", "-map", "0:a:0",
                "-af", af,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                "-pix_fmt", "yuv420p", "-r", "30",
                "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart",
                "-shortest",
                output_path,
            ]

        proc = subprocess.run(cmd, capture_output=True, text=True, creationflags=SUBPROCESS_FLAGS, timeout=240)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr or "ffmpeg 클립 렌더링 실패")
        return output_path
    finally:
        try:
            os.remove(overlay_png)
        except Exception:
            pass
