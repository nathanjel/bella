# clause: C-3-138
# spec: section 3 (Boolean operations, class statements), section 7 (tracebacks)
# status: P1
# source: Python/codegen.c (codegen_boolop, codegen_class_body), Python/flowgraph.c
"""The truth conversion that decides an inner expression has its own line.
The closing namespace store inherits the line of the selected arm."""


class Probe:
    def __bool__(self) -> bool:
        raise ValueError


def decide() -> None:
    try:
        ((
            Probe() and 1) or 2)
    except ValueError as exc:
        tb = exc.__traceback__
        assert tb is not None
        print("truth", tb.tb_lineno - decide.__code__.co_firstlineno)


class Namespace(dict[str, object]):
    def __setitem__(self, key: str, value: object) -> None:
        if key == "__static_attributes__":
            raise ValueError
        super().__setitem__(key, value)


class Meta(type):
    @classmethod
    def __prepare__(mcls, name: str, bases: tuple[type, ...], /, **kw: object) -> Namespace:
        return Namespace()


def close(flag: bool) -> None:
    try:
        class C(metaclass=Meta):
            (flag if  # noqa: B018 - a store of the result would change the line
             flag else
             3)
    except ValueError as exc:
        tb = exc.__traceback__
        assert tb is not None and tb.tb_next is not None
        print("store", flag, tb.tb_next.tb_lineno - tb.tb_lineno)


decide()
close(True)
close(False)
