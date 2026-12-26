# clause: C-7-129
# spec: section 7 (Network, module omissions), D-20, D-30 (sys.modules)
# status: P1
# source: Lib/ssl.py and the import guard in Lib/asyncio/base_events.py on CPython 3.15.2
# deviation: D-20
"""An omitted _ssl aborts ssl initialization on each attempt."""
import sys
from types import ModuleType

for attempt in range(2):
    try:
        import ssl as loaded
    except ImportError as error:
        print(attempt, type(error).__name__, error.name, error.path)
    else:
        print(attempt, loaded.__name__)
    print("ssl" in sys.modules, sys.modules.get("_ssl") is None)
    print("collections" in sys.modules, "enum" in sys.modules, "socket" in sys.modules)

ssl: ModuleType | None
try:
    import ssl
except ImportError:
    ssl = None
print("guard", ssl is None)

import importlib.util  # noqa: E402  # inspect the failed import before loading importlib.util

for name in ("ssl", "_ssl"):
    print(name, importlib.util.find_spec(name) is not None, name in sys.stdlib_module_names)
