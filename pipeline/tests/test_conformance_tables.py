"""Integrity of the two published views of the deviation register."""
from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import tomllib
import unittest
from collections import Counter
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools import render_conformance as render

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
DATA = DOCS / "conformance"
GENERATOR = ROOT / "tools/render_conformance.py"
SPEC = DOCS / "dialect-spec.md"


def published_ids(text: str, heading: str) -> list[str]:
    body = text.split(heading + "\n", 1)[1].split("\n#", 1)[0]
    return re.findall(r"^\| (?:\w+ \| )?`?(D-\d\d[a-z]*)`? \|", body, re.M)


def check_lists(text: str, entries: set[str], departures: set[str]) -> None:
    assert Counter(published_ids(text, "### Departures from the documents")) == Counter(departures)
    assert Counter(published_ids(text, "### Entry index")) == Counter(entries)


class Tables(unittest.TestCase):
    def test_corrected_judgments(self) -> None:
        clauses = {k + c["suffix"]: c for k, group in render.load().items() for c in group}
        for kind, labels in {
            "requires": "38c", "silent": "04d 24c 21b 25f 65b 34ad",
            "open": "24e 25k 65g", "departs": "21f 34g 34h 34i 34p",
        }.items():
            for label in labels.split():
                self.assertEqual(clauses["D-" + label]["reference"], kind, label)
        for kind, labels in {
            "requires": "68d 68e 68f 68g 78a 78b 80a 80b",
            "silent": "54d 79a 79b 80c",
        }.items():
            for label in labels.split():
                clause = clauses["D-" + label]
                self.assertEqual((clause["reference"], clause["relation"]), (kind, "different"), label)
                self.assertTrue(clause["pointer"], label)
        for label in ("68d", "68e"):
            self.assertEqual(clauses["D-" + label]["pointer"], "pipeline/tests/test_scope_resolution.py")
        self.assertIn("optional-module", clauses["D-20d"]["note"])
        self.assertIn("pyvenv.cfg", clauses["D-21f"]["scope"])
        self.assertIn("_exec", clauses["D-34p"]["bella"])
        self.assertIn("reloadable Python source", clauses["D-34p"]["scope"])
        for label in ("34g", "34h", "34i"):
            self.assertIn("SourceFileLoader", clauses["D-" + label]["scope"])
            self.assertIn("not covered", clauses["D-" + label]["coverage"])
        for label in ("18a", "18c"):
            self.assertIn("§8:182", clauses["D-" + label]["coverage"])
            self.assertIn("§4", clauses["D-" + label]["coverage"])
        self.assertEqual(clauses["D-18c"]["coverage"],
                         "§8:182 ignores .start under E-04 for site customisation (.start not named separately in §4)")
        for label, date in {"15b": "3.11", "34a": "3.4", "34h": "3.4", "34i": "3.3",
                            "34n": "3.5", "34p": "3.4"}.items():
            self.assertEqual(clauses["D-" + label]["since"], date)
        self.assertIn("3.15", clauses["D-04g"]["since"])
        language, library, *_ = render.maps()
        units = {r["unit"]: r for r in language + library}
        self.assertIn("ModuleNotFoundError", units["ssl"]["import_result"])
        self.assertIn("D-21f", units["sys"]["departures"])
        for unit, key in (("signal", "D-24c"), ("gc", "D-24e"), ("signal", "D-25k"), ("sys", "D-65g")):
            self.assertIn(key, units[unit]["differences"])
            self.assertNotIn(key, units[unit]["departures"])
        self.assertEqual(units["001.1"]["disposition"], "supported")
        self.assertEqual(Counter(r["disposition"] for r in language),
                         Counter(supported=315, later=15, excluded=35, partial=30, background=20))
        self.assertEqual(Counter(r["disposition"] for r in library),
                         Counter({"present": 202, "absent": 197, "partial": 91, "not-applicable": 19, "later": 1}))
        self.assertEqual(Counter(c["reference"] for k, g in render.load().items() if int(k[2:]) <= 77 for c in g),
                         Counter(silent=112, open=79, departs=41, requires=16))
        self.assertEqual([units[k]["disposition"] for k in ("030.1", "queue", "ssl")], ["supported", "present", "later"])
        for suffix in "ghi":
            self.assertIn("D-34" + suffix, units["importlib.machinery"]["departures"])
        for name in ("dir", "vars"):
            self.assertIn("imports.cpp:refuse_bootstrap_namespace", units["function/" + name]["stops"])
        summary = (DOCS / "conformance.md").read_text().split("### Counts by chapter\n")[1].split("\n#")[0]
        compiled_promises = sum(r["how"] == "compiled" and r["promised"] in {"[P1]", "[P4]"} for r in library)
        for line in ("Language · Compound statements | 38 | 36 | — | 1 | 0 | 0 | 1 | 0",
                     "Built-ins · functions | 73 | — | 48 | 24 | 0 | 0 | 0 | 1",
                     f"Modules · compiled from source | 84 | {compiled_promises} | 45 | 38 | 1 | 0 | 0 | 0"):
            self.assertIn(line, summary)

    def test_register_map_links(self) -> None:
        language, library, peps, _ = render.maps()
        units = {r["unit"]: r["differences"].split() for r in language + library}
        provisions = {r["row"]: r["clauses"].split() for r in peps}
        for label, keys, rows in (
            ("54d", "085.3 101.1", "626.2"),
            ("68d", "125.1 126.1 151.1", "695 709"),
            ("68e", "125.1 126.1 151.1", "709"),
            ("68f", "101.1 125.1 151.1", "709"),
            ("68g", "033.1 126.1 151.1", "695 709"),
            ("78a", "010.1", "343"),
            ("78b", "032.1", "492"),
            ("79a", "070.1 231.1 annotationlib codeop", ""),
            ("79b", "070.1 sys asyncio _thread functools operator type/bytearray type/code type/frame type/function", ""),
            ("80a", "function/isinstance", "604 3119"),
            ("80b", "function/issubclass", "604 3119"),
            ("80c", "function/isinstance function/issubclass", ""),
        ):
            for key in keys.split():
                self.assertIn("D-" + label, units[key], key)
            for row in rows.split():
                self.assertIn("D-" + label, provisions[row], row)

    def test_phase_four(self) -> None:
        language, library, peps, gaps = render.maps()
        protocols = set("030.1 031.1 032.1 061.1 062.1 117.1 118.1 118.2 118.3 119.1 119.2 "
                        "120.1 120.2 133.7 153.1 153.2 153.3 155.3 156.2 158.1 167.1 264.2".split())
        self.assertEqual({r["unit"] for r in language if "[P4]" in r["spec"]}, protocols)
        for row in language:
            if row["unit"] in protocols:
                self.assertEqual(row["disposition"], "supported", row["unit"])
                self.assertRegex(row["evidence"], r"C-\d+-\d+")
                self.assertNotIn("milestone", row["note"])
        modules = {r["unit"]: r for r in library if r["kind"] == "module"}
        self.assertEqual({k: r["disposition"] for k, r in modules.items() if r["promised"] == "[P4]"}, {
            "asyncio": "partial", "concurrent.futures": "partial", "queue": "present",
            "select": "present", "selectors": "present", "socket": "partial",
        })
        for name in ("asyncio", "socket", "concurrent.futures", "subprocess"):
            self.assertIn("#scheduled-work", modules[name]["stops"])
        self.assertIn("eager_start=True", modules["asyncio"]["stops"])
        self.assertIn("phase 4", modules["subprocess"]["flag"])
        for row in library:
            if row["unit"] in {"function/aiter", "function/anext", "type/async_generator"}:
                self.assertIn("[P4]", row["spec"])
                self.assertRegex(row["evidence"], r"C-\d+-\d+")
            if row["unit"] in {"function/aiter", "function/anext"}:
                self.assertEqual(row["spec"], "§3:66 Builtins [P1] + §3:52 Statements, async [P4]")
            if row["unit"] == "type/async_generator":
                self.assertIn("#excluded-operations", row["stops"])
        for name in ("subprocess", "ssl", "threading"):
            self.assertEqual(modules[name]["promised"], "[P2+]")
        self.assertEqual(modules["sys"]["promised"], "[P1]")
        for hook in ("asyncgen_hooks", "coroutine_origin_tracking_depth"):
            for action in ("get", "set"):
                self.assertIn(f"{action}_{hook}", modules["sys"]["note"])
        for row in peps:
            if row["row"] in {"492", "525", "530", "654"}:
                self.assertEqual(row["disposition"], "supported")
                self.assertIn("[P4]", row["note"])
            if row["row"] in {"446.2", "475.2", "567.2", "3148", "3156"}:
                self.assertEqual(row["disposition"], "partial")
                self.assertIn("#scheduled-work", row["note"])
        for row in gaps:
            if row["PEP"] == "525":
                self.assertIn("[P4]", row["compiled"])
        for path in (SPEC, DOCS / "conformance.md"):
            self.assertIn("[P4] arrived with phase 4 and is available now", path.read_text())

    def test_frontend_witnesses(self) -> None:
        from pipeline.l1 import frontend, grammar

        for source, error, text in [
            ("[*xs for xs in ()]", grammar.Unsupported, "PEP 798"),
            ("{*xs for xs in ()}", grammar.Unsupported, "PEP 798"),
            ("{**xs for xs in ()}", grammar.Unsupported, "PEP 798"),
            ("(*xs for xs in ())", grammar.Unsupported, "PEP 798"),
            ("def f():\n    global __builtins__\n", grammar.DialectError, "a global declaration"),
            ("def f():\n    from pkg.__builtins__ import x\n", grammar.DialectError, "importing a submodule"),
            ("class C:\n    def f(self):\n        del self\n        super()\n", grammar.Unsupported, "after deletion of the first argument"),
            ("class C:\n    def f(self, flag):\n        if flag: del self, flag\n        super()\n",
             grammar.Unsupported, "after deletion of the first argument"),
        ]:
            compile(source, "example.py", "exec")
            with self.assertRaisesRegex(error, text):
                frontend.lower(source, "example.py")
        for source in (
            "def f():\n    from __builtins__ import x\n",
            "class C:\n    def f(self, flag):\n        if flag: del self\n        super()\n",
            "class C:\n    def f(self):\n        super()\n        del self\n",
        ):
            frontend.lower(source, "example.py")

    def test_review_predicates(self) -> None:
        stops = render.read_map("stops")
        def cases(message: str) -> set[tuple[str, str]]:
            return {(r["standing"], r["condition"]) for r in stops if message in r["message"]}
        self.assertEqual(cases("super() after deletion of the first argument"), {
            ("later", "Zero-argument super() after deleting the first argument"),
            ("open", "Zero-argument super() with a live first argument when deletion cannot be ruled out"),
        })
        self.assertEqual(cases("allocating an instance of a subclass of super"), {
            ("internal", "Allocate an instance of a subclass of super"),
        })
        self.assertEqual(cases("sys.excepthook with"), {
            ("open", "Pass an exception proxy with __traceback__ to sys.excepthook"),
        })
        self.assertEqual({r["condition"]: r["standing"] for r in stops if "display_invalid_exception" in r["site"]}, {
            "Report an exception after deleting sys.stderr": "decided",
            "Report an exception with unwritable sys.stderr": "later",
        })
        self.assertEqual(cases("locals() inside a list"), {
            ("later", "locals() inside an inlined list, set or dict comprehension in a function"),
            ("decided", "locals() inside an inlined list, set or dict comprehension in a class or module"),
        })
        for call in ("eval", "exec"):
            self.assertEqual(cases(f"{call}() in a function or class body"), {
                ("decided", f"Staged {call} with implicit function locals"),
                ("open", f"Staged {call} with implicit class locals"),
            })
        modules = "_frozen_importlib or _frozen_importlib_external"
        self.assertEqual({(r["condition"], r["standing"], r["clauses"], r["decided_by"].split(" → ")[0])
                          for r in stops if r["via"] == "runtime/src/imports.cpp:module_dict_get"
                          and r["site"] == "runtime/src/imports.cpp:refuse_bootstrap_namespace"}, {
            (f"vars() of {modules}", "registered", "D-34ab", ""),
            (f"Read __dict__ directly on {modules}", "decided", "", "RL-419"),
        })
        self.assertEqual(cases("compile at {site} of a {type}"), {
            ("excluded", "Compile run-only source other than str or bytes that the dry run never sees"),
            ("open", "Definition-time compile of source rejected for its representation"),
        })
        run_only = next(r for r in stops if r["condition"].startswith("Compile run-only source"))
        self.assertIn("E-01", run_only["spec"])
        units = {r["unit"]: r for rows in render.maps()[:2] for r in rows}
        for key, words in {"269.1": "ModuleNotFoundError", "273.1": "declaration alone",
                           "072.3": "custom mro", "102.2": "UnboundLocalError"}.items():
            self.assertIn(words, units[key]["note"])
        self.assertFalse(cases("outside any frame"))
        for name in ("_fix_co_filename", "_override_frozen_modules_for_tests", "_contextvars", "Invalid replacement builtins"):
            self.assertTrue(any(name in r["condition"] and r["standing"] == "tracked" for r in stops))
        self.assertTrue(any("io.StringIO.__new__" in r["note"] and r["standing"] == "open" for r in stops))
        self.assertTrue(any("operators, calls or branches" in r["message"] and r["standing"] == "build" for r in stops))

    def test_repaired_stops_in_maps(self) -> None:
        language, library, *_ = render.maps()
        units = {r["unit"]: r for r in language + library}
        self.assertIn("__classcell__", units["102.1"]["note"])
        self.assertIn("test_small_stops_frontend.py", units["102.2"]["evidence"])
        self.assertIn("test_namespace_package_stop", units["190.1"]["evidence"])
        self.assertIn("test_small_stops_frontend.py", units["269.1"]["evidence"])
        for name in ("globals", "issubclass"):
            row = units["function/" + name]
            self.assertEqual((row["disposition"], row["stops"]), ("present", ""), name)
        self.assertIn("D-80b", units["function/issubclass"]["differences"])
        # A refusal shared with another unit can still limit a built-in.
        for unit, site in (("function/delattr", "refuse_own_hash_name"), ("function/super", "_mark_deleted_super"),
                           ("type/type", "type_new"), ("sys", "try_invalid_printer")):
            self.assertEqual(units[unit]["disposition"], "partial", unit)
            self.assertIn(site, units[unit]["stops"])
        self.assertNotIn("delattr_given", units["function/delattr"]["stops"])
        self.assertNotIn("#unresolved-scope", units["type/type"]["stops"])
        for name in ("locals", "vars", "dir"):
            row = units["function/" + name]
            self.assertEqual(row["disposition"], "partial", name)
            self.assertIn("frame_locals", row["stops"])
            self.assertNotIn("outside any frame", row["stops"])
            self.assertNotIn("#open-stops", row["stops"])

    def test_metadata_and_class_information_stops(self) -> None:
        from pipeline.tests.test_type_metadata import STOPS

        stops = render.read_map("stops")
        sites = {"runtime/src/types.cpp:" + name for name in ("type_sizes", "type_offsets", "type_flags", "descriptor_doc")}
        metadata = [r for r in stops if r["site"] in sites]
        self.assertEqual(len(metadata), 5)
        for row in metadata:
            self.assertEqual(row["standing"], "internal")
            self.assertIn("control", row["witness"])
            self.assertIn("test_renamed_c_types.py", row["witness"])
        witnesses = [r for r in stops if "pipeline/tests/test_type_metadata.py" in r["witness"]]
        for name, message in STOPS.items():
            with self.subTest(name=name):
                self.assertTrue(any(r["message"].replace("{name}", name.removeprefix("builtins.")) == message
                                    and name in r["witness"] for r in witnesses))
        self.assertFalse(any(r["unit"] == "function/issubclass" for r in stops))
        omissions = [r for r in stops if r["site"] == "runtime/src/call.cpp:refuse_omission"]
        self.assertEqual(Counter(r["standing"] for r in omissions), Counter(excluded=35, decided=2))
        self.assertEqual({r["via"].split()[0] for r in omissions},
                         {"runtime/src/call.cpp:" + f for f in ("refuse_in", "refuse_shadowed", "refuse_absent_data_descriptor")})

    def test_inventory_sites(self) -> None:
        from tools import stop_sites

        stops = render.read_map("stops")
        self.assertEqual(stop_sites.differences(ROOT, stops), [])
        locked = json.loads((ROOT / "closure.lock.json").read_text())
        for module, functions in locked["unsupported_functions"].items():
            for function in functions:
                self.assertIn(f"{module}:{function}", {r["condition"] for r in stops})
        for row in stops:
            for path in re.findall(r"pipeline/tests/[\w./-]+\.py", row["witness"]):
                self.assertTrue((ROOT / path).exists(), path)

    def test_source_pointers(self) -> None:
        for path in [*DATA.glob("*.*"), *ROOT.glob("conformance/names-*.txt"), DOCS / "conformance.md", SPEC]:
            with self.subTest(path=path.name):
                source = path.read_text()
                if path == SPEC:
                    source = source.split(render.START)[1].split(render.END)[0]
                self.assertIsNone(re.search(r"\.(?:cpp|hpp|py|txt|toml):\d", source))

    def test_specification_lines(self) -> None:
        # Check the words at each destination. A moved row can leave another valid row in its place.
        sections: dict[tuple[str, int], str] = {}
        section = ""
        for number, line in enumerate(SPEC.read_text().splitlines(), 1):
            if heading := re.match(r"## (\d+)\. ", line):
                section = heading[1]
            sections[section, number] = line

        ledger = "The phase-1 set is a dependency-closed manifest"
        computed = "Imports with a computed name"
        reached = "What a compiled module may contain"
        # Most stops use the specification's first column. Others abbreviate or describe the rule.
        labels = {
            "sys.modules": "Imports", "Question 80": "E-02", "Definition-time staging": "The staging exemption",
            "staging": "The staging exemption", "Class mutation": "What is deliberately not excluded",
            "Literal class": "A method assigned on a class", "Computed access": "`getattr`, `setattr`",
            "Computed class": "`setattr(Cls, computed, v)`", "Runtime class": "`type(name, bases, ns)`",
            "Threads and async": "Threads, the island", "Unbounded int": "`int`", "All str": "`str`",
            "Octet views": "`bytes`, `bytearray`", "Type metadata": "`type`", "Sentinel": "`sentinel`",
            "sys,": "Files and OS", "Child processes": "Process and signals, later",
            "Import guards": "Import guards (", "Statements, async": "Statements, async",
            "Functions, reflection": "Functions, reflection", "Classes, later": "Classes, later",
            "Data model, later": "Data model, later",
            "Archive on sys.path": "Persistence and compression", "Persistence": "Persistence and compression",
            "Unlisted modules": ledger, "Closure ledger": ledger, "Compiled dependencies": ledger,
            "concerns a reached statement": reached, "Computed imports": computed,
            "promises ModuleNotFoundError": computed, "What a compiled module may contain": reached,
            "Environment": "Environment.", "ignores": "Environment.", "Staging contract": "Staging contract.",
        }
        def library_anchor(unit: str, section: str, words: str, offset: int) -> str:
            if section == "3":
                if unit == "copyreg":
                    return "Data model, later"
                if unit in {"function/aiter", "function/anext"}:   # promised as built-ins, and as part of async
                    return "Builtins" if words.startswith("Builtins") else "Statements, async"
                if unit == "type/async_generator":
                    return "Statements, async"
                return {"exception": "Exceptions", "threadsafety": "Threads, processes, signals",
                        "constant": "Builtins", "function": "Builtins"}[unit.partition("/")[0]]
            if section == "4":
                return ("E-02", "E-07")[offset] if unit.startswith("type/") else "E-01"
            if section == "6":
                if unit in {"function/memoryview", "type/memoryview"}:
                    return "`bytes`, `bytearray`"
                return "`None`, `NotImplemented`"
            if section == "8":
                staged = {"dataclasses", "function/compile", "function/eval", "function/exec"}
                return "Staging contract." if unit in staged else "Environment."
            self.assertEqual(section, "7")
            if unit == "sys" and offset:
                return "Concurrency on one thread"
            if offset:
                return "The `codeop` shim"
            if unit in {"encodings", "importlib"}:
                return computed
            if words.startswith("(default)") or unit in {"gc", "tokenize"}:
                return ledger
            if unit == "ssl" and words.startswith(")"):
                return "Import guards"
            return ""  # A named module in the standard library table.

        for path in DATA.iterdir():
            if not path.is_file():
                continue
            for index, line in enumerate(path.read_text().splitlines(), 1):
                self.assertNotRegex(line, r"§\d+ lines? \d+", "use §section:line for checked pointers")
                unit = line.partition("\t")[0]
                for ref in re.finditer(r"§(\d+):(\d+(?:,\d+)*)", line):
                    words = line[ref.end():].lstrip()
                    for offset, coordinate in enumerate(ref[2].split(",")):
                        target = sections.get((ref[1], int(coordinate)), "")
                        where = f"{path.name}:{index} {ref[0]} → {target[:60]}"
                        if path.name == "library-map.tsv":
                            prefix = library_anchor(unit, ref[1], words, offset)
                            if not prefix:
                                name = "ctypes.pythonapi" if unit == "ctypes" else unit
                                self.assertIn(f"`{name}`", target, where)
                                continue
                        elif words.startswith("Concurrency"):
                            threads = unit == "_thread" or words.startswith("Concurrency, threads")
                            prefix = "Concurrency, threads" if threads else "Concurrency on one thread"
                        else:
                            prefix = next((v for k, v in labels.items() if words.startswith(k)), "")
                            if not prefix:
                                title = target.removeprefix("| ").partition(" | ")[0]
                                self.assertTrue(title and words.startswith(title), where)
                                continue
                        self.assertTrue(target.removeprefix("| ").startswith(prefix), where)

        # Each retained provision has a numeric spec_line. Check its own destination
        # independently of the line number, even when two provisions share a PEP.
        provisions = {
            ("2", "`sys.getsizeof` values"): "412",
            ("2", "Performance, memory footprint"): "831",
            ("3", "The grammar is CPython"): "223 236 263 414 515 617 3112 3113 3120 3127 3131",
            ("3", "Statements |"): "203 341 526 572 634 635 636 758 765 3132",
            ("3", "Statements, async |"): "492 525 530",
            ("3", "Expressions |"): "202 274 289 308 448 465 498 701 750 798",
            ("3", "Functions |"): "232 318 468 570 614 3102 3155",
            ("3", "Functions, reflection |"): "362 362.2 484.2 646 649 649.2 695 696 749 749.2 3107",
            ("3", "Classes |"): "252 253 487 520 560 3115 3129 3135",
            ("3", "Data model |"): "205 207 208 234 307 357 424 3101 3114",
            ("3", "Data model, later |"): "307.2 560.2 574 688 695.2 3118.2 3137.2 3154",
            ("3", "Exceptions |"): "343 352 409 415 654 657 678 709.4 3109 3110 3134 3151",
            ("3", "Generators |"): "255 342 380 479",
            ("3", "Imports |"): "221 328 420 562 810",
            ("3", "Scoping |"): "227 667 709 709.2 3104",
            ("3", "Modules |"): "302.2 366 451",
            ("3", "Builtins |"): "214 278 553 585 604 3105 3111",
            ("3", "Threads, processes, signals |"): "684",
            ("4", "E-01 |"): "236.2 667.3 762",
            ("4", "E-02 |"): "492.2 525.2 626.2 657.2 667.2 3134.2",
            ("4", "E-03 |"): "454 578 626 669 709.3 768 799",
            ("4", "E-04 |"): "250 273.2 302 370 451.2 810.3 829",
            ("4", "E-05 |"): "683",
            ("4", "E-08 |"): "264",
            ("6", "`int`"): "237 238 285",
            ("6", "`float`"): "331 378 682",
            ("6", "`str`"): "100 261 393 456 616 3138",
            ("6", "`bytes`, `bytearray`"): "358 461 688.2 3118 3137",
            ("6", "`dict`"): "584 3106",
            ("6", "`set`, `frozenset`"): "218",
            ("6", "`frozendict`"): "814",
            ("6", "`range`, `slice`"): "201 260 279 322 618",
            ("6", "`type`"): "3119",
            ("6", "`sentinel`"): "661 661.2",
            ("7", "Core data |"): ("309 372 435 443 484 544 557 567 586 589 591 593 612 613 647 "
                                   "655 673 675 681 698 705 728 742 747 800"),
            ("7", "Text |"): "100.2 292 293 305",
            ("7", "Numbers |"): "327 450 485 628 791 3141",
            ("7", "Dates |"): "418 495 564 615",
            ("7", "Files and OS |"): "277 383 428 428.2 446 471 475 519 524 3116",
            ("7", "Process and signals, later |"): "324 371",
            ("7", "Concurrency on one thread |"): "567.2 3148 3156",
            ("7", "Concurrency, threads |"): "703",
            ("7", "Network |"): "446.2 466 475.2 476 493",
            ("7", "Persistence and compression |"): "273 706 784",
            ("7", "Hashing and security |"): "506",
            ("7", "Development |"): "230 282 389 702",
            ("7", ledger): "282.2 391 417 441 680 734 3108 3144",
            ("7", computed): "594 632",
            ("8", "A program is a closed world"): "488 552 3147",
            ("8", "Entry and exit."): "217 338",
            ("8", "Environment."): "230.2 235 405 421 528 529 538 540 565 578.2 587 597 686 810.2",
            ("9", "- Objects on a reference cycle"): "442",
        }
        anchors = {key: anchor for anchor, keys in provisions.items() for key in keys.split()}
        peps = render.read_map("pep-map")
        self.assertEqual(set(anchors), {r["row"] for r in peps if not r["set_aside"]})
        for row in peps:
            if row["set_aside"]:
                self.assertFalse(row["spec_line"])
                continue
            with self.subTest(provision=row["row"], line=row["spec_line"]):
                section, prefix = anchors[row["row"]]
                target = sections[section, int(row["spec_line"])]
                self.assertTrue(target.removeprefix("| ").startswith(prefix), (prefix, target[:60]))

    def test_stop_sweep(self) -> None:
        from tools import stop_sites

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = {
                "runtime/src/example.cpp": (
                    'void f() { throw NotImplemented("bad " + name + " in " "f"); }\n'
                    '[[noreturn, gnu::cold, gnu::noinline]] void g() { throw NotImplemented("bad " + name + " in f"); }\n'
                    'void h() { if (x) throw NotImplemented("again"); return NotImplemented("again"); }\n'
                    '// throw NotImplemented("comment");\n'
                ),
                "runtime/prelude/example.py": 'def f(name):\n    _bella_refuse("bad " + name)\n',
                "pipeline/l1/frontend.py": 'def lower():\n    raise L.Unsupported("a construct")\n',
            }
            rows = [{"site": site, "message": message} for site, message in (
                ("runtime/src/example.cpp:f", "bad {name} in f"),
                ("runtime/src/example.cpp:g", "bad {name} in f"),
                ("runtime/src/example.cpp:h runtime/src/example.cpp:h#2", "again"),
                ("runtime/prelude/example.py:f", "bad {name}"),
                ("pipeline/l1/frontend.py:lower", "a construct"),
            )]
            for path, source in files.items():
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(source)
            self.assertEqual(stop_sites.differences(root, rows), [])
            for path, source in files.items():
                (root / path).write_text("\n\n" + source)
            self.assertEqual(stop_sites.differences(root, rows), [])
            for path, source in files.items():
                with self.subTest(path=path):
                    (root / path).write_text(source.replace("bad", "new", 1).replace("a construct", "new"))
                    errors = stop_sites.differences(root, rows)
                    self.assertEqual(len(errors), 2, errors)
                    self.assertTrue(any("missing" in e and "new" in e for e in errors))
                    self.assertTrue(any("gone" in e and path in e for e in errors))
                    (root / path).write_text(source)

    def test_stop_sweep_skips_only_the_evaluator_loader(self) -> None:
        from tools import stop_sites

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "pipeline/l1/modules.py"
            path.parent.mkdir(parents=True)
            path.write_text(
                'def eval1_loader():\n    def exec_module():\n        raise Unsupported("evaluator only")\n'
                'def lower_file():\n    raise Unsupported("shared lowering")\n'
            )
            self.assertEqual(stop_sites.differences(root, [
                {"site": "pipeline/l1/modules.py:lower_file", "message": "shared lowering"},
            ]), [])

    def test_stop_sweep_shared_messages(self) -> None:
        from tools import stop_sites

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "runtime/src/call.cpp"
            path.parent.mkdir(parents=True)
            source = (
                'constexpr std::string_view REASON = "declined";\n'
                'constexpr AbsentByEntry ABSENT_BY_ENTRY[] = {{"demo:x", REASON}};\n'
                'void f() { throw NotImplemented(absent_name(scope, name)); }\n'
            )
            path.write_text(source)
            rows = [{"site": "runtime/src/call.cpp:f", "template": "{}.{} ({})",
                     "message": "demo.x (declined)", "via": "runtime/src/call.cpp:ABSENT_BY_ENTRY"}]
            self.assertEqual(stop_sites.differences(root, rows), [])
            path.write_text(source.replace("declined", "changed"))
            errors = stop_sites.differences(root, rows)
            self.assertTrue(any("changed" in e and "missing" in e for e in errors))
            self.assertTrue(any("declined" in e and "gone" in e for e in errors))
            path.write_text(source)
            test = root / "pipeline/tests/test_demo.py"
            test.parent.mkdir(parents=True)
            test.write_text('size = 70\nassert size > 1\n')
            self.assertEqual(stop_sites.differences(root, rows), [])
            test.write_text('check_output(done, 70, b"", b"bella: not implemented: demo.x (declined)")')
            self.assertIn("missing witness: pipeline/tests/test_demo.py", stop_sites.differences(root, rows))

    def test_socket_stop_callers(self) -> None:
        from tools import stop_sites

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "runtime/src/socket.cpp"
            path.parent.mkdir(parents=True)
            path.write_text('void deferred(string name) { throw NotImplemented("socket." + name); }\n'
                            'void read() { require_family(family, "read"); }\n')
            rows = [{"site": "runtime/src/socket.cpp:deferred", "message": "socket.read", "template": "socket.{}"}]
            self.assertEqual(stop_sites.differences(root, rows), [])
            path.write_text(path.read_text().replace('"read"', '"write"'))
            errors = stop_sites.differences(root, rows)
            self.assertTrue(any("socket.write" in error for error in errors))
            self.assertTrue(any("socket.read" in error for error in errors))

    def test_named_stops(self) -> None:
        from pipeline.tests import test_excluded_names as native

        stops = render.read_map("stops")
        names = {r["message"].split(" (")[0]: r["message"] for r in stops}
        for key in set(native.rows()) - native.READS.keys():
            name = key.replace(":", ".")
            self.assertIn(name, names)
            suffix = f" {native.EXCLUDED[key]})" if key in native.EXCLUDED else native.NOT_YET
            self.assertTrue(names[name].endswith(suffix), name)
        manifest = tomllib.loads((ROOT / "manifest.toml").read_text())
        for table in ("refused", "unstaged", "entry_stops"):
            for name, message in manifest[table].items():
                self.assertTrue(any(r["condition"].startswith(name) and r["message"] == message for r in stops), name)
        modules = set(manifest["excluded"]["modules"]) - {"tracemalloc", "ctypes.pythonapi"}
        self.assertLessEqual({"Import " + name for name in modules}, {r["condition"] for r in stops})
        for row in stops:
            self.assertNotIn('" "', row["message"])
            self.assertNotIn(" + ", row["message"])

    def test_stops(self) -> None:
        stops = render.read_map("stops")
        bootstrap = {r["clauses"] for r in stops if r["unit"] == "importlib"}
        self.assertLessEqual({"D-34aa", "D-34ab", "D-34ac", "D-34p", "D-34ad"}, bootstrap)
        machinery = [r for r in stops if r["unit"] == "importlib.machinery"]
        for method, suffix in (("get_code", "g"), ("get_source", "g"), ("source_to_code", "h"), ("get_data", "i")):
            self.assertTrue(any(r["condition"].endswith(method) and r["clauses"] == "D-34" + suffix for r in machinery))
        for row in ({"unit": "ssl"}, {"clauses": "D-34x"}, {"clauses": ""}):
            stop = next(r for r in machinery if r["clauses"] == "D-34g")
            with self.subTest(row=row), self.assertRaises(ValueError):
                render.validate_stops([{**stop, **row}], render.maps(), render.load())
        opened = [r for r in stops if r["standing"] == "open"]
        self.assertEqual(Counter(r["standing"] for r in stops if r["unit"] == "269.1"),
                         Counter(excluded=3, decided=2))
        self.assertEqual({(r["condition"], r["standing"]) for r in stops if r["unit"] == "273.1"}, {
            ("global __builtins__ without a write", "decided"),
            ("global __builtins__ followed by assignment", "excluded"),
        })
        declaration = next(r for r in stops if r["condition"] == "global __builtins__ without a write")
        self.assertTrue(declaration["decided_by"].startswith("2026-11-25 — Question 46 changed"))
        self.assertIn("“and any `global __builtins__`”", declaration["decided_by"])
        namespace = {r["condition"]: r for r in stops if r["unit"] == "190.1"}
        self.assertEqual(set(namespace), {"Discover children of namespace package", "Import namespace package"})
        self.assertEqual({r["standing"] for r in namespace.values()}, {"decided"})
        discovery = namespace["Discover children of namespace package"]
        self.assertTrue(discovery["decided_by"].startswith("2026-11-12 — the path finder's discovery"))
        self.assertIn("“A namespace package, whose portions the registry does not keep, stops by name.”",
                      discovery["decided_by"])
        imported = namespace["Import namespace package"]
        self.assertTrue(imported["decided_by"].startswith("2026-12-30 — importing a namespace package"))
        self.assertIn("add an empty one", imported["message"])
        self.assertEqual({(r["standing"], r["message"]) for r in stops if r["site"] == "runtime/src/imports.cpp:namespace_package"},
                         {("decided", imported["message"]), ("specified", imported["message"])})
        evidence = imported["note"]
        self.assertIn("docs/emitter.md §4a", evidence)
        self.assertIn("“A namespace package is refused when imported.”", evidence)
        for unit, state, source in (
            ("function/locals", "later", "2026-12-03"), ("102.2", "later", "2026-12-03"),
            ("072.3", "later", "2026-12-03"), ("072.3", "decided", "2026-11-12"),
            ("function/vars", "decided", "2026-11-15"), ("function/dir", "decided", "2026-11-15"),
        ):
            with self.subTest(unit=unit, state=state):
                self.assertTrue(any(r["unit"] == unit and r["standing"] == state
                                    and r["decided_by"].startswith(source) for r in stops))
        self.assertFalse(any("eval2.py" in r["site"] or "eval1.py" in r["site"] for r in opened))
        detail = (DOCS / "conformance.md").read_text()
        for state, heading in render.STOP_HEADINGS.items():
            body = detail.split("### " + heading + "\n")[1].split("\n#")[0]
            rows = [line.split(" | ") for line in body.splitlines() if line.startswith("| ")][2:]
            self.assertEqual(Counter((line[0][2:], line[1]) for line in rows),
                             Counter((render.cell(r["unit"]), render.cell(r["condition"]))
                                     for r in stops if r["standing"] == state))
        for field in ("unit", "condition", "message", "site", "spec", "witness", "standing"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                render.validate_stops([{**opened[0], field: " "}], render.maps(), render.load())
        with self.assertRaises(ValueError):
            render.validate_stops([{**opened[0], "unit": "unknown"}], render.maps(), render.load())

    def test_stop_evidence(self) -> None:
        stops = render.read_map("stops")
        self.assertEqual(Counter(r["standing"] for r in stops), Counter({
            "open": 19, "decided": 106, "internal": 36, "build": 2, "relay": 4,
            "later": 116, "excluded": 114, "registered": 63, "specified": 15,
            "tracked": 4, "runtime-only": 1, "observed": 3, "unresolved": 5,
        }))
        self.assertEqual({r["standing"] for r in stops
                          if r["message"] == "_socket.sendmsg (sockets: step 3 or later)"}, {"later"})
        self.assertFalse(any(r["standing"] == "unclassified" for r in stops))
        # BOOTSTRAP_STOPS deletes these installed methods before looking them up.
        for method in ("FrozenImporter.get_source", "FileFinder.discover"):
            deleted = next(r for r in stops if method in r["message"] and r["unit"] == "importlib")
            self.assertEqual(deleted["standing"], "decided")
            self.assertEqual(deleted["site"], "runtime/src/call.cpp:refuse_in")
            self.assertTrue(deleted["decided_by"].startswith("RL-419 "))
        inputs, data = render.maps(), render.load()
        render.validate_stops(stops, inputs, data)
        for state, field, invalid in [
            ("decided", "decided_by", ""), ("decided", "decided_by", "RL-999999 → “stops”"),
            ("decided", "decided_by", "2026-11-03 — missing → “stops”"),
            ("decided", "decided_by", "RL-1038 → “wrong verdict”"),
            ("open", "spec", "no citation"), ("open", "spec", "dialect-spec.md §3:51"),
            ("open", "note", ""), ("open", "use", ""), ("open", "use", "0/?"),
            ("internal", "note", ""), ("relay", "note", ""), ("build", "note", ""),
            ("tracked", "note", ""), ("observed", "spec", ""), ("unresolved", "use", ""),
            ("runtime-only", "use", ""),
        ]:
            row = next(r for r in stops if r["standing"] == state)
            with self.subTest(field=field, invalid=invalid), self.assertRaises(ValueError):
                render.validate_stops([{**row, field: invalid}], inputs, data)

    def test_stop_counts_by_part(self) -> None:
        inputs = render.maps()
        parts = render.unit_parts(inputs)
        stops = render.read_map("stops")
        expected = Counter(parts[r["unit"]] for r in stops if r["standing"] == "open")
        summary = (DOCS / "conformance.md").read_text().split("### Counts by chapter\n")[1].split("\n#")[0]
        counts = {line.split(" | ")[0][2:]: int(line.split(" | ")[-1].rstrip(" |"))
                  for line in summary.splitlines() if line.startswith("| ") and line.split(" | ")[1].isdigit()}
        self.assertEqual(Counter(counts), expected)
        self.assertEqual(counts["Language · Simple statements"], 0)
        self.assertEqual(counts["Language · The import system"], 0)
        detail = (DOCS / "conformance.md").read_text()
        body = detail.split("### Decided stops by part\n")[1].split("\n#")[0]
        rows = [line for line in body.splitlines() if line.startswith("| ")][2:]
        decided = [r for r in stops if r["standing"] == "decided"]
        self.assertIn(f"{len(decided)} conditions", body)
        warning = detail.split("### Open stops\n", 1)[1].split("\n#", 1)[0].split("| Unit |", 1)[0].strip()
        self.assertIn("An open stop is a known implementation gap", warning)
        self.assertIn("It grants no exception to the specification.", warning)
        self.assertIn(warning, detail.split("### Counts by chapter\n")[1].split("\n#")[0])
        self.assertIn(warning, SPEC.read_text())
        self.assertEqual(Counter(line.split(" | ")[0][2:] for line in rows),
                         Counter(parts[r["unit"]] for r in decided))
        self.assertEqual(Counter(line.split(" | ")[-1][:-2] for line in rows),
                         Counter(render.cell(r["decided_by"]) for r in decided))

    def test_empty_cells(self) -> None:
        data = render.load()
        clause = data["D-04"][0]
        for name in ("scope", "cpython", "bella", "documented", "coverage", "note", "confidence", "since_source"):
            with self.subTest(name=name), patch.dict(clause, {name: " "}), self.assertRaises(ValueError):
                render.validate(data)

    def test_register_and_regeneration(self) -> None:
        original = SPEC.read_text()
        ids = set(render.load())
        self.assertEqual(render.author_ids(original), ids)
        for line in ("| D-99 | Example | accepted | no |", "Added today: D-99, another entry."):
            changed = original.replace(render.END, render.END + "\n" + line)
            self.assertEqual(render.author_ids(changed), ids | {"D-99"})
            with self.assertRaises(ValueError):
                render.validate(render.load(), changed)
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            spec = directory / SPEC.name
            prefix, rest = original.split(render.START)
            suffix = rest.split(render.END)[1]
            prefix = "before  \r\n" + prefix + "prefix\r\n"
            suffix += "\r\nafter  "
            spec.write_bytes((prefix + render.START + "stale" + render.END + suffix).encode())
            register = directory / "deviations.toml"
            source = (DOCS / register.name).read_bytes()
            register.write_bytes(source)
            with patch.object(render, "DOCS", directory), patch.object(sys, "argv", ["render"]):
                self.assertEqual(render.main(), 0)
                first = spec.read_bytes()
                self.assertEqual(render.main(), 0)
                self.assertEqual(spec.read_bytes(), first)
            self.assertEqual(first.split(render.START.encode())[0], prefix.encode())
            self.assertEqual(first.split(render.END.encode())[1], suffix.encode())
            self.assertEqual(register.read_bytes(), source)

    def test_future_entries(self) -> None:
        data = render.load()
        register = render.records(DOCS / "deviations.toml")
        spec = SPEC.read_text().replace(render.END, render.END + "\nAdded today: D-98 and D-99.")
        for key, kind, subjects in [
            ("D-98", "requires", [("with", "2.5", "PEP 343", "506-508"),
                                  ("async with", "3.5", "PEP 492", "1726-1727")]),
            ("D-99", "open", [("names outside the documents", "not found", "not found", "23-25")]),
        ]:
            group = data[key] = []
            for suffix, (topic, version, source, span) in zip("ab", subjects, strict=False):
                cite = dict(document="Language Reference", version="3.15.2", lines=span)
                if key == "D-98":
                    cite.update(file="doc-3.15.2/reference/compound_stmts.rst", chapter="Compound statements",
                                section=topic, quote="is loaded for later use." if suffix == "a" else "aenter = manager.__aenter__")
                else:
                    cite.update(file="doc-3.15.2/reference/introduction.rst", chapter="Introduction",
                                section="Introduction", quote="other implementations of the same language may work differently.")
                group.append(dict(suffix=suffix, scope=topic, since=version, since_source=source, reference=kind,
                                  cpython="exit first" if key == "D-98" else "extra names",
                                  bella="enter first" if key == "D-98" else "tracked separately",
                                  relation="different", measured=render.PIN, cites=[cite], pointer="",
                                  confidence="high", note="Example clause"))
            register[key] = dict(reference=kind, measured=render.PIN,
                                 cites=[render.citation(c["cites"][0]) for c in group])
            if key == "D-98":                   # dated clauses: the field; undated ones: no field
                register[key]["since"] = render.since(group)
        with patch.object(render, "records", return_value=register):
            render.validate(data, spec)
            for key, value in [("D-99", "not found"), ("D-98", None), ("D-98", "a 2.5")]:
                kept = dict(register[key])
                if value is None:
                    del register[key]["since"]
                else:
                    register[key]["since"] = value
                with self.assertRaisesRegex(ValueError, f"{key} inconsistent date"):
                    render.validate(data, spec)
                register[key] = kept
            render.validate(data, spec)
        if "BELLA_LANGDEF" in os.environ:
            render.check_citations(Path(os.environ["BELLA_LANGDEF"]), render.maps(), data)
        index = render.overview(render.maps(), data, register, render.read_map("stops"))
        self.assertIn("conformance.md#entry-index", index)
        detail = render.detail(render.maps(), data, render.read_map("stops"), register)
        self.assertIn("requires | D-98", detail)
        self.assertIn("a 2.5, b 3.5", detail)
        self.assertIn("open | D-99", detail)
        for label in ("D-98a", "D-98b", "D-99a", "PEP 343", "PEP 492"):
            self.assertIn(label, detail)

    def test_published(self) -> None:
        subprocess.run([sys.executable, GENERATOR, "--check"], check=True)
        register = tomllib.loads((DOCS / "deviations.toml").read_text())["deviations"]
        data = render.load()
        self.assertEqual(set(data), set(register))
        self.assertEqual(render.author_ids(SPEC.read_text()), set(data))
        departures = set()
        for key, clauses in data.items():
            kinds = {c["reference"] for c in clauses}
            self.assertTrue(kinds and kinds <= {"requires", "open", "silent", "departs"})
            self.assertEqual(register[key]["reference"], next(iter(kinds)) if len(kinds) == 1 else "mixed")
            # The register carries every date its clauses record, and has no field where they record none.
            if any(c["since"] != "not found" for c in clauses):
                self.assertEqual(register[key]["since"], render.since(clauses), key)
            else:
                self.assertNotIn("since", register[key], key)
            for clause in clauses:
                self.assertIn(clause["relation"], {"different", "conditional", "internal", "same", "unverified"})
                if clause["reference"] == "departs":
                    departures.add(key + clause["suffix"])
        text = SPEC.read_text().split(render.START)[1].split(render.END)[0]
        self.assertLessEqual(len(text.splitlines()), 35)
        self.assertIn("| Open stops |", text)
        self.assertRegex(text, r"Of its \d+ rows, \d+ are open stops and \d+ are unresolved scope questions")
        self.assertIn("The Same column counts entries whose clauses are all classified Same.", text)
        self.assertRegex(text, r"\d+ entries have at least one departing clause")
        detail = (DOCS / "conformance.md").read_text()
        for name in ("counts-by-chapter", "departures-from-the-documents", "clause-comparisons",
                     "open-stops", "unresolved-scope", "entry-index", "cpython-names-missing-from-the-compiled-program",
                     "unregistered-comprehension-stops"):
            self.assertIn("conformance.md#" + name, text)
            self.assertIn("### " + name.replace("-", " ") + "\n", detail.lower())
        for label in ("21f", "34ad", "65b"):
            self.assertIn("D-" + label, text)
        self.assertNotIn("Measured on", detail)
        self.assertIn("Files matching pattern (stdlib/packages)", detail)
        self.assertIn("694/904 files searched", detail)
        for unit in ("037.1", "072.3", "102.2", "190.1", "269.1", "273.1", "278.1", "280.1",
                     "function/isinstance", "function/issubclass", "function/delattr", "function/globals",
                     "function/locals", "function/dir", "function/vars", "gc", "sys"):
            line = next(line for line in detail.splitlines() if line.startswith(f"| {unit} |"))
            inventory = line.split(" | ")[4 if unit[0].isdigit() else 3]
            if unit == "072.3":
                self.assertIn("#decided-stops-by-part", line)
                self.assertIn("#scheduled-work", line)
            elif unit in {"function/isinstance", "function/issubclass", "function/delattr", "function/globals"}:
                self.assertEqual(inventory, "", unit)
                if unit in {"function/isinstance", "function/issubclass"}:
                    self.assertIn("D-80a" if unit == "function/isinstance" else "D-80b", line)
            elif unit in {"function/dir", "function/locals", "function/vars", "269.1"}:
                self.assertNotIn("#open-stops", inventory)
                self.assertIn("#excluded-operations" if unit == "269.1" else "#decided-stops-by-part", inventory)
            elif unit in {"190.1", "273.1"}:
                self.assertNotIn("#open-stops", line)
                if unit == "190.1":
                    self.assertIn("[2 decided](#decided-stops-by-part)", line)
                    self.assertNotIn("remains open", line)
                else:
                    self.assertIn("[1 decided](#decided-stops-by-part)", line)
                    self.assertIn("[1 excluded](#excluded-operations)", line)
                    self.assertIn("declaration alone does not bind or delete", line)
            else:
                self.assertIn("#open-stops", line, unit)
        self.assertIn("121/0", detail)
        check_lists(detail, set(data), departures)
        for key in ["D-39", "`D-10a`"]:
            with self.assertRaises(AssertionError):
                check_lists(detail.replace(f"| {key} |", "| missing |"), set(data), departures)
        self.assertIn(r"a\|b", render.cell("a|b"))

    def test_explain_register(self) -> None:
        entry = tomllib.loads((DOCS / "deviations.toml").read_text())["deviations"]["D-71"]
        result = subprocess.run([sys.executable, "-m", "tools.bella_lint", "--explain", "D-71"],
                                cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(entry["summary"], result.stdout)

    def test_missing_kind(self) -> None:
        data = render.load()
        del data["D-01"][0]["reference"]
        with self.assertRaisesRegex(ValueError, "D-01a"):
            render.validate(data)

    def test_stale(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp, "dialect-spec.md")
            original = SPEC.read_text()
            path.write_text(original.replace(render.START, render.START + "\nstale"))
            (path.parent / "deviations.toml").write_bytes((DOCS / "deviations.toml").read_bytes())
            errors = StringIO()
            with (patch.object(render, "DOCS", path.parent), patch.object(sys, "argv", ["render", "--check"]),
                  redirect_stderr(errors)):
                self.assertEqual(render.main(), 1)
            self.assertIn("out of date: dialect-spec.md", errors.getvalue())
            self.assertIn("out of date: conformance.md", errors.getvalue())
            self.assertIn("\nstale", path.read_text())

    def test_units(self) -> None:
        language, library, peps, gaps = render.maps()
        self.assertEqual([len(rows) for rows in (language, library, peps, gaps)], [415, 510, 334, 81])
        units = [r["unit"] for r in language + library]
        self.assertEqual(len(units), len(set(units)))
        self.assertEqual(len({r["row"] for r in peps}), len(peps))
        self.assertEqual(len({r["id"] for r in gaps}), len(gaps))
        locked = json.loads((ROOT / "closure.lock.json").read_text())["modules"]
        for row in library:
            self.assertLessEqual(set(filter(None, row["cross_links"].split(" | "))), set(units))
            if row["kind"] == "module":
                self.assertEqual(row["how"], locked.get(row["unit"], {}).get("status", "-"), row["unit"])
        for row in peps:
            self.assertLessEqual(set(row["units"].split()), set(units))
        self.assertEqual({r["id"] for r in gaps},
                         set(re.findall(r"\b(\d+[a-z]+) PEP ", " ".join(r["gap"] for r in peps))))
        detail = (DOCS / "conformance.md").read_text()
        for heading, rows, key in [
            ("Language Reference", language, "unit"), ("Library Reference", library, "unit"),
            ("Final PEPs", peps, "row"), ("Possible gaps in the manuals", gaps, "id"),
        ]:
            body = detail.split(f"### {heading}\n")[1].split("\n#")[0]
            self.assertEqual(Counter(html.unescape(s).strip("`") for s in re.findall(r"^\| ([^|]+?) \|", body, re.M)[2:]),
                             Counter(r[key] for r in rows))
        summary = (DOCS / "conformance.md").read_text().split("### Counts by chapter\n")[1].split("\n#")[0]
        totals: Counter[str] = Counter()
        parts: dict[str, int] = {}
        stop_count = 0
        for line in summary.splitlines():
            if line.startswith("| ") and line.split(" | ")[1].isdigit():
                label, *values = line.split(" | ")
                stop_count += int(values[-1].strip(" |"))
                counts = [int(x) for x in values[:-2] if x != "—"]
                if label.startswith("| Modules"):
                    counts.pop(1)  # promises overlap availability
                self.assertEqual(counts[0], sum(counts[1:]), label)
                totals[label.split(" · ")[0][2:]] += counts[0]
                parts[label[2:]] = counts[0]
        self.assertEqual(stop_count, sum(r["standing"] == "open" for r in render.read_map("stops")))
        self.assertEqual(totals, {"Language": len(language), "Built-ins": 212,
                                  "Modules": 297, "Library": 1,
                                  "PEPs": len({r["number"] for r in peps if not r["set_aside"]})})
        chapters = Counter(r["path"].split(" / ")[0] for r in language if r["file"] != "index.rst")
        for chapter, count in chapters.items():
            self.assertEqual(parts[f"Language · {chapter}"], count)
        for page, count in Counter(Path(r["file"]).stem for r in library if r["file"].startswith("builtins/")).items():
            self.assertEqual(parts[f"Built-ins · {page}"], count)
        for status, count in Counter(r["how"] for r in library if r["kind"] == "module").items():
            name = {"-": "absent", "compiled": "compiled from source"}.get(status, status)
            self.assertEqual(parts[f"Modules · {name}"], count)
        for topic, count in Counter(r["topic"] for r in peps if r["number"] == r["row"] and not r["set_aside"]).items():
            self.assertEqual(parts[f"PEPs · {topic}"], count)
        self.assertEqual(set(re.findall(r"D-\d+[a-z]+", summary)),
                         {k + c["suffix"] for k, group in render.load().items()
                          for c in group if c["reference"] == "departs"})

    def test_brief_counts(self) -> None:
        region = SPEC.read_text().split(render.START)[1].split(render.END)[0]
        parts, entries = re.findall(r"(?:^\| .*\n)+", region, re.M)
        language, library, peps, _ = render.maps()
        opened = Counter(r["unit"] for r in render.read_map("stops") if r["standing"] == "open")
        for part, units in (("Language", language), ("Library modules", [r for r in library if r["kind"] == "module"]),
                            ("Built-ins", [r for r in library if r["file"].startswith("builtins/")])):
            promised = sum(r.get("promised") in {"[P1]", "[P4]"} or r["disposition"] == "supported" for r in units)
            available = sum(r["disposition"] == "present" for r in units)
            expected_row = (part, len(units), promised if part != "Built-ins" else "—",
                            available if part != "Language" else "—", sum(r["disposition"] == "partial" for r in units),
                            sum(opened[r["unit"]] for r in units))
            self.assertIn("| " + " | ".join(map(str, expected_row)) + " |", parts)
        retained = {r["number"] for r in peps if not r["set_aside"]}
        self.assertEqual(len(retained), 233)
        states = [{r["disposition"].split()[0] for r in peps if r["number"] == number} for number in retained]
        partial = sum(len(group) > 1 or group == {"partial"} for group in states)
        full = states.count({"supported"})
        self.assertIn("mixed dispositions counted as partial", region)
        self.assertIn(f"| Retained Final PEPs | 233 | {full} | — | {partial} | 0 |", parts)
        self.assertTrue(entries.startswith("| Document judgment | Register entries |"))
        self.assertEqual(len(entries.splitlines()), 7)
        data = render.load()
        for line in entries.splitlines()[2:]:
            label, total, *columns = line[2:-2].split(" | ")
            groups = [g for g in data.values() if render.kind(g) == label.lower()]
            self.assertEqual(int(total), len(groups))
            counts: Counter[str] = Counter()
            for group in groups:
                relations = {c["relation"] for c in group}
                counts[relations.pop() if len(relations) == 1 else "mixed"] += 1
            self.assertEqual(list(map(int, columns)), [counts[k] for k in
                             ("different", "conditional", "internal", "same", "unverified", "mixed")])

    def test_required_references(self) -> None:
        with patch.dict(os.environ, {}, clear=True), redirect_stderr(StringIO()) as errors:
            with patch.object(sys, "argv", ["render", "--check-references"]):
                self.assertEqual(render.main(), 1)
            self.assertIn("BELLA_LANGDEF", errors.getvalue())
            with patch.object(sys, "argv", ["render", "--check"]):
                self.assertEqual(render.main(), 0)
            self.assertIn("skipped", errors.getvalue())

    def test_names(self) -> None:
        detail = (DOCS / "conformance.md").read_text().split("### CPython names missing")[1]
        missing, extra = detail.split("### Additional names in surveyed dictionaries")
        def names(text: str, column: int) -> set[str]:
            rows = [line.replace("`", "")[2:-2].split(" | ") for line in text.splitlines()
                    if line.startswith("| ")][2:]
            return {f"{row[0]}:{name}" for row in rows if column < len(row)
                    for name in row[column].strip().split(", ") if name}
        marks = dict(line.split("\t") for line in (ROOT / "conformance/names-documented.txt").read_text().splitlines())
        self.assertEqual(names(missing, 1), {key for key, mark in marks.items() if mark != "tracked"})
        self.assertEqual(names(missing, 2), {key for key, mark in marks.items() if mark == "tracked"})
        self.assertEqual(names(extra, 1), set((ROOT / "conformance/names-surplus.txt").read_text().splitlines()))

    def test_links(self) -> None:
        data = render.load()
        clauses = {k + c["suffix"]: c for k, group in data.items() for c in group}
        self.assertEqual(len(clauses), sum(map(len, data.values())))
        detail = (DOCS / "conformance.md").read_text().split("## Against CPython 3.15.2")[1]
        self.assertEqual(Counter(re.findall(r"^\| (D-\d+[a-z]+) \|", detail, re.M)), Counter(clauses.keys()))
        self.assertEqual(clauses["D-38a"]["reference"], "requires")
        self.assertEqual(clauses["D-38c"]["reference"], "requires")
        self.assertEqual(clauses["D-39a"]["reference"], "silent")
        self.assertEqual(clauses["D-65a"]["confidence"], "low")
        source = "\n".join(p.read_text() for p in DATA.iterdir() if p.is_file())
        spec = SPEC.read_text()
        self.assertLessEqual(set(re.findall(r"E-\d+", source)), set(re.findall(r"^\| (E-\d+) \|", spec, re.M)))
        self.assertLessEqual(set(re.findall(r"D-\d+[a-z]*", source)), set(data) | set(clauses))
        cases = {p.name for p in (ROOT / "conformance/cases").glob("C-*.py")}
        self.assertLessEqual(set(re.findall(r"C-\d+-\d+_[\w.-]+\.py", source)), cases)
        self.assertLessEqual(set(re.findall(r"C-\d+-\d+", source)), {n.split("_")[0] for n in cases})
        for path in set(re.findall(r"pipeline/tests/[\w./-]+\.(?:py|txt)", source)):
            self.assertTrue((ROOT / path).is_file(), path)
        log = (DOCS / "reviews/review-log.md").read_text()
        self.assertLessEqual(set(re.findall(r"RL-\d+", source)), set(re.findall(r"^\| (RL-\d+) \|", log, re.M)))
        for clause in clauses.values():
            pointer = clause["pointer"]
            if pointer in {"conformance/names-surplus.txt", "conformance/names-documented.txt"}:
                self.assertTrue((ROOT / pointer).is_file())
                continue
            if pointer and not pointer.startswith("RL-"):
                self.assertTrue(pointer.startswith(("conformance/cases/", "pipeline/tests/")) and (ROOT / pointer).is_file(), pointer)
        language, library, peps, _ = render.maps()
        for row in language + library:
            for column in ("departures", "differences"):
                for key in re.findall(r"D-\d+[a-z]+", row[column]):
                    self.assertEqual(clauses[key]["reference"] == "departs", column == "departures", key)
        for row in peps:
            for key in row["clauses"].split():
                self.assertIn(int(row["number"]), {t.get("number") for t in clauses[key]["cites"]})

    @unittest.skipUnless(os.environ.get("BELLA_LANGDEF"), "set BELLA_LANGDEF to the document root")
    def test_citations(self) -> None:
        base = Path(os.environ["BELLA_LANGDEF"])
        data = render.load()
        render.check_citations(base, render.maps(), data)
        data["D-01"][0]["cites"][0]["lines"] = "37-37"
        with self.assertRaisesRegex(ValueError, "D-01a invalid citation"):
            render.check_citations(base, render.maps(), data)


if __name__ == "__main__":
    unittest.main()
