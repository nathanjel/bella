"""Finite execution records for the threaded reference model (packet A).

The wire format is an in-memory mapping. ID leaves keep their domains, even at
the raw boundary. Every field is required, including empty domains and explicit
None. A decoder verdict concerns only the supplied fixture. No transition runs
here, and no verdict authorizes product threads.
"""

import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, fields, is_dataclass, replace
from enum import Enum, auto
from functools import cache
from hashlib import sha256
from types import MappingProxyType, UnionType
from typing import Literal, Never, Protocol, TypeAliasType, TypeGuard, cast, get_args, get_origin, get_type_hints


@dataclass(frozen=True, slots=True)
class _Id:
    value: int

    def __post_init__(self) -> None:
        if type(self.value) is not int:
            raise TypeError("expected an integer identifier")


@dataclass(frozen=True, slots=True)
class Generation(_Id):
    pass


@dataclass(frozen=True, slots=True)
class Epoch(_Id):
    pass


@dataclass(frozen=True, slots=True)
class Resource(_Id):
    pass


@dataclass(frozen=True, slots=True)
class Root(_Id):
    pass


@dataclass(frozen=True, slots=True)
class Version(_Id):
    pass


@dataclass(frozen=True, slots=True)
class Source(_Id):
    pass


@dataclass(frozen=True, slots=True)
class Event(_Id):
    pass


@dataclass(frozen=True, slots=True)
class Edge(_Id):
    pass


@dataclass(frozen=True, slots=True)
class Claim(_Id):
    pass


@dataclass(frozen=True, slots=True)
class Reservation(_Id):
    pass


@dataclass(frozen=True, slots=True)
class Grant(_Id):
    pass


type Roots = tuple[Root, ...]
type Deadline = int | None  # absolute monotonic tick
type Reason = Literal["grant", "timeout", "interruption", "cancellation", "shutdown"]
type Value = None | bool | int | str | bytes | Root | tuple[Value, ...]


_HINTS: dict[type, dict[str, object]] = {}


def _hints(cls: type) -> dict[str, object]:
    if cls not in _HINTS:
        _HINTS[cls] = get_type_hints(cls)
    return _HINTS[cls]


def _primitive(value: object) -> bool:
    # Membership would ask the submitted class's metaclass for equality.
    cls = type(value)
    return value is None or cls is bool or cls is int or cls is str or cls is bytes


@cache
def _domain(hint: object) -> tuple[object, tuple[object, ...]]:
    """Only trusted annotations, never values from a fixture or the wire."""
    return get_origin(hint), get_args(hint)


def _matches(hint: object, value: object) -> bool:
    """Direct inputs must already be immutable, down to each Value leaf."""
    if type(value) is hint:
        return True
    if hint is Value:
        return (_primitive(value) or type(value) is Root
                or type(value) is tuple and all(_matches(Value, v) for v in value))
    if isinstance(hint, TypeAliasType):
        return _matches(hint.__value__, value)
    origin, args = _domain(hint)
    if origin is tuple:
        item, _ = args
        return type(value) is tuple and all(_matches(item, v) for v in value)
    if origin is Literal:
        return type(value) is str and value in args
    if origin is UnionType:
        return any(_matches(arm, value) for arm in args)
    return False


class _Record:
    __slots__ = ()

    def __post_init__(self) -> None:
        for name, hint in _hints(type(self)).items():
            value = getattr(self, name)
            if type(self) is Result and name == "history":
                valid = value is None or _registered_history(value)
            else:
                valid = _matches(hint, value)
            if not valid:
                raise TypeError(f"invalid {type(self).__name__}.{name}")


@dataclass(frozen=True, slots=True)
class Owned(_Record):
    edge: Edge
    generation: Generation


@dataclass(frozen=True, slots=True)
class Error(_Record):
    exception: Owned
    site: str
    type_name: str
    arguments: tuple[Value, ...]
    context: Edge | None
    chain: tuple[Edge, ...]
    suppress_context: bool


@dataclass(frozen=True, slots=True)
class Wait(_Record):
    generation: Generation
    resource: Resource
    attempt: int
    deadline: Deadline


@dataclass(frozen=True, slots=True)
class Outcome(_Record):
    wait: Wait
    event: Event
    reason: Reason
    grant: Grant | None


@dataclass(frozen=True, slots=True)
class Binding(_Record):
    root: Root
    key: Value
    version: Version
    source: Source
    value: Value


@dataclass(frozen=True, slots=True)
class Read(Binding):
    kind: Literal["visible", "forward"]


@dataclass(frozen=True, slots=True)
class Write(_Record):
    before: Version
    after: Binding
    kind: Literal["store", "issue", "publish"]


@dataclass(frozen=True, slots=True)
class PendingStore(_Record):
    event: Event
    owner: Generation
    binding: Binding


@dataclass(frozen=True, slots=True)
class Alias(_Record):
    root: Root
    names: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ResourceState(_Record):
    resource: Resource
    kind: str
    state: Value
    owner: Generation | None


@dataclass(frozen=True, slots=True)
class GrantState(_Record):
    grant: Grant
    resource: Resource
    owner: Generation
    event: Event
    phase: str


@dataclass(frozen=True, slots=True)
class Strong(_Record):
    owned: Owned
    root: Root
    target: Root


@dataclass(frozen=True, slots=True)
class Weak(_Record):
    edge: Edge
    target: Root
    phase: str
    owner: Generation


@dataclass(frozen=True, slots=True)
class Debit(_Record):
    number: int
    edge: Edge
    root: Root
    version: Version
    target: Root
    payer: Generation
    event: Event
    due: int


@dataclass(frozen=True, slots=True)
class Obligation(_Record):
    phase: str
    owner: Generation
    event: Event


@dataclass(frozen=True, slots=True)
class Graph(_Record):
    live: tuple[Generation, ...]
    bindings: tuple[Binding, ...]
    aliases: tuple[Alias, ...]
    resources: tuple[ResourceState, ...]
    strong: tuple[Strong, ...]
    weak: tuple[Weak, ...]
    debits: tuple[Debit, ...]
    grants: tuple[GrantState, ...]
    pending: tuple[PendingStore, ...]
    obligations: tuple[Obligation, ...]


@dataclass(frozen=True, slots=True)
class Input(_Record):
    name: str
    value: Value


@dataclass(frozen=True, slots=True)
class Fixture(_Record):
    """Bound independently of the submitted record, before inspecting any step."""

    name: str
    mode: str
    digest: str
    allowed: tuple[int, ...]
    branches: tuple[str, ...]
    target: str
    variant: str
    epoch: Epoch
    initial: Graph
    inputs: tuple[Input, ...]


@dataclass(frozen=True, slots=True)
class Dependency(_Record):
    kind: str
    event: Event


@dataclass(frozen=True, slots=True)
class Change(_Record):
    action: str
    owned: Owned


