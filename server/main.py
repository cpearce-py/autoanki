"""FastAPI app: preview a card, then commit it to Anki on approval."""
import html
import logging
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import anki, config, llm, media

app = FastAPI(title="anki-cards")
logger = logging.getLogger(__name__)

# Previews awaiting approval, keyed by preview id. In-memory is fine: single
# user, and an unapproved preview is worthless after a restart anyway.
_previews: dict[str, dict] = {}


class SentenceIn(BaseModel):
    sentence: str = Field(min_length=1, max_length=1000)


class PreviewIn(BaseModel):
    preview_id: str


def _discard_preview(preview_id: str) -> bool:
    preview = _previews.pop(preview_id, None)
    if not preview:
        return False
    for key in ("image_name", "audio_name"):
        if preview.get(key):
            (config.PREVIEW_DIR / preview[key]).unlink(missing_ok=True)
    return True


def _cleanup_expired_previews() -> None:
    cutoff = time.time() - config.PREVIEW_TTL_SECONDS
    for preview_id, preview in list(_previews.items()):
        if preview.get("created_at", 0) < cutoff:
            _discard_preview(preview_id)

    for path in config.PREVIEW_DIR.iterdir():
        if path.is_file() and path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)


def _notes_html(card: dict) -> str:
    parts = []
    vocab_items = [
        f"<li><b>{html.escape(v.get('french', ''))}</b> — {html.escape(v.get('english', ''))}"
        + (f" <i>({html.escape(v['note'])})</i>" if v.get("note") else "")
        + "</li>"
        for v in card["vocab"]
        if isinstance(v, dict)
    ]
    if vocab_items:
        parts.append("<ul>" + "".join(vocab_items) + "</ul>")
    if card.get("grammar"):
        parts.append(f"<p><b>Grammar:</b> {html.escape(str(card['grammar']))}</p>")
    if card.get("register"):
        parts.append(f"<p><b>Usage:</b> {html.escape(str(card['register']))}</p>")
    return "".join(parts)


@app.get("/api/health")
def health():
    try:
        anki._invoke("version")
        anki_ok, anki_error = True, None
    except Exception as e:
        anki_ok, anki_error = False, str(e)
    return {
        "anki_ok": anki_ok,
        "anki_error": anki_error,
        "llm_model": config.LLM_MODEL,
        "llm_base_url": config.LLM_BASE_URL,
        "image_provider": config.IMAGE_PROVIDER,
        "tts_provider": config.TTS_PROVIDER,
        "deck": config.ANKI_DECK,
    }


@app.post("/api/preview")
def preview(body: SentenceIn):
    _cleanup_expired_previews()
    sentence = body.sentence.strip()
    if not sentence:
        raise HTTPException(400, "Empty sentence.")

    try:
        duplicate = anki.is_duplicate(sentence)
    except anki.AnkiUnavailable as e:
        raise HTTPException(503, str(e))

    try:
        card = llm.generate_card(sentence)
    except Exception as e:
        raise HTTPException(502, f"Translation failed: {e}")

    pid = uuid.uuid4().hex
    image_name = audio_name = None
    warnings = []

    try:
        img = media.fetch_image(card["image_prompt"])
    except Exception:
        logger.exception("Image generation failed for preview %s", pid)
        warnings.append("Image generation failed; the card will be text-only.")
        img = None  # a card without a picture beats a failed card
    if img:
        image_name = f"{pid}.{img[1]}"
        (config.PREVIEW_DIR / image_name).write_bytes(img[0])

    try:
        audio = media.fetch_audio(card["french"])
    except Exception:
        logger.exception("Audio generation failed for preview %s", pid)
        warnings.append(
            "Audio generation failed; the card will have no pronunciation audio."
        )
        audio = None
    if audio:
        audio_name = f"{pid}.{audio[1]}"
        (config.PREVIEW_DIR / audio_name).write_bytes(audio[0])

    _previews[pid] = {
        "english": sentence,
        "french": card["french"],
        "notes_html": _notes_html(card),
        "image_name": image_name,
        "audio_name": audio_name,
        "duplicate": duplicate,
        "created_at": time.time(),
    }
    return {
        "preview_id": pid,
        "english": sentence,
        "french": card["french"],
        "notes_html": _previews[pid]["notes_html"],
        "image_url": f"/media/{image_name}" if image_name else None,
        "audio_url": f"/media/{audio_name}" if audio_name else None,
        "duplicate": duplicate,
        "warnings": warnings,
    }


@app.post("/api/discard")
def discard(body: PreviewIn):
    return {"discarded": _discard_preview(body.preview_id)}


@app.post("/api/add")
def add(body: PreviewIn):
    _cleanup_expired_previews()
    p = _previews.get(body.preview_id)
    if not p:
        raise HTTPException(404, "Preview expired — submit the sentence again.")
    if p.get("duplicate"):
        raise HTTPException(409, "This sentence already exists in the deck.")

    picture_field = audio_field = ""
    stored_media = []
    try:
        if p["image_name"]:
            stored = anki.store_media(
                f"ankicards-{p['image_name']}",
                (config.PREVIEW_DIR / p["image_name"]).read_bytes(),
            )
            stored_media.append(stored)
            picture_field = f'<img src="{stored}">'
        if p["audio_name"]:
            stored = anki.store_media(
                f"ankicards-{p['audio_name']}",
                (config.PREVIEW_DIR / p["audio_name"]).read_bytes(),
            )
            stored_media.append(stored)
            audio_field = f"[sound:{stored}]"

        note_id = anki.add_note(
            {
                "English": p["english"],
                "French": p["french"],
                "Picture": picture_field,
                "Notes": p["notes_html"],
                "Audio": audio_field,
            }
        )
    except Exception as e:
        for filename in reversed(stored_media):
            try:
                anki.delete_media(filename)
            except Exception:
                logger.exception("Could not roll back Anki media %s", filename)
        if isinstance(e, anki.AnkiUnavailable):
            raise HTTPException(503, str(e)) from e
        if isinstance(e, RuntimeError):
            raise HTTPException(502, str(e)) from e
        logger.exception("Unexpected failure while adding preview %s", body.preview_id)
        raise HTTPException(500, "Could not add the card.") from e

    _discard_preview(body.preview_id)
    return {"note_id": note_id, "deck": config.ANKI_DECK}


@app.get("/media/{filename}")
def preview_media(filename: str):
    path = (config.PREVIEW_DIR / filename).resolve()
    if path.parent != config.PREVIEW_DIR.resolve() or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


@app.get("/")
def index():
    return FileResponse(Path(__file__).resolve().parent.parent / "static" / "index.html")
