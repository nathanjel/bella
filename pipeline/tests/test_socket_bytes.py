"""Unix stream I/O, the library's SocketIO and signals."""
from pathlib import Path

import pytest

from pipeline.tests.test_socket_type import compare_program


@pytest.mark.parametrize("name", ["buffers", "exports", "readers", "signals", "streams", "writers", "partial", "review_bytes"])
def test_socket_bytes(name: str, tmp_path: Path) -> None:
    compare_program(name, tmp_path)
