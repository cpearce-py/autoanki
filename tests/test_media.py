import base64
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from server import media


class MediaTests(unittest.TestCase):
    @patch("server.media.OpenAI")
    @patch("server.media.config.OPENAI_API_KEY", "test-key")
    @patch("server.media.config.IMAGE_PROVIDER", "openai")
    def test_openai_image_uses_recommended_low_cost_model(self, openai):
        client = MagicMock()
        openai.return_value = client
        client.images.generate.return_value = SimpleNamespace(
            data=[SimpleNamespace(b64_json=base64.b64encode(b"png").decode())]
        )

        result = media.fetch_image("An empty coffee cup")

        self.assertEqual(result, (b"png", "png"))
        client.images.generate.assert_called_once_with(
            model="gpt-image-2",
            prompt="An empty coffee cup",
            size="1024x1024",
            quality="low",
        )

    @patch("server.media.OpenAI")
    @patch("server.media.config.TTS_VOICE", "alloy")
    @patch("server.media.config.OPENAI_API_KEY", "test-key")
    @patch("server.media.config.TTS_PROVIDER", "openai")
    def test_openai_tts_uses_recommended_low_cost_model(self, openai):
        client = MagicMock()
        openai.return_value = client
        client.audio.speech.create.return_value = SimpleNamespace(content=b"mp3")

        result = media.fetch_audio("Bonjour")

        self.assertEqual(result, (b"mp3", "mp3"))
        client.audio.speech.create.assert_called_once_with(
            model="tts-1", voice="alloy", input="Bonjour"
        )


if __name__ == "__main__":
    unittest.main()