@dataclass(frozen=True, slots=True)
class Step(_Record):
    """One expanded substep. Each read samples one preimage, each write names its postimage."""

    event: Event
    generation: Generation
    epoch: Epoch
    sequence: int
    po: int
    invocation: int
    start: int
    end: int | None
    phase: str
    substep: int
    operation: str
    arguments: tuple[Value, ...]
    roots: Roots
    reads: tuple[Read, ...]
    writes: tuple[Write, ...]
    dependencies: tuple[Dependency, ...]
    cause: Event | None
    callback: Event | None
    resource: Resource | None
    grant: Grant | None
    wait: Wait | None
    outcome: Outcome | None
    result: Value
    error: Error | None
    ownership: tuple[Change, ...]
    cleanup: tuple[Edge, ...]
    completion: str | None


@dataclass(frozen=True, slots=True)
class Poll(_Record):
    generation: Generation
    loop: str
    unit: str
    counter: int
    limit: int
    resets: tuple[Event, ...]
    requests: tuple[Event, ...]
    service: tuple[Event, ...]


@dataclass(frozen=True, slots=True)
class Cut(_Record):
    event: Event
    states: tuple[Generation, ...]
    roots: Roots
    candidates: Roots
    nodes: Roots
    edges: tuple[Edge, ...]
    scratch: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class History(_Record):
    fixture: Fixture
    events: tuple[Step, ...]
    final: Graph
    polls: tuple[Poll, ...]
    cuts: tuple[Cut, ...]
    complete: bool
    tick: int


type Verdict = Literal["INVALID", "VALID", "HELD", "PREFIX"]


@dataclass(frozen=True, slots=True)
class Result(_Record):
    verdict: Verdict
    reason: str
    event: Event | None = None
    obligations: tuple[Obligation, ...] = ()
    history: History | None = None


# Future transition signatures. A ticket consumes Active, and retains the
# published roots until a successful return. A retry takes no new ownership.
@dataclass(frozen=True, slots=True)
class Active(_Record):
    generation: Generation
    epoch: Epoch


@dataclass(frozen=True, slots=True)
class Refused(_Record):
    generation: Generation
    reason: str


@dataclass(frozen=True, slots=True)
class Ticket(_Record):
    generation: Generation
    roots: Roots
    epoch: Epoch


@dataclass(frozen=True, slots=True)
class Quarantined(_Record):
    ticket: Ticket


@dataclass(frozen=True, slots=True)
class Armed(_Record):
    wait: Wait


@dataclass(frozen=True, slots=True)
class Compensate(_Record):
    wait: Wait
    grant: Grant
    event: Event


@dataclass(frozen=True, slots=True)
class AlreadyGranted(_Record):
    outcome: Outcome


@dataclass(frozen=True, slots=True)
class Validated(_Record):
    claim: Claim
    versions: tuple[Version, ...]
    sources: tuple[Source, ...]


@dataclass(frozen=True, slots=True)
class Retry(_Record):
    restored: tuple[Owned, ...]


@dataclass(frozen=True, slots=True)
class Released(_Record):
    claim: Claim


@dataclass(frozen=True, slots=True)
class Commit(_Record):
    reservation: Reservation
    versions: tuple[Version, ...]
    transferred: tuple[Owned, ...]
    displaced: tuple[Debit, ...]


@dataclass(frozen=True, slots=True)
class Paid(_Record):
    commit: Commit
    edges: tuple[Edge, ...]


@dataclass(frozen=True, slots=True)
class Receipt(_Record):
    sender: Generation
    recipient: Generation
    payload: Owned | Error


@dataclass(frozen=True, slots=True)
class Clean(_Record):
    generation: Generation
    edges: tuple[Edge, ...]


@dataclass(frozen=True, slots=True)
class Notification(_Record):
    generation: Generation
    event: Event
    cleanup: Clean | None  # absent for synthetic notification


class Transitions(Protocol):
    """Model interface only. Resolve each wait once, including before parking.

    Hold validation through take or abort. Restore inputs to their owner on
    prepare or publish failure, and transfer once on commit or receipt.
    """

    def admit(self, generation: Generation, epoch: Epoch) -> Active | Refused: ...
    def detach(self, active: Active, roots: Roots, epoch: Epoch) -> Ticket: ...
    def return_from_native(self, ticket: Ticket, epoch: Epoch) -> Active | Quarantined: ...
    def prepare(self, active: Active, resource: Resource, deadline: Deadline) -> Wait: ...
    def arm(self, wait: Wait) -> Armed | Outcome: ...
    def grant(self, wait: Wait, grant: Grant, event: Event) -> Outcome | Compensate: ...
    def cancel(self, wait: Wait, reason: Reason, event: Event) -> Outcome | AlreadyGranted: ...
    def claim(self, active: Active, roots: tuple[Root, ...]) -> Claim: ...
    def validate(self, claim: Claim, versions: tuple[Version, ...], sources: tuple[Source, ...]) -> Validated | Retry: ...
    def take(self, validated: Validated, edge: Edge) -> Owned: ...
    def abort(self, claim: Claim) -> Released: ...
    def writer_prepare(self, active: Active, roots: tuple[Root, ...], inputs: tuple[Owned, ...]) -> Reservation | Error: ...
    def publish(self, reservation: Reservation, versions: tuple[Version, ...]) -> Commit | Retry: ...
    def retire(self, commit: Commit, edges: tuple[Edge, ...]) -> Paid: ...
    def transfer(self, sender: Generation, recipient: Generation, payload: Owned | Error) -> Receipt: ...
    def cleanup(self, active: Active, edges: tuple[Edge, ...]) -> Clean: ...
    def terminal(self, clean: Clean, event: Event) -> Notification: ...
    def synthetic(self, generation: Generation, event: Event) -> Notification: ...


class _Missing(Enum):
    FIELD = auto()


MISSING = _Missing.FIELD
type Wire = None | bool | int | str | bytes | _Id | tuple[Wire, ...] | Raw
type Raw = dict[str, Wire]


def _encode_record(record: _Record) -> Raw:
    return {name: _encode(getattr(record, name)) for name in _hints(type(record))}


def _encode(value: object) -> Wire:
    if value is None or isinstance(value, (bool, int, str, bytes, _Id)):
        return value
    if isinstance(value, tuple):
        return tuple(_encode(item) for item in value)
    if isinstance(value, _Record):
        return _encode_record(value)
    raise TypeError(f"invalid wire value {type(value).__name__}")


def encode_history(history: History) -> Raw:
    return _encode_record(history)


class _Contradiction(Exception):
    def __init__(self, reason: str, event: Event | None) -> None:
        self.result = Result("INVALID", reason, event)


def _same(left: object, right: object) -> bool:
    """Compare payloads without conflating True with 1, including inside tuples."""
    if isinstance(left, tuple) and isinstance(right, tuple):
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right, strict=True))
    if type(left) is not type(right):
        return False
    if is_dataclass(left) and not isinstance(left, type):
        return all(_same(getattr(left, f.name), getattr(right, f.name)) for f in fields(left))
    return left == right


