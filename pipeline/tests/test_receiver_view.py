"""CALL_LIST_APPEND in typed bodies and loop regions. Only the exact arm reads the local without a count."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from pipeline.build import build, to_cpp

HERE = Path(__file__).with_name("receiver_view")


def _body(cpp: str, name: str) -> str:
    start = cpp.index(f"// {'generator' if name == 'gen' else 'function'} {name}  (")
    return cpp[start:].split("\n// function ", 1)[0].split("\n// generator ", 1)[0]


def _check_append(cpp: str, on: bool) -> None:
    for name in ("param", "loop", "deleted", "nested", "checked", "argument", "self_item", "resize"):
        body = _body(cpp, name)
        count = 2 if name == "nested" else 1
        assert body.count("rt::list_append_call(") == count, name
        assert "rt::load_method(" in body, name  # boxed resume still owns the receiver
        checked = name in ("checked", "deleted")
        if not on:
            load = 'rt::load_fast(seq, "seq")' if checked else "rt::Owned::share(seq.get())"
            receivers = re.findall(r"rt::Owned (tv\d+) = " + re.escape(load), body)
            assert len(receivers) == count, name
            for recv in receivers:
                assert f"rt::list_append_call({recv}.get()," in body and f"{recv}.reset();" in body
            continue
        assert "rt::Owned::share(seq.get())" not in body, name
        if checked:
            assert body.index('rt::bound(seq, "seq");') < body.index("rt::is_exact_list(")
        receivers = re.findall(r"rt::list_append_call\((tv\d+),", body)
        assert len(receivers) == count, name
        for recv in receivers:
            assert f"const Obj {recv} = seq.get();" in body
            assert not re.search(rf"\b{recv}\.(reset|release)\(", body)
            guard = body.index(f"rt::is_exact_list({recv});")
            fallback = body.index("if (!list_", guard)
            share = body.index(f"rt::Owned::share({recv});", fallback)
            lookup = body.index(f"rt::load_method_owned(held_{recv},", share)
            assert lookup < body.index("}", fallback)
            assert f"{{held_{recv}.release()," in body


def _check_counted(cpp: str) -> None:
    assert "rt::load_deref(seq," in _body(cpp, "cell")
    assert "Ref::share(seq.get())" in _body(cpp, "gen")
    assert re.search(r"rt::Owned tv\d+ = rt::load_global_cell\(.*S_shared\)", _body(cpp, "global_receiver"))
    assert "rt::Owned::share(seq.get())" in _body(cpp, "walrus")
    assert "rt::Owned::share(d.get())" in _body(cpp, "generic")
    for name in ("global_receiver", "temporary", "walrus", "branch", "join"):
        assert _body(cpp, name).count("rt::list_append_call(") == 1, name
    assert cpp.count("rt::list_append_call(") == len(re.findall(r"rt::list_append_call\(tv\d+\.get\(\),", cpp))


def test_receiver_counts() -> None:
    for switch in ("off", "on"):
        with patch.dict(os.environ, BELLA_VIEWS=switch):
            _check_counted(to_cpp((HERE / "counted.txt").read_text(), "prog.py", "m_prog"))
            _check_append(to_cpp((HERE / "append.txt").read_text(), "prog.py", "m_prog"), switch == "on")


def _run(command: list[str], folder: Path) -> tuple[int, bytes, bytes]:
    # Force a resize to raise in append.txt. Only the children have a limit, and neither test observes capacity.
    cap = ("import os, resource, sys\n"
           "resource.setrlimit(resource.RLIMIT_AS, (256 << 20, 256 << 20))\n"
           "os.execv(sys.argv[1], sys.argv[1:])\n")
    done = subprocess.run([sys.executable, "-c", cap, *command], env=dict(os.environ, PYTHONHASHSEED="0"), cwd=folder,
                          capture_output=True, timeout=120)
    return done.returncode, done.stdout, done.stderr


def test_receivers_on_both_paths() -> None:
    if not shutil.which("g++"):
        return
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for source in sorted(HERE.glob("*.txt")):
            program = folder / (source.stem + ".py")
            program.write_bytes(source.read_bytes())
            want = _run([sys.executable, "-P", "-s", str(program)], folder)
            assert want[0] == 0 and want[1], want
            if source.stem == "append":
                assert b"resize first True" in want[1]
            for switch in ("on", "off"):
                kept = folder / f"{source.stem}-{switch}.cpp"
                with patch.dict(os.environ, BELLA_VIEWS=switch, BELLA_ORACLE="off"):
                    exe = build(program, program.name, keep=kept)
                assert _run([str(exe)], folder) == want, (source.name, switch)
                if source.stem == "append":
                    _check_append(kept.read_text(), switch == "on")
                else:
                    _check_counted(kept.read_text())


if __name__ == "__main__":
    test_receiver_counts()
    test_receivers_on_both_paths()
