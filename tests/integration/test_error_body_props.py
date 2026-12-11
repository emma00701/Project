"""No submitted value ever appears in a VALIDATION_ERROR body (PBT-03; BR-E2)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from starlette.testclient import TestClient

from tests.integration.support import LOCAL, build_client

MARKER = "QZXMARK"
marked = st.text(min_size=0, max_size=40).map(lambda s: f"{MARKER}{s}{MARKER}")
bad_values = st.one_of(
    marked.map(lambda m: m * 3),  # too long for "name"
    marked,
    st.lists(marked, max_size=3),
    st.dictionaries(marked, marked, max_size=2),
)


@pytest.fixture(scope="module")
def module_client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    with build_client(Path(tmp_path_factory.mktemp("errprops"))) as client:
        yield client


@settings(max_examples=60, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(name=bad_values, count=bad_values, extra_key=st.booleans())
def test_validation_errors_never_echo_values(
    module_client: TestClient, name: object, count: object, extra_key: bool
) -> None:
    body: dict[str, object] = {"name": name, "count": count}
    if extra_key:
        body[f"{MARKER}key"] = name
    response = module_client.post(
        "/api/test/echo",
        content=json.dumps(body),
        headers={"Origin": LOCAL, "content-type": "application/json"},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"
    assert MARKER not in response.text  # neither values nor client-chosen key names
