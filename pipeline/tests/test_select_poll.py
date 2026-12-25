"""pollObject argument conversion and signal re-entry on one thread."""
from pathlib import Path

import pytest

from pipeline.tests.test_select_select import compare_program


@pytest.mark.parametrize("name", ["poll", "poll_signal", "modify_errno"])
def test_poll(name: str, tmp_path: Path) -> None:
    compare_program(name, tmp_path)
