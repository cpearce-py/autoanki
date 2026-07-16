import unittest
from unittest.mock import patch

from server import anki


class AnkiTests(unittest.TestCase):
    @patch("server.anki._invoke", return_value=None)
    def test_store_media_rejects_empty_filename(self, invoke):
        with self.assertRaisesRegex(RuntimeError, "returned no filename"):
            anki.store_media("image.png", b"image")

    @patch("server.anki.ensure_setup")
    @patch("server.anki._invoke")
    def test_successful_add_is_not_reported_as_failed_if_deck_move_fails(
        self, invoke, ensure_setup
    ):
        invoke.side_effect = [123, [456], RuntimeError("move failed")]

        with self.assertLogs("server.anki", level="ERROR"):
            note_id = anki.add_note({"English": "Hello"})

        self.assertEqual(note_id, 123)
        ensure_setup.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
