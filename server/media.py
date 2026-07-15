"""Optional image generation / stock photo lookup and TTS audio."""
import base64

import httpx
from openai import OpenAI

from . import config


def fetch_image(image_prompt: str) -> tuple[bytes, str] | None:
    """Returns (bytes, extension) or None if no provider configured / lookup failed."""
    if config.IMAGE_PROVIDER == "openai" and config.OPENAI_API_KEY:
        client = OpenAI(api_key=config.OPENAI_API_KEY)
        resp = client.images.generate(
            model="gpt-image-1", prompt=image_prompt, size="1024x1024", quality="low"
        )
        return base64.b64decode(resp.data[0].b64_json), "png"

    if config.IMAGE_PROVIDER == "pexels" and config.PEXELS_API_KEY:
        r = httpx.get(
            "https://api.pexels.com/v1/search",
            params={"query": image_prompt, "per_page": 1},
            headers={"Authorization": config.PEXELS_API_KEY},
            timeout=20,
        )
        photos = r.json().get("photos") or []
        if not photos:
            return None
        img = httpx.get(photos[0]["src"]["medium"], timeout=20)
        return img.content, "jpg"

    return None


def fetch_audio(french: str) -> tuple[bytes, str] | None:
    """French TTS. Returns (bytes, extension) or None if not configured."""
    if config.TTS_PROVIDER == "openai" and config.OPENAI_API_KEY:
        client = OpenAI(api_key=config.OPENAI_API_KEY)
        resp = client.audio.speech.create(
            model="gpt-4o-mini-tts",
            voice=config.TTS_VOICE,
            input=french,
            instructions="Speak in clear, natural French.",
        )
        return resp.content, "mp3"
    return None