def _controls() -> dict[str, History]:
    """The three model-only rows of CONTRACT §1. No input from the recorder."""
    actor, root, epoch, event = Generation(1), Root(1), Epoch(1), Event(1)
    old, origin = Version(0), Source(0)
    graph = Graph((actor,), (Binding(root, "x", old, origin, 7),), (), (), (), (), (), (), (), ())
    pin = Fixture("binding-read", "pin", sha256(b"x = 7\nobserved = x\n").hexdigest(),
                  (), (), "x86-64", "cpython-3.15.2", epoch, graph, ())
    read = Step(event, actor, epoch, 0, 0, 1, 0, 1, "return", 0, "read", ("x",), (root,),
                (Read(root, "x", old, origin, 7, "visible"),), (), (), None, None, None,
                None, None, None, 7, None, (), (), None)

    lock = Resource(2)
    held = replace(graph, resources=(ResourceState(lock, "lock", "held", actor),))
    waiting = replace(pin, name="live-wait", initial=held,
                      digest=sha256(b"lock held, attempt 3 armed, deadline 25").hexdigest())
    armed = replace(read, operation="wait", phase="armed", end=None, resource=lock,
                    wait=Wait(actor, lock, 3, 25), arguments=(), roots=(), reads=(), result=None)

    compiled = replace(pin, name="pending-store", mode="compiled", allowed=(74,), variant="model",
                       digest=sha256(b"x = 7; x = 8; observed = x").hexdigest())
    new = Binding(root, "x", Version(1), Source(1), 8)
    issue = replace(read, operation="store", phase="issue", arguments=("x", 8), reads=(),
                    writes=(Write(old, new, "issue"),), result=None)
    own = replace(read, event=Event(2), sequence=1, po=1, invocation=2, start=1, end=2,
                  reads=(Read(root, "x", new.version, new.source, 8, "forward"),),
                  result=8, dependencies=(Dependency("data", event),))
    pending = replace(graph, pending=(PendingStore(event, actor, new),))
    return {
        pin.name: History(pin, (read,), graph, (), (), True, 1),
        waiting.name: History(waiting, (armed,), held, (), (), False, 2),
        compiled.name: History(compiled, (issue, own), pending, (), (), False, 2),
    }


_LOCAL_FIXTURES = MappingProxyType(_controls())

# Register future concrete History classes by fixture name here. A new
# authority can require additional fields without changing the old wire.
_HISTORY_SCHEMAS: Mapping[str, type[History]] = MappingProxyType({})


def _history_schema(name: str, base: type[History] = History) -> type[History]:
    if name in _LOCAL_FIXTURES:
        return base
    return _HISTORY_SCHEMAS.get(name, base)


def _registered_history(value: object, base: type[History] = History) -> bool:
    return isinstance(value, base) and type(value) is _history_schema(value.fixture.name)


def _control(fixture: Fixture) -> History | None:
    # The caller may have obtained IDs from the read-only control table.
    # Construct the selected row only from model constants and the bound fixture.
    row = _controls().get(fixture.name)
    if row and fixture.name == "live-wait" and fixture.initial.debits:
        # The debit's event is a local name, also bound to the wait below.
        debit = Debit(4, Edge(2), Root(1), Version(0), Root(3), Generation(1),
                      fixture.initial.debits[0].event, 3)
        graph = replace(row.final, debits=(debit,))
        row = replace(row, fixture=replace(row.fixture, initial=graph), final=graph)
    return row


# Input contract: mappings and list/tuple suppliers yield exact str keys and builtin scalars.
# ID and missing-marker leaves require class identity and are copied into private storage.
# Bind the validated authority first, then walk each submitted object once.
# After capture nothing may call back into a submitted object or the caller's fixture.
# Both entry points return a Result for every input unless the model itself is defective, with one exception:
# what a supplier raises that is no Exception (an interrupt, an exit) is passed on, since catching it here
# would hide an interrupt of the run (review A274).
class _Absent(Enum):
    FIELD = auto()


_ABSENT = _Absent.FIELD
type _Fact = None | bool | int | str | bytes | _Id | _Absent | _Fields | tuple[_Fact, ...]


class _Fields:
    """A schema-checked record, possibly with holes at any depth."""

    def __init__(self, schema: type[_Record], path: str, event: Event | None) -> None:
        self.schema = schema
        self.path = path
        self.event = event
        self.data: dict[str, _Fact] = {}

    def __getitem__(self, key: str) -> _Fact:
        # Even absent fields have entries. A misspelling cannot look absent.
        return self.data[key]

    def location(self, key: str) -> str:
        return f"{self.path}.{key}" if self.path else key

    def records(self, key: str) -> Iterator[_Fields]:
        items = self[key]
        if isinstance(items, tuple):
            for item in items:
                if isinstance(item, _Fields):
                    yield item

    def reject(self, key: str, reason: str) -> Never:
        raise _Contradiction(f"{reason} at {self.location(key)}", self.event)


def _build(value: _Fact) -> object:
    if isinstance(value, _Fields):
        return value.schema(**{key: _build(item) for key, item in value.data.items()})
    if isinstance(value, tuple):
        return tuple(_build(item) for item in value)
    assert value is not _ABSENT
    return value


_EVENT_RECORDS = (Step, Debit, GrantState, PendingStore, Obligation, Cut)


@cache
def _container(hint: object) -> type[_Record] | tuple[object] | None:
    """Which traversal is permitted here? Only trusted annotations are cached."""
    if hint is Value:
        return (Value,)
    if isinstance(hint, TypeAliasType):
        return _container(hint.__value__)
    origin, args = _domain(hint)
    if origin is UnionType:
        return _container(args[0])
    if origin is tuple:
        return (args[0],)
    if isinstance(hint, type) and issubclass(hint, _Record):
        return hint
    return None


def _depth_limit() -> int:
    # Each tuple can cost two frames (the function and its generator).
    # Leave room for the innermost constructor, validation and diagnostics.
    available = sys.getrecursionlimit() - 24
    frame = sys._getframe().f_back
    while frame is not None:
        available -= 1
        frame = frame.f_back
    return available // 2


def _id_class(cls: type) -> TypeGuard[type[_Id]]:
    return (cls is Root or cls is Generation or cls is Epoch or cls is Resource
            or cls is Version or cls is Source or cls is Event or cls is Edge
            or cls is Claim or cls is Reservation or cls is Grant)


def _private(hint: object, value: object, depth: int) -> object:
    """Reconstruct typed inputs from exact classes. Constructors revalidate every field."""
    if depth < 0:
        raise ValueError
    if _primitive(value):
        return value
    cls = type(value)
    if cls is tuple and not value:
        return ()
    if _id_class(cls):
        return cls(cast(_Id, value).value)
    shape = _container(hint)
    if isinstance(shape, tuple) and cls is tuple:
        return tuple(_private(shape[0], item, depth - 1) for item in cast("tuple[object, ...]", value))
    if shape is not None and cls is shape:
        return cls(**{key: _private(field, getattr(value, key), depth - 1)
                      for key, field in _hints(cls).items()})
    raise ValueError


