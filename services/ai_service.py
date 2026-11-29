import json
import logging
import os

import requests


logger = logging.getLogger(__name__)
REQUEST_TIMEOUT_SECONDS = 8
MAX_SOURCE_CHARACTERS = 24000

STUDY_GUIDE_INSTRUCTIONS = (
    "Create a concise revision guide from the supplied academic PDF text. "
    "Return only a JSON object with exactly two keys: "
    '"summary" (an array of exactly 5 short revision bullet points) and '
    '"questions" (an array of exactly 3 likely VTU 10-mark exam questions). '
    "Do not invent facts that are not supported by the source."
)


class StudyGuideUnavailable(Exception):
    pass


def _parse_guide(content):
    content = content.strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[-1]
        if content.endswith("```"):
            content = content[:-3].strip()

    start = content.find("{")
    end = content.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Provider response did not contain a JSON object.")

    result = json.loads(content[start:end + 1])
    summary = result.get("summary")
    questions = result.get("questions")
    if isinstance(summary, str):
        summary = [line.strip(" -*\t") for line in summary.splitlines() if line.strip()]
    if isinstance(questions, str):
        questions = [line.strip(" -*\t") for line in questions.splitlines() if line.strip()]
    if not isinstance(summary, list) or not isinstance(questions, list):
        raise ValueError("Provider response is missing summary or questions arrays.")

    summary = [str(item).strip() for item in summary if str(item).strip()]
    questions = [str(item).strip() for item in questions if str(item).strip()]
    if len(summary) < 5 or len(questions) < 3:
        raise ValueError("Provider returned an incomplete study guide.")
    return {"summary": summary[:5], "questions": questions[:3]}


def _chat_completion(url, api_key, model, pdf_text):
    response = requests.post(
        url,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": STUDY_GUIDE_INSTRUCTIONS},
                {
                    "role": "user",
                    "content": pdf_text[:MAX_SOURCE_CHARACTERS],
                },
            ],
            "temperature": 0.3,
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return _parse_guide(content)


def _gemini_completion(api_key, pdf_text):
    response = requests.post(
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-2.5-flash:generateContent",
        params={"key": api_key},
        json={
            "system_instruction": {"parts": [{"text": STUDY_GUIDE_INSTRUCTIONS}]},
            "contents": [{"parts": [{"text": pdf_text[:MAX_SOURCE_CHARACTERS]}]}],
            "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
        },
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    content = response.json()["candidates"][0]["content"]["parts"][0]["text"]
    return _parse_guide(content)


def generate_study_guide(pdf_text):
    providers = [
        (
            "Groq",
            os.getenv("GROQ_API_KEY"),
            lambda key: _chat_completion(
                "https://api.groq.com/openai/v1/chat/completions",
                key,
                "llama-3.3-70b-versatile",
                pdf_text,
            ),
        ),
        (
            "Google AI Studio",
            os.getenv("GEMINI_API_KEY"),
            lambda key: _gemini_completion(key, pdf_text),
        ),
        (
            "OpenRouter",
            os.getenv("OPENROUTER_API_KEY"),
            lambda key: _chat_completion(
                "https://openrouter.ai/api/v1/chat/completions",
                key,
                "meta-llama/llama-3.3-70b-instruct:free",
                pdf_text,
            ),
        ),
    ]

    for provider_name, api_key, generate in providers:
        if not api_key:
            logger.warning("%s study-guide provider skipped: API key is not configured.", provider_name)
            continue
        try:
            guide = generate(api_key)
            guide["provider_used"] = provider_name
            return guide
        except Exception as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            reason = f"HTTP {status_code}" if status_code else type(exc).__name__
            logger.warning("%s study-guide provider failed (%s).", provider_name, reason)

    raise StudyGuideUnavailable(
        "No configured AI provider could generate the study guide. Check provider keys and try again."
    )
