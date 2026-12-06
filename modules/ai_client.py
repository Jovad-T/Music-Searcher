import json
import time
from modules.storage import load_api_keys


def strip_json_fences(raw_text):
    text = (raw_text or "").strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def generate_ai_text(
    prompt,
    prefer_engine="Gemini",
    expect_json=False,
    groq_model="llama-3.3-70b-versatile",
    gemini_model="gemini-2.5-flash",
    temperature=0.7,
):
    """Dual-engine AI caller (Groq / Gemini) with automatic failover."""
    keys = load_api_keys()
    active_groq = keys.get("groq", "").strip()
    active_gemini = keys.get("gemini", "").strip()

    if not active_groq and not active_gemini:
        return None, None, "Groq 또는 Gemini API Key를 먼저 입력해 주세요. (AI STUDIO 또는 상단 ⚙️ 설정에서 등록 가능)"

    order = [prefer_engine, "Groq" if prefer_engine == "Gemini" else "Gemini"]
    last_err = None

    for engine in order:
        if engine == "Groq" and not active_groq:
            continue
        if engine == "Gemini" and not active_gemini:
            continue

        try:
            if engine == "Groq":
                from groq import Groq

                client = Groq(api_key=active_groq)
                kwargs = {
                    "model": groq_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": temperature,
                }
                if expect_json:
                    kwargs["response_format"] = {"type": "json_object"}
                completion = client.chat.completions.create(**kwargs)
                raw = completion.choices[0].message.content or ""
                used = f"Groq ({groq_model})"
            else:
                try:
                    from google import genai
                    from google.genai import types

                    client = genai.Client(api_key=active_gemini)
                    cfg_kwargs = {"temperature": temperature}
                    if expect_json:
                        cfg_kwargs["response_mime_type"] = "application/json"
                    resp = client.models.generate_content(
                        model=gemini_model,
                        contents=prompt,
                        config=types.GenerateContentConfig(**cfg_kwargs),
                    )
                    raw = resp.text or ""
                except ImportError:
                    import google.generativeai as legacy_genai

                    legacy_genai.configure(api_key=active_gemini)
                    gen_cfg = {"temperature": temperature}
                    if expect_json:
                        gen_cfg["response_mime_type"] = "application/json"
                    model = legacy_genai.GenerativeModel(
                        model_name=gemini_model,
                        generation_config=gen_cfg,
                    )
                    raw = model.generate_content(prompt).text or ""
                used = f"Gemini ({gemini_model})"

            if expect_json:
                parsed = json.loads(strip_json_fences(raw))
                return parsed, used, None
            return raw.strip(), used, None
        except Exception as ex:
            last_err = str(ex)
            time.sleep(0.3)

    return None, None, f"AI 호출 실패: {last_err}"


def analyze_images_with_gemini(prompt, image_bytes_list, gemini_model="gemini-2.5-flash"):
    """Analyze one or more uploaded screenshots using Gemini multimodal vision."""
    keys = load_api_keys()
    active_gemini = keys.get("gemini", "").strip()
    if not active_gemini:
        return None, None, "스크린샷 비전 분석에는 Gemini API Key가 필요합니다. (AI STUDIO 또는 상단 ⚙️ 설정에서 등록)"

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=active_gemini)
        contents = [prompt]
        for img_bytes, mime in image_bytes_list:
            contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime or "image/png"))
        resp = client.models.generate_content(model=gemini_model, contents=contents)
        return (resp.text or "").strip(), f"Gemini Vision ({gemini_model})", None
    except ImportError:
        try:
            import io
            from PIL import Image
            import google.generativeai as legacy_genai

            legacy_genai.configure(api_key=active_gemini)
            model = legacy_genai.GenerativeModel(model_name=gemini_model)
            contents = [prompt]
            for img_bytes, _ in image_bytes_list:
                contents.append(Image.open(io.BytesIO(img_bytes)))
            resp = model.generate_content(contents)
            return (resp.text or "").strip(), f"Gemini Vision ({gemini_model})", None
        except Exception as ex:
            return None, None, f"Gemini 비전 분석 실패: {ex}"
    except Exception as ex:
        return None, None, f"Gemini 비전 분석 실패: {ex}"