def _authority(value: Fixture, limit: int) -> Fixture:
    if type(value) is not Fixture:
        raise _Contradiction("invalid fixture", None)
    try:
        return cast(Fixture, _private(Fixture, value, limit))
    except (AttributeError, TypeError, ValueError):
        # Even a frozen record may have been restored with invalid slots.
        raise _Contradiction("invalid fixture", None) from None


class _Capture:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        # Keep originals alive even when yielded by a generator. An id can
        # otherwise be reused during the walk. None marks an active path.
        self.seen: dict[int, tuple[object, object | None, int]] = {}
        self.problem: str | None = None
        self.event: Event | None = None

    def snapshot(self, schema: type[History], raw: Mapping[str, object]) -> dict[str, object]:
        try:
            copy, _ = self.take(schema, raw, "", 0)
        except Exception:
            # Malformed iterators and pairs also invalidate the submission.
            # Never trust a submitted exception as a verdict or diagnostic.
            raise _Contradiction(self.problem or "invalid history", self.event) from None
        if type(copy) is not dict:
            raise _Contradiction("invalid history", None)
        return copy

    def take(self, hint: object, raw: object, path: str, depth: int) -> tuple[object, int]:
        """Return the private copy and its height in edges, including shared paths."""
        if depth > self.limit:
            self.problem = f"invalid {path or 'history'}"
            raise ValueError
        if _primitive(raw):
            return raw, 0
        if raw is MISSING and type(raw) is _Missing:
            return _ABSENT, 0
        cls = type(raw)
        if cls is tuple and not raw and isinstance(_container(hint), tuple):
            return (), 0
        values: dict[str, object] = {}
        try:
            identity = id(raw)
            previous = self.seen.get(identity)
            if previous is not None:
                if previous[1] is None:
                    raise ValueError  # a cycle
                if depth + previous[2] > self.limit:
                    raise ValueError
                return previous[1], previous[2]
            copy: object
            if _id_class(cls):
                # Validate and detach the int even for a restored frozen ID.
                copy = cls(cast(_Id, raw).value)
                self.seen[identity] = (raw, copy, 0)
                return copy, 0
            shape = _container(hint)
            self.seen[identity] = (raw, None, 0)
            height = 0
            if isinstance(shape, tuple):
                if not issubclass(cls, (tuple, list)):
                    raise ValueError
                items = cast("tuple[object, ...] | list[object]", raw)
                sequence = []
                for i, item in enumerate(items):
                    child, size = self.take(shape[0], item, f"{path}[{i}]", depth + 1)
                    sequence.append(child)
                    if size >= height:
                        height = size + 1
                copy = tuple(sequence)
            elif shape is not None:
                hints = _hints(shape)
                for key, item in cast("Mapping[object, object]", raw).items():
                    if type(key) is not str:
                        self.problem = f"invalid key at {path or 'history'} (item {len(values)})"
                        raise ValueError
                    if (depth < self.limit and key in hints and key not in values
                            and _primitive(item)):
                        # A scalar has no children, identity hooks or supplier.
                        values[key] = item
                        if not height:
                            height = 1
                        continue
                    name = f"{path}.{key}" if path else key
                    if key in values:
                        self.problem = f"duplicate {name}"
                        raise ValueError
                    if key not in hints:
                        # There is no permitted traversal for this field.
                        self.problem = f"unexpected {name}"
                        raise ValueError
                    values[key], size = self.take(hints[key], item, name, depth + 1)
                    if size >= height:
                        height = size + 1
                copy = values
            else:
                raise ValueError
            self.seen[identity] = (raw, copy, height)
            return copy, height
        except Exception:
            if self.problem is None:
                self.problem = f"invalid {path or 'history'}"
            if _container(hint) in _EVENT_RECORDS and self.event is None:
                event = values.get("event")
                if type(event) is Event:
                    self.event = event
            raise


class _Decoder:
    """Check domains on the canonical copy, retaining every known sibling."""

    def __init__(self) -> None:
        self.missing: Result | None = None

    def field(self, schema: object, raw: object, name: str, event: Event | None) -> _Fact:
        if raw is _ABSENT:
            if self.missing is None:
                self.missing = Result("HELD", f"missing {name}", event)
            return _ABSENT
        if schema is Value and (_primitive(raw) or type(raw) is Root):
            return cast(_Fact, raw)
        shape = _container(schema)
        if isinstance(shape, tuple):
            if type(raw) is not tuple:
                raise _Contradiction(f"invalid {name}", event)
            item_type, = shape
            items = tuple(self.field(item_type, item, f"{name}[{i}]", event)
                          for i, item in enumerate(raw))
            # The pinned 1a reason suffices only when the event has one read.
            if (item_type is Read and len(items) == 1 and self.missing is not None
                    and self.missing.reason == f"missing {name}[0].source"):
                self.missing = replace(self.missing, reason="missing source")
            return items
        if shape is not None and type(raw) is dict:
            return self.record(shape, raw, event, name)
        if _matches(schema, raw):
            return cast(_Fact, raw)
        raise _Contradiction(f"invalid {name}", event)

    def record(self, schema: type[_Record], values: dict[str, object],
               event: Event | None, path: str) -> _Fields:
        hints = _hints(schema)
        if schema in _EVENT_RECORDS:
            identity = values.get("event")
            if type(identity) is Event:
                event = identity
        record = _Fields(schema, path, event)
        # A shared mapping may have been captured under a different schema.
        for key in values:
            if key not in hints:
                raise _Contradiction(f"unexpected {record.location(key)}", event)
        for key, hint in hints.items():
            name = record.location(key)
            try:
                record.data[key] = self.field(hint, values.get(key, _ABSENT), name, event)
            except RecursionError:
                raise _Contradiction(f"invalid {name}", event) from None
        return record


def _differences(actual: _Fact, expected: object, path: str, event: Event | None
                 ) -> Iterator[tuple[str, Event | None]]:
    """Compare only present facts, reporting the most specific known location."""
    if actual is _ABSENT or expected is _ABSENT:
        return
    if isinstance(actual, _Fields) and isinstance(expected, _Record):
        for name in _hints(type(expected)):
            yield from _differences(actual[name], getattr(expected, name), actual.location(name), actual.event)
    elif isinstance(actual, _Fields) and isinstance(expected, Mapping):
        for name, wanted in expected.items():
            yield from _differences(actual[name], wanted, actual.location(name), actual.event)
    elif isinstance(actual, tuple) and isinstance(expected, tuple):
        for i, (left, right) in enumerate(zip(actual, expected, strict=False)):
            yield from _differences(left, right, f"{path}[{i}]", event)
        if len(actual) != len(expected):
            if len(actual) > len(expected):
                extra = actual[len(expected)]
                yield f"{path}[{len(expected)}]", extra.event if isinstance(extra, _Fields) else event
            else:
                yield path, event
    elif not _same(actual, expected):
        yield path, event


def _require(actual: _Fact, expected: object, path: str, event: Event | None, reason: str) -> None:
    for location, associated in _differences(actual, expected, path, event):
        raise _Contradiction(f"{reason} at {location}", associated)


