"""One set of immutable metadata per code, with independently writable function fields."""

from refmodel import objects as model


def test_code_owns_the_initial_strings() -> None:
    code = model.RefCode("nested", "outer.<locals>.nested", "A docstring with spaces.")
    identifier = model.RefCode("nested", "nested", "".join(("nest", "ed")))
    assert identifier.name is identifier.qualname is identifier.doc
    module = model.RefModule("example")
    model.incref(module)
    first = model.RefFunction(module, code)
    model.incref(first)
    second = model.RefFunction(module, code)
    model.incref(second)
    assert first.name is second.name is code.name
    assert first.qualname is second.qualname is code.qualname
    assert first.doc is second.doc is code.doc
    first.name = first.qualname = "new"
    first.doc = None
    model.decref(first)
    assert second.name is code.name and code.name == "nested"
    assert second.qualname is code.qualname and code.qualname == "outer.<locals>.nested"
    assert second.doc is code.doc and code.doc == "A docstring with spaces."
    model.decref(second)
    model.decref(module)
