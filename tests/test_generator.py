from collections import Counter
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from scripts.generate_challenge import GenerationError, choose_assignment, request_gemini, run_daily, today_ist
from scripts.schema import TOPICS, generation_schema
from scripts.validator import InvalidChallenge, validate_archive
from tests.fixtures import draft_data, stored_challenge


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "data/challenges.json"
        self.path.parent.mkdir()
        self.path.write_text("[]\n")
        self.environment = patch.dict(os.environ, {"GEMINI_API_KEY": "test-secret-not-a-real-key", "GEMINI_MODEL": ""})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def response(self, archive=None):
        data = draft_data()
        data["topic"], data["difficulty"] = choose_assignment(archive or [])
        return json.dumps(data)

    def test_numbering_and_idempotency_before_key_lookup(self):
        request = Mock(return_value=self.response())
        result = run_daily(self.path, day=date(2026, 12, 22), requester=request)
        self.assertEqual((result.id, result.challenge_number, result.date), ("dsa-0001", 1, date(2026, 12, 22)))
        original = self.path.read_bytes()
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            self.assertIsNone(run_daily(self.path, day=date(2026, 12, 22), requester=request))
        request.assert_called_once()
        self.assertEqual(self.path.read_bytes(), original)

    def test_next_number_is_assigned_by_application(self):
        old = stored_challenge()
        self.path.write_text(json.dumps([old.model_dump(mode="json")]))
        data = draft_data()
        data.update(title="Event Count", slug="event-count", problem_statement="Return the total number of event labels supplied.")
        data["topic"], data["difficulty"] = choose_assignment([old])
        data["solution"]["code"] = "def longest_gentle_run(nums: list[int], max_step: int) -> int:\n    return len(nums)"
        for case in [*data["examples"], *data["test_cases"]]:
            case["expected_output"] = len(case["input"]["nums"])
        result = run_daily(self.path, day=date(2026, 12, 22), requester=Mock(return_value=json.dumps(data)))
        self.assertEqual(result.id, "dsa-0002")
        self.assertEqual(len(validate_archive(self.path.read_text())), 2)

    def test_retry_invalid_response_without_extra_commits(self):
        request = Mock(side_effect=["{}", self.response()])
        sleeper = Mock()
        run_daily(self.path, day=date(2026, 12, 22), requester=request, sleeper=sleeper)
        self.assertEqual(request.call_count, 2)
        sleeper.assert_called_once_with(2)
        self.assertEqual(len(json.loads(self.path.read_text())), 1)

    def test_rate_limit_is_bounded_and_preserves_archive(self):
        original = self.path.read_bytes()
        request = Mock(side_effect=GenerationError("Rate limited", retryable=True, rate_limited=True))
        sleeper = Mock()
        with self.assertRaises(GenerationError):
            run_daily(self.path, requester=request, sleeper=sleeper)
        self.assertEqual(request.call_count, 3)
        self.assertEqual([call.args[0] for call in sleeper.call_args_list], [15, 30])
        self.assertEqual(self.path.read_bytes(), original)
        self.assertFalse(self.path.with_suffix(".lock").exists())

    def test_permanent_api_failure_does_not_retry(self):
        request = Mock(side_effect=GenerationError("Unauthorized"))
        with self.assertRaises(GenerationError):
            run_daily(self.path, requester=request)
        request.assert_called_once()

    def test_all_invalid_responses_preserve_existing_valid_challenge(self):
        self.path.write_text(json.dumps([stored_challenge().model_dump(mode="json")]))
        original = self.path.read_bytes()
        with self.assertRaises(GenerationError):
            run_daily(self.path, day=date(2026, 12, 22), requester=Mock(return_value="{invalid"), sleeper=Mock())
        self.assertEqual(self.path.read_bytes(), original)

    def test_invalid_existing_archive_is_not_overwritten(self):
        self.path.write_text("{broken")
        request = Mock()
        with self.assertRaises(InvalidChallenge):
            run_daily(self.path, requester=request)
        self.assertEqual(self.path.read_text(), "{broken")
        request.assert_not_called()

    def test_atomic_replace_failure_preserves_archive(self):
        original = self.path.read_bytes()
        with patch("scripts.generate_challenge.os.replace", side_effect=OSError("disk error")):
            with self.assertRaises(OSError):
                run_daily(self.path, requester=Mock(return_value=self.response()))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_existing_lock_blocks_generation(self):
        self.path.with_suffix(".lock").touch()
        request = Mock()
        with self.assertRaises(GenerationError):
            run_daily(self.path, requester=request)
        request.assert_not_called()

    def test_unexpected_archive_edit_is_never_overwritten(self):
        replacement = b"[]\n\n"

        def request(*_):
            self.path.write_bytes(replacement)
            return self.response()

        with self.assertRaises(GenerationError):
            run_daily(self.path, requester=request)
        self.assertEqual(self.path.read_bytes(), replacement)

    def test_future_archive_date_blocks_generation(self):
        self.path.write_text(json.dumps([stored_challenge(day="2026-12-25").model_dump(mode="json")]))
        request = Mock()
        with self.assertRaises(GenerationError):
            run_daily(self.path, day=date(2026, 12, 22), requester=request)
        request.assert_not_called()

    def test_credential_echo_is_rejected(self):
        original = self.path.read_bytes()
        with self.assertRaises(GenerationError):
            run_daily(self.path, requester=Mock(return_value=os.environ["GEMINI_API_KEY"]))
        self.assertEqual(self.path.read_bytes(), original)

    def test_missing_key_and_non_flash_models_fail_before_api(self):
        for environment in ({"GEMINI_API_KEY": ""}, {"GEMINI_MODEL": "gemini-3-pro"}):
            with patch.dict(os.environ, environment):
                request = Mock()
                with self.assertRaises(GenerationError):
                    run_daily(self.path, requester=request)
                request.assert_not_called()

    def test_topic_rotation_and_difficulty_distribution(self):
        archive = []
        for number in range(1, 541):
            topic, difficulty = choose_assignment(archive)
            archive.append(SimpleNamespace(topic=topic, difficulty=difficulty, challenge_number=number))
        self.assertEqual(Counter(item.difficulty for item in archive), {"Easy": 216, "Medium": 243, "Hard": 81})
        self.assertEqual(set(item.topic for item in archive[:27]), set(TOPICS))
        self.assertEqual(set(Counter(item.topic for item in archive).values()), {20})

    def test_date_uses_india_timezone(self):
        with patch("scripts.generate_challenge.datetime") as clock:
            clock.now.side_effect = lambda tz: datetime(2026, 12, 21, 20, tzinfo=timezone.utc).astimezone(tz)
            self.assertEqual(today_ist(), date(2026, 12, 22))

    def test_api_schema_keeps_fields_without_expanding_json_unions(self):
        schema = generation_schema()
        self.assertIn("title", schema["properties"])
        self.assertIn("title", schema["required"])
        self.assertEqual(schema["$defs"]["JsonValue"], {})
        self.assertNotIn("Value6", schema["$defs"])
        self.assertNotIn("maxItems", json.dumps(schema))
        self.assertNotIn("maxLength", json.dumps(schema))
        self.assertEqual(schema["$defs"]["Example"]["properties"]["input"]["type"], "object")

    def test_api_failure_reason_is_reported_without_provider_payload(self):
        import httpx
        from google import genai
        real_client = genai.Client

        def factory(**kwargs):
            def transport(request):
                return httpx.Response(400, json={"error": {
                    "code": 400, "status": "INVALID_ARGUMENT",
                    "message": "private provider payload",
                }})
            kwargs["http_options"].client_args = {"transport": httpx.MockTransport(transport)}
            return real_client(**kwargs)

        with patch("google.genai.Client", side_effect=factory):
            with self.assertRaises(GenerationError) as raised:
                run_daily(self.path, requester=request_gemini)
        self.assertIn("HTTP 400", str(raised.exception))
        self.assertIn("schema", str(raised.exception))
        self.assertNotIn("private provider payload", str(raised.exception))
        self.assertEqual(self.path.read_text(), "[]\n")

    def test_requester_error_redacts_credentials(self):
        key = os.environ["GEMINI_API_KEY"]
        with self.assertRaises(GenerationError) as raised:
            run_daily(self.path, requester=Mock(side_effect=GenerationError(f"Failed: {key}")))
        self.assertNotIn(key, str(raised.exception))
        self.assertIn("[REDACTED]", str(raised.exception))

    def test_sdk_request_has_structured_output_and_no_hidden_retries(self):
        with patch("google.genai.Client") as factory:
            client = factory.return_value.__enter__.return_value
            client.models.generate_content.return_value = SimpleNamespace(text=self.response())
            result = request_gemini("prompt", "gemini-3.1-flash-lite", "fake-key")
            self.assertIsInstance(json.loads(result), dict)
            options = factory.call_args.kwargs["http_options"]
            self.assertEqual(options.retry_options.attempts, 1)
            config = client.models.generate_content.call_args.kwargs["config"]
            self.assertEqual(config.response_mime_type, "application/json")
            self.assertEqual(config.response_json_schema, generation_schema())

    def test_real_sdk_serializes_request_without_network(self):
        import httpx
        from google import genai
        real_client = genai.Client
        observed = []
        raw = self.response()

        def transport(request):
            observed.append(json.loads(request.content))
            return httpx.Response(200, json={"candidates": [{"content": {"role": "model", "parts": [{"text": raw}]}, "finishReason": "STOP"}]})

        def factory(**kwargs):
            kwargs["http_options"].client_args = {"transport": httpx.MockTransport(transport)}
            return real_client(**kwargs)

        with patch("google.genai.Client", side_effect=factory):
            self.assertEqual(request_gemini("test prompt", "gemini-3.1-flash-lite", "fake-key"), raw)
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0]["generationConfig"]["responseMimeType"], "application/json")
        self.assertIn("responseJsonSchema", observed[0]["generationConfig"])
        self.assertNotIn("fake-key", json.dumps(observed[0]))


if __name__ == "__main__":
    unittest.main()
