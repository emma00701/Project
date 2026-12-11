"""The test helpers themselves catch what they claim to (Step 17)."""

from __future__ import annotations

import pytest

from closetcast.domain.models import Category
from tests.strategies.domain import closet_of_size
from tests.support.a11y import check_page

GOOD = (
    '<!DOCTYPE html><html lang="en"><body><header><nav></nav></header><main><h1>T</h1>'
    '<label for="q">Q</label><input id="q" name="q" data-testid="q-input">'
    '<img src="/x.png" alt="">'
    '<button type="submit" data-testid="go-button">Go</button></main>'
    "<footer></footer></body></html>"
)


def test_a_good_page_passes() -> None:
    assert check_page(GOOD) == []


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (('lang="en"', ""), "lang"),
        (("<h1>T</h1>", ""), "exactly one h1"),
        (("<h1>T</h1>", "<h1>T</h1><h1>U</h1>"), "exactly one h1"),
        (('alt=""', ""), "img without alt"),
        (('<label for="q">Q</label>', ""), "<input> without a label"),
        ((">Go<", "><"), "button without an accessible name"),
        (('data-testid="go-button"', ""), "without data-testid"),
        (("<footer></footer>", ""), "missing <footer>"),
        (("<main>", "<main><script>x()</script>"), "inline <script>"),
        (("<main>", '<main style="color:red">'), "inline style"),
        (('<img src="/x.png" alt="">', '<p id="q">dup</p>'), "duplicate id"),
    ],
)
def test_each_problem_is_reported(change: tuple[str, str], problem: str) -> None:
    html = GOOD.replace(*change)
    assert any(problem in found for found in check_page(html)), check_page(html)


def test_closet_of_size_500_is_valid_and_varied() -> None:
    closet = closet_of_size(500)
    assert len(closet) == 500
    assert len({item.id for item in closet}) == 500
    assert {item.category for item in closet} == set(Category)
    assert {item.warmth for item in closet} == {1, 2, 3, 4, 5}
