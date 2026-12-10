import datetime
import hashlib
import re
import time
import requests

_MODEL_CACHE = {}
_CACHE_TTL_SEC = 600  # 10 minutes

DEFAULT_GROQ_MODELS = {
    "GPT-OSS 120B (최신 고성능/기본 권장 🧠)": "openai/gpt-oss-120b",
    "Llama 3.3 70B Versatile (안정적/다목적)": "llama-3.3-70b-versatile",
    "GPT-OSS 20B (초고속/경량 ⚡)": "openai/gpt-oss-20b",
}

DEFAULT_GEMINI_MODELS = {
    "Gemini 2.5 Flash (빠른 큐레이션 / 기본 권장 ⚡)": "gemini-2.5-flash",
    "Gemini 2.5 Pro (고급 추론 / 심층 사고 🧠)": "gemini-2.5-pro",
    "Gemini 2.0 Flash (초경량 / 빠른 속도 ⚡)": "gemini-2.0-flash",
}

DEFAULT_OPENROUTER_MODELS = {
    "openrouter/free (최신 무료 모델 자동 라우팅 🆓)": "openrouter/free",
    "deepseek/deepseek-r1:free (심층 사고 무료 🆓 · 🧠)": "deepseek/deepseek-r1:free",
    "meta-llama/llama-3.3-70b-instruct:free (안정적 무료 🆓)": "meta-llama/llama-3.3-70b-instruct:free",
    "anthropic/claude-sonnet-4 (프로 큐레이션 🔥 · 🧠)": "anthropic/claude-sonnet-4",
    "openai/gpt-4o-mini (초고속/저비용 ⚡)": "openai/gpt-4o-mini",
}


def _key_hash(api_key):
    return hashlib.sha256((api_key or "").strip().encode("utf-8")).hexdigest()[:16]


def clear_model_cache():
    _MODEL_CACHE.clear()


def _groq_rank(item):
    mid = (item.get("id") or "").lower()
    created = int(item.get("created") or 0)
    # Tier score: higher is better / shown higher
    score = 0
    if "gpt-oss-120b" in mid:
        score = 100
    elif "llama-4" in mid or "maverick" in mid:
        score = 96
    elif "qwen3" in mid or "qwq" in mid or "deepseek-r1" in mid:
        score = 92
    elif "llama-3.3-70b" in mid:
        score = 88
    elif "compound" in mid:
        score = 85
    elif "gpt-oss-20b" in mid or "scout" in mid:
        score = 82
    elif "70b" in mid or "120b" in mid:
        score = 78
    elif "32b" in mid:
        score = 74
    elif "8b" in mid or "instant" in mid:
        score = 65
    else:
        score = 60
    return (score, created)


def _format_groq_label(mid):
    low = mid.lower()
    badges = []
    if any(k in low for k in ("gpt-oss", "r1", "qwq", "qwen3", "thinking", "reason", "compound")):
        badges.append("🧠 사고")
    if any(k in low for k in ("instant", "8b", "20b", "scout", "mini", "flash")):
        badges.append("⚡ 고속")
    if any(k in low for k in ("120b", "maverick", "70b")):
        badges.append("🔥 고성능")
    tag = f" ({' · '.join(badges)})" if badges else ""
    return f"{mid}{tag}"


def fetch_live_groq_models(api_key, force_refresh=False):
    """Fetch live active chat/reasoning models from Groq API (/openai/v1/models)."""
    key = (api_key or "").strip()
    if not key:
        return dict(DEFAULT_GROQ_MODELS), False, len(DEFAULT_GROQ_MODELS), ""

    ck = f"groq:{_key_hash(key)}"
    now = time.time()
    if not force_refresh and ck in _MODEL_CACHE and (now - _MODEL_CACHE[ck]["ts"]) < _CACHE_TTL_SEC:
        c = _MODEL_CACHE[ck]
        return c["models"], c["live"], len(c["models"]), c["synced"]

    skip_tokens = ("whisper", "tts", "playai", "guard", "safeguard", "orpheus", "embedding", "moderation", "allam")
    try:
        r = requests.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=6,
        )
        if r.status_code == 200:
            raw = r.json().get("data", [])
            valid = []
            for item in raw:
                mid = (item.get("id") or "").strip()
                if not mid or item.get("active") is False:
                    continue
                if any(st in mid.lower() for st in skip_tokens):
                    continue
                valid.append(item)
            if valid:
                valid.sort(key=_groq_rank, reverse=True)
                models = {}
                for item in valid:
                    mid = item["id"].strip()
                    models[_format_groq_label(mid)] = mid
                synced = datetime.datetime.now().strftime("%H:%M:%S")
                _MODEL_CACHE[ck] = {"ts": now, "models": models, "live": True, "synced": synced}
                return models, True, len(models), synced
    except Exception:
        pass

    return dict(DEFAULT_GROQ_MODELS), False, len(DEFAULT_GROQ_MODELS), ""


