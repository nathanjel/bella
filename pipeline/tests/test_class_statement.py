"""Class creation across common shapes and user hooks."""
import os
import subprocess
import sys
from pathlib import Path
from textwrap import indent

from pipeline.build import build

HERE = Path(__file__).with_name("class_statement")


def shapes() -> dict[str, str]:
    result = {"empty": "class C: pass"}
    for size in (1, 5, 20):
        result[f"methods{size}"] = "class C:\n" + "".join(f"    def f{i}(self): pass\n" for i in range(size))
    result["attrs"] = "class C:\n" + "".join(f"    x{i} = {i}\n" for i in range(5))
    result["slots"] = 'class C: __slots__ = ("x", "y")'
    for base in ("A", "A, B", "dict", "Exception", "int", "Hook", "metaclass=Meta"):
        result[base] = f"class C({base}): pass"
    result["decorated"] = """class C:
    @property
    def x(self): return 1
    @classmethod
    def y(cls): return cls
    @staticmethod
    def z(): return 2"""
    result["descriptors"] = "class C:\n    x = Descriptor()\n    y = Descriptor()"
    fields = "\n    x: int\n    y: str"
    result["annotations"] = "class C:" + fields
    result["dataclass"] = "@dataclass\nclass C:" + fields
    result["Enum"] = "class C(Enum):\n" + "".join(f"    X{i} = {i}\n" for i in range(5))
    result["NamedTuple"] = "class C(NamedTuple):" + fields
    result["Protocol"] = "class C(Protocol):\n    def f(self): ..."
    result["ABC"] = "class C(ABC):\n" + "".join(f"    @abstractmethod\n    def f{i}(self): ...\n" for i in range(2))
    return result


def program() -> str:
    pieces = ["""# mypy: ignore-errors
def event(label, *args):
    print(label, [type(a).__name__ for a in args])
    for a in args:
        if type(a) is str or type(a) is int:
            print(a)
        elif type(a) is dict:
            print(list(a))
        elif type(a) is tuple:
            print([type(b).__name__ for b in a])
""", (HERE / "setup.txt").read_text(), (HERE / "hooks.txt").read_text()]
    good = shapes()
    good.update({
        "combined": """@decorate
class C(Alias(), metaclass=Meta):
    event("body")
    a = Descriptor()
    b = Descriptor()
    def f(self): return __class__
    def store(self): self.x = 1""",
        "cell": "class C(Hook):\n    def f(self): return __class__",
        "keyword": "class C(Kw, tag=42): pass",
        "rebind": "class C(Hook):\n    install()\n    x = Descriptor()",
    })
    for name, body in good.items():
        pieces.extend([f"print({name!r})", body, """print(list(C.__dict__), [b.__name__ for b in C.__mro__])
print(C.__qualname__, C.__module__, C.__dict__.get("__firstlineno__"), C.__dict__.get("__static_attributes__"))
print(type(C.__dict__.get("__annotate_func__")).__name__)"""])
        if name in ("cell", "combined"):
            pieces.append("print(C().f() is C)")
        if name in ("annotations", "dataclass", "NamedTuple"):
            pieces.append('print([(k, v.__name__) for k, v in C.__annotations__.items()])')
    bad = {
        "duplicate": "class C(A, A): event('body')",
        "conflict": "class C(Left, Right): event('body')",
        "mro": "class C(AB, BA): event('body')",
        "layout": "class C(dict, int): event('body')",
        "base": "class C(bool): event('body')",
        "entries": "class C(A, Wrong()): event('body')",
        "prepare": "class C(metaclass=BadPrepare): event('body')",
        "keyword": "class C(A, tag=1): event('body')",
        "slots": "class C: __slots__ = ('x', 2)",
        "set_name": "class C: x = Fails()",
        "body": "class C(Hook): raise LookupError",
        "cell": "class C(metaclass=LostCell):\n    def f(self): return __class__",
    }
    for name, body in bad.items():
        pieces.extend([f"print('bad', {name!r})", "try:", indent(body, "    "),
                       "except Exception as exc:\n    print(type(exc).__name__)\nelse:\n    raise AssertionError"])
    pieces.append((HERE / "construction.txt").read_text())
    for size in (0, 1, 4, 8, 16, 32):
        pieces.extend(["class Chain(A): pass"] + ["class Chain(Chain): pass"] * size)
        pieces.append("print([b.__name__ for b in Chain.__mro__], Chain.mro() == list(Chain.__mro__))")
        for slots in ("", "    __slots__ = ('z', 'a')"):
            pieces.extend(["class C(Chain):", "    head = Descriptor()", slots])
            pieces.extend(f"    x{i} = {i}" for i in range(size))
            pieces.extend(["    tail = Descriptor()", "print(list(C.__dict__))"])
    return "\n".join(pieces) + "\n"


def test_class_statement(tmp_path: Path) -> None:
    source = tmp_path / "prog.py"
    source.write_text(program())
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    want = subprocess.run([sys.executable, "-P", "-s", str(source)], cwd=tmp_path, env=env,
                          capture_output=True, check=True)
    got = subprocess.run([str(build(source, source.name, notes=False))], cwd=tmp_path, env=env,
                         capture_output=True, check=True)
    assert got.stdout.splitlines(keepends=True) == want.stdout.splitlines(keepends=True)
    assert got.stderr == want.stderr
