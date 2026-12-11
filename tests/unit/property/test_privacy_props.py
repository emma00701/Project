"""safe_next properties (PBT-03; BR-N5 open-redirect guard)."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from closetcast.domain.privacy import safe_next

paths = st.one_of(
    st.none(),
    st.text(max_size=600),
    st.text(max_size=100).map(lambda s: "/" + s),
    st.text(max_size=100).map(lambda s: "//" + s),
)


@given(path=paths)
def test_result_is_input_or_root(path: str | None) -> None:
    result = safe_next(path)
    assert result in ("/", path)


@given(path=paths)
def test_result_is_always_local(path: str | None) -> None:
    result = safe_next(path)
    assert result.startswith("/")
    assert not result.startswith("//")
    assert "\\" not in result
    assert all(ord(ch) >= 32 and ord(ch) != 127 for ch in result)
    assert len(result) <= 500


@given(path=paths)
def test_idempotent(path: str | None) -> None:
    assert safe_next(safe_next(path)) == safe_next(path)
