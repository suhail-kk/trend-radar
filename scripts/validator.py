"""Syntax, type-shape, archive and duplicate checks. Never runs model code."""

from __future__ import annotations

import ast
import json
import re
import unicodedata
from difflib import SequenceMatcher

from scripts.schema import Challenge, ChallengeDraft


class InvalidChallenge(ValueError):
    """A response or archive failed validation."""


def normalize(value: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", value).casefold()))


def parse_json(raw: str):
    def reject_constant(value):
        raise InvalidChallenge("Non-finite numbers are not JSON values")

    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise InvalidChallenge("Duplicate JSON keys")
            result[key] = value
        return result

    try:
        return json.loads(raw, parse_constant=reject_constant, object_pairs_hook=unique_keys)
    except (ValueError, RecursionError) as error:
        raise InvalidChallenge("Invalid JSON response or archive") from error


def _signature(code: str, function_name: str) -> ast.FunctionDef:
    try:
        module = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError) as error:
        raise InvalidChallenge("Invalid Python syntax") from error
    matches = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == function_name]
    if len(matches) != 1:
        raise InvalidChallenge("Expected one top-level named solution function")
    function = matches[0]
    args = function.args
    if args.posonlyargs or args.vararg or args.kwarg or args.kwonlyargs or args.defaults or function.decorator_list:
        raise InvalidChallenge("Use a plain function with named, required parameters and no decorators")
    if not args.args or any(arg.annotation is None for arg in args.args) or function.returns is None:
        raise InvalidChallenge("Provide parameter and return annotations")
    for annotation in [*(arg.annotation for arg in args.args), function.returns]:
        _check_annotation(annotation)
    return function


def _type_name(node: ast.AST) -> str:
    return node.id if isinstance(node, ast.Name) else ""


def _check_annotation(node: ast.AST) -> None:
    if isinstance(node, ast.Name) and node.id in {"int", "float", "bool", "str"}:
        return
    if isinstance(node, ast.Constant) and node.value is None:
        return
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        _check_annotation(node.left)
        _check_annotation(node.right)
        return
    if isinstance(node, ast.Subscript):
        name = _type_name(node.value)
        if name in {"list", "List", "Optional"}:
            _check_annotation(node.slice)
            return
        if name in {"dict", "Dict"} and isinstance(node.slice, ast.Tuple) and len(node.slice.elts) == 2:
            if _type_name(node.slice.elts[0]) != "str":
                raise InvalidChallenge("JSON dictionaries require string keys")
            _check_annotation(node.slice.elts[1])
            return
    raise InvalidChallenge("Use JSON-compatible annotations: primitives, list, dict[str, ...], Optional, or | None")


def _matches(value, annotation: ast.AST) -> bool:
    if isinstance(annotation, ast.Constant):
        return value is None
    if isinstance(annotation, ast.BinOp):
        return _matches(value, annotation.left) or _matches(value, annotation.right)
    name = _type_name(annotation)
    if name:
        return {"str": type(value) is str, "int": type(value) is int,
                "float": type(value) in (int, float), "bool": type(value) is bool}.get(name, False)
    name = _type_name(annotation.value)
    if name == "Optional":
        return value is None or _matches(value, annotation.slice)
    if name in {"list", "List"}:
        return isinstance(value, list) and all(_matches(item, annotation.slice) for item in value)
    return isinstance(value, dict) and all(
        isinstance(key, str) and _matches(item, annotation.slice.elts[1]) for key, item in value.items()
    )


def _algorithm_shape(code: str, function_name: str) -> str:
    """A conservative duplicate heuristic, independent of identifiers/literals."""
    function = _signature(code, function_name)

    class Anonymize(ast.NodeTransformer):
        def visit_Name(self, node):
            return ast.copy_location(ast.Name(id="value", ctx=node.ctx), node)

        def visit_arg(self, node):
            return ast.arg(arg="arg", annotation=None)

        def visit_Constant(self, node):
            return ast.copy_location(ast.Constant(value=type(node.value).__name__), node)

        def visit_FunctionDef(self, node):
            self.generic_visit(node)
            node.name, node.returns, node.type_comment = "function", None, None
            return node

    return ast.dump(Anonymize().visit(function), include_attributes=False)


