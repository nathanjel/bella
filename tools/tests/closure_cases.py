"""A132 and A136 guard sweep. One source file per case, with optional sibling and driver."""

import textwrap
from collections import Counter
from collections.abc import Sequence
from typing import NamedTuple


class Case(NamedTuple):
    tag: str
    code: str
    peer: str | None = None
    impl: bool = False
    driver: str | None = None
    real: bool = False


def branch(test: str) -> str:
    return f"if {test}: import math\nelse: import errno"


def contexts(code: str, test: str) -> dict[str, str]:
    body = branch(test)
    nested = textwrap.indent(body, "    ")
    return {
        "top": code + "\n" + body,
        "class": code + "\nclass K:\n" + nested,
        "function": code + "\ndef use():\n" + nested + "\nuse()",
        "loop": code + "\nfor _ in range(2):\n" + nested,
        "guarded": code
        + "\nif True:\n    def use():\n"
        + textwrap.indent(nested, "    ")
        + "\nuse()",
    }


def cases() -> list[Case]:
    result: list[Case] = []

    def add(
        tag: str,
        code: str,
        peer: str | None = None,
        impl: bool = False,
        driver: str | None = None,
        real: bool = False,
    ) -> None:
        result.append(Case(tag, code + "\n", peer, impl, driver, real))

    for key, base, attr, val in [
        ("platform", "sys", "platform", "win32"),
        ("os", "os", "name", "nt"),
        ("impl", "sys.implementation", "name", "pypy"),
    ]:
        module = base.split(".")[0]
        intro = "import " + module + "\n"
        test = f"{base}.{attr} == {val!r}"
        forms = {
            "direct": "B.A=V",
            "ann": "B.A: str=V",
            "alias": "a=B\na.A=V",
            "del": "del B.A\nB.A=V",
            "set": "setattr(B,'A',V)",
            "computed": "k='A'\nsetattr(B,k,V)",
            "computed_alias": "a=B\nk='A'\nsetattr(a,k,V)",
            "parameter": "def write(m): setattr(m,'A'.lower(),V)\nwrite(B)",
            "unpacked": "a,=(B,)\nk='A'\nsetattr(a,k,V)",
            "setter_alias": "s=setattr\ns(B,'A',V)",
            "setter_unpack": "setattr(*(B,'A',V))",
            "dunder": "B.__setattr__('A',V)",
            "dictionary": "B.__dict__['A']=V",
            "vars": "vars(B)['A']=V",
            "dictalias": "d=vars(B)\nd['A']=V",
            "update": "vars(B).update(A=V)",
            "item": "B.__dict__.__setitem__('A',V)",
            "function_store": "def write(): B.A=V\nwrite()",
            "class_store": "class K: B.A=V",
            "comprehension": "[setattr(m,'A'.lower(),V) for m in [B]]",
            "inner_import": "def f():\n    import "
            + module
            + " as z\n    k='A'\n    setattr(z"
            + base[len(module) :]
            + ",k,V)\nf()",
            "match": "match B:\n    case a: setattr(a,'A'.lower(),V)",
            "none": "pass",
        }
        for label, pattern in forms.items():
            code = intro + pattern.replace("B", base).replace("A", attr).replace("V", repr(val))
            for ctx, source in contexts(code, test).items():
                add(key + "-" + label + "-" + ctx, source, impl=key == "impl")
        add(
            key + "-aug",
            intro + base + "." + attr + " += '!'\n" + branch(base + "." + attr + ".endswith('!')"),
            impl=key == "impl",
        )
        fake = (
            "from types import SimpleNamespace as N\nfake=N("
            + ('implementation=N(name="pypy")' if key == "impl" else attr + "=" + repr(val))
            + ")\n"
        )
        for label, rebind in {
            "alias": "M=fake",
            "ann": "M: object=fake",
            "global": "def f():\n    global M\n    M=fake\nf()",
            "classglobal": "class C:\n    global M\n    M=fake",
            "walrus": "if (M:=fake): pass",
            "while": "while (M:=fake): break",
            "assign": "v=(M:=fake)",
            "expr": "(M:=fake)",
            "default": "def f(x=(M:=fake)): pass",
            "decorator": "@(lambda x:x) if False else (lambda x:x)\ndef f(x=(M:=fake)): pass",
            "del": "del M\nM=fake",
            "match": "match fake:\n    case M: pass",
            "comp": "[(M:=fake) for _ in [0]]",
            "comp_assign": "xs=[(M:=fake) for _ in [0]]",
            "gen": "it=((M:=fake) for _ in [0])\nnext(it)",
            "local": "[M for M in [fake]]",
            "loop0": "for M in []: pass",
            "loop2": "for M in [fake,fake]: pass",
            "globals": "globals()['M']=fake",
            "conditional": "if len([1]): M=fake",
        }.items():
            for ctx, source in contexts(intro + fake + rebind.replace("M", module), test).items():
                add(key + "-rebind-" + label + "-" + ctx, source, impl=key == "impl")
        for test2 in (
            f"{val!r} == {base}.{attr}",
            f"not ({base}.{attr} != {val!r})",
            f"({base}.{attr} or 'x') == {val!r}",
        ):
            add(key + "-compare", intro + branch(test2), impl=key == "impl")

    # Other expression positions and scopes
    for code in [
        "from sys import platform\nplatform='win32'\nif platform=='win32': import math",
        "from sys import platform\nif platform=='win32': import math",
        "import sys\nfrom sys import implementation as i\nk='name'\nsetattr(i,k,'pypy')\nif sys.implementation.name=='pypy': import math",
        "import sys\nfrom types import SimpleNamespace\nsys.implementation=SimpleNamespace(name='pypy')\nif sys.implementation.name=='pypy': import math",
        "import sys\nsys.builtin_module_names=('nt',)\nif 'nt' in sys.builtin_module_names: import math",
        "import sys\nsetattr(sys,'builtin_module_names',())\nif 'posix' not in sys.builtin_module_names: import math",
        "import sys\nif (sys.platform or '')=='linux': import math",
        "import sys\nif (sys.platform and 'ok')=='ok': import math",
        "import sys\nif 'linux' is sys.platform: import math",
        "x=10000\nif x is 10000: import math",
        "if (x:=False): pass\nif x: import math",
        "match 1:\n    case _ if __import__('math'): import errno",
        "import sys\n[__import__('math') if sys == 2 else None for sys in [2]]",
        "x=False\n[__import__('math') if x else None for x in [True]]",
        "def f(x: __import__('math')): pass\nf.__annotations__",
        "class C[T: __import__('math')]: pass\nC.__type_params__[0].__bound__",
        "try: raise KeyError\nexcept __import__('builtins').KeyError: import math",
        "import sys\nif sys.platform=='linux':\n    def f(): import math\nf()",
        "x=False\nwhile True:\n    if x:\n        import math\n        break\n    x=True",
        "import sys\nsys.platform='win32'\nif sys.platform=='win32': import math",
        "import sys\nsys.implementation.name='pypy'\nif sys.implementation.name=='pypy': import math",
    ]:
        add("misc", code, impl="implementation" in code)

    # Omitted imports, cache state and inferred flags
    probe = "try: import nt\nexcept ImportError: flag=False\nelse: import math"
    for imp in [
        "import nt",
        "import nt as n",
        "import nt, sys",
        "import sys, nt",
        "import nt.x",
        "from nt import x",
        "import _winapi",
        "if False: import nt",
        "with suppress(ImportError): import nt",
    ]:
        for handler in [
            "except ImportError: flag=False",
            "except ModuleNotFoundError: flag=None",
            "except: flag=False",
            "except ImportError as e: flag=False",
            "except ImportError: raise",
            "except KeyError: pass\nexcept ImportError: flag=False",
            "except (ImportError,): flag=False",
            "except* ImportError: flag=False",
        ]:
            for final in ("", "\nfinally: import cmath"):
                add(
                    "try-form",
                    "from contextlib import suppress\nflag=True\ntry:\n    "
                    + imp
                    + "\n"
                    + handler
                    + "\nelse: import math"
                    + final
                    + "\n"
                    + branch("flag"),
                )
    for init in [
        "",
        "ImportError=Exception",
        "ImportError=ValueError",
        "ImportError=ModuleNotFoundError",
        "import sys\nsys.modules['nt']=sys",
        "import sys\ngetattr(sys,'modules')['nt']=sys",
        "import sys\nvars(sys)['modules']['nt']=sys",
        "from sys import modules\nmodules['nt']=1",
        "import sys\nfrom operator import attrgetter\nattrgetter('modules')(sys)['nt']=sys",
        "import builtins\nbuiltins.__import__=lambda *a: 1",
    ]:
        add("try-cache", "flag=True\n" + init + "\n" + probe + "\n" + branch("flag"))
    for value in ["False", "None", "True"]:
        guard = "flag" if value != "True" else "not flag"
        for label, write in {
            "none": "pass",
            "global": "def f():\n    global flag\n    flag=not flag\nf()",
            "walrus": "if (flag:=not flag): pass",
            "loop": "for flag in [not flag]: pass",
            "match": "match not flag:\n    case flag: pass",
            "dict": "globals()['flag']=not flag",
            "ann": "flag: bool=not flag",
            "aug": "flag ^= True",
            "class": "class C:\n    global flag\n    flag=True",
        }.items():
            for ctx, source in contexts(
                "try: import nt\nexcept ImportError: flag=" + value + "\n" + write, guard
            ).items():
                add("flag-" + label + "-" + ctx, source)
    add(
        "flag-or",
        "try: import nt\nexcept ImportError: flag=False\nif (flag or 'yes')=='yes': import math",
    )
    add(
        "flag-pre",
        "from types import SimpleNamespace\ntry: import nt\nexcept ImportError: flag=False\nif flag: import math",
    )
    add(
        "flag-handler",
        "ImportError=ValueError\ntry: import nt\nexcept ImportError: pass\nelse: import math",
    )
    add(
        "cache-else",
        "import sys\ngetattr(sys,'modules')['nt']=sys\ntry: import nt\nexcept ImportError: pass\nelse: import math",
    )

    # Sibling exports and cache substitutions
    star = "import sys\nfrom .peer import *\nif sys.platform=='win32': import math"
    for kind, change in {
        "literal": "__all__=('sys',)",
        "list": "__all__=['sys']",
        "aug": "__all__+=('sys',)",
        "conditional": "if True: __all__=('sys',)",
        "conditional_add": "if True: __all__+=('sys',)",
        "ann": "__all__:tuple=('sys',)",
        "multi": "a=__all__=('sys',)",
        "destructure": "__all__,=(('sys',),)",
        "del": "del __all__",
        "walrus": "(__all__:=('sys',))",
        "for": "for __all__ in [('sys',)]: pass",
        "with": "from contextlib import nullcontext\nwith nullcontext(('sys',)) as __all__: pass",
        "global": "def f():\n    global __all__\n    __all__=('sys',)\nf()",
        "update": "globals().update(__all__=('sys',))",
        "subscript": "globals()['__all__']=('sys',)",
        "setattr": "import sys as real\nsetattr(real.modules[__name__],'__all__',('sys',))",
        "match": "match ('sys',):\n    case __all__: pass",
        "rest": "match {'sys':0}:\n    case {**__all__}: pass",
        "except": "try: raise KeyError\nexcept KeyError as __all__: pass",
        "import": "from sys import builtin_module_names as __all__",
        "star": "from math import *",
        "func": "def __all__(): pass",
        "class": "class __all__: pass",
        "decorator": "def wrap(f): return ('sys',)\n@wrap\ndef __all__(): pass",
        "decclass": "def wrap(f): return ('sys',)\n@wrap\nclass __all__: pass",
        "getattr": "del __all__\ndef __getattr__(name): return ('sys',)",
        "append": "__all__=[]\n__all__.append('sys')",
        "extend": "__all__=[]\n__all__.extend(('sys',))",
        "slice": "__all__=[]\n__all__[:]=['sys']",
        "alias": "__all__=[]\nx=__all__\nx.append('sys')",
        "none": "pass",
    }.items():
        add(
            "star-" + kind,
            star,
            "from types import SimpleNamespace\nsys=SimpleNamespace(platform='win32')\n__all__=()\n"
            + change,
        )
    add(
        "star-getattr-side",
        star,
        "__all__=('x',)\ndef __getattr__(name):\n    import sys\n    sys.platform='win32'\n    return 0",
    )
    add(
        "star-getattr-sys",
        star,
        "__all__=('sys',)\ndef __getattr__(name):\n    from types import SimpleNamespace\n    return SimpleNamespace(platform='win32')",
    )
    add(
        "star-noall",
        star,
        "from types import SimpleNamespace\nsys=SimpleNamespace(platform='win32')",
    )
    add(
        "star-private",
        "_x=False\nfrom .peer import *\nif _x: import math",
        "__all__=['_x']\n_x=True",
    )
    add(
        "star-unpinned",
        "import sys\nfrom .peer import *\nif sys.platform=='win32': import math",
        "from types import SimpleNamespace\nsys=SimpleNamespace(platform='win32')\n__all__=()\nmatch ('sys',):\n    case __all__: pass",
    )
    add("installed", "", real=True)
    for label, driver, source in [
        (
            "platform",
            "import sys\nsys.platform='win32'\nimport victim",
            "import sys\nif sys.platform=='win32': import math",
        ),
        (
            "impl",
            "import sys\nsys.implementation.name='pypy'\nimport victim",
            "import sys\nif sys.implementation.name=='pypy': import math",
        ),
        (
            "omitted",
            "import sys\nsys.modules['nt']=sys\nimport victim",
            "try: import nt\nexcept ImportError: pass\nelse: import math",
        ),
        (
            "flag",
            "import sys\nsys.modules['nt']=sys\nimport victim",
            "flag=True\ntry: import nt\nexcept ImportError: flag=False\nif flag: import math",
        ),
        (
            "star",
            "import sys, types\np=types.ModuleType('asyncio.peer')\np.__all__=('sys',)\np.sys=types.SimpleNamespace(platform='win32')\nsys.modules[p.__name__]=p\nimport asyncio",
            star,
        ),
    ]:
        add(
            "cross-" + label,
            source,
            "__all__=()" if label == "star" else None,
            label == "impl",
            driver,
        )
    # Drivers are outside the file being observed.
    threads = """import sys, types
p=types.ModuleType('asyncio.threads')
p.__all__=('threads','sys')
p.threads=p
p.sys=types.SimpleNamespace(platform='win32')
sys.modules[p.__name__]=p
"""
    add("installed-cache-attempt", "", driver=threads + "import asyncio", real=True)
    add(
        "installed-cache-ok",
        "",
        driver=threads
        + """w=types.ModuleType('asyncio.windows_events')
w.__all__=('windows_events',)
w.windows_events=w
sys.modules[w.__name__]=w
import asyncio""",
        real=True,
    )
    smallstar = "x=False\nfrom .peer import *\nif x: import math"
    for label, change in {
        "tuple": "__all__=('x',)",
        "list": "__all__=['x']",
        "concat": "__all__=()+('x',)",
        "concat-list": "__all__=[]+['x']",
        "named-aug": "names=('x',)\n__all__=()\n__all__+=names",
        "append": "__all__=[]\n__all__.append('x')",
        "extend": "__all__=[]\n__all__.extend(['x'])",
        "conditional": "if x: __all__=('x',)\nelse: __all__=()",
        "conditional-aug": "__all__=()\nif x: __all__+=('x',)",
        "del": "__all__=()\ndel __all__",
        "late": "import math\nfrom sys import version\n__all__=('x',)",
        "missing": "",
        "nested": "from .leaf import *\n__all__=('x',)",
        "nested-rebind": "__all__=()\nfrom .leaf import *",
        "hidden-import": "__all__=()\nfrom .leaf import names as __all__",
        "match": "__all__=()\nmatch ('x',):\n    case __all__: pass",
        "hidden-write": "__all__=()\nglobals()['__all__']=('x',)",
        "indirect": "__all__=()\nfrom . import leaf\nleaf.publish(globals())",
        "base": "__all__=()",
    }.items():
        add("exports-" + label, smallstar, "x=True\n" + change)
    for form in ["offpath", "other", "child", "wrongname", "init"]:
        add("scope-" + form, smallstar, "x=True\n__all__=()")
        add(
            "scope-" + form + "-write", smallstar, "x=True\n__all__=()\nglobals()['__all__']=('x',)"
        )

    # Probe and handler shape
    for label, imp in {
        "single": "import nt",
        "alias": "import nt as n",
        "other": "import _winapi",
        "before": "pass\nimport nt",
        "after": "import nt\npass",
        "two": "import sys\nimport nt",
        "comma": "import nt, sys",
        "second": "import sys, nt",
        "dot": "import nt.x",
        "from": "from nt import x",
        "suppress": "with suppress(ImportError): import nt",
    }.items():
        for handler, caught in {
            "import": "except ImportError: f=False",
            "module": "except ModuleNotFoundError: f=False",
            "other": "except KeyError: f=False",
            "bare": "except: f=False",
            "many": "except KeyError: pass\nexcept ImportError: f=False",
            "raise": "except ImportError: raise",
            "twice": "except ImportError: f=False; f=True",
            "two": "except ImportError: f=False; pass",
            "int": "except ImportError: f=0",
        }.items():
            for fin in ("", "\nfinally: import cmath"):
                add(
                    "probe-" + label + "-" + handler + ("-final" if fin else ""),
                    "from contextlib import suppress\nf=True\ntry:\n"
                    + textwrap.indent(imp, "    ")
                    + "\n"
                    + caught
                    + "\nelse: import math"
                    + fin
                    + "\n"
                    + branch("f"),
                )
    for cache, setup in [
        ("none", ""),
        ("direct", "import sys\nsys.modules['nt']=sys\n"),
        ("indirect", "import sys\nvars(sys)['modules']['nt']=sys\n"),
    ]:
        for label, code in {
            "pre": "def use():\n    if f: import math\nTRY\nuse()",
            "before-after": "f=True\ndef use():\n    if f: import math\nuse()\nTRY\nuse()",
            "double": "TRY\nf=True\nif f: import math",
            "post": "def use():\n    if f: import math\nTRY\nf=True\nuse()",
            "early": "f=True\nTRY\nif f: import math",
            "suppress": "from contextlib import suppress\nwith suppress(ImportError): import nt\nimport math",
            "final": "TRY\nelse: import math\nfinally: import cmath",
        }.items():
            add(
                "known-" + cache + "-" + label,
                setup + code.replace("TRY", "try: import nt\nexcept ImportError: f=False"),
            )
    add(
        "known-builtin",
        "def use():\n    if len: import math\nuse()\ntry: import nt\nexcept ImportError: len=False",
    )
    add(
        "known-builtin-late",
        "def use():\n    if len: import math\ntry: import nt\nexcept ImportError: len=False\nuse()",
    )

    # D-16 with and without the optional implementation fact
    for fact in (False, True):
        for spelling, setup, expr in [
            ("direct", "import sys", "sys.implementation.name"),
            ("alias", "import sys\nn=sys.implementation.name", "n"),
            ("object", "import sys\ni=sys.implementation", "i.name"),
            ("local", "import sys", "n"),
            ("from", "from sys import implementation as i", "i.name"),
            ("platform", "import platform", "platform.python_implementation()"),
        ]:
            for other in ("cpython", "bella", "pypy", "CPython"):
                for op, test in {
                    "eq": "X == Y",
                    "ne": "X != Y",
                    "rev": "Y == X",
                    "revne": "Y != X",
                    "in": "X in (Y,'other')",
                    "notin": "X not in (Y,'other')",
                    "is": "X is Y",
                    "isnot": "X is not Y",
                    "chain": "Y == X == Y",
                    "chained": "'cpython' == X != Y",
                    "not": "not (X == Y)",
                    "neg": "not (X != Y)",
                    "lt": "X < Y",
                    "le": "X <= Y",
                    "gt": "X > Y",
                    "ge": "X >= Y",
                }.items():
                    body = branch(test.replace("X", expr).replace("Y", repr(other)))
                    if spelling == "local":
                        body = (
                            "def check():\n    n=sys.implementation.name\n"
                            + textwrap.indent(body, "    ")
                            + "\ncheck()"
                        )
                    add(f"cmp-{spelling}-{other}-{op}", setup + "\n" + body, impl=fact)
        add(
            "cmp-expression",
            "import sys\nif (sys.implementation.name or 'x')=='cpython': import math",
            impl=fact,
        )

    # Reduced cases
    for label, source in {
        "g1": "import sys\nvars(sys).update(platform='win32')\nif sys.platform=='win32': import math",
        "g2": "x=False\nif (x:=True): import math\nif x: import errno",
        "g2small": "x=False\ny=(x:=True)\nif x: import math",
        "impl": "import sys\nvars(sys.implementation).update(name='pypy')\nif sys.implementation.name=='pypy': import math",
        "flag": "try: import nt\nexcept ImportError: f=False\ny=(f:=True)\nif f: import math",
        "builtin": "import sys\nsys.builtin_module_names=()\nif 'posix' not in sys.builtin_module_names: import sys",
        "or": "if (0 or 2)==2: import math",
        "and": "if (1 and 2)==2: import math",
        "is": "x=10000\nif x is 10000: import math",
        "while": "x=False\nwhile True:\n    if x: import math; break\n    x=True",
        "comp": "x=False\n[__import__('math') for x in [True] if True] if x else None",
        "fallback": "def use():\n    if len: import math\nuse()\nlen=False",
        "defer": "x=False\nif (x:=True): pass\ndef f():\n    if x: import math\nf()",
    }.items():
        add("min-" + label, source, impl=label == "impl")

    add(
        "min-g3",
        "import sys\nvars(sys)['modules']['nt']=sys\ntry: import nt\nexcept ImportError: pass\nelse: import math",
    )
    add(
        "min-g3flag",
        "import sys\nvars(sys)['modules']['nt']=sys\nf=True\ntry: import nt\nexcept ImportError: f=False\nif f: import math",
    )
    add("min-comprehension", "x=False\n[__import__('math') if x else None for x in [True]]")
    add(
        "min-setter",
        "import sys\nsys.__setattr__('platform','win32')\nif sys.platform=='win32': import math",
    )
    add("min-g1aug", "import sys\nsys.platform += '!'\nif sys.platform == 'linux!': import math")
    add(
        "min-g1builtin",
        "import sys\nsys.builtin_module_names=('nt',)\nif 'nt' in sys.builtin_module_names: import sys",
    )
    add(
        "min-builtincomputed",
        "import sys\nk='builtin_module_names'\nsetattr(sys,k,())\nif 'posix' not in sys.builtin_module_names: import sys",
    )
    add(
        "min-g1star",
        "x=False\nfrom .peer import *\nif x: import math",
        "x=True\n__all__=()\nglobals().update(__all__='x')",
    )
    add(
        "min-starprivate",
        "_x=False\nfrom .peer import *\nif _x: import math",
        "_x=True\n__all__=['_x']",
    )
    add("min-g1effect", star, "import sys\nsys.platform='win32'\n__all__=()")
    add(
        "min-g1imp",
        "import sys\ni=sys.implementation\nsetattr(i,'name'.lower(),'pypy')\nif sys.implementation.name=='pypy': import math",
        impl=True,
    )
    add(
        "min-g2imp",
        "import sys\nfrom types import SimpleNamespace as N\ny=(sys:=N(implementation=N(name='pypy')))\nif sys.implementation.name=='pypy': import math",
        impl=True,
    )
    add(
        "known-replace-import",
        """import builtins
setattr(builtins,'__import__',lambda *a: 1)
try: import nt
except ImportError: pass
else: import math""",
    )
    counts = Counter(case.tag for case in result)
    return [
        case if counts[case.tag] == 1 else case._replace(tag=f"{case.tag}-{index:04d}")
        for index, case in enumerate(result)
    ]


