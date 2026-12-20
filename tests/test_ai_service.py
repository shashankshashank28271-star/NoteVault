import json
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

    def test_gemini_completion_uses_current_configured_model(self):
        response = Mock()
        response.json.return_value = {
            "candidates": [{
                "content": {"parts": [{"text": "Generated content"}]},
            }],
        }

        with patch.dict(
            os.environ,
            {"GEMINI_MODEL": "gemini-3.8-flash"},
            clear=False,
        ), patch.object(ai_service.requests, "post", return_value=response) as post:
            result = ai_service._gemini_completion(
                "test-gemini-key",
                "System prompt",
                [{"role": "user", "content": "Question"}],
            )

        self.assertEqual(result, "Generated content")
        self.assertIn(
            "/models/gemini-3.8-flash:generateContent",
            post.call_args.args[0],
        )
        self.assertEqual(
            post.call_args.kwargs["headers"]["x-goog-api-key"],
            "test-gemini-key",
        )
        self.assertNotIn("params", post.call_args.kwargs)

    def test_openai_completion_uses_configured_chat_model(self):
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": "OpenAI response"}}]
        }

        with patch.object(ai_service.requests, "post", return_value=response) as post:
            result = ai_service._openai_completion(
                "test-openai-key",
                "System prompt",
                [{"role": "user", "content": "Question"}],
                model="gpt-test",
            )

        self.assertEqual(result, "OpenAI response")
        self.assertEqual(post.call_args.args[0], "https://api.openai.com/v1/chat/completions")
        self.assertEqual(post.call_args.kwargs["json"]["model"], "gpt-test")
        self.assertEqual(
            post.call_args.kwargs["headers"]["Authorization"],
            "Bearer test-openai-key",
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
            "temporarily unavailable|took too long",
        ):
            ai_service._generate(
                "System prompt",
                [{"role": "user", "content": "Question"}],
            )

        self.assertEqual(groq_completion.call_count, 2)
        gemini_completion.assert_not_called()

    @patch.dict(
        os.environ,
        {"GROQ_API_KEY": "test-groq-key", "GEMINI_API_KEY": "test-gemini-key"},
        clear=True,
    )
    @patch.object(ai_service, "_gemini_completion", return_value="Gemini response")
    @patch.object(ai_service, "_groq_completion")
    def test_invalid_groq_models_fall_through_to_gemini(
        self, groq_completion, gemini_completion
    ):
        invalid_model = Mock(status_code=404)
        groq_completion.side_effect = requests.HTTPError(
            "model not found", response=invalid_model
        )

        result = ai_service._generate(
            "System prompt",
            [{"role": "user", "content": "Question"}],
        )

        self.assertEqual(result, "Gemini response")
        self.assertEqual(groq_completion.call_count, 2)
        gemini_completion.assert_called_once_with(
            "test-gemini-key",
            "System prompt",
            [{"role": "user", "content": "Question"}],
        )

    @patch.dict(
        os.environ,
        {
            "GROQ_API_KEY": "test-groq-key",
            "GEMINI_API_KEY": "test-gemini-key",
            "OPENAI_API_KEY": "test-openai-key",
            "OPENAI_MODEL": "gpt-test",
        },
        clear=False,
    )
    @patch.object(ai_service, "_openai_completion", return_value="OpenAI response")
    @patch.object(ai_service, "_gemini_completion")
    @patch.object(ai_service, "_groq_completion")
    def test_openai_is_used_after_groq_and_gemini_fail(
        self,
        groq_completion,
        gemini_completion,
        openai_completion,
    ):
        groq_completion.side_effect = requests.Timeout("Groq timed out")
        gemini_completion.side_effect = requests.HTTPError(
            "Gemini rate limited",
            response=Mock(status_code=429),
        )

        result = ai_service._generate(
            "System prompt",
            [{"role": "user", "content": "Question"}],
        )

        self.assertEqual(result, "OpenAI response")
        self.assertTrue(groq_completion.called)
        gemini_completion.assert_called_once()
        openai_completion.assert_called_once()
        self.assertEqual(openai_completion.call_args.kwargs["model"], "gpt-test")

    @patch.dict(
        os.environ,
        {
            "GROQ_API_KEY": "test-groq-key",
            "GEMINI_API_KEY": "test-gemini-key",
            "OPENAI_API_KEY": "",
            "VERCEL": "1",
        },
        clear=False,
    )
    @patch.object(ai_service, "_gemini_completion", return_value="Gemini response")
    @patch.object(ai_service, "_groq_completion")
    def test_vercel_provider_failures_use_bounded_timeouts_and_fallback(
        self,
        groq_completion,
        gemini_completion,
    ):
        groq_completion.side_effect = requests.HTTPError(
            "rate limited",
            response=Mock(status_code=429),
        )

        result = ai_service._generate(
            "System prompt",
            [{"role": "user", "content": "Question"}],
        )

        self.assertEqual(result, "Gemini response")
        self.assertLessEqual(
            groq_completion.call_args.kwargs["timeout"],
            7.0,
        )
        self.assertLessEqual(
            gemini_completion.call_args.kwargs["timeout"],
            7.0,
        )

    @patch.dict(
        os.environ,
        {
            "GROQ_API_KEY": "test-groq-key",
            "GEMINI_API_KEY": "test-gemini-key",
            "OPENAI_API_KEY": "",
            "VERCEL": "1",
        },
        clear=False,
    )
    @patch.object(ai_service, "_gemini_completion", return_value="Gemini response")
    @patch.object(ai_service, "_groq_completion", side_effect=requests.Timeout("timed out"))
    def test_vercel_groq_timeout_falls_through_to_gemini(
        self,
        groq_completion,
        gemini_completion,
    ):
        result = ai_service._generate(
            "System prompt",
            [{"role": "user", "content": "Question"}],
        )

        self.assertEqual(result, "Gemini response")
        groq_completion.assert_called_once()
        self.assertLessEqual(groq_completion.call_args.kwargs["timeout"], 3.0)
        gemini_completion.assert_called_once()

    @patch.dict(os.environ, {}, clear=True)
    def test_missing_and_example_keys_return_configuration_error(self):
        with self.assertRaisesRegex(
            ai_service.AIServiceUnavailable,
            "not configured",
        ):
            ai_service._generate(
                "System prompt",
                [{"role": "user", "content": "Question"}],
            )

        with patch.dict(
            os.environ,
            {
                "GROQ_API_KEY": "your_groq_api_key_here",
                "GEMINI_API_KEY": "your_gemini_api_key_here",
            },
            clear=True,
        ):
            with self.assertRaisesRegex(
                ai_service.AIServiceUnavailable,
                "not configured",
            ):
                ai_service._generate(
                    "System prompt",
                    [{"role": "user", "content": "Question"}],
                )

    @patch.dict(
        os.environ,
        {"GROQ_API_KEY": "invalid-key", "GEMINI_API_KEY": ""},
        clear=True,
    )
    @patch.object(ai_service, "_gemini_completion")
    @patch.object(ai_service, "_groq_completion")
    def test_rejected_provider_key_returns_friendly_configuration_error(
        self, groq_completion, gemini_completion
    ):
        unauthorized = Mock(status_code=401)
        groq_completion.side_effect = requests.HTTPError(
            "unauthorized",
            response=unauthorized,
        )

        with self.assertRaisesRegex(
            ai_service.AIServiceUnavailable,
            "API key was rejected",
        ):
            ai_service._generate(
                "System prompt",
                [{"role": "user", "content": "Question"}],
            )

        groq_completion.assert_called_once()
        gemini_completion.assert_not_called()

    @patch.object(
        ai_service,
        "_generate",
        return_value=(
            "### Key Concepts\n- Study point\n\n"
            "### Important Details\n- Supporting detail"
        ),
    )
    def test_summary_requests_structured_key_concepts_and_formulas(self, generate):
        result = ai_service.generate_summary("Document with formulas")

        self.assertIn("Key Concepts", result)
        prompt = generate.call_args.args[0]
        self.assertIn("bullet", prompt)
        self.assertIn("Formulas & Equations", prompt)
        self.assertIn("only factual source", prompt)
        self.assertIn("do not infer", prompt)

    @patch.object(ai_service, "_generate", return_value="Unstructured response")
    def test_summary_rejects_unstructured_provider_response(self, _):
        with self.assertRaisesRegex(ValueError, "invalid summary"):
            ai_service.generate_summary("Document text")

    @patch.object(ai_service, "_generate")
    def test_mind_map_returns_normalized_hierarchical_json(self, generate):
        generate.return_value = json.dumps({
            "title": "Wave Motion",
            "branches": [
                {
                    "label": "Properties",
                    "items": [
                        {"label": "Frequency", "items": ["Measured in hertz"]},
                    ],
                },
                {
                    "label": "Equations",
                    "items": ["v = f lambda"],
                },
            ],
        })

        result = ai_service.generate_mind_map("Note text with wave equations")

        self.assertEqual(result["title"], "Wave Motion")
        self.assertEqual(
            result["branches"][0]["items"][0],
            {"label": "Frequency", "items": ["Measured in hertz"]},
        )
        self.assertEqual(
            result["branches"][1]["items"][0],
            {"label": "v = f lambda", "items": []},
        )
        self.assertIn(
            "only the supplied document",
            generate.call_args.args[0],
        )

    @patch.object(ai_service, "_generate", return_value='{"title":"Map","branches":[]}')
    def test_mind_map_rejects_empty_branch_structure(self, _):
        with self.assertRaisesRegex(ValueError, "invalid mind map"):
            ai_service.generate_mind_map("Note text")

    @patch.object(
        ai_service,
        "_generate",
        return_value=(
            "Flashcards:\n```json\n"
            + json.dumps([
                {"front": f"Question {index}", "back": f"Answer {index}"}
                for index in range(8)
            ])
            + "\n```"
        ),
    )
    def test_flashcards_safely_parse_fenced_json_and_normalize_legacy_fields(self, _):
        cards = ai_service.generate_flashcards("Document text")

        self.assertEqual(len(cards), 8)
        self.assertEqual(
            cards[0],
            {"question": "Question 0", "answer": "Answer 0"},
        )

    @patch.object(ai_service, "_generate", return_value="not valid JSON")
    def test_malformed_flashcards_return_a_clear_validation_error(self, _):
        with self.assertRaisesRegex(ValueError, "invalid flashcards"):
            ai_service.generate_flashcards("Document text")

    @patch.object(ai_service, "_generate")
    def test_document_questions_use_fast_model(self, generate):
        generate.return_value = "Answer"
        history = [
            {"role": "user", "content": "Previous question"},
            {"role": "assistant", "content": "Previous answer"},
        ]

        result = ai_service.answer_question(
            "Document text",
            "Question",
            history,
        )

        self.assertEqual(result, "Answer")
        self.assertEqual(
            generate.call_args.kwargs["model"],
            ai_service.GROQ_FAST_MODEL,
        )
        self.assertIn("only with claims directly supported", generate.call_args.args[0])
        self.assertIn("not provide enough information", generate.call_args.args[0])
        self.assertEqual(generate.call_args.args[1][:2], history)
        self.assertIn("Document text", generate.call_args.args[1][-1]["content"])
        self.assertIn("Student question:\nQuestion", generate.call_args.args[1][-1]["content"])


if __name__ == "__main__":
    unittest.main()
