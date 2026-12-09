"""The compiler's tests. Their ad-hoc programs are no dialect programs: the builds they make have no types and the checker refuses
none of them (the author's answer of 2026-12-09 for C1, "Test-only switch"; pipeline/oracle.py). Set here for a module run
directly (`python3 -m pipeline.tests.test_x`) and in conftest.py for pytest; a test of the oracle clears it."""
import os

os.environ.setdefault("BELLA_ORACLE", "off")
