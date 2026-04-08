import time

from groq import Groq

from config import GROQ_API_KEY, GROQ_MODEL


class GroqAIError(Exception):
    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.status_code = status_code


def _status_from_exception(exc):
    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int):
        return status_code

    response = getattr(exc, "response", None)
    response_code = getattr(response, "status_code", None)
    if isinstance(response_code, int):
        return response_code

    return 502


def _extract_content(response):
    choices = getattr(response, "choices", None) or []
    if not choices:
        return ""

    message = getattr(choices[0], "message", None)
    content = getattr(message, "content", "")

    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict):
                text = part.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(parts).strip()

    return str(content).strip()


def summarize_with_groq(title, body):
    if not GROQ_API_KEY:
        raise GroqAIError("Missing GROQ_API_KEY.", status_code=500)

    prompt = f"""
    Summarize this GitHub issue or PR:

    Title: {title}
    Description: {body}

    Give a short, clear explanation.
    """

    client = Groq(api_key=GROQ_API_KEY, timeout=20.0)
    retries = 1
    last_exc = None
    models_to_try = []
    for m in [GROQ_MODEL, "llama-3.3-70b-versatile", "llama-3.1-8b-instant"]:
        if m and m not in models_to_try:
            models_to_try.append(m)

    for model_name in models_to_try:
        for attempt in range(retries + 1):
            try:
                response = client.chat.completions.create(
                    model=model_name,
                    messages=[{"role": "user", "content": prompt}],
                )
                content = _extract_content(response)
                if not content:
                    raise GroqAIError("Groq API returned an empty response.", status_code=502)
                return content
            except GroqAIError:
                raise
            except Exception as exc:
                last_exc = exc
                message = str(exc).lower()
                model_gone = ("model_decommissioned" in message) or ("no longer supported" in message)

                if model_gone:
                    break

                if attempt < retries:
                    time.sleep(0.6)
                    continue
                break

    status_code = _status_from_exception(last_exc)
    raise GroqAIError(f"Groq API error: {last_exc}", status_code=status_code)
