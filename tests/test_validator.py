import copy
import json
import unittest

from scripts.validator import InvalidChallenge, validate_archive, validate_draft
from tests.fixtures import draft_data, stored_challenge


class ValidatorTests(unittest.TestCase):
    def test_valid_json_and_native_types(self):
        challenge = validate_draft(json.dumps(draft_data()), [])
        self.assertEqual(challenge.examples[0].expected_output, 3)
        self.assertIsInstance(challenge.examples[0].input["nums"], list)

    def test_invalid_json(self):
        for raw in ("{", "[]", '{"x": NaN}', '{"x": 1, "x": 2}', "```json\n{}\n```"):
            with self.subTest(raw=raw), self.assertRaises(InvalidChallenge):
                validate_draft(raw, [])

    def test_missing_required_field(self):
        data = draft_data()
        del data["input_format"]
        with self.assertRaises(InvalidChallenge):
            validate_draft(data, [])

    def test_metadata_cannot_be_generated(self):
        data = draft_data()
        data["id"] = "model-assigned"
        with self.assertRaises(InvalidChallenge):
            validate_draft(data, [])

    def test_invalid_difficulty_and_topic(self):
        for key, value in (("difficulty", "Expert"), ("topic", "Unknown")):
            data = draft_data()
            data[key] = value
            with self.subTest(key=key), self.assertRaises(InvalidChallenge):
                validate_draft(data, [])

    def test_assignment_is_enforced(self):
        with self.assertRaises(InvalidChallenge):
            validate_draft(draft_data(), [], difficulty="Hard")

    def test_invalid_python_syntax(self):
        data = draft_data()
        data["solution"]["code"] = "def bad(:"
        with self.assertRaises(InvalidChallenge):
            validate_draft(data, [])

    def test_signatures_must_match(self):
        data = draft_data()
        data["starter_code"] = data["starter_code"].replace("nums:", "values:")
        with self.assertRaises(InvalidChallenge):
            validate_draft(data, [])

    def test_examples_and_tests_require_typed_inputs_and_outputs(self):
        for wrong_input, wrong_output in (({"nums": "[]", "max_step": 1}, 0), ({"nums": [], "max_step": True}, 0), ({"nums": [], "extra": 2}, 0), ({"nums": [], "max_step": 0}, "0")):
            data = draft_data()
            data["examples"][0]["input"] = wrong_input
            data["examples"][0]["expected_output"] = wrong_output
            with self.subTest(data=wrong_input), self.assertRaises(InvalidChallenge):
                validate_draft(data, [])

    def test_minimum_examples_and_distinct_tests(self):
        for field in ("examples", "test_cases"):
            data = draft_data()
            data[field] = data[field][:1]
            with self.subTest(field=field), self.assertRaises(InvalidChallenge):
                validate_draft(data, [])
        data = draft_data()
        data["test_cases"] = [copy.deepcopy(data["test_cases"][0]) for _ in range(5)]
        with self.assertRaises(InvalidChallenge):
            validate_draft(data, [])

    def test_conflicting_expected_results(self):
        data = draft_data()
        data["test_cases"][0]["expected_output"] = 9
        with self.assertRaises(InvalidChallenge):
            validate_draft(data, [])

    def test_duplicate_title_slug_statement_and_renamed_algorithm(self):
        old = stored_challenge()
        for same_field in ("title", "slug", "problem_statement", "algorithm"):
            data = draft_data()
            data["title"], data["slug"], data["problem_statement"] = "A different task", "a-different-task", "Find a particular pattern in a collection of events."
            if same_field != "algorithm":
                data[same_field] = getattr(old, same_field)
            else:
                for field in ("starter_code",):
                    data[field] = data[field].replace("nums", "values")
                data["solution"]["code"] = data["solution"]["code"].replace("nums", "values").replace("best", "answer")
                for case in [*data["examples"], *data["test_cases"]]:
                    case["input"]["values"] = case["input"].pop("nums")
            with self.subTest(field=same_field), self.assertRaises(InvalidChallenge):
                validate_draft(data, [old])

    def test_archive_numbering_dates_and_schema(self):
        record = stored_challenge().model_dump(mode="json")
        self.assertEqual(len(validate_archive(json.dumps([record]))), 1)
        for key, value in (("id", "dsa-0002"), ("challenge_number", 2), ("date", "not-a-date")):
            changed = {**record, key: value}
            with self.subTest(key=key), self.assertRaises(InvalidChallenge):
                validate_archive(json.dumps([changed]))

    def test_code_is_never_executed(self):
        data = draft_data()
        data["solution"]["code"] = "raise RuntimeError('must never execute')\n" + data["solution"]["code"]
        # Syntax checking is deliberately not a code sandbox or safety guarantee.
        validate_draft(data, [])


if __name__ == "__main__":
    unittest.main()
