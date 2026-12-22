"""Hand-authored test data, not part of the production challenge archive."""

from scripts.generate_challenge import VERIFICATION
from scripts.schema import Challenge


def draft_data():
    return {
        "title": "Longest Gentle Sensor Run", "slug": "longest-gentle-sensor-run",
        "difficulty": "Easy", "topic": "Arrays", "tags": ["arrays", "consecutive-run"],
        "problem_statement": "A sensor records integer readings in order. Return the length of the longest contiguous run in which the absolute difference between every pair of adjacent readings is at most max_step. An empty list has answer zero; a single reading is a run of length one.",
        "input_format": "nums is a JSON array mapped to a Python list[int]. max_step is a nonnegative integer.",
        "output_format": "Return one integer: the longest valid contiguous run length.",
        "constraints": ["0 <= len(nums) <= 100000", "-1000000 <= nums[i] <= 1000000", "0 <= max_step <= 1000000"],
        "examples": [
            {"input": {"nums": [2, 4, 5, 12, 13], "max_step": 2}, "expected_output": 3, "explanation": "The run [2, 4, 5] has adjacent differences 2 and 1. The jump from 5 to 12 ends it."},
            {"input": {"nums": [], "max_step": 0}, "expected_output": 0, "explanation": "There are no readings, so no nonempty run exists."},
        ],
        "hints": ["Consider what happens when one adjacent pair breaks the rule.", "Track the length of the valid run ending at the current reading.", "Reset that length to one after a large jump, and retain the largest length seen."],
        "starter_code": "def longest_gentle_run(nums: list[int], max_step: int) -> int:\n    pass",
        "solution": {
            "language": "python", "function_name": "longest_gentle_run", "approach": "One forward scan",
            "code": "def longest_gentle_run(nums: list[int], max_step: int) -> int:\n    best = 0\n    run = 0\n    for i, value in enumerate(nums):\n        if i == 0 or abs(value - nums[i - 1]) > max_step:\n            run = 1\n        else:\n            run += 1\n        best = max(best, run)\n    return best",
            "explanation": "Each valid run is extended until an adjacent jump is too large. Keep the current length and the best length across the entire list.",
            "steps": ["Start both lengths at zero.", "For each reading, reset or extend the current run based on its predecessor.", "Update the maximum length.", "Return the maximum; it remains zero for an empty list."],
            "time_complexity": "O(n)", "time_complexity_explanation": "Each reading is visited once, with constant work per reading.",
            "space_complexity": "O(1)", "space_complexity_explanation": "Only a fixed number of counters is stored, independent of input length.",
        },
        "test_cases": [
            {"input": {"nums": [], "max_step": 0}, "expected_output": 0},
            {"input": {"nums": [7], "max_step": 0}, "expected_output": 1},
            {"input": {"nums": [2, 4, 5, 12, 13], "max_step": 2}, "expected_output": 3},
            {"input": {"nums": [3, 3, 3], "max_step": 0}, "expected_output": 3},
            {"input": {"nums": [-5, -3, -1, 8], "max_step": 2}, "expected_output": 3},
            {"input": {"nums": [1, 9, 2, 8], "max_step": 1}, "expected_output": 1},
        ],
    }


def stored_challenge(number=1, day="2026-12-20"):
    return Challenge.model_validate_json(__import__("json").dumps({
        **draft_data(), "id": f"dsa-{number:04d}", "challenge_number": number,
        "date": day, "solution_verification": VERIFICATION,
    }))
