# clause: C-7-94
# spec: section 7 (the sys surface) (D-30)
# status: P1
# source: Python/sysmodule.c (_PySys_InitCore: _git, _framework, abi_info; sys__is_gil_enabled_impl, sys_getdlopenflags_impl,
#         sys_setdlopenflags_impl, sys__jit), Python/initconfig.c (_base_executable, _home), Python/pystate.c (dlopenflags)
"""What sys says of the build it runs on (Question 76: A): the compiled program's own facts, as sys.version is. What depends
on where and how CPython was built prints only its type: the executable a virtual environment is made from, the home its
configuration names, the identity of its source, and whether it has a JIT at all. The rest is the same: no macOS framework,
the ABI (64-bit pointers, no free threading, no debug build, little-endian), the GIL, a JIT that is neither enabled nor
running, and the flags dlopen is given, which a program sets and reads back."""
import os
import sys
from collections.abc import Callable


def attempt(thunk: Callable[[], object]) -> str:
    try:
        result = thunk()
    except Exception as exc:  # noqa: BLE001  # which exception, by class
        return type(exc).__name__
    return ascii(result)


print(type(sys._base_executable).__name__, ascii(sys._framework), type(sys._home).__name__ in ("str", "NoneType"))  # type: ignore[attr-defined]
print(type(sys._git).__name__, len(sys._git), [type(part).__name__ for part in sys._git])  # type: ignore[attr-defined]
jit = sys._jit
print(type(jit).__name__, jit.__name__, ascii(jit.__doc__), jit.__package__, jit.__loader__, jit.__spec__, "sys._jit" in sys.modules,
      sorted(name for name in vars(jit) if not name.startswith("__")))
print(type(jit.is_available()).__name__, jit.is_enabled(), jit.is_active(), type(jit.is_enabled).__name__, jit.is_enabled.__module__,
      jit.is_enabled.__qualname__, jit.is_enabled.__self__ is jit, attempt(lambda: jit.is_active(1)))  # type: ignore[attr-defined,call-arg]
info = sys.abi_info
print(type(info).__name__, info, info.pointer_bits, info.free_threaded, info.debug, info.byteorder, sorted(vars(info)))
print(sys._is_gil_enabled(), attempt(lambda: sys._is_gil_enabled(1)))  # type: ignore[call-arg]
flags = sys.getdlopenflags()
print(flags, flags == os.RTLD_NOW, attempt(lambda: sys.getdlopenflags(1)))  # type: ignore[call-arg]
print(sys.setdlopenflags(os.RTLD_NOW | os.RTLD_GLOBAL), sys.getdlopenflags() == os.RTLD_NOW | os.RTLD_GLOBAL,  # type: ignore[func-returns-value]
      attempt(lambda: sys.setdlopenflags("x")), attempt(lambda: sys.setdlopenflags()), attempt(lambda: sys.setdlopenflags(2**70)),  # type: ignore[arg-type,call-arg]
      attempt(lambda: sys.setdlopenflags(flags=1)), sys.setdlopenflags(-1), sys.getdlopenflags())  # type: ignore[call-arg,func-returns-value]
sys.setdlopenflags(flags)
for name in ("_is_gil_enabled", "getdlopenflags", "setdlopenflags"):
    fn = getattr(sys, name)
    print(name, type(fn).__name__, fn.__module__, fn.__self__ is sys)
