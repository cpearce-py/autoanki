"""App configuration, loaded from .env / environment variables."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# LLM — any OpenAI-compatible endpoint (OpenAI, Ollama, Anthropic compat layer)
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "ollama")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3.5:latest")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "300"))
LLM_MAX_OUTPUT_TOKENS = int(os.getenv("LLM_MAX_OUTPUT_TOKENS", "800"))

# Image generation: "none", "openai" (gpt-image-2), or "pexels" (stock photos)
IMAGE_PROVIDER = os.getenv("IMAGE_PROVIDER", "none")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")

# Text-to-speech for the French sentence: "none" or "openai" (tts-1)
TTS_PROVIDER = os.getenv("TTS_PROVIDER", "none")
TTS_VOICE = os.getenv("TTS_VOICE", "alloy")

# Anki
ANKI_URL = os.getenv("ANKI_URL", "http://localhost:8765")
ANKI_DECK = os.getenv("ANKI_DECK", "French")
ANKI_MODEL_NAME = "French Sentence"

# Where preview media (images/audio awaiting approval) is kept
PREVIEW_DIR = ROOT / ".previews"
PREVIEW_DIR.mkdir(exist_ok=True)
PREVIEW_TTL_SECONDS = int(os.getenv("PREVIEW_TTL_SECONDS", "3600"))
