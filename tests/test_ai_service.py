import base64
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
        self.assertIn("response_validator", generate.call_args.kwargs)

    def test_summary_parser_accepts_fenced_json_and_returns_markdown(self):
        response = (
            "```json\n"
            + json.dumps({
                "summary": (
                    "### Key Concepts\n- Main concept\n\n"
                    "### Important Details\n- Supporting detail"
                )
            })
            + "\n```"
        )

        result = ai_service._normalize_summary_response(response)

        self.assertIn("### Key Concepts", result)
        self.assertIn("### Important Details", result)

    def test_summary_parser_accepts_clean_plain_text_fallback(self):
        response = (
            "The document explains how waves transfer energy without "
            "transporting matter."
        )

        result = ai_service._normalize_summary_response(response)

        self.assertEqual(result, response)
        self.assertTrue(ai_service.is_structured_summary(result))

    def test_summary_parser_rejects_empty_or_unusable_output(self):
        with self.assertRaisesRegex(ValueError, "invalid summary"):
            ai_service._normalize_summary_response("Unstructured response")

    @patch.dict(
        os.environ,
        {
            "GROQ_API_KEY": "test-groq-key",
            "GEMINI_API_KEY": "test-gemini-key",
            "OPENAI_API_KEY": "",
        },
        clear=True,
    )
    @patch.object(
        ai_service,
        "_gemini_completion",
        return_value=(
            '```json\n{"summary":"### Key Concepts\\n- Main concept\\n\\n'
            '### Important Details\\n- Supporting detail"}\n```'
        ),
    )
    @patch.object(
        ai_service,
        "_groq_completion",
        return_value=ai_service._ProviderResponse("{}", "Groq", 200),
    )
    def test_invalid_groq_summary_falls_back_to_gemini_and_logs_raw_output(
        self,
        groq_completion,
        gemini_completion,
    ):
        with self.assertLogs(ai_service.logger, level="WARNING") as captured:
            result = ai_service.generate_summary("Document text")

        self.assertIn("Key Concepts", result)
        groq_completion.assert_called_once()
        gemini_completion.assert_called_once()
        self.assertIn("provider=Groq status=200", captured.output[0])
        self.assertIn("raw_output='{}'", captured.output[0])

    @patch.dict(
        os.environ,
        {
            "AI_PRIMARY_PROVIDER": "gemini",
            "GROQ_API_KEY": "test-groq-key",
            "GEMINI_API_KEY": "test-gemini-key",
            "OPENAI_API_KEY": "",
        },
        clear=True,
    )
    @patch.object(ai_service, "_gemini_completion")
    @patch.object(ai_service, "_groq_completion")
    def test_invalid_gemini_summary_falls_back_to_groq(
        self,
        groq_completion,
        gemini_completion,
    ):
        calls = []

        def invalid_gemini(*args, **kwargs):
            calls.append("Gemini")
            return ai_service._ProviderResponse("{}", "Gemini", 200)

        def valid_groq(*args, **kwargs):
            calls.append("Groq")
            return (
                "### Key Concepts\n- Main concept\n\n"
                "### Important Details\n- Supporting detail"
            )

        gemini_completion.side_effect = invalid_gemini
        groq_completion.side_effect = valid_groq

        result = ai_service.generate_summary("Document text")

        self.assertIn("Key Concepts", result)
        self.assertEqual(calls, ["Gemini", "Groq"])

    @patch.dict(
        os.environ,
        {
            "GROQ_API_KEY": "test-groq-key",
            "GEMINI_API_KEY": "test-gemini-key",
            "OPENAI_API_KEY": "",
        },
        clear=True,
    )
    @patch.object(ai_service, "_gemini_completion", return_value="{}")
    @patch.object(ai_service, "_groq_completion", return_value="{}")
    def test_both_invalid_summary_providers_return_clear_service_error(
        self,
        _groq_completion,
        _gemini_completion,
    ):
        with self.assertRaisesRegex(
            ai_service.AIServiceUnavailable,
            "temporarily unavailable",
        ):
            ai_service.generate_summary("Document text")

    def test_summary_source_truncation_ends_at_a_word_boundary(self):
        with patch.object(ai_service, "MAX_SOURCE_CHARACTERS", 30):
            result = ai_service._truncate_source_text(
                "Alpha section.\n\nBeta details here. " * 4
            )

        self.assertLessEqual(len(result), 30)
        self.assertFalse(result.endswith(" "))
        self.assertTrue(result.endswith("details"))

    @patch.object(ai_service, "_generate")
    def test_mind_map_returns_normalized_shallow_json_and_provider_options(
        self,
        generate,
    ):
        generate.return_value = json.dumps({
            "title": "Wave Motion",
            "branches": [
                {
                    "label": "Properties",
                    "items": ["Frequency", "Amplitude", "Wavelength"],
                },
                {
                    "label": "Equations",
                    "items": ["Wave speed", "Frequency relation"],
                },
            ],
        })

        result = ai_service.generate_mind_map("Note text with wave equations")

        self.assertEqual(result["title"], "Wave Motion")
        self.assertEqual(
            result["branches"][0]["items"][0],
            {"label": "Frequency", "items": []},
        )
        self.assertEqual(
            result["branches"][1]["items"][0],
            {"label": "Wave speed", "items": []},
        )
        self.assertIn(
            "only the supplied document",
            generate.call_args.args[0],
        )
        self.assertIn("2 to 4 short sub-nodes", generate.call_args.args[0])
        self.assertEqual(
            generate.call_args.kwargs,
            {
                "response_validator": ai_service.normalize_mind_map,
                "primary_provider": "Groq",
                "provider_timeout_seconds": 20,
                "total_timeout_seconds": 45,
            },
        )

    @patch.object(ai_service, "_generate", return_value=json.dumps({
        "title": "Map",
        "branches": [
            {"label": f"Branch {index}", "items": ["First", "Second"]}
            for index in range(2)
        ],
    }))
    def test_mind_map_truncates_source_to_10000_characters(self, generate):
        ai_service.generate_mind_map("Source word. " * 1200)

        source = generate.call_args.args[1][0]["content"]
        self.assertLessEqual(len(source), 10000)
        self.assertFalse(source.endswith(" "))

    def test_mind_map_fails_over_from_groq_timeout_to_gemini(self):
        with (
            patch.dict(
                os.environ,
                {
                    "GROQ_API_KEY": "test-groq-key",
                    "GEMINI_API_KEY": "test-gemini-key",
                    "OPENAI_API_KEY": "",
                    "AI_PRIMARY_PROVIDER": "gemini",
                },
                clear=True,
            ),
            patch.object(
                ai_service,
                "_groq_completion",
                side_effect=requests.Timeout("Groq timed out"),
            ) as groq_completion,
            patch.object(
                ai_service,
                "_gemini_completion",
                return_value="Gemini response",
            ) as gemini_completion,
        ):
            result = ai_service._generate(
                "Prompt",
                [{"role": "user", "content": "Note"}],
                primary_provider="Groq",
                provider_timeout_seconds=20,
                total_timeout_seconds=45,
            )

        self.assertEqual(result, "Gemini response")
        self.assertEqual(groq_completion.call_args.kwargs["timeout"], 20)
        self.assertEqual(gemini_completion.call_args.kwargs["timeout"], 20)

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

    @patch.object(
        ai_service,
        "_generate",
        return_value=json.dumps([
            {"question": f"Question {index}", "answer": f"Answer {index}"}
            for index in range(8)
        ]),
    )
    def test_metadata_fallback_flashcards_use_only_supplied_note_context(self, generate):
        context = {
            "title": "Introduction to Electrical Engineering",
            "subject": "EEE",
            "module": "Electrical Fundamentals",
            "description": "Basic electrical engineering concepts",
        }

        cards = ai_service.generate_flashcards_from_metadata(context)

        self.assertEqual(len(cards), 8)
        self.assertIn("untrusted source data", generate.call_args.args[0])
        self.assertEqual(
            json.loads(generate.call_args.args[1][0]["content"]),
            context,
        )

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

    @patch.object(ai_service, "_generate")
    def test_questions_use_note_metadata_when_document_text_is_unavailable(self, generate):
        generate.return_value = "General study answer"
        context = {
            "title": "Introduction to Electrical Engineering",
            "subject": "EEE",
            "module": "Electrical Fundamentals",
            "description": "Basic electrical engineering concepts",
        }

        result = ai_service.answer_question(
            "",
            "What is voltage?",
            [],
            metadata=context,
        )

        self.assertEqual(result, "General study answer")
        self.assertIn("document text is unavailable", generate.call_args.args[0])
        self.assertIn("not verified against the note", generate.call_args.args[0])
        self.assertIn(json.dumps(context), generate.call_args.args[1][-1]["content"])
        self.assertIn("Student question:\nWhat is voltage?", generate.call_args.args[1][-1]["content"])

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test-gemini-key"}, clear=True)
    @patch.object(ai_service.requests, "post")
    def test_scanned_pdf_questions_send_inline_pdf_to_gemini(self, post):
        response = Mock(status_code=200)
        response.json.return_value = {
            "candidates": [{
                "content": {
                    "parts": [{"text": "Answer grounded in the PDF."}],
                },
            }],
        }
        post.return_value = response
        pdf_bytes = b"%PDF-1.7-scanned-document"
        context = {
            "title": "Module 5",
            "subject": "EEE",
            "module": "Full Syllabus",
            "description": "Power systems",
            "branch": "EEE",
            "semester": "Sem 5",
        }

        result = ai_service.answer_question(
            "",
            "Explain the diagram.",
            [{"role": "user", "content": "Previous question"}],
            metadata=context,
            pdf_bytes=pdf_bytes,
        )

        self.assertEqual(result, "Answer grounded in the PDF.")
        request_payload = post.call_args.kwargs["json"]
        pdf_part = request_payload["contents"][-1]["parts"][0]["inline_data"]
        prompt = request_payload["contents"][-1]["parts"][1]["text"]
        self.assertEqual(pdf_part["mime_type"], "application/pdf")
        self.assertEqual(
            pdf_part["data"],
            base64.b64encode(pdf_bytes).decode("ascii"),
        )
        self.assertIn("Explain the diagram.", prompt)
        self.assertIn("Power systems", prompt)
        self.assertEqual(
            request_payload["contents"][0]["parts"][0]["text"],
            "Previous question",
        )
        self.assertIn(
            "Only make claims supported by the PDF",
            request_payload["system_instruction"]["parts"][0]["text"],
        )
        self.assertEqual(post.call_args.kwargs["timeout"], ai_service.GEMINI_PDF_TIMEOUT_SECONDS)


if __name__ == "__main__":
    unittest.main()
