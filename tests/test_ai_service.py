import os
import unittest
from unittest.mock import Mock, patch

import requests

from services import ai_service


class GroqModelTests(unittest.TestCase):
    def test_completion_sends_the_selected_model_and_environment_key(self):
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": "Generated content"}}]
        }

        with patch.dict(
            os.environ,
            {"GROQ_API_KEY": "test-groq-key"},
            clear=False,
        ), patch.object(ai_service.requests, "post", return_value=response) as post:
            result = ai_service._groq_completion(
                os.environ["GROQ_API_KEY"],
                "System prompt",
                [{"role": "user", "content": "Question"}],
                model=ai_service.GROQ_PRIMARY_MODEL,
            )

        self.assertEqual(result, "Generated content")
        self.assertEqual(
            post.call_args.kwargs["headers"]["Authorization"],
            "Bearer test-groq-key",
        )
        self.assertEqual(
            post.call_args.kwargs["json"]["model"],
            "openai/gpt-oss-120b",
        )

    @patch.dict(
        os.environ,
        {"GROQ_API_KEY": "test-groq-key", "GEMINI_API_KEY": ""},
        clear=False,
    )
    @patch.object(ai_service, "_gemini_completion")
    @patch.object(ai_service, "_groq_completion")
    def test_rate_limit_retries_once_with_fast_model(
        self, groq_completion, gemini_completion
    ):
        rate_limit_response = Mock(status_code=429)
        groq_completion.side_effect = [
            requests.HTTPError("rate limited", response=rate_limit_response),
            "Fallback content",
        ]

        result = ai_service._generate(
            "System prompt",
            [{"role": "user", "content": "Question"}],
        )

        self.assertEqual(result, "Fallback content")
        self.assertEqual(groq_completion.call_count, 2)
        self.assertEqual(
            [call.kwargs["model"] for call in groq_completion.call_args_list],
            [ai_service.GROQ_PRIMARY_MODEL, ai_service.GROQ_FAST_MODEL],
        )
        self.assertEqual(groq_completion.call_args_list[0].args[0], "test-groq-key")
        gemini_completion.assert_not_called()

    @patch.dict(
        os.environ,
        {"GROQ_API_KEY": "test-groq-key", "GEMINI_API_KEY": ""},
        clear=False,
    )
    @patch.object(ai_service, "_gemini_completion")
    @patch.object(ai_service, "_groq_completion")
    def test_timeout_retries_once_with_fast_model(
        self, groq_completion, gemini_completion
    ):
        groq_completion.side_effect = [
            requests.Timeout("request timed out"),
            "Fallback content",
        ]

        result = ai_service._generate(
            "System prompt",
            [{"role": "user", "content": "Question"}],
        )

        self.assertEqual(result, "Fallback content")
        self.assertEqual(groq_completion.call_count, 2)
        self.assertEqual(
            groq_completion.call_args_list[1].kwargs["model"],
            ai_service.GROQ_FAST_MODEL,
        )
        gemini_completion.assert_not_called()

    @patch.dict(
        os.environ,
        {"GROQ_API_KEY": "test-groq-key", "GEMINI_API_KEY": ""},
        clear=False,
    )
    @patch.object(ai_service, "_gemini_completion")
    @patch.object(ai_service, "_groq_completion")
    def test_failed_fast_retry_returns_friendly_unavailable_error(
        self, groq_completion, gemini_completion
    ):
        groq_completion.side_effect = [
            requests.Timeout("request timed out"),
            requests.Timeout("fallback timed out"),
        ]

        with self.assertRaisesRegex(
            ai_service.AIServiceUnavailable,
            "AI is unavailable right now",
        ):
            ai_service._generate(
                "System prompt",
                [{"role": "user", "content": "Question"}],
            )

        self.assertEqual(groq_completion.call_count, 2)
        gemini_completion.assert_not_called()

    @patch.object(ai_service, "_generate")
    def test_document_questions_use_fast_model(self, generate):
        generate.return_value = "Answer"

        result = ai_service.answer_question("Document text", "Question", [])

        self.assertEqual(result, "Answer")
        self.assertEqual(
            generate.call_args.kwargs["model"],
            ai_service.GROQ_FAST_MODEL,
        )


if __name__ == "__main__":
    unittest.main()
