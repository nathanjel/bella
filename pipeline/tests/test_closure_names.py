"""Coverage and classification of the two surveys in tools/missing_names.py.

The compiled comparison runs once, in test_missing_names. These checks need no compiler.
"""
from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path

import pytest

from tools import missing_names as names


def test_the_second_survey_covers_the_rest_of_the_lock() -> None:
    lock = json.loads((names.ROOT / "closure.lock.json").read_text(encoding="utf-8"))
    phase = tomllib.loads((names.ROOT / "manifest.toml").read_text(encoding="utf-8"))["phase1"]
    native = set(phase["mapped"] + phase["core"]) - names.NOT_IMPORTED
    modules = names.source_modules(lock)
    assert native <= names.table().keys()
    assert set(modules) == set(lock["modules"]) - native
    assert set(names.STOPS) <= set(modules)
    assert len(modules) == len(set(modules))
    assert {"annotationlib", "codeop", "_thread", "_pydecimal", "os.path", "unittest.main"} <= set(modules)
    assert modules.index("_thread") < modules.index("_pydecimal")
    program = names.source_program(modules)
    for name in modules:
        assert f"    import {name}\n" in program


def test_each_missing_name_has_one_decision() -> None:
    listed = names.BASELINE.read_text(encoding="utf-8").splitlines()
    marks = names.classifications(names.DOCUMENTED.read_text(encoding="utf-8").splitlines())
    assert sorted(marks) == listed
    assert marks["sys:_current_frames"] == "library/sys.rst:254"
    assert marks["sys:is_remote_debug_enabled"] == "tracked"
    assert marks["_thread._ExceptHookArgs:n_fields"] == "tracked"
    assert marks["code:co_branches"] == "tracked"


def test_missing_malformed_and_duplicate_marks_are_refused() -> None:
    for row in ("m:n", "m:n\t", "m:n\towed", "m:n\tlibrary/foo.rst:0"):
        with pytest.raises(ValueError):
            names.classifications([row])
    with pytest.raises(ValueError):
        names.classifications(["m:n\ttracked", "m:n\tlibrary/foo.rst:1"])


def test_update_preserves_evidence_and_refuses_unmarked_names(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for label in ("BASELINE", "SURPLUS", "DOCUMENTED"):
        path = tmp_path / label
        path.write_text("m:old\ttracked\n" if label == "DOCUMENTED" else "m:old\n", encoding="utf-8")
        monkeypatch.setattr(names, label, path)
    monkeypatch.setattr(names, "ROOT", tmp_path)
    monkeypatch.setattr(names, "compare", lambda: (["m:new"], ["m:helper"]))
    monkeypatch.setattr(sys, "argv", ["missing_names.py", "--update"])
    assert names.main() != 0
    assert names.BASELINE.read_text() == names.SURPLUS.read_text() == "m:old\n"
    names.DOCUMENTED.write_text("m:old\ttracked\nm:new\tlibrary/foo.rst:27\n", encoding="utf-8")
    assert names.main() == 0
    assert names.BASELINE.read_text() == "m:new\n"
    assert names.SURPLUS.read_text() == "m:helper\n"
    assert names.DOCUMENTED.read_text() == "m:new\tlibrary/foo.rst:27\n"
    monkeypatch.setattr(sys, "argv", ["missing_names.py"])
    assert names.main() == 0
    for changed in ("", "m:helper\nm:extra\n"):
        names.SURPLUS.write_text(changed, encoding="utf-8")
        assert names.main() != 0
    names.SURPLUS.write_text("m:helper\n", encoding="utf-8")
    names.DOCUMENTED.write_text("", encoding="utf-8")
    assert names.main() != 0


def test_unfiltered_builtins_are_only_used_for_reporting() -> None:
    native = names.table()["builtins"]
    site = {"quit", "exit", "help", "copyright", "credits", "license"}
    assert not native & site
    reference = names.reference_builtins()
    assert reference == native | site
    assert reference - (native | {"help"}) == site - {"help"}
    assert names.table()["builtins"] == native
    marks = names.classifications(names.DOCUMENTED.read_text().splitlines())
    assert {key for key in marks if key.startswith("builtins:")} == {"builtins:" + name for name in site}
    assert all("builtins/constants.rst:" in marks["builtins:" + name] for name in site)
    assert "reference/datamodel.rst:3320" in marks["FrameLocalsProxy:__setitem__"]
    assert "reference/datamodel.rst:3329" in marks["FrameLocalsProxy:__delitem__"]
    assert "peps/pep-0667.rst:156" in marks["FrameLocalsProxy:keys"]


def test_reporting_only_site_names_do_not_require_native_stops() -> None:
    from pipeline.tests import test_excluded_names

    reported = set(names.BASELINE.read_text().splitlines())
    native = names.table()["builtins"]
    assert {key for key in reported if key.startswith("builtins:")} - set(test_excluded_names.rows()) == {
        "builtins:" + name for name in names.reference_builtins() - native
    }
