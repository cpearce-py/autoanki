"""Translation + card enrichment via any OpenAI-compatible chat API."""
import json
import re

import httpx
from openai import OpenAI
from pydantic import BaseModel, ConfigDict, Field

from . import config

SYSTEM_PROMPT = """You are a French teacher creating flashcard content for an English speaker.
Given an English sentence, respond with ONLY a JSON object (no markdown fences, no prose) with these keys:

- "french": a natural, idiomatic French translation of the sentence.
- "vocab": array of 2-5 objects for the most useful words/expressions in the French sentence,
  each {"french": "...", "english": "...", "note": "..."} where note covers gender,
  irregularities, or usage (empty string if nothing useful to say).
- "grammar": one or two short sentences explaining a grammar point the translation illustrates
  (tense choice, agreement, word order...). Plain text.
- "register": one short sentence on formality/usage — would a French speaker actually say this,
  and in what context? Plain text.
- "image_prompt": a one-sentence description of a simple, concrete illustration of the
  sentence's meaning, in English, suitable for an image generator. No text in the image.

Keep every field concise. The JSON must be valid."""

_client = OpenAI(
    base_url=config.LLM_BASE_URL,
    api_key=config.LLM_API_KEY,
    timeout=config.LLM_TIMEOUT,
)


class VocabItem(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True, extra="ignore")

    french: str = Field(min_length=1, max_length=200)
    english: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=300)


class CardContent(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True, extra="ignore")

    french: str = Field(min_length=1, max_length=1000)
    vocab: list[VocabItem] = Field(min_length=2, max_length=5)
    grammar: str = Field(max_length=1000)
    usage_register: str = Field(
        validation_alias="register", serialization_alias="register", max_length=500
    )
    image_prompt: str = Field(min_length=1, max_length=500)


def _extract_json(text: str) -> dict:
    # Thinking models (e.g. qwen) may wrap output in <think> blocks or code fences.
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    start = text.find("{")
    if start == -1:
        raise ValueError(f"no JSON object in LLM response: {text[:200]!r}")
    value, _ = json.JSONDecoder().raw_decode(text[start:])
    if not isinstance(value, dict):
        raise ValueError("LLM response was not a JSON object")
    return value


# Ollama's OpenAI-compatible endpoint can't turn off "thinking", which makes
# reasoning models take minutes per card. Its native API can, so use that path.
_IS_OLLAMA = "11434" in config.LLM_BASE_URL


def _complete(messages: list[dict]) -> str:
    if _IS_OLLAMA:
        native_url = config.LLM_BASE_URL.replace("/v1", "") + "/api/chat"
        r = httpx.post(
            native_url,
            json={
                "model": config.LLM_MODEL,
                "messages": messages,
                "stream": False,
                "think": False,
                "format": "json",
                "options": {
                    "temperature": 0.4,
                    "num_predict": config.LLM_MAX_OUTPUT_TOKENS,
                },
            },
            timeout=config.LLM_TIMEOUT,
        )
        r.raise_for_status()
        return r.json()["message"]["content"] or ""
    resp = _client.chat.completions.create(
        model=config.LLM_MODEL,
        messages=messages,
        temperature=0.4,
        max_tokens=config.LLM_MAX_OUTPUT_TOKENS,
    )
    return resp.choices[0].message.content or ""


def generate_card(sentence: str) -> dict:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": sentence},
    ]
    last_err = None
    for _ in range(2):
        text = ""
        try:
            text = _complete(messages)
            return CardContent.model_validate(_extract_json(text)).model_dump(by_alias=True)
        except ValueError as e:
            last_err = e
            messages.extend(
                [
                    {"role": "assistant", "content": text},
                    {
                        "role": "user",
                        "content": (
                            "Return the same answer again as one valid JSON object "
                            "with exactly the requested value types."
                        ),
                    },
                ]
            )
    raise RuntimeError(f"LLM returned unusable output after 2 attempts: {last_err}")