def validate_draft(raw: str | dict, existing: list[Challenge], *, topic=None, difficulty=None) -> ChallengeDraft:
    payload = parse_json(raw) if isinstance(raw, str) else raw
    try:
        draft = ChallengeDraft.model_validate(payload)
    except ValueError as error:
        raise InvalidChallenge("Response does not match the challenge schema") from error
    if topic and draft.topic != topic or difficulty and draft.difficulty != difficulty:
        raise InvalidChallenge("Response does not match the assigned topic/difficulty")
    validate_structure(draft)
    reject_duplicates(draft, existing)
    return draft


def validate_structure(draft: ChallengeDraft) -> None:
    name = draft.solution.function_name
    starter = _signature(draft.starter_code, name)
    solution = _signature(draft.solution.code, name)
    if ast.dump(starter.args) != ast.dump(solution.args) or ast.dump(starter.returns) != ast.dump(solution.returns):
        raise InvalidChallenge("Starter and solution signatures differ")
    if not any(isinstance(node, ast.Return) for node in ast.walk(solution)):
        raise InvalidChallenge("Solution has no return statement")
    parameters = {arg.arg: arg.annotation for arg in solution.args.args}
    seen = set()
    expected_for_input = {}
    for case in [*draft.examples, *draft.test_cases]:
        if set(case.input) != set(parameters):
            raise InvalidChallenge("Input keys must match function parameter names")
        if not all(_matches(case.input[key], annotation) for key, annotation in parameters.items()):
            raise InvalidChallenge("Input types do not match function annotations")
        if not _matches(case.expected_output, solution.returns):
            raise InvalidChallenge("Output type does not match return annotation")
        key = json.dumps(case.input, sort_keys=True, allow_nan=False)
        output = json.dumps(case.expected_output, sort_keys=True, allow_nan=False)
        if key in expected_for_input and expected_for_input[key] != output:
            raise InvalidChallenge("Conflicting expected outputs for the same input")
        expected_for_input[key] = output
    for case in draft.test_cases:
        seen.add(json.dumps(case.input, sort_keys=True, allow_nan=False))
    if len(seen) < 5:
        raise InvalidChallenge("Provide five distinct test inputs")


def reject_duplicates(draft: ChallengeDraft, existing: list[Challenge]) -> None:
    shape = _algorithm_shape(draft.solution.code, draft.solution.function_name)
    statement = normalize(draft.problem_statement)
    for old in existing:
        if normalize(draft.title) == normalize(old.title) or draft.slug.casefold() == old.slug.casefold():
            raise InvalidChallenge("Duplicate title or slug")
        previous = normalize(old.problem_statement)
        if statement == previous or SequenceMatcher(None, statement, previous, autojunk=False).ratio() >= .88:
            raise InvalidChallenge("Duplicate or very similar problem statement")
        if shape == _algorithm_shape(old.solution.code, old.solution.function_name):
            raise InvalidChallenge("Solution structure repeats an existing challenge")


def validate_archive(raw: str) -> list[Challenge]:
    payload = parse_json(raw)
    if not isinstance(payload, list):
        raise InvalidChallenge("Archive must be a JSON array")
    archive: list[Challenge] = []
    for index, item in enumerate(payload, 1):
        try:
            # JSON mode permits ISO dates while preserving strict native value types.
            challenge = Challenge.model_validate_json(json.dumps(item, allow_nan=False))
        except ValueError as error:
            raise InvalidChallenge("Existing archive contains invalid records; refusing to overwrite it") from error
        if challenge.challenge_number != index or challenge.id != f"dsa-{index:04d}":
            raise InvalidChallenge("Archive numbering or IDs are inconsistent")
        if archive and challenge.date <= archive[-1].date:
            raise InvalidChallenge("Archive dates must be unique and increasing")
        validate_structure(challenge)
        if any(normalize(old.title) == normalize(challenge.title) or old.slug == challenge.slug
               or normalize(old.problem_statement) == normalize(challenge.problem_statement) for old in archive):
            raise InvalidChallenge("Archive contains duplicate challenges")
        archive.append(challenge)
    return archive
