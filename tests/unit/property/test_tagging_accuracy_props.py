"""Properties of the accuracy score (BR-Z)."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from closetcast.domain.models import Category, Color, TaggingResult
from closetcast.domain.tagging_accuracy import tagging_accuracy
from tests.strategies.closet import item_tags

names = st.sampled_from([f"{n}.jpg" for n in range(6)])
results = st.dictionaries(
    names,
    st.one_of(
        st.none(),
        st.just(TaggingResult(is_clothing=False)),
        item_tags().map(lambda t: TaggingResult(is_clothing=True, tags=t)),
    ),
)
labels = st.dictionaries(
    names, st.tuples(st.sampled_from(list(Category)[:2]), st.sampled_from(list(Color)[:2]))
)


@given(labels=labels, results=results)
def test_accuracy_equals_a_simple_count(
    labels: dict[str, tuple[Category, Color]], results: dict[str, TaggingResult | None]
) -> None:
    for name in list(labels)[::2]:  # make about half correct
        result = results.get(name)
        if result is not None and result.tags is not None:
            labels[name] = (result.tags.category, result.tags.primary_color)
    report = tagging_accuracy(labels, results)
    right = 0
    for name, label in labels.items():
        r = results.get(name)
        if r and r.tags and (r.tags.category, r.tags.primary_color) == label:
            right += 1
    assert report.correct == right
    assert 0 <= report.accuracy <= 1
    for name in results:
        fewer = {k: v for k, v in results.items() if k != name}
        assert tagging_accuracy(labels, fewer).accuracy <= report.accuracy