def _number(value: int) -> str:
    """Keep diagnostics exact even beyond CPython's decimal conversion limit."""
    try:
        return str(value)
    except ValueError:
        return hex(value)


def _sources(record: _Fields, fixture: Fixture, closed_reader: bool) -> None:
    """A partial declaration cannot license an invented reader source."""
    sources: dict[Source, Binding | _Fields] = {}
    events = record["events"]
    unknown = not isinstance(events, tuple) or _ABSENT in events

    def declare(binding: Binding | _Fields, event: Event | None) -> None:
        nonlocal unknown
        source = binding.source if isinstance(binding, Binding) else binding["source"]
        if not isinstance(source, Source):
            unknown = True
        elif source in sources:
            raise _Contradiction(f"duplicate source S{_number(source.value)}", event)
        else:
            sources[source] = binding

    for binding in fixture.initial.bindings:
        declare(binding, None)
    for store in fixture.initial.pending:
        declare(store.binding, store.event)
    for step in record.records("events"):
        writes = step["writes"]
        if not isinstance(writes, tuple) or _ABSENT in writes:
            unknown = True
        for write in step.records("writes"):
            after = write["after"]
            if write["kind"] == "publish":
                continue
            if write["kind"] is _ABSENT or not isinstance(after, _Fields):
                unknown = True
            else:
                declare(after, step.event)
    for step in record.records("events"):
        for read in step.records("reads"):
            source = read["source"]
            if not isinstance(source, Source):
                continue
            target = sources.get(source)
            if target is None:
                if not unknown or closed_reader:
                    reason = f"fabricated source S{_number(source.value)}"
                    reads = step["reads"]
                    if isinstance(reads, tuple) and len(reads) > 1:
                        read.reject("source", reason)
                    raise _Contradiction(reason, step.event)
                continue
            for key in ("root", "key", "version", "value"):
                expected = target[key] if isinstance(target, _Fields) else getattr(target, key)
                if expected is not _ABSENT:
                    _require(read[key], expected, read.location(key), step.event,
                             f"source S{_number(source.value)} disagrees with {key}")


def _past_due(tick: _Fact, due: _Fact) -> bool:
    return isinstance(tick, int) and isinstance(due, int) and tick > due


def _boundary(record: _Fields, fixture: Fixture) -> tuple[Obligation, ...]:
    """Check outstanding facts even when owner, phase or ID is unavailable."""
    complete, tick, final = record["complete"], record["tick"], record["final"]
    live: list[Obligation] = []
    events: set[Event] = set()

    def owe(phase: _Fact, owner: _Fact, item: _Fields, location: str) -> None:
        if complete is True:
            label = phase if isinstance(phase, str) else "obligation"
            raise _Contradiction(f"unfinished {label} at {location}", item.event)
        if isinstance(phase, str) and isinstance(owner, Generation) and item.event is not None:
            obligation = Obligation(phase, owner, item.event)
            if obligation in live and item.schema is Obligation:
                raise _Contradiction(f"duplicate obligation at {location}", item.event)
            live.append(obligation)

    for step in record.records("events"):
        if step.event is not None:
            if step.event in events:
                step.reject("event", "duplicate event")
            events.add(step.event)
        if step["epoch"] not in (_ABSENT, fixture.epoch):
            step.reject("epoch", "wrong epoch")
        start, end = step["start"], step["end"]
        if isinstance(start, int) and isinstance(end, int) and end < start:
            step.reject("end", "reversed interval")
        if end is None:
            owe(step["phase"], step["generation"], step, step.location("end"))
        wait = step["wait"]
        if isinstance(wait, _Fields):
            for key in ("generation", "resource"):
                if step[key] is not _ABSENT and wait[key] not in (_ABSENT, step[key]):
                    wait.reject(key, f"wrong wait {key}")
        if step["error"] not in (None, _ABSENT) and step["result"] not in (None, _ABSENT):
            step.reject("result", "both result and error")
    if not isinstance(final, _Fields):
        return tuple(live)
    for debit in final.records("debits"):
        due, number = debit["due"], debit["number"]
        if _past_due(tick, due):
            if isinstance(number, int):
                raise _Contradiction(f"overdue debit {_number(number)}", debit.event)
            debit.reject("due", "overdue debit")
        owe("debit", debit["payer"], debit, debit.path)
    for pending in final.records("pending"):
        owe("publication", pending["owner"], pending, pending.path)
    for grant in final.records("grants"):
        if grant["phase"] == "committed":
            owe("grant", grant["owner"], grant, grant.location("phase"))
    for explicit in final.records("obligations"):
        owe(explicit["phase"], explicit["owner"], explicit, explicit.path)
        if fixture.name in _LOCAL_FIXTURES:
            if explicit["owner"] not in (_ABSENT, *fixture.initial.live):
                explicit.reject("owner", "unbound obligation owner")
            steps = record["events"]
            if (isinstance(steps, tuple) and len(events) == len(steps)
                    and explicit.event and explicit.event not in events):
                explicit.reject("event", "unbound obligation event")
    return tuple(live)


def _issue(write: _Fields, initial: Graph) -> None:
    after, before = write["after"], write["before"]
    if not isinstance(after, _Fields) or write["kind"] != "issue":
        return
    version = after["version"]
    if isinstance(before, Version) and isinstance(version, Version) and version.value <= before.value:
        after.reject("version", "version did not advance")
    # Each additional known operand must still admit the same preimage.
    candidates = initial.bindings
    for key in ("root", "key", "version"):
        operand = before if key == "version" else after[key]
        if operand is _ABSENT:
            continue
        candidates = tuple(b for b in candidates if not any(
            _differences(operand, getattr(b, key), key, None)))
        if not candidates:
            if key == "version":
                write.reject("before", "wrong preimage")
            after.reject(key, "wrong preimage")


class _EventRefs:
    """Known equalities between slots and event IDs, in both directions.

    A reference can constrain another reference when the target is missing.
    Never write it back into the evidence.
    """

    def __init__(self) -> None:
        self.targets: dict[str, Event] = {}
        self.occupied: dict[Event, str] = {}

    def agrees(self, slot: str, value: _Fact) -> bool:
        if value is _ABSENT:
            return True
        if not isinstance(value, Event):
            return False
        return (self.targets.setdefault(slot, value) == value
                and self.occupied.setdefault(value, slot) == slot)


def _event_count(steps: tuple[_Fact, ...], row: History) -> Result:
    """Report the first insertion only if its location is unambiguous."""
    if not steps:
        return Result("HELD", "empty events")
    if len(steps) > len(row.events):
        # Compare the earliest and latest possible placements of the fixed
        # steps. IDs and clocks can change even on an unchanged script.
        patterns = tuple({key: getattr(step, key) for key in _hints(Step)
                          if key not in ("event", "start", "end", "dependencies")}
                         for step in row.events)

        def first_extra(direction: int) -> int | None:
            indices = iter(range(len(steps))[::direction])
            matched = set()
            for pattern in patterns[::direction]:
                index = next((i for i in indices if _agrees(steps[i], pattern)), None)
                if index is None:
                    return None
                matched.add(index)
            return next(i for i in range(len(steps)) if i not in matched)

        index = first_extra(1)
        if index is not None and index == first_extra(-1):
            extra = steps[index]
            return Result("HELD", f"unclassified events[{index}]", extra.event if isinstance(extra, _Fields) else None)
    return Result("HELD", f"unclassified events count {len(steps)}")