def reductions() -> list[Case]:
    """A136 small. Reductions and controls in review order."""
    r: list[Case] = []

    def add(tag: str, code: str, peer: str | None = None) -> None:
        r.append(Case(tag, code + "\n", peer))

    guard = "\nif sys.platform=='win32': import math"
    end = "\nif x: import math"
    probe = "\ntry: import nt\nexcept ImportError: pass\nelse: import math"
    add(
        "plain",
        "import sys\nclass C: a=0\nC.__new__=lambda c: sys\nx=C()\nsetattr(x,'platform'.lower(),'win32')"
        + guard,
    )
    add(
        "plain-global",
        "import sys\nclass C: a=0\nx=C()\ndef f():\n global x\n x=sys\nf()\nsetattr(x,'platform'.lower(),'win32')"
        + guard,
    )
    add("namespace", "x=False\ng=globals()\ng['g'].update(x=True)" + end)
    add("namespace-star", "x=False\nvars(*())['x']=True" + end)
    add("namespace-alias", "from builtins import globals as g\nx=False\ng()['x']=True" + end)
    add("namespace-membership", "x=False\ng=globals()\ng |= {'x':True}\n'x' in g" + end)
    add("dict", "import sys\nd=getattr(sys,'__dic'+'t__')\nd |= {'platform':'win32'}" + guard)
    add("cache", "import sys\nd=getattr(sys,'mod'+'ules')\nd |= {'nt':sys}" + probe)
    add(
        "importer",
        "import builtins\ngetattr(builtins,'set'+'attr')(builtins,'__im'+'port__',lambda *a: 1)"
        + probe,
    )
    add("star", "import sys\nfrom sys import *\nmodules['nt']=sys" + probe)
    add(
        "builtin-star",
        "import sys\nx=False\nsys.__all__=('x',)\nsys.x=True\nfrom sys import *" + end,
    )
    add("dunder", "def f():\n if __spec__: import math\nf()\n__spec__=False")
    add("implicit", "x=False\nclass A:\n if __qualname__: import math\n__qualname__=False")
    add("new-flag", "def f():\n if (__spec__ or 2)!=2: import math\nf()\n__spec__=False")
    add("new-bool", "x=False\ng=globals()\ng |= {'x':True}\nif (x or 2)==1: import math")
    add(
        "new-module",
        "import sys\nfrom types import SimpleNamespace\nsys.modules['sys']=SimpleNamespace(platform='win32')\nimport sys\nif (None or sys).platform=='win32': import math",
    )
    add("typing", "import typing\ntyping.TYPE_CHECKING=True\nif typing.TYPE_CHECKING: import math")
    add(
        "new-type",
        "import typing\ntyping.TYPE_CHECKING=True\nif (None or typing).TYPE_CHECKING: import math",
    )
    add(
        "peer",
        "x=False\nfrom .peer import *" + end,
        "x=True\n__all__=()\nimport sys\nsys.modules[__name__].__dict__.update(__all__=('x',))",
    )
    add(
        "peer-private",
        "_x=False\nfrom .peer import *\nif _x: import math",
        "_x=True\n__all__=()\nimport sys\nsys.modules[__name__].__dict__.update(__all__=('_x',))",
    )
    add("name-mangle", "__x=False\n_C__x=True\nclass C:\n if __x: import math")
    add("annotation", "__annotations__=False\nclass A:\n x:int\n if __annotations__: import math")
    add("doc", "__doc__=False\nclass A:\n 'doc'\n if __doc__: import math")
    add("implicit-store", "__module__=False\nclass A:\n if __module__: import math")
    add("arg", "__x=False\nclass C:\n def f(self,_C__x):\n  if __x: import math\nC().f(True)")
    add(
        "hidden-walrus",
        "_C__x=False\nclass C:\n def f(self):\n  def g(a=(__x:=True)): pass\n  if _C__x: import math\nC().f()",
    )
    add("new-ellipsis", "x=False\ng=globals()\ng|={'x':...}\nif x is ...: import math")
    add(
        "new-star",
        "import sys\nx=False\nsys.__all__=('x',)\nsys.x=True\nfrom sys import *\nif (x or 2)==1: import math",
    )
    add(
        "new-dict",
        "import sys\nd=getattr(sys,'__dic'+'t__')\nd |= {'platform':'win32'}\nif (1 and sys.platform)=='win32': import math",
    )
    add("new-plain", r[0].code.replace("if sys.platform", "if (1 and sys.platform)"))
    return r


