"""TRUSTED_ORIGIN parser: accepted values are always exact HTTPS origins (PBT-03)."""

from __future__ import annotations

from urllib.parse import urlsplit

from hypothesis import given
from hypothesis import strategies as st

from closetcast.config import parse_trusted_origin

label = st.from_regex(r"[a-z0-9]([a-z0-9-]{0,10}[a-z0-9])?", fullmatch=True)
hosts = st.lists(label, min_size=1, max_size=4).map(".".join)
valid_origins = st.builds(
    lambda h, p: f"https://{h}" + (f":{p}" if p else ""),
    hosts,
    st.one_of(st.none(), st.integers(1, 65535)),
)
noise = st.text(alphabet=st.sampled_from(list("abc019.-:/?#@*[] %HTPShtps")), max_size=40)
candidates = st.one_of(
    valid_origins, noise, valid_origins.map(lambda o: o + "/"), noise.map(lambda n: "https://" + n)
)


@given(value=candidates)
def test_accepted_values_are_exact_https_origins(value: str) -> None:
    try:
        parsed = parse_trusted_origin(value)
    except ValueError:
        return
    if parsed is None:
        assert value.strip() == ""
        return
    parts = urlsplit(parsed)
    assert parts.scheme == "https"
    assert parts.path == "" and parts.query == "" and parts.fragment == ""
    assert parts.username is None and parts.password is None
    assert "*" not in parsed and " " not in parsed
    assert parsed == parsed.lower()
    assert parsed == f"https://{parts.netloc}"
    assert parts.port is None or 1 <= parts.port <= 65535


@given(origin=valid_origins)
def test_valid_origins_are_accepted_and_stable(origin: str) -> None:
    parsed = parse_trusted_origin(origin)
    assert parsed is not None
    assert parse_trusted_origin(parsed) == parsed
