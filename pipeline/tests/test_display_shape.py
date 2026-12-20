"""Which dict displays keep their table at their place (Question 95's K, C-6-36): those whose keys are distinct exact str constants. A
repeated key makes a smaller table than the display's count, and any other key may not be a str, so those are built key by key."""
from __future__ import annotations

from pipeline.build import to_cpp

SHAPES = '''
class Name(str):
    pass


def kept(v: int) -> list[dict[str, int]]:
    return [{"a": v}, {"a": v, "b": v}, {"": v, "\\u017b": v, "a b": v}]


def built(v: int, k: str) -> list[object]:
    return [{}, {"a": v, "a": v}, {"a": v, k: v}, {1: v}, {"a": v, 1: v}, {("a",): v}, {b"a": v}, {None: v}, {"a": v, "b": v, "a": v}, {Name("a"): v}]


def merged(v: dict[str, int]) -> dict[str, int]:
    return {"a": 1, **v}
'''


def test_which_displays_keep_their_table() -> None:
    text = to_cpp(SHAPES, "shapes.py", "m_shapes")
    lines = [line for line in text.splitlines() if "rt::build_map" in line]
    kept = [line for line in lines if "rt::build_map_at(BELLA_DICT_SHAPE(), " in line]
    assert len(kept) == 4, "\n".join(lines)                    # the three of `kept`, and the constant part of `merged`
    # the empty dict a unit, a class and its functions start with or ask for aside: the nine of `built` that have keys
    assert sum("rt::build_map({" in line and "rt::build_map({}" not in line for line in lines) == 9, "\n".join(lines)


if __name__ == "__main__":
    test_which_displays_keep_their_table()
    print("ok")
