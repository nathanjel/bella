# clause: C-3-91
# spec: section 3 (Expressions: t-strings, PEP 750), section 7 (string.templatelib)
# status: P1
# source: Objects/templateobject.c, Objects/interpolationobject.c, Lib/string/templatelib.py, Python/codegen.c (t-strings)
"""Template strings (PEP 750). A t-string evaluates its interpolations left to right, once each, and makes a Template of
its strings (one more than its interpolations, empty ones kept) and its Interpolations (value, expression text, conversion,
format spec, the spec's own interpolations formatted first); `x=` keeps the text and defaults the conversion to repr.
Adjacent t-strings are one; a Template adds a Template, never a str. Iterating gives the non-empty strings and the
Interpolations in order. Template() and Interpolation() make them directly: adjacent strings join, an empty string between two
interpolations is kept. convert() applies a conversion as format() would. Interpolations match by position."""
from string.templatelib import Interpolation, Template, convert
from collections.abc import Callable

LOG: list[str] = []


def seen(name: str, value: object) -> object:
    LOG.append(name)
    return value


def attempt(thunk: Callable[[], object]) -> str:
    try:
        result = thunk()
    except Exception as exc:  # noqa: BLE001  # which exception, by class
        return type(exc).__name__
    return ascii(result)


def parts(t: Template) -> tuple[object, ...]:
    return (t.strings, [(i.value, i.expression, i.conversion, i.format_spec) for i in t.interpolations], t.values)


name, width, price = "widget", 8, 3.5
plain = t"plain text"
print("plain:", type(plain).__name__, parts(plain), list(plain))
basic = t"{name} costs {price:.2f}!"
print("basic:", parts(basic), list(basic))
print("conversions:", parts(t"{name!r} {name!s} {name!a} {name=} {price=:.1f} {name = }"))
print("nested spec:", parts(t"{name:>{width}}|{price:{width}.{1 + 1}f}"))
print("empty strings kept:", parts(t"{name}{price}"), parts(t""), list(t"{name}{price}"))
LOG.clear()
ordered = t"{seen('a', 1)}{seen('b', 2):{seen('c', 'd')}}{seen('e', 3)!r}"
print("evaluation order:", LOG, parts(ordered))
print("adjacent:", parts(t"one {name} " t"two {price}"), parts(t"raw \n" rt"\n{name}"))
print("triple quoted:", parts(t"""a
{name}
b"""))
added = basic + t" and {width} more"
print("added:", parts(added), attempt(lambda: basic + "str"), attempt(lambda: "str" + basic))  # type: ignore[operator]
print("iteration:", [type(p).__name__ for p in t"x{name}y{price}"], [type(p).__name__ for p in t"{name}{price}"])
made = Template("a", "b", Interpolation(1, "one"), Interpolation(2, "two", "r", ">3"), "c", "")
print("made:", parts(made), parts(Template()), parts(Template(Interpolation(5, "five"))), parts(Template("x", "", "y")))
print("made by keywords:", parts(Template(*["p", Interpolation(0, "zero")])), attempt(lambda: Template(1)), attempt(lambda: Template(strings=())))  # type: ignore[arg-type,call-arg]
i = Interpolation(3.14159, "pi", None, ".2f")
print("interpolation:", i.value, i.expression, i.conversion, i.format_spec, Interpolation.__match_args__,
      attempt(lambda: Interpolation(1, "x", "q")), attempt(lambda: Interpolation(1, 2)), attempt(lambda: Interpolation()))  # type: ignore[arg-type,call-arg]
print("defaults:", Interpolation(7).expression, Interpolation(7).conversion, Interpolation(7).format_spec)
match i:
    case Interpolation(value, expression, conversion, spec):
        print("matched:", value, expression, conversion, spec)
print("convert:", convert(name, None), convert(name, "r"), convert(name, "s"), convert("café", "a"), attempt(lambda: convert(name, "x")))  # type: ignore[call-overload]
print("rendered:", "".join(p if isinstance(p, str) else format(convert(p.value, p.conversion), p.format_spec) for p in basic))
print("immutable:", attempt(lambda: setattr(basic, "strings", ())), attempt(lambda: setattr(i, "value", 0)))
print("types:", Template.__module__, Interpolation.__module__, Template.__name__, Interpolation.__qualname__, isinstance(basic, Template),
      type(basic.strings).__name__, type(basic.interpolations).__name__, attempt(lambda: type("T", (Template,), {})))
print("reprs:", repr(Template("a", Interpolation(1, "x", "r", "02d"))), repr(Interpolation("v", "e")))
print("no str:", str(t"x").startswith("Template("), attempt(lambda: hash(basic)) == "TypeError", basic == basic, t"a" == t"a")
