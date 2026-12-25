"""Linux epoll and the pinned library's unmodified selectors.py."""
from pathlib import Path

import pytest

from pipeline.tests.test_select_select import compare_program


@pytest.mark.parametrize("name", ["epoll", "selectors"])
def test_epoll(name: str, tmp_path: Path) -> None:
    compare_program(name, tmp_path)
