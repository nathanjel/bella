"""PassSpec: every pass is registered with its levels, facts, obligations and proof status.

The pass manager refuses to run a pass whose record is incomplete, and derives the pass order
from the facts (design document, section 8). The proof ladder (section 9) is recorded in
``status``: stated -> tested -> validated -> proved; ``evidence`` names what holds a status past "stated": the test modules,
the conformance cases (by clause id) and the make targets that run the pass against CPython (the final round's D2).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any

from pipeline.host import __builtins__ as __builtins__


class Level(Enum):
    L0 = "L0 CPython ast"
    L1 = "L1 PyCore"
    L2 = "L2 Typed IR"
    L3 = "L3 Ownership IR"
    L4 = "L4 C++ intent IR"


class Fact(Enum):
    CONSTANTS_FOLDED = "expressions of constants CPython's compiler folds are constants"
    NO_CHAINED_COMPARE = "no chained comparisons"
    NO_WITH = "no with statements"
    NO_TRY_STAR = "no try statements with except* clauses"
    NO_COMPREHENSIONS = "no comprehensions"
    NO_FSTRINGS = "no f-strings"
    NO_DECORATORS = "no decorators"
    CLASS_BODIES_EXPLICIT = "class bodies carry their implicit stores; zero-argument super() is explicit; qualnames recorded"
    PRIVATE_NAMES_MANGLED = "private names mangled"
    NO_IMPORTS = "import statements are intrinsic calls and stores"
    SINGLE_TARGETS = "every assignment has one target"
    NO_MATCH = "no match statements"
    ANNOTATIONS_EXPLICIT = "module and class annotations are __annotate__ functions; module docstrings are __doc__ stores"
    NO_TYPE_PARAMS = "PEP 695 type parameters and aliases are generic scopes and intrinsic calls"
    FUNCTION_ANNOTATIONS_EXPLICIT = "a function's annotations are its __annotate__ function, defined before it"
    EXPLICIT_TRUTH = "truth tests explicit"
    NAMES_BOUND = "every bare name statically bound"
    NAMES_RESOLVED = "every name access is one of CPython's instructions; code objects carry CPython's slot tables"
    ANF = "A-normal form: every operand a constant or a temporary, every operation named, in evaluation order"
    LIFETIMES_EXPLICIT = "every reference a temporary holds ends at a Release or a consumer, where CPython drops it"
    BOUND_MARKED = "a fast local marked bound is assigned on every path to that load"
    VIEWS_MARKED = "a load a local outlives is marked a view: its temporary takes no reference of its own"
    TYPES = "expression types from the oracle"
    LAYOUT = "boxed locations, scopes and drop order for checked L2"
    JOINS = "typed entries, operands and boxed continuations"
    OPERATIONS = "boxed helper, operand, transfer and release witnesses"
    DOUBLE_LOCALS = "guarded binary64 arithmetic with immediate slot stores and checked exits"
    CONTROL = "structured boxed tests, loop edges, windows and typed splices"
    UNIT = "complete L4 translation unit with linked bodies and entries"
    RANGES = "integer ranges"
    ESCAPE = "escape and ownership"
    CYCLE_FREEDOM = "cycle-free classes"


class Discharge(Enum):
    TESTED = "rung 1: executable semantics + differential tests"
    VALIDATED = "rung 2: translation validation (Z3 certificate per build)"
    CHECKED = "rung 3: verified checker of an emitted witness"
    PROVED = "rung 4: mechanised proof"


@dataclass(frozen=True)
class Obligation:
    kind: str          # wf | semantics | fact_sound | terminates
    statement: str


@dataclass(frozen=True)
class PassSpec:
    name: str
    source: Level
    target: Level
    requires: frozenset[Fact] = frozenset()
    produces: frozenset[Fact] = frozenset()
    invalidates: frozenset[Fact] = frozenset()
    obligations: tuple[Obligation, ...] = ()
    discharge: Discharge = Discharge.TESTED
    status: str = "stated"          # stated | tested | validated | proved
    evidence: tuple[str, ...] = ()  # what holds the status: "pipeline/tests/...py", "conformance/cases/C-x-yy", "make <target>"

    def complete(self) -> list[str]:
        """Reasons the record is incomplete (empty means runnable)."""
        problems = []
        if not self.obligations:
            problems.append("no obligations stated")
        kinds = {o.kind for o in self.obligations}
        if "wf" not in kinds:
            problems.append("no well-formedness obligation")
        if "semantics" not in kinds and self.source != self.target:
            problems.append("a lowering pass needs a semantics-preservation obligation")
        if self.status not in ("stated", "tested", "validated", "proved"):
            problems.append(f"unknown status {self.status}")
        if self.status != "stated" and not self.evidence:
            problems.append(f"status {self.status} names no evidence")
        return problems


@dataclass
class RegisteredPass:
    spec: PassSpec
    run: Callable[[Any], Any]


REGISTRY: dict[str, RegisteredPass] = {}


def register(spec: PassSpec) -> Callable[[Callable[[Any], Any]], Callable[[Any], Any]]:
    def deco(fn: Callable[[Any], Any]) -> Callable[[Any], Any]:
        if spec.name in REGISTRY:
            raise ValueError(f"pass {spec.name!r} registered twice")
        REGISTRY[spec.name] = RegisteredPass(spec, fn)
        return fn
    return deco


def ladder() -> list[tuple[str, str, str]]:
    """(name, status, discharge) for every registered pass: the proof debt made visible."""
    return [(p.spec.name, p.spec.status, p.spec.discharge.value) for p in REGISTRY.values()]