def _gemini_version_tuple(mid):
    m = re.search(r"gemini-(\d+)(?:\.(\d+))?", mid.lower())
    if m:
        return (int(m.group(1)), int(m.group(2) or 0))
    return (0, 0)


def _gemini_rank(item):
    mid = (item.get("id") or "").lower()
    ver = _gemini_version_tuple(mid)
    is_thinking = 1 if ("thinking" in mid or "pro" in mid) else 0
    is_flash = 1 if ("flash" in mid and "lite" not in mid) else 0
    is_lite = 1 if "lite" in mid else 0
    is_stable = 0 if any(k in mid for k in ("exp", "preview", "-001", "-002", "latest")) else 1
    # Prioritize highest version, then pro/flash, preferring clean stable IDs
    tier = 3 if "pro" in mid else (2 if (is_flash and not is_lite) else (1 if is_lite else 0))
    return (ver[0], ver[1], tier, is_stable, is_thinking)


def _format_gemini_label(mid, display_name=""):
    low = mid.lower()
    badges = []
    if any(k in low for k in ("pro", "thinking")):
        badges.append("🧠 심층 사고")
    if "flash-lite" in low or "lite" in low:
        badges.append("⚡ 초경량")
    elif "flash" in low:
        badges.append("⚡ 빠른 추론")
    if "preview" in low or "exp" in low:
        badges.append("🆕 프리뷰")
    base = display_name.strip() if display_name and len(display_name) < 42 else mid
    tag = f" ({' · '.join(badges)})" if badges else ""
    if base.lower() == mid.lower():
        return f"{mid}{tag}"
    return f"{base} [{mid}]{tag}"


def fetch_live_gemini_models(api_key, force_refresh=False):
    """Fetch live active Gemini generateContent models directly from Google AI API."""
    key = (api_key or "").strip()
    if not key:
        return dict(DEFAULT_GEMINI_MODELS), False, len(DEFAULT_GEMINI_MODELS), ""

    ck = f"gemini:{_key_hash(key)}"
    now = time.time()
    if not force_refresh and ck in _MODEL_CACHE and (now - _MODEL_CACHE[ck]["ts"]) < _CACHE_TTL_SEC:
        c = _MODEL_CACHE[ck]
        return c["models"], c["live"], len(c["models"]), c["synced"]

    skip_tokens = (
        "embedding", "aqa", "imagen", "veo", "tts", "audio",
        "robotics", "computer-use", "image-generation", "vision", "bisect",
    )
    try:
        r = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": key, "pageSize": 100},
            timeout=6,
        )
        if r.status_code == 200:
            raw = r.json().get("models", [])
            valid = []
            seen_ids = set()
            for item in raw:
                methods = item.get("supportedGenerationMethods") or []
                if "generateContent" not in methods:
                    continue
                full_name = (item.get("name") or "").strip()
                mid = full_name.replace("models/", "", 1)
                low = mid.lower()
                if not low.startswith("gemini-"):
                    continue
                if any(st in low for st in skip_tokens):
                    continue
                # Skip dated snapshot duplicates if cleaner alias exists, keep preview/latest/major versions
                if re.search(r"-\d{2}-\d{2}$", low) and "preview" not in low:
                    continue
                if mid not in seen_ids:
                    seen_ids.add(mid)
                    valid.append({"id": mid, "displayName": item.get("displayName") or ""})
            if valid:
                valid.sort(key=_gemini_rank, reverse=True)
                models = {}
                for item in valid[:20]:
                    models[_format_gemini_label(item["id"], item["displayName"])] = item["id"]
                synced = datetime.datetime.now().strftime("%H:%M:%S")
                _MODEL_CACHE[ck] = {"ts": now, "models": models, "live": True, "synced": synced}
                return models, True, len(models), synced
    except Exception:
        pass

    return dict(DEFAULT_GEMINI_MODELS), False, len(DEFAULT_GEMINI_MODELS), ""


