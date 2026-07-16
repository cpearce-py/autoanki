import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import call, patch

from fastapi.testclient import TestClient

from server import main
from tests.test_llm import VALID_CARD


class MainTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.preview_dir_patch = patch(
            "server.main.config.PREVIEW_DIR", Path(self.temp_dir.name)
        )
        self.preview_dir_patch.start()
        main._previews.clear()
        self.client = TestClient(main.app)

    def tearDown(self):
        main._previews.clear()
        self.preview_dir_patch.stop()
        self.temp_dir.cleanup()

    def test_sentence_length_is_limited(self):
        response = self.client.post("/api/preview", json={"sentence": "x" * 1001})
        self.assertEqual(response.status_code, 422)

    @patch("server.main.media.fetch_audio", side_effect=RuntimeError("tts secret"))
    @patch("server.main.media.fetch_image", side_effect=RuntimeError("image secret"))
    @patch("server.main.llm.generate_card", return_value=VALID_CARD)
    @patch("server.main.anki.is_duplicate", return_value=False)
    def test_media_failures_are_visible_but_do_not_fail_preview(
        self, is_duplicate, generate_card, fetch_image, fetch_audio
    ):
        with self.assertLogs("server.main", level="ERROR"):
            response = self.client.post(
                "/api/preview", json={"sentence": "I ran out of coffee."}
            )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIsNone(data["image_url"])
        self.assertIsNone(data["audio_url"])
        self.assertEqual(len(data["warnings"]), 2)
        self.assertNotIn("secret", " ".join(data["warnings"]))

    def test_discard_removes_preview_and_local_media(self):
        image = Path(self.temp_dir.name) / "preview.png"
        image.write_bytes(b"image")
        main._previews["preview"] = {
            "image_name": image.name,
            "audio_name": None,
            "created_at": time.time(),
        }

        response = self.client.post("/api/discard", json={"preview_id": "preview"})

        self.assertEqual(response.json(), {"discarded": True})
        self.assertFalse(image.exists())
        self.assertNotIn("preview", main._previews)

    @patch("server.main.anki.delete_media")
    @patch("server.main.anki.add_note", side_effect=RuntimeError("add failed"))
    @patch("server.main.anki.store_media", side_effect=["stored.png", "stored.mp3"])
    def test_add_failure_rolls_back_stored_media(
        self, store_media, add_note, delete_media
    ):
        image = Path(self.temp_dir.name) / "preview.png"
        audio = Path(self.temp_dir.name) / "preview.mp3"
        image.write_bytes(b"image")
        audio.write_bytes(b"audio")
        main._previews["preview"] = {
            "english": "Hello",
            "french": "Bonjour",
            "notes_html": "",
            "image_name": image.name,
            "audio_name": audio.name,
            "created_at": time.time(),
        }

        response = self.client.post("/api/add", json={"preview_id": "preview"})

        self.assertEqual(response.status_code, 502)
        self.assertEqual(
            delete_media.call_args_list, [call("stored.mp3"), call("stored.png")]
        )
        self.assertIn("preview", main._previews)
        self.assertTrue(image.exists())
        self.assertTrue(audio.exists())

    @patch("server.main.media.fetch_audio")
    @patch("server.main.media.fetch_image")
    @patch("server.main.llm.generate_card")
    @patch("server.main.anki.is_duplicate", return_value=True)
    def test_duplicate_returns_before_llm_or_media_requests(
        self, is_duplicate, generate_card, fetch_image, fetch_audio
    ):
        response = self.client.post(
            "/api/preview", json={"sentence": "I ran out of coffee."}
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json()["detail"], "This sentence already exists in the deck."
        )
        generate_card.assert_not_called()
        fetch_image.assert_not_called()
        fetch_audio.assert_not_called()


if __name__ == "__main__":
    unittest.main()
