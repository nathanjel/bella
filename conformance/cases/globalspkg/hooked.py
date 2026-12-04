"""A module with a `__getattr__` (C-8-30): a name its namespace lacks is the hook's."""
value: object = 1


def set_value(v: object) -> None:
    global value
    value = v


def __getattr__(name: str) -> str:
    return f"hook {name}"
