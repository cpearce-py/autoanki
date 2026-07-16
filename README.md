>[!WARNING]
>In case it's not painfully obvious. This was entirely vibe coded.
>Use at your own risk.

# anki-cards

Type an English sentence in a web page, get a French Anki card — translation,
vocab/grammar/usage notes, optional picture and audio — added straight into
your Anki deck via [AnkiConnect](https://foosoft.net/projects/anki-connect/).

## Run it

1. Start **Anki** (the AnkiConnect add-on must be installed — it is, add-on id `2055492159`).
2. Start the server:

   ```sh
   .venv/bin/uvicorn server.main:app --port 8000
   ```

3. Open <http://localhost:8000>, type a sentence, click **Translate**,
   review the card, click **Add to deck**. Cards land in the **French** deck
   using the **French Sentence** note type (both are created automatically).

## Configuration (`.env`)

The LLM works with **any OpenAI-compatible endpoint** — Ollama (default, free,
local), OpenAI, or Anthropic's compatibility layer. See `.env.example` for the
three ready-made blocks; switching providers is just a matter of changing
`LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL`.

Images (`IMAGE_PROVIDER=openai|pexels`) and French TTS audio
(`TTS_PROVIDER=openai`) are off by default and need an API key; without them
cards are simply created text-only.

## Implementation notes

- **Ollama fast path:** when `LLM_BASE_URL` points at Ollama, the backend uses
  Ollama's native `/api/chat` with `think: false` — reasoning models like qwen
  otherwise spend minutes thinking per card (~20 s vs ~4 min on qwen3.5).
- **Deck placement:** recent Anki versions ignore `deckName` in AnkiConnect's
  `addNote`, so the backend explicitly moves new cards with `changeDeck`.
- **Duplicates** are detected on the English field before any LLM or media API
  request is made.
- Preview media lives in `.previews/` until you approve the card, then it's
  stored into Anki's media collection and deleted locally. Abandoned previews
  are discarded by the browser or cleaned up after an hour.
