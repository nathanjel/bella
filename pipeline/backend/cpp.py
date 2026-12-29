"""Format a completed L4 translation unit against bella/runtime.hpp.

Auxiliaries are alpha-renamings of lexical targets in the instruction stream.
There is no source walk, switch selection or first-use pool allocation here.
"""
from __future__ import annotations

from pipeline.l4 import body as B, control as C, frames as F, operations as O, printer as _printer, unit as U
from pipeline.l4.layout import Path
from pipeline.l4.operations import Arg, H


def c_bytes(b: bytes) -> str:
    """A C++ string literal holding these octets: three octal digits, so what follows cannot join them."""
    return '"' + "".join(chr(c) if 32 <= c < 127 and chr(c) not in '\\"?' else f"\\{c:03o}" for c in b) + '"'


def c_string(s: str) -> str:
    """A C++ string literal holding s as UTF-8."""
    out = []
    for b in s.encode("utf-8", "surrogatepass"):
        c = chr(b)
        if c == "\\":
            out.append("\\\\")
        elif c == '"':
            out.append('\\"')
        elif 32 <= b < 127 and c != "?":
            out.append(c)
        else:
            out.append(f"\\{b:03o}")
    return '"' + "".join(out) + '"'


def _double(digits: str) -> str:
    return digits if "p" in digits else f"std::bit_cast<double>({digits}ULL)"


def const(ref: U.Reference) -> str:
    n = ref.number
    match ref.kind:
        case "none":
            return "rt::None()"
        case "bool":
            return f"rt::boolean({'true' if n else 'false'})"
        case "ellipsis":
            return "Obj::of(rt::ELLIPSIS)"
        case "small" | "long":
            return f"Obj::small({n}{'LL' if ref.kind == 'long' else ''})"
        case "pool":
            return f"K_{n}"
        case "unsupported":
            return f"rt::unsupported_constant({c_string(ref.message)})"
    raise AssertionError(ref)


def initializer(item: U.Literal) -> str:
    data = item.data
    match item.kind:
        case "int":
            return f'rt::big_int_constant("{item.digits[0]}")'
        case "str" | "sized":
            text = c_string(data.decode())
            if item.kind == "sized":
                text = f"std::string_view({text}, {len(data)})"
            return f"Obj::of(rt::intern({text}))"
        case "codepoints":
            return "rt::str_constant_cps({" + ", ".join(f"char32_t{{{x}}}" for x in item.digits) + "})"
        case "bytes":
            return f"rt::bytes_constant({c_bytes(data)}, {len(data)})"
        case "float" | "complex":
            return f"rt::{item.kind}_constant({', '.join(map(_double, item.digits))})"
        case "tuple":
            return "rt::tuple_new({" + ", ".join(map(const, item.items)) + "}).release()"
    raise AssertionError(item)


def signature(sig: F.Signature, prototype: bool = False) -> str:
    name = sig.symbol
    match sig.kind:
        case "module":
            return f"rt::Ref {name}(rt::Module* m)"
        case "resume":
            return f"static Ref {name}(rt::Generator* gen1)"
        case "sequence":
            if prototype:
                return f"static Ref {name}(rt::PyFunction*, rt::Args, rt::SeqEnd*)"
            return f"static Ref {name}(rt::PyFunction* fn, rt::Args args, rt::SeqEnd* pyEnd)"
        case "split":
            return f"static rt::Owned {name}(rt::PyFunction* fn{''.join(f', Obj tva{i}' for i in range(sig.arity))})"
        case "inline":
            params = ["[[maybe_unused]] rt::Module* M", "Ref&& handed", *(f"Obj closure{i}" for i in range(sig.arity))]
            params.extend(f"{'bool' if i == 0 else 'std::int64_t'} rng0_{field}" for i, field in enumerate(sig.words))
            return f"static Ref {name}({', '.join(params)})"
        case "ordinary" | "class" | "factory":
            return f"static Ref {name}(rt::PyFunction* fn, rt::Args args)"
    raise AssertionError(sig)


