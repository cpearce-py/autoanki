import json
import unittest
from unittest.mock import patch

from server import llm


VALID_CARD = {
    "french": "Je n'ai plus de café.",
    "vocab": [
        {"french": "ne plus", "english": "no longer", "note": ""},
        {"french": "le café", "english": "coffee", "note": "masculine"},
    ],
    "grammar": "Ne ... plus expresses that something is no longer true.",
    "register": "Natural in everyday conversation.",
    "image_prompt": "An empty coffee jar on a kitchen counter.",
}


class LlmTests(unittest.TestCase):
    def test_extract_json_ignores_thinking_fences_and_trailing_text(self):
        text = '<think>draft</think>```json\n{"french":"bonjour"}\n``` trailing {bad}'
        self.assertEqual(llm._extract_json(text), {"french": "bonjour"})

    @patch("server.llm._complete")
    def test_generate_card_retries_invalid_value_types(self, complete):
        invalid = dict(VALID_CARD, vocab="not a list")
        complete.side_effect = [json.dumps(invalid), json.dumps(VALID_CARD)]

        result = llm.generate_card("I ran out of coffee.")

        self.assertEqual(result["french"], VALID_CARD["french"])
        self.assertEqual(complete.call_count, 2)
        retry_messages = complete.call_args_list[1].args[0]
        self.assertEqual(retry_messages[-2]["role"], "assistant")
        self.assertIn("valid JSON", retry_messages[-1]["content"])

    @patch("server.llm._complete", return_value="{}")
    def test_generate_card_fails_after_two_invalid_responses(self, complete):
        with self.assertRaisesRegex(RuntimeError, "after 2 attempts"):
            llm.generate_card("Hello.")
        self.assertEqual(complete.call_count, 2)


if __name__ == "__main__":
    unittest.main()
