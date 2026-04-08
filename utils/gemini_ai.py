import time

import google.generativeai as genai

from config import GEMINI_API_KEY, GEMINI_MODEL


class GeminiAIError(Exception):
    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.status_code = status_code


def _extract_text(response):
    text = getattr(response, "text", None)
    if isinstance(text, str) and text.strip():
        return text.strip()

    candidates = getattr(response, "candidates", None) or []
    parts = []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        response_parts = getattr(content, "parts", None) or []
        for part in response_parts:
            value = getattr(part, "text", None)
            if isinstance(value, str) and value.strip():
                parts.append(value.strip())

    return "\n".join(parts).strip()


def summarize_with_gemini(title, body):
    if not GEMINI_API_KEY:
        raise GeminiAIError("Missing GEMINI_API_KEY.", status_code=500)

    prompt = f"""
    Summarize this GitHub issue or PR:

    Title: {title}
    Description: {body}

    Give a short, clear explanation.
    """

    genai.configure(api_key=GEMINI_API_KEY)

    retries = 1
    last_exc = None
    models_to_try = []
    for m in [GEMINI_MODEL, "gemini-1.5-flash", "gemini-1.5-pro"]:
        if m and m not in models_to_try:
            models_to_try.append(m)

    for model_name in models_to_try:
        model = genai.GenerativeModel(model_name)
        for attempt in range(retries + 1):
            try:
                response = model.generate_content(
                    prompt,
                    generation_config={"temperature": 0.3},
                    request_options={"timeout": 20},
                )
                content = _extract_text(response)
                if not content:
                    raise GeminiAIError("Gemini API returned an empty response.", status_code=502)
                return content
            except GeminiAIError:
                raise
            except Exception as exc:
                last_exc = exc
                message = str(exc).lower()
                model_gone = ("not found" in message) or ("unsupported" in message) or ("deprecated" in message)
                if model_gone:
                    break
                if attempt < retries:
                    time.sleep(0.6)
                    continue
                break

    raise GeminiAIError(f"Gemini API error: {last_exc}", status_code=502)
