"""AnkiConnect client: note type setup, duplicate check, note creation."""
import base64
import logging

import httpx

from . import config

logger = logging.getLogger(__name__)


class AnkiUnavailable(Exception):
    pass


def _invoke(action: str, **params):
    try:
        r = httpx.post(
            config.ANKI_URL,
            json={"action": action, "version": 6, "params": params},
            timeout=15,
        )
        r.raise_for_status()
        data = r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise AnkiUnavailable(
            "Can't get a valid response from Anki. Make sure the app is running "
            "with the AnkiConnect add-on."
        ) from e
    if not isinstance(data, dict):
        raise AnkiUnavailable("AnkiConnect returned an invalid response.")
    if data.get("error"):
        raise RuntimeError(f"AnkiConnect {action}: {data['error']}")
    return data.get("result")


CARD_CSS = """
.card { font-family: -apple-system, "Segoe UI", sans-serif; font-size: 22px;
        text-align: center; color: #1a1a1a; background-color: #fbfaf8; padding: 12px; }
.english { font-size: 22px; }
.french { font-size: 26px; font-weight: 600; color: #1d3557; }
img { max-width: 90%; max-height: 320px; border-radius: 10px; margin-top: 10px; }
.notes { font-size: 15px; text-align: left; color: #444; margin: 16px auto 0;
         max-width: 480px; line-height: 1.45; }
.notes b { color: #1d3557; }
.nightMode .card { color: #eee; background-color: #2f2f31; }
.nightMode .french { color: #a8c5ff; }
.nightMode .notes { color: #bbb; }
.nightMode .notes b { color: #a8c5ff; }
"""

FRONT_TEMPLATE = '<div class="english">{{English}}</div>'
BACK_TEMPLATE = """{{FrontSide}}
<hr id="answer">
<div class="french">{{French}}</div>
{{Audio}}
{{#Picture}}<div>{{Picture}}</div>{{/Picture}}
{{#Notes}}<div class="notes">{{Notes}}</div>{{/Notes}}"""


def ensure_setup():
    """Create the deck and note type if they don't exist yet."""
    if config.ANKI_DECK not in _invoke("deckNames"):
        _invoke("createDeck", deck=config.ANKI_DECK)
    if config.ANKI_MODEL_NAME not in _invoke("modelNames"):
        _invoke(
            "createModel",
            modelName=config.ANKI_MODEL_NAME,
            inOrderFields=["English", "French", "Picture", "Notes", "Audio"],
            css=CARD_CSS,
            cardTemplates=[
                {"Name": "English → French", "Front": FRONT_TEMPLATE, "Back": BACK_TEMPLATE}
            ],
        )


def _note_payload(fields: dict) -> dict:
    return {
        "deckName": config.ANKI_DECK,
        "modelName": config.ANKI_MODEL_NAME,
        "fields": fields,
        "options": {"allowDuplicate": False, "duplicateScope": "deck"},
    }


def is_duplicate(english: str) -> bool:
    ensure_setup()
    fields = {"English": english, "French": "-", "Picture": "", "Notes": "", "Audio": ""}
    result = _invoke("canAddNotes", notes=[_note_payload(fields)])
    return not result[0]


def store_media(filename: str, data: bytes) -> str:
    """Store bytes in Anki's media collection; returns the actual stored filename."""
    stored = _invoke(
        "storeMediaFile", filename=filename, data=base64.b64encode(data).decode()
    )
    if not stored:
        raise RuntimeError("AnkiConnect storeMediaFile returned no filename.")
    return stored


def delete_media(filename: str):
    """Remove a previously stored file, used to roll back a failed note add."""
    _invoke("deleteMediaFile", filename=filename)


def add_note(fields: dict) -> int:
    ensure_setup()
    note_id = _invoke("addNote", note=_note_payload(fields))
    if not note_id:
        raise RuntimeError("AnkiConnect addNote returned no note id.")
    # Some Anki versions ignore deckName on addNote and file the card in the
    # notetype's last-used deck; move the cards explicitly to be safe.
    # The note already exists after addNote succeeds, so a move failure must not
    # be reported as an add failure (which could encourage a duplicate retry).
    try:
        cards = _invoke("findCards", query=f"nid:{note_id}")
        if cards:
            _invoke("changeDeck", cards=cards, deck=config.ANKI_DECK)
    except Exception:
        logger.exception(
            "Note %s was added but could not be moved to %s",
            note_id,
            config.ANKI_DECK,
        )
    return note_id