def _bounds(record: _Fields) -> None:
    tick = record["tick"]
    if isinstance(tick, int) and tick < 0:
        record.reject("tick", "negative tick")
    for step in record.records("events"):
        for key in ("start", "end"):
            bound = step[key]
            if isinstance(bound, int) and (bound < 0 or _past_due(bound, tick)):
                step.reject(key, "outside recording interval")


def _pending_refs(steps: tuple[_Fact, ...], final: _Fact) -> Event | None:
    """Both the outstanding store and own read refer to the distinct issue slot."""
    refs = _EventRefs()
    own = None
    for i, step in enumerate(steps):
        if not isinstance(step, _Fields):
            continue
        # A later publication is a separate event. On extended scripts,
        # identify the original slots by their fixed sequence and operation.
        if len(steps) == 2:
            issue = i == 0
            reader = i == 1
        else:
            issue = _agrees(step, {"sequence": 0, "operation": "store", "phase": "issue"})
            reader = _agrees(step, {"sequence": 1, "operation": "read", "phase": "return"})
            if issue and reader:
                continue  # no surviving evidence identifies this slot
        if reader:
            own = step
        if not refs.agrees("issue" if issue else step.path, step["event"]):
            step.reject("event", "conflicting issue")
    if isinstance(final, _Fields):
        for pending in final.records("pending"):
            if not refs.agrees("issue", pending["event"]):
                pending.reject("event", "pending store mismatch")
    if own is not None:
        for dep in own.records("dependencies"):
            if not refs.agrees("issue", dep["event"]):
                dep.reject("event", "wrong dependencies")
    return refs.targets.get("issue")


def _local_facts(record: _Fields, fixture: Fixture) -> None:
    """Contradictions independent of authority for any extra effects."""
    initial = fixture.initial
    _bounds(record)
    final = record["final"]
    if isinstance(final, _Fields):
        for store in final.records("pending"):
            if store["owner"] not in (_ABSENT, *initial.live):
                store.reject("owner", "pending owner not live")
    for i, binding in enumerate(initial.bindings):
        if any(_same((b.root, b.key), (binding.root, binding.key)) for b in initial.bindings[:i]):
            raise _Contradiction(f"conflicting binding at fixture.initial.bindings[{i}]", None)
    for step in record.records("events"):
        if step["generation"] not in (_ABSENT, *initial.live):
            step.reject("generation", "generation not live")
        if step["operation"] == "read":
            for read in step.records("reads"):
                _require(step["result"], read["value"], step.location("result"), step.event, "wrong read result")
                for operand, key in (("roots", "root"), ("arguments", "key")):
                    _require(step[operand], (read[key],), step.location(operand), step.event, f"wrong read {operand}")
        if fixture.name == "pending-store" and step["operation"] == "store":
            for write in step.records("writes"):
                _issue(write, initial)


def _local(record: _Fields, fixture: Fixture, row: History) -> Result | None:
    """Check contradictions before returning the first unclassified extension."""
    _local_facts(record, fixture)
    initial = fixture.initial
    steps = record["events"]
    if not _same(fixture, row.fixture):
        for path, event in _differences(record["fixture"], row.fixture, "fixture", None):
            return Result("HELD", f"unclassified {path}", event)
        return Result("HELD", "unclassified fixture")
    if fixture.name != "pending-store":
        _require(record["final"], row.final, "final", None, "changed final graph")
    if not isinstance(steps, tuple):
        return Result("HELD", "missing events")
    issue = _pending_refs(steps, record["final"]) if row.final.pending else None
    if len(steps) != len(row.events):
        return _event_count(steps, row)

    hold: Result | None = None

    def extension(path: str, event: Event | None = None) -> None:
        nonlocal hold
        if hold is None:
            hold = Result("HELD", f"unclassified {path}", event)

    tick = record["tick"]
    previous = 0
    for step, expected in zip(steps, row.events, strict=True):
        if not isinstance(step, _Fields):
            continue
        for key in ("start", "end"):
            bound = step[key]
            if isinstance(bound, int):
                if bound < previous:
                    step.reject(key, "outside program order")
                previous = bound
        if expected.wait:
            if record["complete"] is True:
                step.reject("wait", "unfinished wait")
            wait = step["wait"]
            if (step["phase"] in ("armed", _ABSENT) and _agrees(wait, expected.wait)
                    and _past_due(tick, expected.wait.deadline)):
                step.reject("wait", "expired deadline")
        for key, actual in step.data.items():
            wanted = getattr(expected, key)
            if key == "dependencies" and expected.dependencies:
                # The issue reference has already been checked, including
                # when the issue ID itself was absent.
                wanted = ({"kind": "data"},)
            if key in ("event", "start") or key == "end" and isinstance(wanted, int) and isinstance(actual, int):
                continue
            for path, event in _differences(actual, wanted, step.location(key), step.event):
                if key == "reads" and fixture.name == "binding-read" and path.endswith(".kind"):
                    for read in step.records("reads"):
                        if read["kind"] != "visible":
                            raise _Contradiction("no pending store", event)
                    continue
                if key == "end" and actual is None:
                    step.reject(key, "unfinished call")
                if key == "reads" and actual == ():
                    extension(path, event)
                elif (key in ("sequence", "po", "invocation", "substep", "end", "result", "generation",
                              "reads", "writes", "resource")
                      or key == "dependencies" and expected.dependencies
                      or key in ("roots", "arguments") and wanted
                      or key == "wait" and path.endswith((".generation", ".resource"))):
                    raise _Contradiction(f"wrong {key} at {path}", event)
                else:
                    extension(path, event)

    final = row.final
    if initial.debits:
        debit = initial.debits[0]
        first_id = steps[0].event if isinstance(steps[0], _Fields) else None
        if first_id is not None and first_id != debit.event:
            raise _Contradiction(f"wrong debit event at events[0].event, bound to E{_number(debit.event.value)}", first_id)
        # No payment in the single armed step. The initial debt and deadline
        # are independently bound even when the final copy has a hole.
        if _past_due(tick, debit.due):
            raise _Contradiction(f"overdue debit {_number(debit.number)}", debit.event)
    if final.pending:
        if issue is not None:
            final = replace(final, pending=(replace(final.pending[0], event=issue),))
        _require(record["final"], final, "final", None, "pending store mismatch")
    for key in ("polls", "cuts", "complete"):
        for path, event in _differences(record[key], getattr(row, key), key, None):
            extension(path, event)
    return hold


def decode_history(raw: Mapping[str, object], fixture: Fixture) -> Result:
    """Bind the submitted record to the independently supplied fixture."""
    return _decode(raw, fixture, publish=False)