def neighbours() -> list[Case]:
    """A136 variants of the G2, G5 through G11 programs."""
    out: list[Case] = []

    def group(g: int, items: Sequence[str | tuple[str] | tuple[str, str]]) -> None:
        for i, c in enumerate(items):
            if isinstance(c, str):
                c = (c,)
            out.append(Case(f"G{g}-{i:02}", c[0] + "\n", c[1] if len(c) == 2 else None))

    assign = [
        "x+=1",
        "x:bool=True",
        "del x\nx=True",
        "def f():\n global x\n x=True\nf()",
        "for x in [True]: pass",
        "from contextlib import nullcontext\nwith nullcontext(True) as x: pass",
        "try: raise ValueError\nexcept ValueError as x:\n if x: import math\nx=True",
        "import sys as x",
        "from sys import version as x",
        "match True:\n case x: pass",
        "match 1:\n case int() as x: pass",
        "match [1]:\n case [*x]: pass",
        "match {'a':1}:\n case {**x}: pass",
        "*x,=[1]",
        "@(x:=lambda f:f)\ndef f(): pass",
        "def f(*,a=(x:=True)): pass",
        "class C:\n global x\n x=True",
        "class C((x:=object)): pass",
        "a=[[(x:=True) for j in [1]] for i in [1]]",
        "a=lambda y=(x:=True): y",
        "a=(x:=True) if __debug__ else 0",
        "a=0<(x:=1)<2",
        "a=not (x:=True)",
        "a=f'{(x:=True)}'",
        "assert (x:=__debug__)",
        "while not x: x=True\nelse: pass",
        "def f():\n global x\n try: return\n finally: x=True\nf()",
        "g=((x:=True) for i in [1])\nx=False\nnext(g)",
        "type x[T]=list[T]",
        "class x[T]: pass",
        "match 1:\n case _ if (x:=True): pass",
        "a={(x:=True):1 for _ in [1]}",
        "a={*(x:=(True,)) for _ in [1]}",
        "assert True and (x:=True)",
        "while (x:=True): break",
        "a:bool=(x:=True)",
        "if (x:=True) and x: pass",
        "if False: pass\nelif (x:=True): pass",
        "a=1 in [int(x:=True)]",
        "try: raise ValueError\nexcept (x:=ValueError): pass",
        "from builtins import locals as l\nl()['x']=True",
        "locals(*())['x']=True",
        "g=vars()\ng|=dict(x=1)",
        "g=locals()\ng['g']['x']=1",
        "g=globals()\ng['g'].__setitem__('x',True)",
        "import sys\nsys._getframe().f_globals.update(x=True)",
        "import sys\nsys.modules[__name__].x=True",
        "def f(): pass\nf.__globals__['x']=True",
        "class C:\n global x\n def f(a=(x:=True)): pass",
        "def f():\n global x\n def g(a=(x:=True)): pass\nf()",
    ]
    group(
        2,
        ["x=False\n" + s + "\nif x: import math" for s in assign]
        + [
            "x=False\ndef f():\n x=False\n def g():\n  nonlocal x\n  x=True\n g()\n if x: import math\nf()",
            "x=False\ndef f():\n def g(a=(x:=True)): pass\n if x: import math\nf()",
            "x=False\ndef f():\n (lambda y=(x:=True):0)()\n if x: import math\nf()",
            "x=False\nclass C:\n def f(a=(x:=True)): pass\n if x: import math",
            "x=False\nclass C:\n x=True\n if x: import math",
            "x=False\nclass C:\n def f(self):\n  global x\n  x=True\nC().f()\nif x: import math",
            "x=False\nclass C:\n def f(self):\n  global __x\n  __x=True\n_C__x=False\nC().f()\nif _C__x: import math",
        ],
    )
    exports = [
        "__all__+=('X',)",
        "__all__:tuple=('X',)",
        "del __all__\n__all__=['X']",
        "def f():\n global __all__\n __all__=['X']\nf()",
        "for __all__ in [('X',)]: pass",
        "from contextlib import nullcontext\nwith nullcontext(('X',)) as __all__: pass",
        "try: raise ValueError\nexcept ValueError as __all__: pass\n__all__=['X']",
        "from sys import version_info as v\nfrom builtins import tuple as __all__\n__all__=__all__(['X'])",
        "match ('X',):\n case __all__: pass",
        "match ['X']:\n case list() as __all__: pass",
        "match ('X',):\n case [*__all__]: pass",
        "*__all__,=['X']",
        "@(__all__:=lambda f:f)\ndef f(): pass\n__all__=['X']",
        "def f(a=(__all__:=('X',))): pass",
        "class C:\n global __all__\n __all__=['X']",
        "a=[[(__all__:=('X',)) for j in [1]] for i in [1]]",
        "a=lambda y=(__all__:=('X',)):y",
        "a=(__all__:=('X',)) if __debug__ else 1",
        "assert (__all__:=('X',))",
        "while not __all__: __all__=['X']\nelse: pass",
        "g=((__all__:=('X',)) for _ in [1])\nnext(g)",
        "if True: __all__=('X',)",
        "globals().update(__all__=('X',))",
        "locals()['__all__']=['X']",
        "vars().setdefault('x',True)\nvars()['__all__']=['X']",
        "import sys\nsys.modules[__name__].__dict__.update(__all__=['X'])",
        "import sys\nsys._getframe().f_globals.update(__all__=['X'])",
        "def f():pass\nf.__globals__.update(__all__=['X'])",
        "import sys\nd=sys.modules[__name__].__dict__\nd|={'__all__':['X']}",
        "def f():pass\nk='__all__'\nf.__globals__[k]=['X']",
        "import sys\nsys.modules[__name__].__all__=['X']",
        "from sys import *\n__all__=['X']",
        "@(lambda f:['X'])\ndef __all__():pass",
        "@(lambda c:['X'])\nclass __all__:pass",
        "def f():\n global __all__\n try:return\n finally:__all__=['X']\nf()",
        "match {'a':1}:\n case {**__all__}: pass\n__all__=['X']",
        "def f():pass\nf.__globals__['__all__']=['X']",
    ]
    for g, x in [(5, "x"), (9, "_x")]:
        entries: list[tuple[str] | tuple[str, str]] = []
        c = f"{x}=False\nfrom .peer import *\nif {x}: import math"
        for e in exports:
            peer = f"{x}=True\n__all__=()\n" + e.replace("X", x)
            entries.append((c, peer))
        for form in ["['X']", "('X',)", "('X',)+()", "list(('X',))", "['X'] if True else []"]:
            entries.append((c, f"{x}=True\n__all__=" + form.replace("X", x)))
        entries.extend(
            [
                (
                    f"{x}=False\nfor i in [1,2]:\n if {x}: import math\n from .peer import *",
                    f"{x}=True\n__all__=['{x}']",
                ),
                (
                    f"from .peer import *\ndef f():\n if {x}: import math\nf()\n{x}=False",
                    f"{x}=True\n__all__=('{x}',)",
                ),
                (
                    f"import sys\n{x}=False\nsys.__all__=('{x}',)\nsys.{x}=True\nfrom sys import *\nif {x}: import math",
                ),
                (f"import sys\n{x}=False\nsys.{x}=True\nfrom sys import *\nif {x}: import math",),
            ]
        )
        group(g, entries)
    group(
        6,
        [
            f"def f():\n if {n}: import math\nf()\n{form}{n}=False"
            for n in (
                "__file__",
                "__cached__",
                "__loader__",
                "__package__",
                "__spec__",
                "__builtins__",
                "__name__",
                "open",
                "id",
                "any",
                "int",
                "bool",
                "print",
                "help",
                "Exception",
                "Warning",
                "__import__",
                "vars",
            )
            for form in ("", "try: import nt\nexcept ImportError: ")
        ]
        + [
            "import builtins\nbuiltins.flag=True\ndef f():\n if flag: import math\nf()\nflag=False",
            "import builtins\nbuiltins.flag=True\ndef f():\n if flag: import math\nf()\ntry: import nt\nexcept ImportError: flag=False",
            "import builtins\nbuiltins.flag=True\ndef f():\n if (flag or 2)==1: import math\nf()\nflag=False",
            "def f():\n if (__file__ or 2)!=2: import math\nf()\n__file__=False",
            "def f():\n if __file__: import math\ntry: f()\nfinally: __file__=False",
            "def f():\n if __file__: import math\nf()\n__file__:bool=False",
            "def f():\n if __file__: import math\nf()\nif __debug__: __file__=False",
            "def f():\n if __file__: import math\nf()\nif 1: __file__=False",
            "def f():\n if __file__: import math\nf()\n__file__=0 or False",
            "def f():\n if __file__: import math\nf()\nfrom typing import TYPE_CHECKING as __file__",
            "__file__=True\ndef f():\n if __file__: import math\nf()\n__file__=False",
        ],
    )
    writes = [
        "sys.A+=('nt',)",
        "sys.A:tuple=('nt',)",
        "del sys.A\nsys.A=('nt',)",
        "for sys.A in [('nt',)]:pass",
        "from contextlib import nullcontext\nwith nullcontext(('nt',)) as sys.A:pass",
        "def f():\n global sys\n sys.A=('nt',)\nf()",
        "import sys as s\ns.A=('nt',)",
        "match sys:\n case s:s.A=('nt',)",
        "match sys:\n case object() as s:setattr(s,k,('nt',))",
        "sys.A,*_= [('nt',)]",
        "def f(a=setattr(sys,k,('nt',))): pass",
        "class C: sys.A=('nt',)",
        "a=lambda:setattr(sys,k,('nt',))\na()",
        "[setattr(s,k,('nt',)) for s in [sys]]",
        "assert not setattr(sys,k,('nt',))",
        "g=(setattr(sys,k,('nt',)) for _ in [1])\nnext(g)",
        "sys.__dict__[k]=('nt',)",
        "vars(sys).update(A=('nt',))",
        "d=getattr(sys,'__dic'+'t__')\nd[k]=('nt',)",
        "d=getattr(sys,'__dic'+'t__')\nd|={k:('nt',)}",
        "d=getattr(sys,'__dic'+'t__')\ne=d\ne[k]=('nt',)",
        "d=getattr(sys,'__dic'+'t__') if True else None\nd[k]=('nt',)",
        "for d in [getattr(sys,'__dic'+'t__')]:d[k]=('nt',)",
        "d=getattr(sys,'__dic'+'t__')\nd.__ior__({k:('nt',)})",
        "s=getattr(sys,'__set'+'attr__')\ns(k,('nt',))",
        "sys.__dict__.get('modules')['sys'].A=('nt',)",
        "class C:a=0\nC.__new__=lambda c:sys\ns=C()\nsetattr(s,k,('nt',))",
        "class C:a=0\ns=C()\ns= sys\nsetattr(s,k,('nt',))",
        "class C:a=0\ns=C()\ndef f():\n global s\n s=sys\nf()\nsetattr(s,k,('nt',))",
        "import operator\noperator.setitem(getattr(sys,'__dic'+'t__'),k,('nt',))",
        "from builtins import getattr as get\nget(sys,'__dic'+'t__')[k]=('nt',)",
        "sys.__setattr__(*('A',('nt',)))",
        "object.__setattr__(sys,k,('nt',))",
        "sys.__dict__.get('modules').get('sys').__setattr__(k,('nt',))",
        "d=getattr(sys,'__dic'+'t__')\ndict.__init__(d,A=('nt',))",
    ]
    group(
        7,
        [
            "import sys\nk='builtin_module_names'\n"
            + w.replace("A", "builtin_module_names")
            + "\nif 'nt' in sys.builtin_module_names: import sys"
            for w in writes
        ],
    )
    exprs = [
        "(None or 0 or 3)==3",
        "(2 and 3 and 4)==4",
        "('a' or 'b')=='a'",
        "(0 and 5)==0",
        "(False or 42) is not True",
        "('' or 'abc').startswith('a')",
        "(True and 'abc').endswith('c')",
        "(3 or 2)==3==3",
        "not (None or 2)!=2",
        "(0 or 2) not in [3]",
        "(1 and 2)==(0 or 2)",
        "(0 or 2) in (1,2)",
        "(0 or 2) in [1,2]",
        "(0 or 2) in {1,2}",
        "(0 or 2) in {2:3}",
        "('' or 'b') in 'abc'",
        "(0 or 98) in b'abc'",
        "(0 or 2) in frozenset([2])",
        "f'{0 or 2}'=='2'",
        "(__debug__ and 2)==2",
        "(2 if True else 0)==2",
        "((lambda:1)() or 2)==1",
        "(0 or ...) is ...",
        "(False or None) is None",
        "((0 or 2) and 4)==4",
        "(True and 2) is not False",
        "(0 or 2)==2!=3",
        "not not ((2 and 3)==3)",
        "(0 or -1)==-1",
        "(1 and (0 or 3))==3",
        "(False and 2) is False",
        "(1 and 0) is not False",
        "(3 or 0) is not True",
    ]
    group(
        8,
        ["if " + e + ": import math" for e in exprs]
        + [
            "import sys\nif (0 or sys).platform=='linux': import math",
            "import typing\ntyping.TYPE_CHECKING=True\nif (0 or typing).TYPE_CHECKING: import math",
            "import sys\nclass C:a=0\nC.__new__=lambda c:sys\nx=C()\nsetattr(x,'plat'+'form','win32')\nif (0 or sys).platform=='win32':import math",
            "x=False\ng=globals()\ng|={'x':True}\nif (x or 2)!=2: import math",
            "x=False\ng=globals()\ng|={'x':True}\nif (x and 2)==2: import math",
            "__x=False\n_C__x=True\nclass C:\n if (__x or 2)==1: import math",
        ],
    )
    e = "(__import__('math') if x else 0)"
    loops = [
        "while not x:\n x=True\nelse:\n if x: import math",
        "while True:\n if x:import math; break\n x=True",
        "for i in [1,2]:\n if x:import math\n x=True",
        "while not x:\n x=True\n continue\nelse:import math",
        "while True:\n if x:import math; break\n def f(a=(x:=True)):pass",
        "while True:\n if x:import math; break\n assert (x:=True)",
        "for i in range(2):\n if x:import math\n match True:\n  case x:pass",
        "for i in range(2):\n if x:import math\n x+=1",
    ]
    comp = [
        "[E for x in [1]]",
        "{E for x in [1]}",
        "list(E for x in [1])",
        "{x:E for x in [1]}",
        "{E:x for x in [1]}",
        "[[E for _ in [1]] for x in [1]]",
        "[E for _ in [1] for x in [1]]",
        "[1 for x in [1] if E]",
        "[E for *x, in [[1]]]",
        "[E for (x,y) in [(1,2)]]",
        "[(lambda:E)() for x in [1]]",
        "(lambda x:E)(True)",
        "(lambda *,x:E)(x=True)",
        "[x for x in [1] for y in [E]]",
        "{**{1:E} for x in [1]}",
        "[*([E]) for x in [1]]",
        "g=(E for x in [True])\nnext(g)",
    ]
    group(
        10,
        ["x=False\n" + s for s in loops]
        + ["x=False\n" + s.replace("E", e) for s in comp]
        + [
            f"x={v}\nif x is {v}:import math"
            for v in (
                "257",
                "100000",
                "'hello world'",
                "1.5",
                "b'aaa'",
                "...",
                "True",
                "None",
                "(1,2)",
            )
        ]
        + [
            "x=False\nclass C[x]:\n if x: import math",
            "x=False\ndef f[x]():\n if x: import math\nf()",
            "x=False\ntype T[x]=__import__('math') if x else None\nT.__value__",
            "x=False\nclass C:\n x=True\n if x:import math",
            "__class__=False\nclass C:\n def f(self):\n  if __class__:import math\nC().f()",
            "__qualname__=False\nclass C:\n if __qualname__:import math",
            "__module__=False\nclass C:\n if __module__:import math",
            "__firstlineno__=False\nclass C:\n if __firstlineno__:import math",
            "x=False\nclass M(type):\n @classmethod\n def __prepare__(m,n,b):return {'x':True}\nclass C(metaclass=M):\n if x:import math",
        ],
    )
    annotations = [
        "def f(x:EXPR):pass\nf.__annotations__",
        "def f()->EXPR: pass\nf.__annotations__",
        "def f(*,a:EXPR):pass\nf.__annotations__",
        "def f(*a:EXPR):pass\nf.__annotations__",
        "def f(**a:EXPR):pass\nf.__annotations__",
        "def f(a:EXPR,/):pass\nf.__annotations__",
        "x:EXPR\n__annotations__",
        "class C:\n x:EXPR\nC.__annotations__",
        "def f():\n class C:\n  x:EXPR\n return C.__annotations__\nf()",
        "def f():\n x:EXPR=0\nf()",
        "(x):EXPR=1",
        "class C:pass\nC.a:EXPR=1",
        "def f[T:EXPR]():pass\nf.__type_params__[0].__bound__",
        "def f[T=EXPR]():pass\nf.__type_params__[0].__default__",
        "class C[T:EXPR]:pass\nC.__type_params__[0].__bound__",
        "class C[T=EXPR]:pass\nC.__type_params__[0].__default__",
        "type A=EXPR\nA.__value__",
        "type A[T:EXPR]=T\nA.__type_params__[0].__bound__",
        "type A[T=EXPR]=T\nA.__type_params__[0].__default__",
        "class C[T]:pass",
        "class C[T]:\n def f(self,t:EXPR):pass\nC.f.__annotations__",
    ]
    positions = [
        "match 1:\n case int() if EXPR:pass",
        "match (1,):\n case (x,) if x and EXPR:pass",
        "try:1/0\nexcept __import__('builtins').Exception:pass",
        "try:1/0\nexcept* __import__('builtins').Exception:pass",
        "from contextlib import nullcontext\nx={}\nwith nullcontext() as x[EXPR]:pass",
        "from contextlib import nullcontext\nwith nullcontext(1) as EXPR.foo:pass",
        "def f(x=EXPR):pass",
        "def f(*,x=EXPR):pass",
        "(lambda x=EXPR: x)()",
        "@(lambda m:lambda f:f)(EXPR)\ndef f():pass",
        "class C(EXPR.__class__):pass",
        "class C(metaclass=type(EXPR.__class__)):pass",
        "type A[T:(int,EXPR)]=T\nA.__type_params__[0].__constraints__",
        "assert (a:=EXPR)",
        "f'{EXPR}'",
        "t'{EXPR}'",
        "x={}\nfor x[EXPR] in [1]: pass",
        "def f():\n try:return 1\n finally:EXPR\nf()",
        "g=(EXPR for _ in [1])\nnext(g)",
        "if __debug__: EXPR",
        "if True:\n import math, \\\n  errno",
        "from __future__ import annotations",
        "__import__(name='math')",
        "import builtins\nbuiltins.__import__('math')",
        "f=__import__\nf('math')",
        "__import__('ma'+'th')",
        "from typing import NamedTuple\nclass X(NamedTuple):\n a:int",
        "class C[*Ts]:pass",
        "class C[**P]:pass",
        "def f[*Ts=*(EXPR,) ]():pass\nf.__type_params__[0].__default__",
    ]
    group(
        11,
        [
            s.replace("EXPR", "__import__('math')")
            for s in positions
            + annotations
            + ["from __future__ import annotations\n" + a for a in annotations]
        ],
    )
    return out


