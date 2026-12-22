"""The shared storage contract; no generated code is executed."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16000)]
Difficulty = Literal["Easy", "Medium", "Hard"]
TOPICS = (
    "Arrays", "Strings", "Hash Map", "Sets", "Two Pointers", "Sliding Window",
    "Stack", "Queue", "Linked List", "Binary Search", "Sorting", "Recursion",
    "Backtracking", "Trees", "Binary Search Tree", "Heap and Priority Queue",
    "Graphs", "Breadth-first Search", "Depth-first Search", "Greedy Algorithms",
    "Dynamic Programming", "Prefix Sum", "Bit Manipulation", "Matrix", "Intervals",
    "Union Find", "Trie",
)
Topic = Literal[*TOPICS]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TestCase(StrictModel):
    input: dict[str, JsonValue]
    expected_output: JsonValue


class Example(TestCase):
    explanation: Text


class Solution(StrictModel):
    language: Literal["python"]
    function_name: Annotated[str, StringConstraints(pattern=r"^[a-z_][a-z0-9_]*$", max_length=80)]
    approach: Text
    code: Text
    explanation: Text
    steps: Annotated[list[Text], Field(min_length=2, max_length=12)]
    time_complexity: Text
    time_complexity_explanation: Text
    space_complexity: Text
    space_complexity_explanation: Text


class ChallengeDraft(StrictModel):
    title: Annotated[Text, Field(max_length=140)]
    slug: Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=180)]
    difficulty: Difficulty
    topic: Topic
    tags: Annotated[list[Text], Field(min_length=1, max_length=6)]
    problem_statement: Text
    input_format: Text
    output_format: Text
    constraints: Annotated[list[Text], Field(min_length=1, max_length=10)]
    examples: Annotated[list[Example], Field(min_length=2, max_length=4)]
    hints: Annotated[list[Text], Field(min_length=2, max_length=4)]
    starter_code: Text
    solution: Solution
    test_cases: Annotated[list[TestCase], Field(min_length=5, max_length=10)]


class Challenge(ChallengeDraft):
    id: Annotated[str, StringConstraints(pattern=r"^dsa-[0-9]{4,}$")]
    challenge_number: Annotated[int, Field(ge=1)]
    date: date
    solution_verification: Literal["structural-only; not execution-verified"]


def generation_schema() -> dict:
    """Keep the API grammar small; validate the full contract locally.

    Expanding JsonValue into nested unions makes Gemini's constrained decoder
    exceed its state limit. Leave these variable-shaped values unconstrained
    in the API schema, while Pydantic and signature checks validate the result.
    """
    schema = ChallengeDraft.model_json_schema()
    schema["$defs"]["JsonValue"] = {}

    def simplify(value):
        if isinstance(value, dict):
            return {key: ({name: simplify(field) for name, field in child.items()}
                          if key in {"properties", "$defs"} else simplify(child))
                    for key, child in value.items()
                    if key not in {"title", "minLength", "maxLength", "minItems", "maxItems", "pattern"}}
        if isinstance(value, list):
            return [simplify(child) for child in value]
        return value

    return simplify(schema)
