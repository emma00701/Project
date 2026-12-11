from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from closetcast.db.session import Database
from tests.support.db import make_db
from tests.support.fixed import FixedClock


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    db = make_db(tmp_path)
    yield db
    db.dispose()
