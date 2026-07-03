import os
import time
import requests
from dotenv import load_dotenv
from tavily import TavilyClient
from app.utils.logger import logger

load_dotenv()

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
FALLBACK_MODELS = [
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemma-3-27b-it:free",
    "deepseek/deepseek-chat-v3.1:free",
]

_OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
if not _OPENROUTER_API_KEY:
    raise ValueError(
        "OPENROUTER_API_KEY is missing or empty. Set it in your .env file before starting the app."
    )


def _is_retryable_error(status_code: int, data: dict) -> bool:
    if status_code == 502:
        return True
    if "error" in data:
        msg = data["error"].get("message", "")
        code = data["error"].get("code", 0)
        if status_code == 429 or code == 429 or "resource exhausted" in msg.lower():
            return True
    return False


def _attempt_request(payload: dict, headers: dict) -> tuple[int, dict]:
    response = requests.post(OPENROUTER_BASE_URL, json=payload, headers=headers)
    return response.status_code, response.json()


def call_llm(
    system_prompt: str,
    messages: list,
    model: str | None = None,
    max_tokens: int = 2048,
    reasoning_enabled: bool = True,
) -> dict:
    headers = {
        "Authorization": f"Bearer {_OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
    }

    if model is not None:
        candidates = [model] + [m for m in FALLBACK_MODELS if m != model]
    else:
        candidates = list(FALLBACK_MODELS)

    tried: list[str] = []
    last_error_msg = ""

    for candidate in candidates:
        tried.append(candidate)
        payload = {
            "model": candidate,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system_prompt}] + messages,
            "reasoning": {"enabled": reasoning_enabled},
        }

        for attempt in range(1, 3):
            logger.info("Trying model %s attempt %d", candidate, attempt)
            try:
                status_code, data = _attempt_request(payload, headers)
            except requests.RequestException as e:
                raise RuntimeError(f"OpenRouter request error: {e}") from e

            if status_code == 200 and "error" not in data:
                if len(tried) > 1 or attempt > 1:
                    logger.info("Succeeded with model %s on attempt %d", candidate, attempt)
                return data

            if _is_retryable_error(status_code, data):
                last_error_msg = data.get("error", {}).get("message", str(status_code))
                logger.warning(
                    "Model %s attempt %d failed with retryable error: %s",
                    candidate,
                    attempt,
                    last_error_msg,
                )
                if attempt < 2:
                    logger.info("Waiting 5 seconds before retry...")
                    time.sleep(5)
                continue

            # Non-retryable — fail immediately.
            logger.error("OpenRouter returned a non-retryable error response: %s", data)
            if "error" in data:
                raise RuntimeError(f"OpenRouter error: {data['error']['message']}")
            raise RuntimeError(
                f"OpenRouter request failed with status {status_code}: {data}"
            )

        logger.warning("Model %s exhausted all attempts, falling back to next model.", candidate)

    raise RuntimeError(
        f"All models exhausted after trying: {tried}. Last error: {last_error_msg}"
    )


def extract_text_from_response(response: dict) -> str:
    return response["choices"][0]["message"]["content"]


def call_search(query: str, max_results: int = 5) -> list:
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise ValueError("TAVILY_API_KEY is not set")

    client = TavilyClient(api_key=api_key)
    results = client.search(query, max_results=max_results)
    return results.get("results", [])
