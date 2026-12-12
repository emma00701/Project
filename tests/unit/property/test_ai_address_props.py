"""OPENAI_BASE_URL parser: photos can only go to OpenAI or this computer (PBT-03, U2-S2)."""

from __future__ import annotations

from urllib.parse import urlsplit

from hypothesis import given
from hypothesis import strategies as st

from closetcast.config import OPENAI_ADDRESS, parse_ai_address

segment = st.from_regex(r"[A-Za-z0-9_~-][A-Za-z0-9._~-]{0,8}", fullmatch=True)
local_addresses = st.builds(
    lambda host, port, path: f"http://{host}" + (f":{port}" if port else "") + path,
    st.sampled_from(["localhost", "127.0.0.1"]),
    st.one_of(st.none(), st.integers(1, 65535)),
    st.lists(segment, max_size=3).map(lambda parts: "".join(f"/{p}" for p in parts)),
)
noise = st.text(alphabet=st.sampled_from(list("ab01.-:/?#@*[]\\ %\nlocalhst")), max_size=30)
candidates = st.one_of(
    local_addresses,
    st.builds(lambda a, n: a + n, local_addresses, noise),
    st.builds(lambda n, a: "http://" + n + a.removeprefix("http://"), noise, local_addresses),
    st.builds(lambda n: OPENAI_ADDRESS + n, noise),
    noise,
)


@given(value=candidates)
def test_accepted_addresses_are_openai_or_this_computer(value: str) -> None:
    try:
        address = parse_ai_address(value)
    except ValueError:
        return
    if address.kind == "openai":
        assert value in ("", OPENAI_ADDRESS)
        assert address.url == OPENAI_ADDRESS
        return
    parts = urlsplit(address.url)
    assert parts.scheme == "http"
    assert parts.hostname in ("localhost", "127.0.0.1")
    assert parts.username is None and parts.password is None
    assert parts.query == "" and parts.fragment == ""
    assert parts.port is None or 1 <= parts.port <= 65535


@given(value=local_addresses)
def test_local_addresses_are_accepted_and_stable(value: str) -> None:
    address = parse_ai_address(value)
    assert address.kind == "local"
    assert address.url == value
    assert parse_ai_address(address.url) == address