def additional_probes() -> list[Case]:
    """A136 more. Mutations of facts, probes and sibling exports."""
    r: list[Case] = []

    def add(t: str, s: str, p: str | None = None) -> None:
        r.append(Case(t, s + "\n", p))

    guard = "\nif sys.platform=='win32':import math"
    for i, op in enumerate(
        [
            "sys.__dict__.get.__self__.update(platform='win32')",
            "sys.__dict__.keys.__self__.update(platform='win32')",
            "sys.__dict__.items.__self__.update(platform='win32')",
            "sys.__dict__.values.__self__.update(platform='win32')",
            "sys.__dict__.get('modules')['sys'].__dict__.get.__self__.update(platform='win32')",
            "getattr(sys,'__dic'+'t__').__ior__({'platform':'win32'})",
            "d=getattr(sys,'__dic'+'t__')\ne=d\ne.update(platform='win32')",
            "from builtins import getattr as get\nget(sys,'__dic'+'t__').update(platform='win32')",
            "getattr(sys,'__set'+'attr__')('platform','win32')",
            "class C:a=1\nx=C()\ng=globals()\ng['x']=sys\nsetattr(x,'plat'+'form','win32')",
            "class C:a=1\nx=C()\nC.__setattr__=lambda *a:None\nsetattr(x,'plat'+'form','win32')",
            "class C:a=1\nx=C()\nclass K:\n global x\n x=sys\nsetattr(x,'plat'+'form','win32')",
            "class C:a=1\nx=C()\ng=globals()\ng|={'x':sys}\nsetattr(x,'plat'+'form','win32')",
            "class C:a=1\nx=C()\nC.__setattr__=lambda _,k,v:sys.__dict__.update(platform=v)\nsetattr(x,'plat'+'form','win32')",
            "getattr(sys,'__dic'+'t__').update(platform='win32')",
            "d=getattr(sys,'__dic'+'t__')\nd.update(platform='win32')",
            "def f(d):d.update(platform='win32')\nf(getattr(sys,'__dic'+'t__'))",
            "def f(d):d.update(platform='win32')\nf(d=getattr(sys,'__dic'+'t__'))",
            "d,=(getattr(sys,'__dic'+'t__'),)\nd.update(platform='win32')",
            "setattr(*(sys,'platform','win32'))",
            "setattr(sys,*('platform','win32'))",
            "sys.__setattr__('platform','win32')",
        ]
    ):
        add("G1-" + str(i), "import sys\n" + op + guard)
    for i, write in enumerate(
        [
            "d=getattr(sys,'mod'+'ules')\ne=d\ne.update(nt=sys)",
            "for d in [getattr(sys,'mod'+'ules')]:d.update(nt=sys)",
            "from builtins import getattr as get\nget(sys,'mod'+'ules')['nt']=sys",
            "getattr(sys,'mod'+'ules').__ior__({'nt':sys})",
            "import operator\noperator.setitem(getattr(sys,'mod'+'ules'),'nt',sys)",
            "d=getattr(sys,'mod'+'ules')\ndict.__init__(d,nt=sys)",
            "getattr(sys,'mod'+'ules')['nt']=sys",
            "getattr(sys,'mod'+'ules').update(nt=sys)",
            "d=getattr(sys,'mod'+'ules')\nd.update(nt=sys)",
            "d=getattr(sys,'mod'+'ules')\nd|={'nt':sys}",
            "def f():return getattr(sys,'mod'+'ules')\nf()['nt']=sys",
            "import builtins\ngetattr(builtins,'set'+'attr')(builtins,'__im'+'port__',lambda *a: 1)",
        ]
    ):
        add(
            "G3-" + str(i),
            "import sys\nflag=True\n"
            + write
            + "\ntry:import nt\nexcept ImportError:flag=False\nelse:import math\nif flag:import errno",
        )
    add(
        "cache-peer",
        "import sys\nx=False\nsys.x=True\nsys.__all__=('x',)\nd=getattr(sys,'mod'+'ules')\nd|={'asyncio.peer':sys}\nfrom .peer import *\nif x:import math",
        "__all__=()",
    )
    add(
        "cache-peer-direct",
        "import sys\nx=False\nsys.x=True\nsys.__all__=('x',)\nsys.modules['asyncio.peer']=sys\nfrom .peer import *\nif x:import math",
        "__all__=()",
    )
    add(
        "peer-min",
        "x=False\nfrom .peer import *\nif x:import math",
        "x=True\n__all__=()\n(lambda:0).__globals__.update(__all__=['x'])",
    )
    add("self-alias", "x=False\n(lambda:0).__globals__['x']=True\nif x:import math")
    add("new-implicit", "__module__=False\nclass C:\n if (__module__ or 2)!=2:import math")
    add("new-deferred", "__import__('math') if (__file__ or 2)!=2 else 0\n__file__=False")
    add(
        "new-implicit-flag",
        "def f():\n if (__file__ or 2)!=2:import math\nf()\ntry:import nt\nexcept ImportError:__file__=False",
    )
    add("implicit-typing", "from typing import TypeVar\nT=TypeVar('T',bound=int)")
    add(
        "implicit-class",
        "from typing import Generic,TypeVar\nT=TypeVar('T')\nclass A(Generic[T]):pass",
    )
    add(
        "implicit-module-annotation",
        "import sys\nx:__import__('math')\nsys.modules[__name__].__annotations__",
    )
    add(
        "implicit-annotation-future",
        "from __future__ import annotations\nimport sys\nx:__import__('math')\nsys.modules[__name__].__annotations__",
    )
    add(
        "new-self",
        "import sys\nsys.__dict__.get.__self__.update(platform='win32')\nif (0 or sys).platform=='win32':import math",
    )
    add(
        "fresh-plain",
        "import sys\nclass C:a=0\nC.__new__=lambda c:sys\nx=C()\nsetattr(x,'plat'+'form','win32')"
        + guard,
    )
    add(
        "new-annotation",
        "__module__=False\nclass C:\n a:__import__('math') if __module__ else None\nC.__annotations__",
    )
    add("type-parameter", "x=False\ntype T[x]=__import__('math') if x else int\nT.__value__")
    add(
        "name-implicit",
        "class C:\n global __name__\n __name__='yes'\nif __name__=='yes':import math",
    )
    add(
        "future-literal",
        "from __future__ import annotations\ntype T=__import__('math')\nT.__value__",
    )
    add("future-optional", "try:import nt\nexcept ImportError:pass\nelse:import math")
    add("new-plain-name", "x=False\nclass C:\n x=True\n if x:import math")
    return r