def check_publish(raw: Mapping[str, object], fixture: Fixture) -> Result:
    """Check only the complete pin fingerprint for C-7-146, with no order search."""
    return _decode(raw, fixture, publish=True)


def _decode(raw: Mapping[str, object], fixture: Fixture, *, publish: bool) -> Result:
    """Check and construct from the same captured facts, even for partial scripts."""
    try:
        limit = _depth_limit()
        fixture = _authority(fixture, limit)
        schema = _history_schema(fixture.name)
        local = fixture.name in _LOCAL_FIXTURES
        canonical = _Capture(limit).snapshot(schema, raw)
        decoder = _Decoder()
        record = decoder.record(schema, canonical, None, "")
        row = _control(fixture) if local else None
        _require(record["fixture"], fixture, "fixture", None, "fixture mismatch")
        live = _boundary(record, fixture)
        _sources(record, fixture, row is not None and fixture.name == "binding-read" and _same(fixture, row.fixture))
        if row is not None:
            hold = _local(record, fixture, row)
        elif publish:
            hold = _publish(record, fixture)
        else:
            hold = Result("HELD", f"unclassified fixture {fixture.name}")
        if publish and row is not None:
            hold = Result("HELD", "unclassified publish fixture")
        if decoder.missing is not None:
            return decoder.missing
        history = cast(History, _build(record))
        if hold is not None:
            return replace(hold, history=history, obligations=live)
        if not history.complete:
            return Result("PREFIX", "live obligations", obligations=live, history=history)
        return Result("VALID", "complete", history=history)
    except _Contradiction as error:
        return error.result


def _agrees(recorded: _Fact, expected: object) -> bool:
    return next(_differences(recorded, expected, "", None), None) is None


_PUBLISH_DIGEST = sha256(b"C-7-146: parent 7, nested [3,5], reply 8, end 11").hexdigest()
_PUBLISH_ORDER = (
    "acquire", "install", "launch", "entry", "observe", "reply", "release", "reacquire",
    "read-reply", "live", "set", "wait", "end", "cleanup", "exit", "join", "read-end",
)


def _publish_slots(record: _Fields, gate: Resource, refs: _EventRefs) -> dict[str, _Fields]:
    """The fixed script has one step per operation, serialized in effect order.

    At normal length even a hole has a position. With a changed count only
    named steps can be located. Unclassified steps still occupy their IDs.
    """
    events = record["events"]
    slots: dict[str, _Fields] = {}
    if not isinstance(events, tuple):
        return slots
    fixed = len(events) == len(_PUBLISH_ORDER)
    previous = -1
    grants = 0
    held = False
    for i, step in enumerate(events):
        if not isinstance(step, _Fields):
            held = False  # a missing slot could contain a release
            continue
        operation = step["operation"]
        if operation in ("release", _ABSENT) and step["resource"] in (gate, _ABSENT):
            held = False
        if (operation in ("acquire", "reacquire") and step["resource"] == gate
                and (step["result"] is True or isinstance(step["grant"], Grant))):
            grants += 1
            # At the fixed length the script itself checks both grants
            # and reports a wrong release at the release slot.
            if not fixed and (held or grants > 2):
                raise _Contradiction("extra successful grant", step.event)
            held = True
        if fixed:
            name = _PUBLISH_ORDER[i]
        elif isinstance(operation, str) and operation in _PUBLISH_ORDER and operation not in slots:
            name = operation
            position = _PUBLISH_ORDER.index(name)
            if position < previous:
                raise _Contradiction(f"wrong {name} order", step.event)
            previous = position
        else:
            name = step.path
        slots[name] = step
        if not refs.agrees(name, step["event"]):
            step.reject("event", "duplicate event")
    return slots


def _worker(slots: Mapping[str, _Fields], parent: Generation) -> Generation | _Absent:
    """Constrain the single child role from every surviving mention."""
    worker: Generation | _Absent = _ABSENT
    for name in ("entry", "observe", "reply", "release", "wait", "end", "cleanup", "exit",
                 "launch"):
        step = slots.get(name)
        if step is None:
            continue
        generation = step["generation"]
        if name == "entry" and generation == parent:
            raise _Contradiction("entry reused live generation", step.event)
        if name == "launch" or name == "cleanup":
            for change in step.records("ownership"):
                owned = change["owned"]
                if isinstance(owned, _Fields) and isinstance(owner := owned["generation"], Generation):
                    if owner == parent or worker not in (_ABSENT, owner):
                        raise _Contradiction(f"wrong {name} ownership", step.event)
                    worker = owner
            if name == "launch":
                continue
        if isinstance(generation, Generation):
            if generation == parent or worker not in (_ABSENT, generation):
                raise _Contradiction(f"wrong {name} generation", step.event)
            worker = generation
    return worker