class Emitter:
    def __init__(self, unit: U.Unit) -> None:
        self.unit = unit
        self.annotate = unit.namespace.startswith("bella::annotate_")
        self.names = dict(unit.names)
        self.globals = {n: i for i, n in enumerate(unit.globals or ())}
        self.by_code = {f.key: f for f in unit.functions}
        self.out: list[str] = []

    def emit(self) -> str:
        u = self.unit
        out = [f"// {u.filename}, compiled by Bella (L2 -> C++26). Generated: do not edit.",
               '#include "bella/runtime.hpp"', "",
               *(["namespace bella { Ref annotate_frame(Obj globals); }", ""] if self.annotate else []),
               f"namespace {u.namespace} {{",
               "namespace rt = ::bella;", "using rt::Obj;", "using rt::Ref;", "",
               "static bool constants_made = false;      // made once, by the module's first run"]
        for _, ident in u.names:
            out.append(f"static const rt::Str* {ident} = nullptr;")
        if u.pool:
            out.append("static Obj " + ", ".join(f"K_{i}" for i in range(1, len(u.pool)+1)) + ";")
        if u.globals is not None:
            out.append("static rt::Layout* GLOBALS = nullptr;   // the module's globals, a cell each (made once, lives to the end)")
        out.append("")
        for fn in u.functions:
            if fn.before:
                out.append(signature(fn.before, True) + ";")
            out.append(self.code_record(fn))
        out.append("")
        out.extend(signature(sig, True) + ";" for sig in u.prototypes)
        out.extend(["", "static void init_constants() {", "    if (constants_made) return;", "    constants_made = true;"])
        out.extend(f"    {ident} = rt::intern({c_string(text)});" for text, ident in u.names)
        out.extend(f"    K_{i} = {initializer(item)};" for i, item in enumerate(u.pool, 1))
        if u.globals is not None:
            out.append("    GLOBALS = new rt::Layout(std::vector<const rt::Str*>{" + ", ".join(self.names[t] for t in u.globals) + "});")
        out.extend(["}", ""])
        for fn in u.functions:
            out.extend(self.function(fn))
            out.append("")
        out.append(f"}}  // namespace {u.namespace}")
        return "\n".join(out) + "\n"

    def code_record(self, fn: U.Function) -> str:
        c, f = fn.record, fn.frame

        def strings(ns: tuple[str, ...]) -> str:
            return "{" + ", ".join(map(c_string, ns)) + "}"

        doc = "nullptr" if c.doc is None else c_string(c.doc)
        quiet = f", false, {c.end}" if c.end else ", true" if c.quiet else ""
        if c.doc_length is not None:
            quiet = f", {str(c.quiet).lower()}, {c.end or 'nullptr'}, {c.doc_length}"
        return (f"static const rt::Code {fn.symbol}{{{c_string(c.name)}, {c_string(c.qualname)}, {c_string(c.file)}, "
                f"{c.first}, {c.positional}, {c.posonly}, {c.kwonly}, {str(c.varargs).lower()}, "
                f"{str(c.varkw).lower()}, {strings(f.names)}, {doc}, {str(c.shown).lower()}, {strings(f.cells)}, "
                f"{strings(f.free)}, {c.flags}, {str(c.inline).lower()}, {{{', '.join(map(str, f.slots))}}}{quiet}}};")

    def _segment(self, call: str) -> str:
        return f"    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment({call});"

    def function(self, fn: U.Function) -> list[str]:
        self.vars = dict(fn.frame.locals)
        self.counter = self.brokes = 0
        self.integer_names: dict[tuple[str, C.Site], str] = {}
        self.flags: dict[Path, str] = {}
        self.caught: dict[Path, str] = {}
        self.status: dict[Path, str] = {}
        self.after: dict[Path, str] = {}
        self.raised: dict[Path, str] = {}
        self.matched: dict[Path, str] = {}
        self.ended: dict[Path, str] = {}
        self.broke: dict[Path, str] = {}
        incoming = fn.frame.incoming
        self.counters: dict[Path, int] = {incoming.producer: 0} if incoming else {}
        # Format the stream first to obtain the spellings of persistent flags.
        self.out = []
        self.block(fn)
        body, self.out = self.out, []
        for entry in fn.entries:
            self.head(fn, entry.signature)
            for a in entry.actions:
                if a.kind == "body":
                    self.out.extend(body)
                else:
                    self.setup(fn, a)
            self.add(0, "}")
        return self.out

    def head(self, fn: U.Function, sig: F.Signature) -> None:
        c = fn.record
        where = f"{c.qualname}  ({self.unit.filename}:{c.first})"
        match sig.kind:
            case "module":
                self.add(0, f"// the module body of {self.unit.filename}")
            case "class":
                self.add(0, f"// the body of class {where}")
            case "inline":
                self.add(0, f"// {c.kind} {where}: an inlined comprehension, called directly")
            case "split":
                self.add(0, f"// the body of {c.qualname}: from its entry, or entered directly by a typed body's call; its parameters'")
                self.add(0, "// references are handed to it, and it lets them go as the function's frame does")
            case "ordinary":
                self.add(0, f"// {c.kind} {where}")
            case "resume":
                self.add(0, f"// {c.kind} {where}: one resume")
            case "factory":
                self.add(0, f"// the {c.kind} function {c.qualname}: its call makes the {c.kind}")
        self.add(0, signature(sig) + " {")

    def setup(self, fn: U.Function, a: F.Setup) -> None:
        f, ns = fn.frame, a.names
        match a.kind:
            case "invocation":
                self.add(1, "rt::Module* M = m;")
            case "init":
                self.add(1, "init_constants();")
            case "start":
                self.add(1, "rt::module_started(m);                     // the __name__ its functions are made under (RL-1165)")
            case "globals":
                self.add(1, "rt::module_cells(m, GLOBALS);")
            case "module-ns":
                self.add(1, "Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);")
            case "mapping":
                self.add(1, "Obj ns = args.pos(0);")
            case "module":
                self.add(1, "[[maybe_unused]] rt::Module* M = fn->module;")
            case "generator-module":
                self.add(1, "[[maybe_unused]] rt::Module* M = gen1->module;")
            case "retry" | "resume-retry":
                self.out.append(self._segment(ns[0] + (", gen1" if a.kind == "resume-retry" else ", fn, args")))
            case "stop":
                self.add(1, f"throw rt::NotImplemented({c_string(ns[0])});")
            case "declare":
                for n in ns:
                    self.add(1, f"Ref {self.vars[n]};")
            case "rt::bind" | "rt::bind_here" | "factory-arguments":
                factory = a.kind == "factory-arguments"
                helper = "rt::bind" if factory else a.kind
                note = "   // before the frame, as for a function (RL-482)" if factory else ""
                self.add(1, f"{helper}(fn, args, {{{', '.join('&' + self.vars[n] for n in ns)}}});{note}")
            case "forward" | "split-retry":
                handed = "".join(f", {self.vars[n]}.release()" for n in ns[1:])
                call = f"{ns[0]}(fn{handed})"
                if a.kind == "forward":
                    self.add(1, f"return Ref::steal({call}.release());")
                else:
                    self.add(1, f"if (rt::stack_short()) [[unlikely]] {{ auto again = [&] {{ return {call}; }}; "
                             "return rt::on_new_segment_with(again); }")
            case "parameters":
                for k, n in enumerate(ns):
                    self.add(1, f"rt::Param tvp{k}{{tva{k}}}; Ref& {self.vars[n]} = tvp{k}.ref();")
            case "no-output":
                self.add(1, f"return {ns[0]}(fn, args, nullptr);")
            case "handed":
                self.add(1, f"{self.vars[ns[0]]} = std::move(handed);     // its one parameter, as a call's binding takes it")
            case "frame" | "marked" | "captured-frame":
                code = "*gen1->code" if a.kind == "captured-frame" else fn.symbol
                guard = "".join(", " + self.vars[n] for n in ns)
                module = "M"
                if self.annotate and f.namespace != "module":
                    # build.annotate_entries: M supplies only the evaluator's helpers (_rt and the format guard).
                    # Its explicit name loads and its Python frame share _g, including through a native import.
                    self.add(1, f"Ref rerun = rt::annotate_frame({self.vars['_g']}.get());")
                    module = "static_cast<rt::Module*>(rerun.get().object())"
                self.add(1, f"rt::{'MarkedFrameGuard' if a.kind == 'marked' else 'FrameGuard'} frame({code}, {module}{guard});")
            case "expose":
                self.add(1, "frame.ns = ns;                             // what locals() is in a class body")
            case "stack":
                self.add(1, f"rt::StackValues stack_values({', '.join(self.vars[n] for n in ns)});")
            case "closure":
                self.add(1, f"{self.vars[ns[0]]} = fn->closure[{a.index}];")
            case "share":
                self.add(1, f"{self.vars[ns[0]]} = Ref::share(closure{a.index});")
            case "wrap" | "cell":
                var = self.vars[ns[0]]
                self.add(1, f"{var} = rt::make_cell({var + '.get()' if a.kind == 'wrap' else ''});")
            case "pending":
                self.add(1, "Ref ret;                                   // a return's value while finally blocks run")
            case "aliases":
                for i, key in enumerate(f.fields):
                    self.add(1, f"Ref& {self.place(key)} = gen1->slots[{i}];")
                for i, flag in enumerate(f.integers):
                    self.add(1, f"int& {self.integer_names[flag]} = gen1->ints[{i}];")
                self.add(1, "[[maybe_unused]] int& cur1 = gen1->handler;")
            case "make" | "make-coroutine" | "make-async-generator":
                make = "make_generator" if a.kind == "make" else a.kind.replace("-", "_")
                code = fn.symbol if a.kind == "make" else "*fn->code"
                self.add(1, f"Ref made = rt::{make}(fn, {code}, {ns[0]}, {len(f.fields)}, {len(f.integers)}, {f.errors});")
                self.add(1, "auto* gen1 = static_cast<rt::Generator*>(made.get().object());")
            case "factory-aliases":
                for name in ns:
                    self.add(1, f"Ref& {self.place(name)} = gen1->slots[{f.fields.index(name)}];")
            case "made":
                if fn.record.kind == "coroutine":
                    self.add(1, "gen1->state = rt::GenState::Created;")
                self.add(1, "return made;")
            case _:
                raise AssertionError(a)

    def place(self, key: str | int | None) -> str:
        if key is None:
            return "ret"
        return f"t{key}" if isinstance(key, int) else self.vars[key]

    def clear_slots(self, names: Path, indent: int) -> list[str]:
        return ["    " * indent + self.place(key) + (" = rt::none_ref();" if isinstance(key, str) else " = Ref{};")
                for key in names]

    def add(self, indent: int, text: str) -> None:
        self.out.append("    " * indent + text)

    def words(self, path: Path) -> tuple[str, ...]:
        return tuple(f"rng{self.counters[path]}_{part}" for part in ("on", "at", "step", "left"))

    def counted_range(self, a: B.Action, level: int) -> None:
        self.counters[a.path] = self.fresh()
        counted, at, step, left = self.words(a.path)
        self.add(level, f"bool {counted};")
        self.add(level, f"std::int64_t {at}, {step}, {left};")
        given = ", ".join(self.argument(x, "") for x in a.args[:-1])
        fun = self.argument(a.args[-1], "")
        self.add(level, f"{counted} = rt::range_here({fun}, {{{given}}}, {at}, {step}, {left});")
        self.add(level, f"if ({counted}) {{")

    def branch_on_order(self, a: B.Action, level: int) -> int:
        op, operator, inverted = a.items
        args = ", ".join(self.argument(x, "") for x in a.args)
        self.taken = taken = f"truth{a.number}" if a.number else self.aux("taken")
        if not a.number:
            self.add(level, f"bool {taken};")
        if a.kind == "compare-identity":
            self.add(level, f"{taken} = {'!' if op == 'is-not' else ''}rt::is_here({args});")
            return level
        helper = (f"rt::in_here<{'true' if op == 'not-in' else 'false'}>" if a.kind == "compare-membership"
                  else f"rt::order_here<rt::CmpOp::{operator}>")
        self.add(level, f"if ({'!' if inverted else ''}{helper}({args}, {taken})) {{")
        return level + 1

    def double_guard(self, arg: Arg) -> str:
        key = arg.key
        if arg.mode == "builtin-abs":
            return f"rt::is_builtin_abs(t{key}.get())"
        assert isinstance(key, str)
        slot = self.vars[key]
        word = f"{slot}.get().is_float_word()"
        if arg.mode == "output":
            return f"({slot}.get().is_unset() || {word})"
        assert arg.mode == "input"
        return word

    def doubles(self, a: B.Action, indent: int) -> int:
        def value(key: int | str) -> str:
            return f"f_dt{key}" if isinstance(key, int) else key

        n, items = a.number, a.items
        dest = f"f_dt{n}"
        match a.kind:
            case "double-entry":
                self.add(indent, "if (" + " && ".join(map(self.double_guard, a.args)) + ") {")
                return indent + 1
            case "double-unpack":
                slot = self.place(items[0])
                self.add(indent, f"double f_dlocal{slot} = {slot}.get().word_float();")
            case "double-local":
                self.add(indent, f"double f_dlocal{self.place(items[0])};")
            case "double-load":
                self.add(indent, f"const double {dest} = f_dlocal{self.place(items[0])};")
            case "double-publish":
                slot = self.place(items[0])
                self.add(indent, f"f_dlocal{slot} = {value(items[1])};")
                self.add(indent, f"(void){slot}.release();")
                self.add(indent, f"{slot} = Ref::steal(Obj::float_word(f_dlocal{slot}));")
            case "double-arith" | "double-truth" | "double-bool":
                op, x, y = items
                expr = f"{value(x)} {op} {value(y)}"
                if a.kind == "double-arith":
                    self.add(indent, f"const double {dest} = {expr};")
                elif a.kind == "double-truth":
                    self.add(indent, f"truth{n} = {expr};")
                else:
                    self.add(indent, f"t{n} = Ref::steal(rt::boolean({expr}));")
            case "double-negate":
                self.add(indent, f"const double {dest} = -({value(items[0])});")
            case "double-abs":
                self.add(indent, f"const double {dest} = std::fabs({value(items[0])});")
            case "double-result":
                self.add(indent, f"double {dest};")
            case "double-fit" | "double-div-fit" | "double-pow-fit":
                check = f"Obj::float_fits({dest})"
                if a.kind == "double-div-fit":
                    left, right = map(value, items)
                    check = f"{right} != 0.0 && Obj::float_fits({dest} = {left} / {right})"
                elif a.kind == "double-pow-fit":
                    left, right = map(value, items)
                    check = f"{left} > 0.0 && rt::pow_plain({left}, {right}, {dest}) && {check}"
                self.add(indent, f"if (!({check})) [[unlikely]] {{")
                return indent + 1
            case "double-restore" | "double-pack":
                self.add(indent, f"t{n} = Ref::steal(Obj::float_word({value(items[0])}));")
            case "double-release":
                self.add(indent, f"t{n} = Ref{{}};")
            case "double-goto":
                self.add(indent, f"goto f_double{n}_{items[0]};")
            case "double-label":
                self.add(0, f"f_double{n}_{items[0]}:;")
            case _:
                raise AssertionError(a)
        return indent

    def block(self, fn: U.Function) -> None:
        indent = 1
        for step in fn.body.steps:
            if isinstance(step, B.Apply):
                indent = self.stmt(step, indent)
            else:
                indent = self.events(step, indent, fn)
        assert indent == 1

    def events(self, a: B.Action, indent: int, fn: U.Function) -> int:
        k, p, n, items = a.kind, a.path, a.number, a.items
        match k:
            case _ if k.startswith("double-"):
                return self.doubles(a, indent)
            case "bools" | "refs":
                prefix, base = ("bool ", "truth") if k == "bools" else ("Ref ", "t")
                self.add(indent, prefix + ", ".join(f"{base}{v}" for v in items) + ";")
            case "typed":
                self.out.extend(_printer.stmts(fn.fragments[n], 1))
            case "boxed":
                self.add(indent, "// the boxed body: what runs when a guard of the typed body does not hold")
            case "label":
                self.add(0, f"{p[0]}:;")
            case "end-error":
                self.add(indent, "if (pyEnd && pyEnd->error) [[unlikely]] {")
                indent += 1
            case "fail-stack":
                self.add(indent, "stack_values.failing();")
            case "fail-frame":
                self.add(indent, "frame.failing();")
            case "return-empty":
                self.add(indent, "return Ref{};")
            case "range":
                self.counted_range(a, indent)
                indent += 1
            case "zero-words":
                _, at, step, left = self.words(p)
                self.add(indent, f"{at} = {step} = {left} = 0;")
            case "receive":
                self.add(indent, f"if (!{self.words(p)[0]}) {{")
                indent += 1
            case "compare-identity" | "compare-membership" | "compare-order":
                indent = self.branch_on_order(a, indent)
            case "assign-test":
                self.add(indent, f"{self.taken} = rt::test(t{n});")
            case "if-taken" | "if-bool" | "if-end" | "if-boxed":
                test = self.taken if k == "if-taken" else f"truth{n}" if k == "if-bool" else (
                    f"rt::{'is_end' if k == 'if-end' else 'test'}(t{n})")
                self.add(indent, f"if ({test}) {{")
                indent += 1
            case "unpacked":
                self.add(indent, f"{self.argument(a.args[0], '')} = std::move({self.unpack}[{n}]);")
            case "else":
                self.add(indent - 1, "} else {")
            case "scope" | "try":
                self.add(indent, "try {" if k == "try" else "{")
                indent += 1
            case "end":
                indent -= 1
                self.add(indent, "}")
            case "catch-all":
                self.add(indent - 1, "} catch (...) {")
            case "ended" | "broke":
                if k == "ended":
                    name = self.ended[p] = self.aux(k)
                else:
                    self.brokes += 1
                    name = self.broke[p] = f"broke{self.brokes}"
                if a.flags:
                    self.integer_names[k, a.flags[0]] = name
                    self.add(indent, f"{name} = 0;")
                else:
                    self.add(indent, f"bool {name} = false;")
            case "loop" | "turn":
                self.add(indent, "for (;; BELLA_LOOK()) {" if k == "turn" else "for (;;) {")
                indent += 1
            case "break-look":
                self.add(indent, f"if ({self.broke[p]}) BELLA_LOOK();")
            case "if-ended":
                self.add(indent, f"if ({self.ended[p]}) {{")
                indent += 1
            case "reason":
                flag = self.flags[p] = self.aux("fin")
                if a.flags:
                    self.integer_names["fin", a.flags[0]] = flag
                    self.add(indent, f"{flag} = 0;")
                else:
                    self.add(indent, f"int {flag} = 0;                            // how the try was left")
            case "handlers" | "local-handlers":
                self.raised[p], self.caught[p] = self.aux("raised"), self.aux("e")
                if n:
                    self.add(indent, f"bool {self.raised[p]} = false;")
                if k == "local-handlers":
                    status = self.status[p] = self.aux("status")
                    self.add(indent, "{")
                    indent += 1
                    self.add(indent, f"rt::LocalRaise {status};")
                self.add(indent, "try {")
                indent += 1
            case "local-subscript" | "local-getattr":
                dest, obj, key = (self.argument(x, "") for x in a.args)
                status = self.status[p]
                site = ", BELLA_SITE()" if k == "local-getattr" else ""
                self.add(indent, f"{dest} = {status}.{k[6:]}({obj}, {key}{site});")
                self.add(indent, f"if ({status}.error) goto {status}_handle;")
            case "local-raise" | "local-cause":
                exc, cause = (self.argument(x, "") for x in a.args)
                status = self.status[p]
                self.add(indent, f"{status}.raise_type({exc}, {cause}, {'true' if k == 'local-cause' else 'false'});")
                self.add(indent, f"goto {status}_handle;")
            case "local-catch":
                status = self.status[p]
                self.add(indent - 1, "} catch (rt::PyError& thrown) {")
                self.add(indent, f"{status}.caught(thrown);")
                self.add(indent - 1, "}")
                self.add(indent - 1, f"{status}_handle:")
                self.add(indent - 1, f"if ({status}) {{")
                self.add(indent, f"rt::PyError& {self.caught[p]} = {status}.value();")
            case "propagate":
                self.add(indent, f"{self.status[p]}.propagate();")
            case "catch" | "catch-final":
                if k == "catch-final":
                    self.caught[p] = self.aux("e")
                self.add(indent - 1, f"}} catch (rt::PyError& {self.caught[p]}) {{")
            case "success":
                self.add(indent, f"if (!{self.raised[p]}) {{")
                indent += 1
            case "dispatch":
                self.add(indent, f"if ({self.flags[p]} == {n}) {{")
                indent += 1
            case "finally" | "flat-finally":
                self.add(indent, f"{self.flags[p]}_end:" + (";" if k == "flat-finally" else ""))
            case "match" | "flat-match":
                obj = f"gen1->errors[{n}]->exc" if k == "flat-match" else f"{self.caught[p]}.exc"
                test = f"rt::exception_matches({obj}.get(), t{items[0]}.get())" if items else "true"
                if k == "flat-match":
                    self.add(indent, f"if ({test}) {{")
                    indent += 1
                else:
                    self.matched[p] = self.aux("h")
                    self.add(indent, f"bool {self.matched[p]} = {test};")
            case "if-matched":
                self.add(indent, f"if ({self.matched[p]}) {{")
                indent += 1
            case "after":
                self.after[p] = self.aux("after")
            case "original-row":
                self.caught[p] = f"(*gen1->errors[{n}])"
            case "join":
                self.add(indent, f"{self.after[p]}:;")
            case "skip-failure":
                self.add(indent, f"goto {self.after[p]};")
            case "arrive-resume":
                self.add(indent, "frame.arrived(e1);")
            case "line":
                self.add(indent, "frame.line = gen1->line;")
            case "resume":
                self.add(indent, "frame.resume(gen1->resumed, gen1->pc);")
                self.add(indent, "for (;;) {")
                self.add(indent + 1, "try {")
                indent += 2
            case "pending":
                self.add(indent, "rt::gen_raise_pending(gen1);")
            case "switch":
                self.add(indent, "switch (gen1->pc) {")
            case "case":
                self.add(indent, f"case {n}:;")
                indent += 1
            case "poll":
                self.add(indent, "BELLA_LOOK();")
            case "save-pc":
                self.prefix = f"gen1->pc = {n}; "
            case "save-frame-line":
                self.add(indent, self.prefix + "gen1->line = frame.line;")
            case "yield-async":
                self.add(indent, f"return rt::gen_async_yield(gen1, {self.argument(a.args[0], '')});")
            case "yield" | "return" | "save":
                self.add(indent, ("ret = " if k == "save" else "return ") + self.argument(a.args[0], "") + ";")
            case "install-anext":
                self.add(indent, f"rt::gen_anext(gen1, {self.argument(a.args[0], '')}, frame.line);")
            case "install-enter" | "install-exit":
                method = "__aenter__" if k == "install-enter" else "__aexit__"
                self.add(indent, f'rt::gen_await(gen1, {self.argument(a.args[0], "")}, "{method}");')
            case "install-await":
                self.add(indent, f"rt::gen_await(gen1, {self.argument(a.args[0], '')});")
            case "install":
                self.add(indent, f"rt::gen_delegate_to(gen1, {self.argument(a.args[0], '')});")
            case "delegate-step":
                self.add(indent, "{")
                indent += 1
                self.add(indent, "Ref step = rt::gen_delegate_step(gen1);")
            case "return-unless-end":
                self.add(indent, "if (!rt::is_end(step)) return step;")
            case "sent":
                self.add(indent, f"t{items[0]} = std::move(gen1->sent);" if items else "gen1->sent = Ref{};")
            case "resume-catch":
                indent -= 1
                self.add(indent, "}")
                self.add(indent, "__builtin_unreachable();")
                self.add(indent - 1, "} catch (rt::PyError& e1) {")
            case "row-switch":
                self.add(indent, "switch (cur1) {")
            case "row":
                self.add(indent, f"case {n}:")
                indent += 1
            case "default-escape":
                self.add(indent, "default:")
                self.add(indent + 1, "break;")
                self.add(indent, "}")
            case "escape-row":
                pass  # fallthrough from the default, also the only path with no switch
            case "cancel-any":
                returning = " || ".join(f"{self.integer_names['fin', site]} == {n}" for site in a.flags)
                self.add(indent, f"if ({returning}) ret = Ref{{}};")
            case "caught":
                self.add(indent, f"rt::gen_caught(gen1, {n}, e1);")
            case "pc":
                self.add(indent, f"gen1->pc = {n};")
            case "again":
                self.add(indent, "continue;")
                indent -= 1
            case "empty":
                for dropped in items:
                    self.add(indent, f"{self.place(dropped)} = Ref{{}};")
            case "finish":
                self.add(indent, "gen1->pc = rt::GEN_RETURNED;")
            case "uncaught":
                self.add(indent, "rt::gen_uncaught(gen1, e1);")
            case "enter" | "restore":
                self.add(indent, f"cur1 = {n};")
            case "resume-case":
                self.add(indent, f"case {n}:;")
            case "push":
                self.add(indent, f"rt::gen_handling_push(gen1, {n});")
            case "pop-row":
                self.add(indent, f"rt::gen_handling_pop(gen1, {n});")
            case "retry":
                self.add(indent, f"rt::gen_rethrow(gen1, {n});")
            case "original":
                self.add(indent, f"throw rt::PyError(gen1->errors[{n}]->exc, gen1->errors[{n}]->recorded);")
            case "keep-error":
                self.prefix = f"{{ rt::Ref keep = gen1->errors[{n}]->exc; "
            case "keep-recording":
                self.prefix += f"std::uint64_t recorded = gen1->errors[{n}]->recorded; "
            case "pop-kept":
                self.prefix += f"rt::gen_handling_pop(gen1, {n}); "
            case "throw-kept":
                self.add(indent, self.prefix + "throw rt::PyError(std::move(keep), recorded); }")
            case "arrive":
                self.add(indent, f"frame.arrived({self.caught[p]});                     // recorded where it arrived (RL-221)")
            case "clear":
                self.out.extend(self.clear_slots(items, indent))
            case "handling":
                self.add(indent, f"rt::Handling {self.aux('h')}({self.caught[p]}.exc);")
            case "raised":
                self.add(indent, f"{self.raised[p]} = true;")
            case "throw":
                self.add(indent, "throw;")
            case "rethrow":
                self.add(indent, f"rt::rethrow({self.caught[p]});")
            case "cancel":
                self.add(indent, f"if ({self.flags[p]} == {n}) ret = Ref{{}};")
            case "goto":
                flag = self.flags[p]
                self.add(indent, f"{flag} = {n}; goto {flag}_end;")
            case "exhausted" | "look":
                name = self.ended[p] if k == "exhausted" else self.broke[p]
                self.add(indent, f"{name} = true;")
            case "break" | "continue":
                self.add(indent, k + ";")
            case "mark":
                self.add(indent, "frame.returning();")
            case "take":
                self.add(indent, "return ret;")
            case "move-ret":
                self.add(indent, "return std::move(ret);")
            case "none":
                self.add(indent, "return rt::none_ref();")
            case "reraise":
                self.add(indent, "rt::reraise();")
            case "cause" | "raise":
                exc, cause = (self.argument(x, "") for x in a.args)
                self.add(indent, f"rt::raise_type({exc}, {cause}, {'true' if k == 'cause' else 'false'});")
            case _:
                raise AssertionError(a)
        return indent

    def stmt(self, step: B.Apply, indent: int) -> int:
        row = step.row
        if row.helper is H.UNPACK:
            source, star, targets = row.args
            assert isinstance(source, Arg) and isinstance(star, Arg) and not isinstance(targets, Arg)
            arr = self.unpack = self.aux("u")
            obj = self.argument(source, "")
            if targets:
                self.add(indent, f"{{ Ref {arr}[{len(targets)}]; rt::unpack({obj}, {arr}, {star.key});")
            else:                                    # no targets: an array of none is no span's source (RL-1425)
                self.add(indent, f"{{ rt::unpack({obj}, std::span<Ref>{{}}, {star.key});")
            return indent + 1
        caught = ""
        if step.error:
            caught = f"Ref::share(gen1->errors[{step.error}]->exc.get())"
        elif step.value == "unbind":
            caught = "Ref::share(rt::None())"
        elif step.original is not None:
            caught = self.caught[step.original]
            if step.value == "bind":
                caught = f"Ref::share({caught}.exc.get())"
        self.add(indent, self.boxed(row, caught, self.words(step.words.producer) if step.words else ()))
        return indent

    def fresh(self) -> int:
        self.counter += 1
        return self.counter

    def aux(self, base: str) -> str:
        """A name of the emitter's own, which no escaped Python name can be."""
        name = f"{base}{self.fresh()}"
        return name

    def argument(self, arg: Arg, caught: str) -> str:
        key = arg.key
        match arg.mode:
            case "slot":
                return f"t{key}"
            case "bool":
                return f"truth{key}"
            case "read" | "unpack":
                return f"t{key}.get()"
            case "hand":
                return f"t{key}.release()"
            case "move":
                return f"std::move(t{key})"
            case "share" | "constant":
                assert isinstance(key, int)
                value = const(self.unit.constants[key])
                return f"Ref::share({value})" if arg.mode == "share" else value
            case "entry":
                assert isinstance(key, int)
                return self.by_code[key].wrapper
            case "function":
                assert isinstance(key, int)
                fn = self.by_code[key]
                return f"{fn.symbol}, {fn.wrapper}"
            case "handler":
                return caught
            case "caught":
                return caught
            case "output":
                return "pyEnd"
            case "module":
                return "M"
            case "namespace":
                return "ns"
            case "unset":
                return "Obj{}"
            case "true" | "false":
                return arg.mode
        assert isinstance(key, str)
        match arg.mode:
            case "text":
                return c_string(key)
            case "local":
                return self.vars[key]
            case "view" | "get":
                return f"{self.vars[key]}.get()"
            case "contents":
                return f"rt::cell_contents({self.vars[key]})"
            case "cell":
                return f"GLOBALS, {self.globals[key]}, {self.names[key]}"
            case "intern":
                return self.names[key]
        raise AssertionError(arg)

    def boxed(self, row: O.Row, caught: str = "", words: tuple[str, ...] = ()) -> str:
        """Print the chosen ABI."""
        h = row.helper
        if h in (H.LINE, H.ENCLOSING):
            return f"frame.line = {row.line};" + (" rt::detail::enclosing_line(frame, frame.line);" if h is H.ENCLOSING else "")

        def render(part: Arg | tuple[Arg, ...]) -> str:
            if isinstance(part, Arg):
                return self.argument(part, caught)
            return "{" + ", ".join(self.argument(x, caught) for x in part) + "}"

        args = list(map(render, row.args))
        if h is H.STORE:
            return f"{args[0]} = {args[1]};"
        if h is H.RESET:
            return f"{args[0]} = Ref{{}};"
        if row.site is not None:
            if h is H.INTRINSIC:
                args.insert(0, "BELLA_INTRINSIC()")
            elif h is H.MAP_AT:
                args.insert(0, "BELLA_DICT_SHAPE()")
            else:
                args.append("BELLA_SITE()")
        if h in (H.MOVING, H.KW_MOVING, H.METHOD_CALL, H.KW_METHOD) or (h is H.EX and row.mask):
            assert row.mask is not None
            args.append(f"{row.mask:#x}")
            if row.callable:
                args.append("true")
        text = ", ".join(args)
        fn = h.value.name
        match h:
            case H.INLINED:
                expr = f"{args[0]}({', '.join([*args[1:], *words])})"
            case H.NEXT:
                expr = f"rt::{fn}({text})"
                if words:
                    counted, at, step, left = words
                    expr = f"({counted} ? rt::range_step({at}, {step}, {left}) : {expr})"
            case H.SHARE:
                expr = f"Ref::share({text})"
            case H.ARITH | H.IARITH:
                inplace = ", true" if h is H.IARITH else ""
                expr = f"rt::arith<rt::BinOp::{row.operator}{inplace}>({text})"
            case H.BINARY | H.INPLACE:
                expr = f"rt::{fn}(rt::BinOp::{row.operator}, {text})"
            case H.ORDER:
                expr = f"rt::order<rt::CmpOp::{row.operator}>({text})"
            case H.COMPARE:
                expr = f"rt::compare(rt::CmpOp::{row.operator}, {text})"
            case H.IS | H.IS_NOT | H.BOX | H.BOX_NOT | H.BOX_NOT_OBJ | H.BOOL | H.NOT | H.NOT_OBJ:
                if h in (H.IS, H.IS_NOT):
                    text = f"rt::is_here({text})"
                if h in (H.NOT_OBJ, H.BOX_NOT_OBJ):
                    text = f"rt::is_true_obj({text})"
                if h in (H.IS_NOT, H.BOX_NOT, H.BOX_NOT_OBJ, H.NOT, H.NOT_OBJ):
                    text = "!" + text
                expr = text if h.value.result == "bool" else f"Ref::steal(rt::boolean({text}))"
            case _:
                expr = f"rt::{fn}({text})"
        return (self.argument(row.dest, caught) + " = " if row.dest else "") + expr + ";"