def _openrouter_is_free(item):
    mid = (item.get("id") or "").lower()
    if mid.endswith(":free") or mid == "openrouter/free":
        return True
    pr = item.get("pricing") or {}
    try:
        return float(pr.get("prompt", 1)) == 0.0 and float(pr.get("completion", 1)) == 0.0
    except Exception:
        return False


def _openrouter_rank(item):
    mid = (item.get("id") or "").lower()
    created = int(item.get("created") or 0)
    is_free = _openrouter_is_free(item)
    score = 0
    if mid == "openrouter/free":
        score = 120
    elif is_free:
        if any(k in mid for k in ("deepseek-r1", "deepseek-v3", "qwen3", "qwq", "gpt-oss", "gemini-2.5", "gemini-3", "llama-4", "llama-3.3-70b")):
            score = 110
        elif any(k in mid for k in ("70b", "72b", "32b", "27b", "24b", "flash", "pro")):
            score = 102
        else:
            score = 92
    else:
        if any(k in mid for k in ("claude-sonnet-4", "claude-4", "claude-3.7-sonnet", "gpt-5", "gpt-4.1", "gpt-4o", "o3", "o4", "gemini-2.5-pro", "deepseek-r1")):
            score = 86
        elif any(k in mid for k in ("claude", "openai/gpt", "google/gemini", "qwen/qwen3", "deepseek/deepseek")):
            score = 76
        else:
            score = 50
    return (score, created)


def _format_openrouter_label(item):
    mid = (item.get("id") or "").strip()
    low = mid.lower()
    badges = []
    if _openrouter_is_free(item):
        badges.append("🆓 무료")
    if any(k in low for k in ("r1", "thinking", "reason", "qwq", "o3", "o4", "pro", "sonnet", "opus", "gpt-oss", "qwen3")):
        badges.append("🧠 사고")
    if any(k in low for k in ("flash", "mini", "haiku", "instant", "lite")):
        badges.append("⚡ 고속")
    if not _openrouter_is_free(item) and any(k in low for k in ("claude", "gpt-5", "gpt-4o", "gpt-4.1", "gemini-2.5-pro", "gemini-3")):
        badges.append("🔥 플래그십")
    tag = f" ({' · '.join(badges)})" if badges else ""
    return f"{mid}{tag}"


def fetch_live_openrouter_models(api_key, force_refresh=False):
    """Fetch live active OpenRouter models (prioritizing top :free + flagship Claude/GPT/DeepSeek/Gemini)."""
    key = (api_key or "").strip()
    if not key:
        return dict(DEFAULT_OPENROUTER_MODELS), False, len(DEFAULT_OPENROUTER_MODELS), ""

    ck = f"openrouter:{_key_hash(key)}"
    now = time.time()
    if not force_refresh and ck in _MODEL_CACHE and (now - _MODEL_CACHE[ck]["ts"]) < _CACHE_TTL_SEC:
        c = _MODEL_CACHE[ck]
        return c["models"], c["live"], len(c["models"]), c["synced"]

    skip_tokens = ("whisper", "tts", "audio", "embed", "moderation", "guard", "image", "flux", "dall-e", "midjourney", "video")
    try:
        r = requests.get(
            "https://openrouter.ai/api/v1/models",
            headers={"Authorization": f"Bearer {key}"},
            timeout=7,
        )
        if r.status_code == 200:
            raw = r.json().get("data", [])
            valid = []
            for item in raw:
                mid = (item.get("id") or "").strip()
                if not mid:
                    continue
                low = mid.lower()
                if any(st in low for st in skip_tokens):
                    continue
                valid.append(item)
            if valid:
                valid.sort(key=_openrouter_rank, reverse=True)
                # Keep top 15 free models + top 12 flagship paid models so dropdown stays clean & curated
                free_top = [it for it in valid if _openrouter_is_free(it)][:15]
                paid_top = [it for it in valid if not _openrouter_is_free(it)][:12]
                combined = free_top + paid_top
                models = {}
                for it in combined:
                    models[_format_openrouter_label(it)] = it["id"].strip()
                if models:
                    synced = datetime.datetime.now().strftime("%H:%M:%S")
                    _MODEL_CACHE[ck] = {"ts": now, "models": models, "live": True, "synced": synced}
                    return models, True, len(models), synced
    except Exception:
        pass

    return dict(DEFAULT_OPENROUTER_MODELS), False, len(DEFAULT_OPENROUTER_MODELS), ""

