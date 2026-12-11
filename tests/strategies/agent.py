"""Hypothesis strategies for agent scripts (PBT-07)."""

from __future__ import annotations

import json

from hypothesis import strategies as st

from closetcast.domain.errors import (
    LLMAuthFailedError,
    LLMNotConfiguredError,
    LLMQuotaExhaustedError,
    LLMUnavailableError,
)
from tests.fakes.llm import Calls, Final, Step

TOOL_NAMES = ["echo", "boom", "not_allowed", "unknown_tool"]

valid_args = st.builds(lambda v: json.dumps({"value": v}), st.integers(-5, 5))
invalid_args = st.sampled_from(
    ["", "{", "[]", '{"value": "x"}', '{"value": 1, "extra": 2}', "x" * 10_001]
)
tool_call = st.tuples(st.sampled_from(TOOL_NAMES), st.one_of(valid_args, invalid_args))
tool_batches = st.lists(tool_call, min_size=1, max_size=5).map(lambda c: Calls(tuple(c)))

owned_output = st.lists(st.integers(1, 5), min_size=1, max_size=4, unique=True).map(
    lambda ids: Final(json.dumps({"item_ids": ids, "explanation": "ok"}))
)
unowned_output = st.lists(st.integers(1, 9), min_size=1, max_size=4).map(
    lambda ids: Final(json.dumps({"item_ids": ids, "explanation": "maybe"}))
)
partial_output = st.builds(
    lambda ids, note: Final(
        json.dumps({"output": {"item_ids": ids, "explanation": "p"}, "note": note})
    ),
    st.lists(st.integers(1, 9), min_size=1, max_size=3),
    st.one_of(st.none(), st.just(""), st.text(max_size=30)),
)
garbage = st.sampled_from([Final(""), Final("not json"), Final('{"item_ids": []}')])
llm_errors = st.sampled_from(
    [LLMUnavailableError(), LLMAuthFailedError(), LLMQuotaExhaustedError(), LLMNotConfiguredError()]
)

steps: st.SearchStrategy[Step] = st.one_of(
    tool_batches,
    tool_batches,
    tool_batches,
    owned_output,
    unowned_output,
    partial_output,
    garbage,
    llm_errors,
)
scripts = st.lists(steps, min_size=0, max_size=12)
