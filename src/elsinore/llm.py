"""OpenAI-compatible Apertus client. Only successful JSON objects enter the cache."""

import hashlib
import json
import os
import threading
import time
from collections import Counter
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

from . import config
from .storage import write_atomic

_client = httpx.Client(timeout=float(os.getenv("LLM_TIMEOUT", "120")))
_locks = [threading.Lock() for _ in range(128)]
_stats_lock = threading.Lock()
_stats = Counter()


def count(**increments: int) -> None:
    with _stats_lock:
        _stats.update(increments)


def stats() -> dict:
    with _stats_lock:
        return dict(_stats)


def retry_delay(header: str | None, attempt: int) -> float:
    try:
        delay = float(header)
    except (TypeError, ValueError):
        try:
            delay = (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds()
        except (TypeError, ValueError, OverflowError):
            delay = 0
    return max(2**attempt, delay)


def valid_object(text, expected):
    parsed = json.loads(text)
    return isinstance(parsed, dict) and (not expected or bool(set(parsed) & set(expected)))


def chat(
    messages,
    model=None,
    max_tokens=1200,
    temperature=0.0,
    json_mode=True,
    use_cache=True,
    expected=(),
):
    body = {
        "model": model or config.LLM_NAME,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    key = hashlib.sha256(
        json.dumps([config.LLM_BASE_URL, body], sort_keys=True).encode()
    ).hexdigest()
    path = config.CACHE / "llm" / f"{key}.json"
    with _locks[int(key[:4], 16) % len(_locks)]:
        if use_cache and path.exists():
            try:
                cached = json.loads(path.read_text())["text"]
                if not json_mode or valid_object(cached, expected):
                    count(cache_hits=1)
                    return cached
            except (ValueError, KeyError, TypeError):
                pass
        if not config.LLM_API_KEY:
            raise RuntimeError("LLM_API_KEY is missing in .env")
        for attempt in range(4):
            delay = 2**attempt
            try:
                count(requests=1)
                response = _client.post(
                    f"{config.LLM_BASE_URL}/chat/completions",
                    json=body,
                    headers={"Authorization": f"Bearer {config.LLM_API_KEY}"},
                )
                if response.status_code in (408, 429, 500, 502, 503, 504):
                    delay = retry_delay(response.headers.get("Retry-After"), attempt)
                    reason = f"HTTP {response.status_code}"
                else:
                    response.raise_for_status()
                    obj = response.json()
                    usage = obj.get("usage") or {}
                    count(
                        **{
                            k: usage[k]
                            for k in ("prompt_tokens", "completion_tokens", "total_tokens")
                            if isinstance(usage.get(k), int)
                        }
                    )
                    answer = obj["choices"][0]["message"]["content"]
                    if json_mode:
                        answer = answer.strip().removeprefix("```json").removesuffix("```").strip()
                        if not valid_object(answer, expected):
                            raise ValueError("Expected JSON object")
                    if use_cache:
                        write_atomic(path, json.dumps({"text": answer, "usage": usage}))
                    return answer
            except httpx.TransportError as error:
                reason = type(error).__name__
            except (ValueError, IndexError, TypeError, KeyError, AttributeError):
                count(parse_failures=1)
                reason = "invalid completion"
            if attempt < 3 and delay <= 120:
                time.sleep(delay)
            else:
                break
        raise RuntimeError(f"Apertus request failed ({reason})")


def preflight(model: str | None) -> None:
    answer = chat(
        [{"role": "user", "content": 'Return the JSON object {"ok":true}.'}],
        model=model,
        max_tokens=32,
        use_cache=False,
    )
    if json.loads(answer).get("ok") is not True:
        raise ValueError("Unexpected response to gateway preflight")
