"""Apertus through the OpenAI-compatible gateway, with retries and a disk cache.

The cache key is the model, the messages and the options. Running the pipeline again reads
the same answers from cache/, so the submission is reproducible without calling the model.
"""

import hashlib
import json
import time

import httpx

from . import config

_client = httpx.Client(timeout=180, headers={"Authorization": f"Bearer {config.LLM_API_KEY}"})


def chat(messages, model=None, max_tokens=1200, temperature=0.0, json_mode=True, use_cache=True):
    model = model or config.LLM_NAME
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    path = config.CACHE / "llm" / f"{key}.json"
    if use_cache and path.exists():
        return json.loads(path.read_text())["text"]
    last = None
    for attempt in range(5):
        try:
            response = _client.post(f"{config.LLM_BASE_URL}/chat/completions", json=body)
            if response.status_code in (429, 500, 502, 503, 504):
                last = f"HTTP {response.status_code}: {response.text[:200]}"
                time.sleep(2**attempt)
                continue
            response.raise_for_status()
            text = response.json()["choices"][0]["message"].get("content") or ""
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"model": model, "text": text}, ensure_ascii=False))
            return text
        except httpx.HTTPError as error:
            last = str(error)
            time.sleep(2**attempt)
    raise RuntimeError(f"Model call failed after retries: {last}")