def _publish_script(record: _Fields, initial: Graph) -> None:
    """Replay the single C-7-146 schedule. Causes name actual event IDs.

    The two list roots, four store sources and two edges are local names in
    this fixture. The nested reference in the box is a root, not its contents.
    """
    parent, = initial.live
    gate, go, handle = (state.resource for state in initial.resources)
    refs = _EventRefs()
    slots = _publish_slots(record, gate, refs)
    worker = _worker(slots, parent)
    final = record["final"]
    first = slots["acquire"]["grant"] if "acquire" in slots else _ABSENT
    second = slots["reacquire"]["grant"] if "reacquire" in slots else _ABSENT
    delivered = next(final.records("grants"), None) if isinstance(final, _Fields) else None
    if second is _ABSENT and delivered is not None:
        second = delivered["grant"]
    if first is not _ABSENT and first == second and isinstance(first, Grant):
        step = slots.get("reacquire", delivered)
        raise _Contradiction("duplicate grant", step.event if step else None)
    box, nested = Root(1), Root(2)
    link = Owned(Edge(1), parent)
    # A missing identity is a gap in the comparison pattern. Never construct
    # a domain record containing a marker (even for an expected value).
    child_ref = {"edge": Edge(2), "generation": worker}
    items = (3, 5)
    contents = (("parent", 7), nested)
    answer = ("reply", sum(items))
    tail = ("end", 11)
    values = Binding(nested, "items", Version(1), Source(1), items)
    installed = Binding(box, "items", Version(1), Source(2), contents)
    reply = Binding(box, "items", Version(2), Source(3), (*contents, answer))
    end = Binding(box, "items", Version(3), Source(4), (*contents, answer, tail))
    positions: dict[Generation | _Absent, int] = {}
    point = 0
    returned: dict[Generation | _Absent, int] = {}
    invocations: set[tuple[Generation | _Absent, int]] = set()

    def expect(actor: Generation | _Absent, operation: str, *, cause: str | None = None,
               resource: Resource | None = None, grant: object = None,
               roots: Roots = (), reads: tuple[Binding, ...] = (), writes: tuple[Write, ...] = (),
               arguments: tuple[Value, ...] = (), result: Value = None,
               dependency: tuple[str, str] | None = None, ownership: tuple[object, ...] = (),
               cleanup: tuple[Edge, ...] = (), completion: str | None = None) -> str:
        nonlocal point
        po = positions.get(actor, 0)
        positions[actor] = po + 1
        step = slots.get(operation)
        if step is None:
            return operation
        event = step.event
        invocation = step["invocation"]
        if isinstance(invocation, int):
            if (actor, invocation) in invocations:
                raise _Contradiction("duplicate invocation", event)
            invocations.add((actor, invocation))
        start, stop = step["start"], step["end"]
        if stop is None:
            raise _Contradiction(f"unfinished {operation}", event)
        # The fixed effects must fit in order within the intervals. Calls in
        # different threads can overlap (e.g. join starts before exit).
        if isinstance(start, int):
            if start < returned.get(actor, 0):
                raise _Contradiction(f"wrong {operation} order", event)
            point = max(point, start)
        if isinstance(stop, int):
            if point > stop:
                raise _Contradiction(f"wrong {operation} order", event)
            returned[actor] = stop
        if operation in ("acquire", "reacquire") and grant is None:
            raise _Contradiction("absent grant", event)
        seen = tuple(Read(b.root, b.key, b.version, b.source, b.value, "visible") for b in reads)
        if cause is not None and not refs.agrees(cause, step["cause"]):
            raise _Contradiction(f"wrong {operation} cause", event)
        if dependency is not None:
            for dep in step.records("dependencies"):
                if not refs.agrees(dependency[1], dep["event"]):
                    raise _Contradiction(f"wrong {operation} dependencies", event)
        dependencies = () if dependency is None else ({"kind": dependency[0]},)
        for key, expected in (
            ("operation", operation), ("generation", actor), ("resource", resource),
            ("cause", None if cause is None else _ABSENT),
            ("sequence", po), ("po", po), ("phase", "return"), ("substep", 0), ("grant", grant),
            ("arguments", arguments), ("roots", roots), ("reads", seen), ("writes", writes),
            ("dependencies", dependencies), ("result", result), ("ownership", ownership),
            ("cleanup", cleanup), ("completion", completion), ("callback", None), ("error", None),
            ("wait", None), ("outcome", None),
        ):
            difference = next(_differences(step[key], expected, step.location(key), event), None)
            if difference is not None:
                if key == "reads" and len(reads) > 1:
                    raise _Contradiction(f"wrong {operation} reads at {difference[0]}", event)
                if key == "writes" and operation == "install":
                    match step[key]:
                        case [_, _Fields(data={"after": _Fields(data={"value": [_, ref]})})] if not _agrees(ref, nested):
                            raise _Contradiction("wrong install identity", event)
                if key == "reads" and operation == "read-reply":
                    if _agrees(step[key], (installed,)):
                        raise _Contradiction("stale reply after publication", event)
                    if _agrees(step[key], (end,)):
                        raise _Contradiction("premature end before go", event)
                if key == "reads" and operation == "read-end" and any(
                    _agrees(step[key], (old,)) for old in (installed, reply)
                ):
                    raise _Contradiction("stale end after join", event)
                label = "edges" if key == "cleanup" else key
                raise _Contradiction(f"wrong {operation} {label}", event)
        return operation

    held = expect(parent, "acquire", resource=gate, grant=first, result=True)
    init = expect(parent, "install", roots=(nested, box),
                  writes=(Write(Version(0), values, "store"), Write(Version(0), installed, "store")),
                  ownership=(Change("take", link),))
    launch = expect(parent, "launch", resource=handle, cause=init, roots=(box, nested),
                    ownership=({"action": "take", "owned": child_ref},))
    entry = expect(worker, "entry", resource=handle, cause=launch)
    seen = expect(worker, "observe", cause=entry, roots=(box, nested), reads=(installed, values),
                  dependency=("identity", init), result=True)
    append = expect(worker, "reply", cause=seen, roots=(box,), arguments=(answer,),
                    dependency=("data", seen), writes=(Write(installed.version, reply, "store"),))
    unlock = expect(worker, "release", resource=gate, cause=append, dependency=("lock", held))
    grant = expect(parent, "reacquire", resource=gate, cause=unlock, grant=second, result=True)
    read = expect(parent, "read-reply", cause=grant, roots=(box,), reads=(reply,), result=reply.value)
    live = expect(parent, "live", resource=handle, cause=entry, result=(True, True, True),
                  dependency=("control", read))
    signal = expect(parent, "set", resource=go, cause=live)
    wait = expect(worker, "wait", resource=go, cause=signal, result=True)
    last = expect(worker, "end", cause=wait, roots=(box,), arguments=(tail,),
                  writes=(Write(reply.version, end, "store"),))
    clean = expect(worker, "cleanup", cause=last, ownership=({"action": "drop", "owned": child_ref},),
                   cleanup=(Edge(2),))
    exit_event = expect(worker, "exit", resource=handle, cause=clean, completion="actual")
    joined = expect(parent, "join", resource=handle, cause=exit_event)
    expect(parent, "read-end", cause=joined, roots=(box,), reads=(end,), result=(tail, False))
    expected_final: dict[str, object] = dict(_encode_record(replace(
        initial, bindings=(values, end), aliases=(Alias(nested, ("nested", "box[1]")),),
        strong=(Strong(link, box, nested),),
        resources=(ResourceState(gate, "lock", "held", parent), ResourceState(go, "event", "set", None),
                   ResourceState(handle, "thread", "joined", None)))))
    expected_final["grants"] = ({"grant": second, "resource": gate, "owner": parent,
                                 "phase": "delivered"},)
    if (delivered is not None and not refs.agrees(grant, delivered["event"])
            or not _agrees(final, expected_final)):
        raise _Contradiction("wrong final graph", None)


def _publish(record: _Fields, fixture: Fixture) -> Result | None:
    if (fixture.name != "C-7-146" or fixture.mode != "pin" or fixture.digest != _PUBLISH_DIGEST
            or fixture.target != "x86-64" or fixture.variant != "cpython-3.15.2"
            or fixture.allowed or fixture.branches or fixture.inputs):
        return Result("HELD", "unclassified publish fixture")
    initial = fixture.initial
    if len(initial.live) != 1 or len(initial.resources) != 3:
        raise _Contradiction("wrong initial graph", None)
    gate, go, handle = (state.resource for state in initial.resources)
    resources = (ResourceState(gate, "lock", "free", None), ResourceState(go, "event", "clear", None),
                 ResourceState(handle, "thread", "new", None))
    if len({gate, go, handle}) != 3 or not _same(initial, Graph(initial.live, (), (), resources, (), (), (), (), (), ())):
        raise _Contradiction("wrong initial graph", None)
    _bounds(record)
    _publish_script(record, initial)
    events = record["events"]
    if (not isinstance(events, tuple) or len(events) != len(_PUBLISH_ORDER)
            or record["polls"] or record["cuts"]):
        return Result("HELD", "unclassified publish script")
    if record["complete"] is not True:
        return Result("HELD", "missing completion")
    return None
