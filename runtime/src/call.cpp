// runtime/src/call.cpp -- the call protocol and argument binding, function objects, names and
// modules, the C++ builtins, sys and its streams, the intrinsics, and the program's start and end
// (bella/runtime.hpp).
#include "bella/runtime.hpp"

#include <cerrno>
#include <charconv>
#include <cmath>
#include <csignal>
#include <cstring>
#include <algorithm>
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <string_view>
#include <fcntl.h>
#include <dlfcn.h>
#include <pthread.h>
#include <sys/stat.h>
#include <unistd.h>
#include <unordered_map>
#include <cstdint>
#include <unordered_set>

namespace bella {

bool active_native_omission(const ClassObject* c, std::string_view name);   // types.cpp: the set also used by dir
void clear_asyncio_thread();                     // asyncio.cpp
void clear_asyncio_tasks();
void finalize_asyncio_caches();
Ref import_display_traceback();                  // imports.cpp: unset for an absent, unlinked traceback
[[noreturn]] void raise_exception_object(Obj cls, Obj value);  // generator.cpp: _PyErr_SetObject

namespace {
int& recursion_depth() { return detail::recursion_depth_v; }   // runtime.hpp's, which FrameGuard counts inline

std::unordered_map<ClassObject*, NativeFn>& constructors() {
    static std::unordered_map<ClassObject*, NativeFn> table;
    return table;
}

}  // namespace

void register_constructor(ClassObject* c, NativeFn ctor) { constructors()[c] = ctor; }

bool is_attribute_error(const PyError& e) { return isinstance(e.exc.get(), exception_class("AttributeError")); }

Ref object_id(Obj v) {                           // id(v); PyLong_FromVoidPtr's for json's markers
    const std::uint64_t id = id_bits(v);
    if (id <= static_cast<std::uint64_t>(kSmallMax)) return Ref::steal(Obj::small(static_cast<std::int64_t>(id)));
    return binary(BinOp::Add, binary(BinOp::LShift, Obj::small(static_cast<std::int64_t>(id >> 32)), Obj::small(32)).get(),
                  Obj::small(static_cast<std::int64_t>(id & 0xffffffffu)));
}
Ref positional_only(Args a, const char* name, std::size_t lo, std::size_t hi) {
    if (a.nkw != 0) raise_new("TypeError", std::string(name) + "() takes no keyword arguments");
    if (a.npos < lo || a.npos > hi) {
        std::string expected = lo == hi ? std::to_string(lo) : "from " + std::to_string(lo) + " to " + std::to_string(hi);
        raise_new("TypeError", std::string(name) + "() takes " + expected + " positional argument" + (hi == 1 ? "" : "s") +
                                   " but " + std::to_string(a.npos) + " were given");
    }
    return Ref{};
}

namespace {
// CPython's argument checks by calling convention; each message is CPython's for that kind.
void no_keywords(Args a, const std::string& qualname) {
    if (a.nkw != 0) raise_new("TypeError", qualname + "() takes no keyword arguments");
}
void check_positional(Args a, const std::string& name, std::size_t lo, std::size_t hi) {   // _PyArg_CheckPositional
    auto plural = [](std::size_t n) { return n == 1 ? " argument" : " arguments"; };
    if (a.npos < lo)
        raise_new("TypeError", name + " expected " + (lo == hi ? "" : "at least ") + std::to_string(lo) + plural(lo) +
                                   ", got " + std::to_string(a.npos));
    if (a.npos > hi)
        raise_new("TypeError", name + " expected " + (lo == hi ? "" : "at most ") + std::to_string(hi) + plural(hi) +
                                   ", got " + std::to_string(a.npos));
}
}  // namespace
void noargs(Args a, const std::string& qualname) {
    no_keywords(a, qualname);
    if (a.npos != 0) raise_new("TypeError", qualname + "() takes no arguments (" + std::to_string(a.npos) + " given)");
}
void onearg(Args a, const std::string& qualname) {
    no_keywords(a, qualname);
    if (a.npos != 1) raise_new("TypeError", qualname + "() takes exactly one argument (" + std::to_string(a.npos) + " given)");
}
void clinic(Args a, const std::string& name, const std::string& qualname, std::size_t lo, std::size_t hi) {
    no_keywords(a, qualname);
    check_positional(a, name, lo, hi);
}

// A builtin's literal name is only needed to report a bad call. Defer the
// std::string construction to the original checks, including keyword precedence.
static inline void noargs(Args a, const char* name) {
    if (a.nkw != 0 || a.npos != 0) noargs(a, std::string(name));
}
static inline void onearg(Args a, const char* name) {
    if (a.nkw != 0 || a.npos != 1) onearg(a, std::string(name));
}
static inline void clinic(Args a, const char* name, const char* qualname, std::size_t lo, std::size_t hi) {
    if (a.nkw != 0 || a.npos < lo || a.npos > hi) clinic(a, std::string(name), std::string(qualname), lo, hi);
}

// A special method's arguments, worded as CPython words them for the receiver's type: a slot
// wrapper ("expected 0 arguments, got 1"), or a method (METH_O, METH_NOARGS) named by its type.
void dunder_args(Obj self, Args a, const char* name, std::size_t n) {
    ClassObject* t = type_of(self);
    if (cpython_attribute_kind(t, name) == "wrapper_descriptor") {
        if (a.nkw != 0) raise_new("TypeError", std::string("wrapper ") + name + "() takes no keyword arguments");
        if (a.npos == n) return;
        if (std::string_view(name) == "__setitem__") check_positional(a, name, n, n);
        raise_new("TypeError", "expected " + std::to_string(n) + (n == 1 ? " argument" : " arguments") + ", got " +
                                   std::to_string(a.npos));
    }
    std::string qualname = t->name + "." + name;
    if (n == 0) noargs(a, qualname);
    else if (n == 1) onearg(a, qualname);
    else clinic(a, name, qualname, n, n);
}

namespace {

std::string quoted_list(const std::vector<std::string>& names) {
    std::string out;
    for (std::size_t i = 0; i < names.size(); ++i) {
        if (i > 0) out += names.size() == 2 ? " and " : (i + 1 == names.size() ? ", and " : ", ");
        out += "'" + names[i] + "'";
    }
    return out;
}
}  // namespace

// ---- calls ----
// a bound method: its self, then the arguments, to its function. On the stack for a call of up to seven arguments, which is
// nearly every call (CPython's vectorcall puts self in the slot before the arguments)
Ref invoke_method(Method* m, Args a) {
    constexpr std::size_t ON_STACK = 8;
    std::size_t n = a.npos + a.nkw + 1;
    Obj small[ON_STACK];
    std::vector<Obj> large;
    Obj* data = small;
    if (n > ON_STACK) {
        large.resize(n);
        data = large.data();
    }
    data[0] = m->self;
    for (std::size_t i = 0; i + 1 < n; ++i) data[i + 1] = a.data[i];
    Ref hold = Ref::share(m->func);              // the method may die while its function runs
    bool handed = a.handed != nullptr && (a.handed->mask != 0 || a.handed->callable);
    if (!handed) return invoke(hold.get(), Args{data, a.npos + 1, a.kwnames, a.nkw});
    // The arguments handed over are the function's to take. A bound method handed over that nothing else holds is CPython's
    // method form (LOAD_ATTR's, or CALL's unpacking of a bound method): its self goes to the function as an argument handed
    // over too, and the method object, which CPython never made, goes now (review A49, RL-1111). Whatever the function does not
    // take goes when it returns or raises, the last first and self after the others, as CALL drops a C function's arguments;
    // the function itself after them (hold). A starred call's tuple and dict stay the caller's, and its tuple reaches no
    // keeper: the function is given a new array (method_vectorcall, _PyObject_Call_Prepend). A 64th argument has no place in
    // the shifted mask: it stays the caller's (review A49, RL-1112)
    constexpr std::uint64_t LAST = std::uint64_t{1} << 63;
    struct Back {
        Handover inner;
        Obj* data;
        std::size_t n;
        ~Back() {
            for (std::size_t i = n; i-- > 0;)
                if (i < 64 && ((inner.mask >> i) & 1u)) decref(data[i]);
        }
    } back{{(a.handed->mask & ~LAST) << 1}, data, std::min<std::size_t>(n, 64)};
    a.handed->mask &= LAST;                      // the rest are this call's now
    if (a.handed->callable && m->refs == 1) {
        data[0] = std::exchange(m->self, Obj{});   // the method's count of self, handed on
        back.inner.mask |= 1u;
        a.handed->callable = false;
        decref(Obj::of(m));
    }
    return invoke(hold.get(), Args{data, a.npos + 1, a.kwnames, a.nkw, &back.inner});
}

Ref invoke_other(Obj f, Args a) {
    if (!f.is_object()) raise_new("TypeError", "'" + name_cut(type_of(f)->name, 200) + "' object is not callable");
    if (f.object()->kind == Kind::Method) return invoke_method(static_cast<Method*>(f.object()), a);
    // what a callable written in C is given stays the caller's (a class, a built-in, an instance's __call__, which CPython
    // calls with a tuple of the arguments): nothing is taken past here, and only a starred call's tuple goes on
    Handover star_only;
    if (a.handed != nullptr && a.handed->star != nullptr) {
        star_only.star = a.handed->star;
        a.handed = &star_only;
    } else {
        a.handed = nullptr;
    }
    Object* o = f.object();
    switch (o->kind) {
        case Kind::PyFunction: {                 // invoke's own case, for a caller that came here
            auto* fn = static_cast<PyFunction*>(o);
            return fn->entry(fn, a);
        }
        case Kind::Builtin: {
            auto* b = static_cast<Builtin*>(o);
            if (b->self.is_unset() && b->binding != Binding::Function) {
                // an unbound method descriptor called directly (str.join(sep, items)): self first,
                // an instance of the method's type (review 2026-11-03, A9-2)
                if (a.npos == 0)
                {
                    if (b->owner != nullptr && (b->binding == Binding::ClassMethod || cpython_attribute_kind(b->owner, b->name) == "wrapper_descriptor"))   // wrapperdescr_call, classmethoddescr_call
                        raise_new("TypeError", "descriptor '" + b->name + "' of '" + b->owner->name + "' object needs an argument");
                    raise_new("TypeError", "unbound method " + (b->owner ? b->owner->name.substr(b->owner->name_prefix) + "." : "") + b->name + "() needs an argument");
                }
                if (b->binding == Binding::ClassMethod && b->owner != nullptr) {   // classmethoddescr_call: bound to the first argument, a type
                    check_classmethod_type(b, a.pos(0));
                    return call_builtin(b, a.pos(0), Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
                }
                if (b->owner != nullptr && !isinstance(a.pos(0), b->owner)) {
                    if (cpython_attribute_kind(b->owner, b->name) == "wrapper_descriptor")   // wrapperdescr_call
                        raise_new("TypeError", "descriptor '" + b->name + "' requires a '" + b->owner->name + "' object but received a '" +
                                                   name_cut(type_of(a.pos(0))->name, 100) + "'");
                    raise_new("TypeError", "descriptor '" + b->name + "' for '" + b->owner->name + "' objects doesn't apply to a '" +
                                               name_cut(type_of(a.pos(0))->name, 100) + "' object");
                }
                return call_builtin(b, a.pos(0), Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
            }
            return call_builtin(b, b->self, a);
        }
        case Kind::Method:
            return invoke_method(static_cast<Method*>(o), a);
        case Kind::Class: {
            auto* c = static_cast<ClassObject*>(o);
            // a metaclass's own __call__ (slot_tp_call): it makes the instances
            if (ClassObject* meta = type_of(Obj::of(c)); meta->heap_type) {
                Obj call = type_lookup(meta, BELLA_NAME("__call__"));
                if (call != type_lookup(types().type, BELLA_NAME("__call__"))) {
                    Ref bound = bind_found(call, Obj::of(c), Obj::of(meta));
                    return invoke(bound.get(), a);
                }
            }
            if (c == types().str && a.npos == 1 && a.nkw == 0)   // c_str's way for one argument, PyObject_Str (CALL_STR_1)
                return no_memory_as_error([&] { return str_of(a.pos(0)); });
            auto it = constructors().find(c);       // a C++ type's own constructor
            if (it != constructors().end()) return no_memory_as_error([&] { return it->second(Obj::of(c), a); });   // RL-1136
            return type_call(c, a);
        }
        case Kind::Function: {
            if (a.nkw != 0) throw NotImplemented("keywords to a native test function");
            std::vector<Obj> data(a.data, a.data + a.npos);
            return Ref::steal(static_cast<Function*>(o)->fn(data));
        }
        default:
            break;
    }
    // __call__ as found on the type and bound through its descriptor, never an instance attribute
    // of that name (review 2026-11-03, A9-10)
    if (Obj call = type_lookup(type_of(f), BELLA_NAME("__call__")); !call.is_unset()) {
        if (is_kind(call, Kind::PyFunction) && !presents_as_builtin(call)) {   // a prelude's built-in function has no __get__ (RL-877)
            Ref hold = Ref::share(call);
            std::vector<Obj> data{f};
            data.insert(data.end(), a.data, a.data + a.npos + a.nkw);
            return invoke(call, Args{data.data(), a.npos + 1, a.kwnames, a.nkw, a.handed});   // tp_call: a starred call's tuple goes on
        }
        Ref bound = bind_found(call, f, Obj::of(type_of(f)));
        return invoke(bound.get(), a);
    }
    raise_new("TypeError", "'" + name_cut(type_of(f)->name, 200) + "' object is not callable");
}

Ref invoke_kw(Obj f, std::initializer_list<Obj> pos, std::initializer_list<const Str*> names,
              std::initializer_list<Obj> values) {
    std::vector<Obj> data(pos);
    data.insert(data.end(), values.begin(), values.end());
    std::vector<const Str*> kw(names);
    return invoke(f, Args{data.data(), pos.size(), kw.data(), kw.size()});
}

// _DO_CALL_FUNCTION_EX: the tuple's items are the positional arguments, the dict's entries the keywords; an exact tuple is
// handed on as itself for a keeper (Question 29). What the caller handed over (handed) a Python function's binding lets go
// of once it has its arguments; else it goes when the call returns, the dict first (PyStackRef_XCLOSE(kwargs), then callargs)
const Tuple* star_tuple_of(const Args& a, const Obj* items, std::size_t n) {
    const Tuple* t = a.handed != nullptr ? a.handed->star : nullptr;
    if (t == nullptr || t->items.size() != n) return nullptr;
    for (std::size_t i = 0; i < n; ++i)
        if (t->items[i] != items[i]) return nullptr;
    return t;
}
// _star_tuple(args, start) for a prelude standing for C that keeps its arguments' tuple (BaseException's args aside, which the
// runtime keeps: lru_cache's key, itemgetter's items, partial passing them on): the tuple a starred call handed the function
// as itself, when args[start:] are its items one for one (Question 29); else args[start:], a new tuple unless start is 0. It is
// asked first thing in the function, before another prelude's function is bound (detail::star_of_prelude_call)
Ref i_star_tuple(Obj, Args a) {
    positional_only(a, "_star_tuple", 2, 2);
    if (!is_kind(a.pos(0), Kind::Tuple)) raise_new("TypeError", "_star_tuple() needs a tuple");
    const auto& items = static_cast<Tuple*>(a.pos(0).object())->items;
    auto start = static_cast<std::size_t>(std::clamp<std::int64_t>(index_value(a.pos(1)), 0, static_cast<std::int64_t>(items.size())));
    const Tuple* star = detail::star_of_prelude_call();
    if (star != nullptr && star->items.size() == items.size() - start &&
        std::equal(star->items.begin(), star->items.end(), items.begin() + static_cast<std::ptrdiff_t>(start)))
        return Ref::share(Obj::of(star));
    if (start == 0) return Ref::share(a.pos(0));
    return tuple_copy(std::span<const Obj>(items).subspan(start));
}
Ref call_ex(Obj f, Obj args, Obj kwargs, unsigned handed) {
    struct Hold {
        Handover h;
        ~Hold() {
            decref(std::exchange(h.after[1], Obj{}));
            decref(std::exchange(h.after[0], Obj{}));
        }
    } hold;
    if (handed & 1u) hold.h.after[0] = args;
    if (handed & 2u) hold.h.after[1] = kwargs;
    std::vector<Obj> data;
    if (is_kind(args, Kind::Tuple)) data = static_cast<Tuple*>(args.object())->items;
    else throw NotImplemented("CALL_FUNCTION_EX with positional arguments that are not a tuple");
    if (is_exact_tuple(args)) hold.h.star = static_cast<const Tuple*>(args.object());
    std::vector<const Str*> names;
    if (!kwargs.is_unset()) {
        if (!is_kind(kwargs, Kind::Dict)) throw NotImplemented("CALL_FUNCTION_EX with keywords that are not a dict");
        for (auto& e : static_cast<Dict*>(kwargs.object())->entries) {
            if (e.key.is_unset()) continue;
            const Str* k = as_str(e.key);
            if (k == nullptr) raise_new("TypeError", "keywords must be strings");
            if (!is_exact_str(e.key)) throw NotImplemented("a subclass of str as a keyword's name (CPython has it; the runtime does not yet)");
            names.push_back(k);
            data.push_back(e.value);
        }
    }
    std::size_t npos = data.size() - names.size();
    return invoke(f, Args{data.data(), npos, names.data(), names.size(), &hold.h});
}

// The protocol object.hpp calls through (descriptors, __getattr__, finalisers): a new reference.
namespace {
Obj hook_call(Obj fn, std::span<const Obj> args) { return invoke(fn, Args{args.data(), args.size(), nullptr, 0}).release(); }
const bool call_hook_installed = (call_hook() = hook_call, true);
Obj hook_call_method(Obj fn, Obj self, std::span<const Obj> rest) { return call_as_method(fn, self, rest).release(); }
const bool call_method_hook_installed = (call_method_hook() = hook_call_method, true);
}  // namespace

// ---- functions and argument binding (CPython's initialize_locals) ----
// Objects/codeobject.c, should_intern_string: the ASCII name characters only.
// A doc with other text is a constant of this code, not a process-wide name.
static Ref code_doc(const Code& code) {
    if (code.doc == nullptr) return none_ref();
    if (code.initial_doc.get().is_unset()) {
        std::string_view text = code.doc_length ? std::string_view(code.doc, code.doc_length) : std::string_view(code.doc);
        bool identifier = std::all_of(text.begin(), text.end(), [](char c) {
            return ('a' <= c && c <= 'z') || ('A' <= c && c <= 'Z') || ('0' <= c && c <= '9') || c == '_';
        });
        code.initial_doc = identifier ? Ref::share(Obj::of(intern(text))) : str_new(text);
    }
    return code.initial_doc;
}

Ref make_function(const Code& code, Ref (*entry)(PyFunction*, Args), Module* m, Obj defaults, Obj kwdefaults,
                  std::initializer_list<Obj> closure, Obj annotate) {
    auto* f = new PyFunction(&code, entry, m);
    Ref r = own(f);
    if (!defaults.is_unset()) f->defaults = Ref::share(defaults);
    if (!kwdefaults.is_unset()) f->kwdefaults = Ref::share(kwdefaults);
    f->closure.reserve(closure.size());
    for (Obj c : closure) f->closure.push_back(Ref::share(c));
    if (!annotate.is_unset()) f->annotate = Ref::share(annotate);
    f->name = Ref::share(Obj::of(code.name_object()));
    f->qualname = Ref::share(Obj::of(code.qualname_object()));
    f->doc = code_doc(code);
    return r;
}

// initialize_locals (Python/ceval.c), the binding of a Python function's parameters, in its order. What the caller handed over
// (Args::owned; Question 30) is taken, by code that is Python in CPython too (a frame of its own, shown, or a comprehension
// CPython inlines): the parameter holds the caller's count, so the argument dies when the function lets go of it. A prelude's
// function is C in CPython, which takes nothing: what it is given stays the caller's. Where the C drops an argument it does
// not keep (a surplus positional, a keyword's value put in **kwds, the keywords left when one fails), this does there; and
// when the binding fails, the parameters already bound go last to first, as the frame that was being made is cleared.
void bind(PyFunction* fn, Args args, std::initializer_list<Ref*> params) {
    const Code& c = *fn->code;
    Ref* const* slot = params.begin();            // the generated call's own array: no copy (RL-1086)
    // The factory for <genexpr> binds both the iterable and its iterator (i_genexpr),
    // although only the iterable counts towards co_argcount (RL-1424).
    auto nkwonly = static_cast<std::size_t>(c.kwonlyargcount);
    std::size_t n = params.size() - nkwonly - c.varargs - c.varkw;
    std::size_t total = n + nkwonly;
    // the function's own __qualname__ (func_qualname), which functools.wraps, _wrap and an assignment change (RL-1060)
    const Str* own = fn->qualname.get().is_unset() ? nullptr : as_str(fn->qualname.get());
    // the name an argument error gives, built only by an error (RL-1086: built at every call, it was 42% of one)
    auto who = [&] { return (own != nullptr ? own->text : std::string(c.qualname)) + "()"; };
    std::uint64_t mine = 0;                      // what this binding was handed and has not yet placed or let go of
    bool takes = c.shown || c.inlined;           // Python in CPython: _PyEvalFramePushAndInit takes what it is handed
    if (args.handed != nullptr && takes) {
        mine = args.handed->mask;
        args.handed->mask = 0;
    }
    // a prelude's function is C in CPython, which a starred call hands its tuple as itself: kept for its _star_tuple (the
    // binding of the call it asks about is the last a prelude's function had)
    if (!takes) detail::star_of_prelude_call() = args.handed != nullptr ? args.handed->star : nullptr;
    // _PyEvalFramePushAndInit_Ex: a starred call's tuple and dict, handed over, go once the frame has its arguments, the tuple
    // first, whether the binding succeeded or not
    struct After {
        Handover* h;
        ~After() {
            if (h == nullptr) return;
            decref(std::exchange(h->after[0], Obj{}));
            decref(std::exchange(h->after[1], Obj{}));
        }
    } after{takes ? args.handed : nullptr};
    auto take = [&](std::size_t i) -> Ref {       // argument i: the caller's count when it was handed over, else a new one
        if (i < 64 && ((mine >> i) & 1u)) {
            mine &= ~(std::uint64_t{1} << i);
            return Ref::steal(args.data[i]);
        }
        return Ref::share(args.data[i]);
    };
    auto drop_from = [&](std::size_t i) {         // kw_fail: the keywords' values from i on, first to last
        for (; i < args.npos + args.nkw; ++i)
            if (i < 64 && ((mine >> i) & 1u)) Ref dropped = take(i);
    };
    std::size_t varargs_slot = total;
    std::size_t varkw_slot = varargs_slot + (c.varargs ? 1 : 0);
    try {
        Dict* kwdict = nullptr;
        if (c.varkw) {
            // a prelude's function is C in CPython, which is given no dict when no keyword is: its **kwds is one shared empty
            // dict then, which no prelude adds to or keeps (D10, 2026-12-06; test_prelude_keywords_read_only), and a new one
            // only when the call gives keywords. A Python function's, and a quiet module's (CPython's Python), is its own.
            static Dict* const no_keywords = static_cast<Dict*>(dict_new().release().object());
            if (args.nkw == 0 && !takes && !c.quiet) *slot[varkw_slot] = Ref::share(Obj::of(no_keywords));
            else *slot[varkw_slot] = dict_new();
            kwdict = static_cast<Dict*>(slot[varkw_slot]->get().object());
        }
        std::size_t placed = std::min(args.npos, n);
        for (std::size_t i = 0; i < placed; ++i) *slot[i] = take(i);
        if (c.varargs) {                          // the other positional arguments, into *args
            std::vector<Obj> extra;
            extra.reserve(args.npos - placed);
            for (std::size_t i = placed; i < args.npos; ++i) extra.push_back(take(i).release());
            *slot[varargs_slot] = tuple_steal(std::move(extra));
        } else {
            for (std::size_t i = placed; i < args.npos; ++i) Ref dropped = take(i);   // too many: dropped now, reported later
        }
        for (std::size_t k = 0; k < args.nkw; ++k) {
            const Str* name = args.kwnames[k];
            std::size_t at = args.npos + k;
            std::size_t found = SIZE_MAX;
            if (c.interned_params.size() != total) {
                c.interned_params.clear();
                for (std::size_t j = 0; j < total; ++j) c.interned_params.push_back(intern(c.varnames[j]));
            }
            for (std::size_t j = static_cast<std::size_t>(c.posonlyargcount); j < total; ++j)   // the pointers first
                if (name == c.interned_params[j]) { found = j; break; }
            if (found == SIZE_MAX)                // then the text (PyObject_RichCompareBool)
                for (std::size_t j = static_cast<std::size_t>(c.posonlyargcount); j < total; ++j)
                    if (name->text == c.varnames[j]) { found = j; break; }
            if (found == SIZE_MAX) {
                if (kwdict == nullptr) {
                    // positional_only_passed_as_keyword: every keyword that names a positional-only parameter, in the
                    // parameters' order, one quoted list; else kw_fail's unexpected keyword, with _Py_CalculateSuggestions
                    std::string conflicts;
                    for (int p = 0; p < c.posonlyargcount; ++p)
                        for (std::size_t k2 = 0; k2 < args.nkw; ++k2)
                            if (args.kwnames[k2]->text == c.varnames[static_cast<std::size_t>(p)])
                                conflicts += (conflicts.empty() ? "" : ", ") + args.kwnames[k2]->text;
                    std::string message;
                    if (!conflicts.empty()) {
                        message = who() + " got some positional-only arguments passed as keyword arguments: '" + conflicts + "'";
                    } else {
                        std::vector<std::string> possible(c.varnames.begin() + c.posonlyargcount, c.varnames.begin() + static_cast<std::ptrdiff_t>(total));
                        std::string suggestion = keyword_suggestion(name->text, possible);
                        message = who() + " got an unexpected keyword argument '" + name->text + "'" +
                                  (suggestion.empty() ? "" : ". Did you mean '" + suggestion + "'?");
                    }
                    drop_from(at);
                    raise_new("TypeError", message);
                }
                Ref value = take(at);             // into **kwds, the handed count dropped after (PyDict_SetItem, then the close)
                dict_set(kwdict, Obj::of(name), value.get());
                continue;
            }
            if (!slot[found]->get().is_unset()) {
                std::string message = who() + " got multiple values for argument '" + name->text + "'";
                drop_from(at);
                raise_new("TypeError", message);
            }
            *slot[found] = take(at);
        }
        // the number of positional arguments, after the keywords (RL-303)
        if (!c.varargs && args.npos > n) {
            std::size_t ndefaults = fn->defaults.get().is_unset() ? 0 : static_cast<Tuple*>(fn->defaults.get().object())->items.size();
            std::size_t given_kwonly = 0;
            for (std::size_t k = 0; k < args.nkw; ++k)
                for (std::size_t j = n; j < total; ++j)
                    if (args.kwnames[k]->text == c.varnames[j]) ++given_kwonly;
            // too_many_positional's atleast: co_argcount - defcount, which is negative when __defaults__ was given more than there are parameters
            std::string takes = ndefaults ? "from " + std::to_string(static_cast<std::int64_t>(n) - static_cast<std::int64_t>(ndefaults)) + " to " + std::to_string(n) : std::to_string(n);
            std::string plural = (ndefaults == 0 && n == 1) ? "" : "s";
            std::string kwpart = given_kwonly ? " positional argument" + std::string(args.npos == 1 ? "" : "s") + " (and " +
                                                    std::to_string(given_kwonly) + " keyword-only argument" +
                                                    (given_kwonly == 1 ? "" : "s") + ")"
                                              : "";
            // too_many_positional: the keyword-only clause, then was or were (A10-13)
            raise_new("TypeError", who() + " takes " + takes + " positional argument" + plural + " but " +
                                       std::to_string(args.npos) + kwpart + (args.npos == 1 && !given_kwonly ? " was" : " were") +
                                       " given");
        }
        // defaults for the positional parameters not given
        std::size_t ndefaults = 0;
        std::vector<Obj>* defaults = nullptr;
        if (!fn->defaults.get().is_unset()) {
            defaults = &static_cast<Tuple*>(fn->defaults.get().object())->items;
            ndefaults = defaults->size();
        }
        std::vector<std::string> missing;
        // initialize_locals' m = co_argcount - defcount, signed: defaults line up with the last parameters, and those past the first are never reached
        const std::int64_t first_default = static_cast<std::int64_t>(n) - static_cast<std::int64_t>(ndefaults);
        for (std::size_t i = args.npos; i < n; ++i) {
            if (!slot[i]->get().is_unset()) continue;
            if (static_cast<std::int64_t>(i) >= first_default) *slot[i] = Ref::share((*defaults)[static_cast<std::size_t>(static_cast<std::int64_t>(i) - first_default)]);
            else missing.push_back(c.varnames[i]);
        }
        if (!missing.empty())
            raise_new("TypeError", who() + " missing " + std::to_string(missing.size()) + " required positional argument" +
                                       (missing.size() == 1 ? "" : "s") + ": " + quoted_list(missing));
        for (std::size_t j = n; j < total; ++j) {
            if (!slot[j]->get().is_unset()) continue;
            Obj d = fn->kwdefaults.get().is_unset() ? Obj{} : dict_get(static_cast<Dict*>(fn->kwdefaults.get().object()),
                                                                       Obj::of(intern(c.varnames[j])));
            if (!d.is_unset()) *slot[j] = Ref::share(d);
            else missing.push_back(c.varnames[j]);
        }
        if (!missing.empty())
            raise_new("TypeError", who() + " missing " + std::to_string(missing.size()) + " required keyword-only argument" +
                                       (missing.size() == 1 ? "" : "s") + ": " + quoted_list(missing));
    } catch (const PyError& e) {
        // the frame that was being made is cleared (clear_thread_frame, _PyFrame_ClearLocals): its variables from the last
        // to the first, **kwds and *args before the parameters, as they are in the frame (review A49, RL-1114)
        for (auto s = params.end(); s != params.begin();) **--s = Ref{};
        rethrow(e);
    } catch (...) {
        drop_from(0);                            // unplaced handovers still belong to this binding
        throw;
    }
}

// ---- names ----
void unbound_local(const char* name) {
    raise_new("UnboundLocalError", std::string("cannot access local variable '") + name + "' where it is not associated with a value");
}
Ref load_deref(const Ref& cell, const char* name, bool free) {
    Obj v = static_cast<Cell*>(cell.get().object())->value;
    if (v.is_unset()) {
        if (free) {                              // format_exc_check_arg: a NameError carries the name
            Ref msg = str_new(std::string("cannot access free variable '") + name +
                              "' where it is not associated with a value in enclosing scope");
            Ref exc = invoke(Obj::of(exception_class("NameError")), {msg.get()});
            set_exception_field(exc.get(), "name", Obj::of(intern(name)));
            raise(exc.get());
        }
        raise_new("UnboundLocalError", std::string("cannot access local variable '") + name +
                                           "' where it is not associated with a value");
    }
    return Ref::share(v);
}
void store_deref(const Ref& cell, Ref value) {
    auto* c = static_cast<Cell*>(cell.get().object());
    Obj old = std::exchange(c->value, value.release());
    decref(old);
}
void delete_deref(const Ref& cell, const char* name, bool free) {
    auto* c = static_cast<Cell*>(cell.get().object());
    if (c->value.is_unset()) {
        if (free) {                              // DELETE_DEREF's _PyEval_FormatExcUnbound: a free variable's NameError, named
            Ref msg = str_new(std::string("cannot access free variable '") + name +
                              "' where it is not associated with a value in enclosing scope");
            Ref exc = invoke(Obj::of(exception_class("NameError")), {msg.get()});
            set_exception_field(exc.get(), "name", Obj::of(intern(name)));
            raise(exc.get());
        }
        raise_new("UnboundLocalError", std::string("cannot access local variable '") + name +
                                           "' where it is not associated with a value");
    }
    decref(std::exchange(c->value, Obj{}));
}
void delete_fast(Ref& slot, const char* name) {
    if (slot.get().is_unset())
        raise_new("UnboundLocalError", std::string("cannot access local variable '") + name +
                                           "' where it is not associated with a value");
    slot = Ref{};
}

namespace {
[[noreturn]] void raise_name_error(const Str* name) {      // NameError.name is the missing name
    Ref msg = str_new("name '" + name->text + "' is not defined");
    Ref exc = invoke(Obj::of(exception_class("NameError")), {msg.get()});
    set_exception_field(exc.get(), "name", Obj::of(name));
    raise(exc.get());
}
}  // namespace

// A lazy import found by a load is resolved, and the namespace it was found in gets the result
// (_PyEval_LoadGlobalStackRef, _PyEval_LoadName)
Ref load_global(Module* m, const Str* name) {
    Dict* ns = m->dict;
    Obj v = dict_get(ns, Obj::of(name));
    if (v.is_unset()) {
        ns = m->builtins != nullptr ? m->builtins : builtins_module()->dict;
        v = dict_get(ns, Obj::of(name));
    }
    if (v.is_unset()) {
        if (m->builtins == nullptr || m->builtins == start_builtins()) refuse_absent_global(m, name);
        raise_name_error(name);
    }
    if (is_kind(v, Kind::LazyImport)) return lazy_reify(v, name, Obj::of(ns));
    return Ref::share(v);
}
// The builtins' cells: a builtins namespace gets a layout that grows the first time a module's code asks it for a name, and
// the asking layout keeps the cell's index for that builtins namespace (another namespace's start the cache again)
Obj builtin_cell_slow(Dict* builtins, Layout* layout, std::size_t i) {
    if (builtins == nullptr) builtins = builtins_module()->dict;
    if (builtins->cells == nullptr) namespace_cells(builtins, new Layout({}, true));   // a builtins namespace lives to the end
    const Layout* of = builtins->cells->layout;
    if (layout->builtins_of != of) {
        layout->builtins_of = of;
        layout->builtins_at.assign(layout->names.size(), -1);
    }
    if (layout->builtins_at[i] < 0)
        layout->builtins_at[i] = static_cast<std::int32_t>(namespace_cell_of(builtins, layout->names[i]));
    return cell_get(builtins, static_cast<std::size_t>(layout->builtins_at[i]));
}
Ref load_name(Obj ns, Module* m, const Str* name) {
    Ref v = mapping_get(ns, Obj::of(name));      // a class namespace may be any mapping (__prepare__)
    if (!v.get().is_unset()) return is_kind(v.get(), Kind::LazyImport) ? lazy_reify(v.get(), name, ns) : v;
    return load_global(m, name);
}
void store_name(Obj ns, const Str* name, Ref value) { mapping_set(ns, Obj::of(name), value.get()); }
void store_global(Module* m, const Str* name, Ref value) { dict_set(m->dict, Obj::of(name), value.get()); }
void delete_name(Obj ns, const Str* name) {
    // DELETE_NAME and DELETE_GLOBAL: _PyEval_FormatExcCheckArg's NameError, which carries the name (RL-498)
    if (is_exact_dict(ns)) {                         // DELETE_NAME: an exact dict's, else __delitem__
        if (!dict_del(static_cast<Dict*>(ns.object()), Obj::of(name))) raise_name_error(name);
        return;
    }
    try {
        delitem(ns, Obj::of(name));
    } catch (const PyError&) {                   // any failure, not a KeyError only: CPython's NameError replaces it (RL-1233)
        raise_name_error(name);
    }
}
void delete_global(Module* m, const Str* name) {
    if (!dict_del(m->dict, Obj::of(name))) raise_name_error(name);
}

// ---- sys.stdout and sys.stderr: UTF-8 text streams over file descriptors 1 and 2 ----
namespace {
struct Stream {
    int fd;
    std::string buffer;
    bool line_buffered;
    void write(std::string_view s) {
        buffer.append(s);
        if (buffer.size() > (1u << 16) || (line_buffered && s.find('\n') != std::string_view::npos)) flush();
    }
    void flush() {
        std::size_t done = 0;
        while (done < buffer.size()) {
            ssize_t n = ::write(fd, buffer.data() + done, buffer.size() - done);
            if (n < 0 && errno == EINTR) continue;   // _Py_write_noraise: again after a signal, and no handler runs here
            if (n <= 0) break;
            done += static_cast<std::size_t>(n);
        }
        buffer.clear();
    }
};
Stream& out_stream() {
    static Stream s{1, {}, isatty(1) != 0};
    return s;
}
Stream& err_stream() {
    static Stream s{2, {}, true};
    return s;
}
}  // namespace

// ---- sys.stdout and sys.stderr as the program has them: what CPython's reports and flushes go through ----
namespace {
Obj std_stream(const char* name) {               // Unset when sys has no such name
    Module* sys = native_module_named("sys");
    if (sys == nullptr) return Obj{};
    return dict_get(sys->dict, Obj::of(intern(name)));
}
}  // namespace
void write_stderr(const std::string& text) {
    Obj f = std_stream("stderr");
    if (f.is_unset()) { err_stream().write(text); return; }   // "lost sys.stderr": the C stream has it
    if (f == None()) return;
    try {
        Ref s = str_new(text);
        Ref w = getattr(f, BELLA_NAME("write"));
        invoke(w.get(), {s.get()});
    } catch (const PyError&) {
    }
}
// PySys_WriteStderr (sys_write): what fits a buffer of 1001 bytes, written with sys.stderr's write, or to the C stream when
// that fails (no sys.stderr, None, a write that raises); "... truncated" after it the same way when it did not fit
void sys_write_stderr(const std::string& text) {
    auto one = [](const std::string& part) {
        Obj f = std_stream("stderr");
        bool written = false;
        if (!f.is_unset()) {
            try {
                Ref s = str_new(part);
                Ref w = getattr(f, BELLA_NAME("write"));
                invoke(w.get(), {s.get()});
                written = true;
            } catch (const PyError&) {
            }
        }
        if (!written) {
            err_stream().write(part);
            err_stream().flush();
        }
    };
    if (text.size() <= 1000) {
        one(text);
        return;
    }
    std::size_t cut = 1000;                      // PyUnicode_FromString of the cut text: one cut inside a character fails
    while (cut > 0 && (static_cast<unsigned char>(text[cut]) & 0xC0) == 0x80) --cut;
    if (cut != 1000) throw NotImplemented("a line of PySys_WriteStderr's cut inside a character");
    one(text.substr(0, 1000));
    one("... truncated");
}
bool flush_std_stream(const char* name, bool report) {   // a closed file is left alone, as file_is_closed says
    Obj f = std_stream(name);
    if (f.is_unset() || f == None()) return true;
    try {
        bool closed = false;
        try {                                    // file_is_closed: no `closed`, or one that cannot be tested, means open (A13 #2)
            Ref c = getattr(f, BELLA_NAME("closed"));
            closed = truth(c.get());
        } catch (const PyError&) {
        }
        if (closed) return true;
        Ref fl = getattr(f, BELLA_NAME("flush"));
        invoke(fl.get(), {});
        return true;
    } catch (PyError& e) {
        if (report) report_unraisable(std::string("Exception ignored while flushing sys.") + name, take_raised(e));
        return false;
    }
}
// A stop where no exception can leave (a finaliser, a weak reference's callback, a coroutine that dies unstarted): what the
// program wrote to sys.stdout first, as the stop at the top has it, then the stop's line and status 70. Without the flush
// a program whose output is a file or a pipe lost every line it had printed before the stop (A134's F5, RL-1447).
// `refused`: the stop is P-1's refusal of a construct, whose line begins otherwise
void stop_where_nothing_leaves(const NotImplemented& e, bool refused) {
    try {
        flush_std_stream("stdout");
    } catch (...) {                              // a stream of the program's that stops or fails in its flush: the stop's line still leaves
    }
    out_stream().flush();
    err_stream().write(std::string(refused ? "bella: refused: " : "bella: not implemented: ") + e.what() + "\n");
    err_stream().flush();
    std::_Exit(70);
}
// pythonrun.c's flush_io, once the main module has run (before an uncaught exception's report, RL-227): sys.stderr, then sys.stdout,
// each flushed whatever its `closed` says, a failure cleared; Py_FinalizeEx's flush_std_files follows, so a replacement stream's flush
// runs twice as CPython runs it (A13 #2)
void flush_io() {
    for (const char* name : {"stderr", "stdout"}) {
        Obj f = std_stream(name);
        if (f.is_unset() || f == None()) continue;
        try {
            Ref fl = getattr(f, BELLA_NAME("flush"));
            invoke(fl.get(), {});
        } catch (const PyError&) {
        }
    }
}
namespace {
}  // namespace
namespace {

// ---- the C++ builtins ----
bool overrides_builtin_len(Obj v) { return is_subclass_instance(v) && overrides_builtin(v, "__len__"); }
Ref b_len(Obj, Args a) {
    onearg(a, "len");
    Obj v = a.pos(0);
    if (const Str* s = as_str(v); s != nullptr && !overrides_builtin_len(v)) return Ref::steal(Obj::small(static_cast<std::int64_t>(s->length)));
    if (is_kind(v, Kind::Tuple) && !overrides_builtin_len(v)) return Ref::steal(Obj::small(static_cast<std::int64_t>(static_cast<Tuple*>(v.object())->items.size())));
    if (is_kind(v, Kind::List) && !overrides_builtin_len(v)) return Ref::steal(Obj::small(static_cast<std::int64_t>(static_cast<List*>(v.object())->items.size())));
    if (is_kind(v, Kind::Dict) && !overrides_builtin_len(v))
        return Ref::steal(Obj::small(static_cast<std::int64_t>(static_cast<Dict*>(v.object())->used)));
    if (is_kind(v, Kind::DictView))
        return Ref::steal(Obj::small(static_cast<std::int64_t>(static_cast<Dict*>(static_cast<DictView*>(v.object())->dict.object())->used)));
    if (is_kind(v, Kind::Range)) {
        std::int64_t n;
        Ref length = range_length_big(v);
        if (!int_fits_i64(length.get(), n)) raise_new("OverflowError", "Python int too large to convert to C ssize_t");
        return length;
    }
    if (is_bytes_like(v) && !overrides_builtin_len(v)) return Ref::steal(Obj::small(static_cast<std::int64_t>(bytes_data(v).size())));
    bool has = false;
    Ref r = call_special(v, "__len__", {}, &has);
    if (has) return int_from_i64(length_value(r.get()));     // as truth takes it (A9-14)
    raise_new("TypeError", "object of type '" + name_cut(type_of(v)->name, 200) + "' has no len()");
}
}  // namespace
std::int64_t object_size(Obj v) {                // PyObject_Size: len()'s answer, its errors
    Ref n = b_len(Obj{}, Args{&v, 1, nullptr, 0});
    std::int64_t out = 0;
    int_fits_i64(n.get(), out);
    return out;
}
namespace {
Ref b_repr(Obj, Args a) {
    onearg(a, "repr");
    return repr_of(a.pos(0));
}
Ref b_format(Obj, Args a) {
    clinic(a, "format", "format", 1, 2);
    Obj spec = a.npos > 1 ? a.pos(1) : Obj{};
    const Str* s = spec.is_unset() ? BELLA_NAME("") : as_str(spec);
    if (s == nullptr) raise_new("TypeError", "format() argument 2 must be str, not " + bad_argument_type(spec));
    return object_format(a.pos(0), s);
}
Ref b_ascii(Obj, Args a) {
    onearg(a, "ascii");
    return ascii_of(a.pos(0));
}
// isinstance and issubclass (Objects/abstract.c): an exact type first, type's own check for a
// class whose metaclass is type, a tuple's items in turn, else the metaclass's __instancecheck__
// or __subclasscheck__, called bound to the class
bool object_recursive_isinstance(Obj inst, Obj cls) {
    if (is_kind(cls, Kind::Class)) {
        if (Obj::of(type_of(inst)) == cls) return true;
        if (type_of(cls) == types().type) {
            // refmodel.immediate_instance: an immediate is an exact int, with no proxy __class__
            // and only object above it. The exact match was handled above. A metaclass's own
            // __instancecheck__ still takes the ordinary path, including inside a tuple.
            if (inst.is_small()) return cls == Obj::of(types().object);
            return real_isinstance(inst, cls);
        }
    }
    if (is_union(cls)) {                         // its args, as a tuple
        Ref args = getattr(cls, BELLA_NAME("__args__"));
        return object_recursive_isinstance(inst, args.get());
    }
    if (is_kind(cls, Kind::Tuple)) {            // "Not a general sequence -- that opens up the road to recursion and stack overflow"
        check_native_stack(" in __instancecheck__");   // _Py_EnterRecursiveCallTstate (left of RL-624, C11)
        for (Obj item : static_cast<Tuple*>(cls.object())->items)
            if (object_recursive_isinstance(inst, item)) return true;
        return false;
    }
    if (Obj checker = type_lookup(type_of(cls), BELLA_NAME("__instancecheck__")); !checker.is_unset()) {
        Ref bound = bind_found(checker, cls, Obj::of(type_of(cls)));
        Ref r = invoke(bound.get(), {inst});
        return truth(r.get());
    }
    return real_isinstance(inst, cls);
}
}  // namespace
bool instance_of(Obj inst, Obj cls) { return object_recursive_isinstance(inst, cls); }
bool object_issubclass(Obj derived, Obj cls) {
    if (is_kind(cls, Kind::Class) && type_of(cls) == types().type) return derived == cls || real_issubclass(derived, cls);
    if (is_union(cls)) {                         // its args, as a tuple
        Ref args = getattr(cls, BELLA_NAME("__args__"));
        return object_issubclass(derived, args.get());
    }
    if (is_kind(cls, Kind::Tuple)) {
        check_native_stack(" in __subclasscheck__");   // object_issubclass's _Py_EnterRecursiveCall (left of RL-624, C11)
        for (Obj item : static_cast<Tuple*>(cls.object())->items)
            if (object_issubclass(derived, item)) return true;
        return false;
    }
    if (Obj checker = type_lookup(type_of(cls), BELLA_NAME("__subclasscheck__")); !checker.is_unset()) {
        // object_issubclass drops the special method before testing its result.
        Ref r = invoke(bind_found(checker, cls, Obj::of(type_of(cls))).get(), {derived});
        return truth(r.get());
    }
    return real_issubclass(derived, cls);
}
namespace {
// D-80: after special method lookup, __bases__ cannot make an object class information.
[[noreturn, gnu::cold, gnu::noinline]] void invalid_classinfo(const char* message) {
    raise_new("TypeError", message);
}
// Objects/abstract.c: abstract_get_bases masks AttributeError and ignores a non-tuple.
[[gnu::cold, gnu::noinline]] Ref abstract_bases(Obj v) {
    Ref bases = optional_getattr(v, BELLA_NAME("__bases__"));
    if (!is_kind(bases.get(), Kind::Tuple)) return {};
    return bases;
}
[[gnu::cold, gnu::noinline]] bool abstract_issubclass(Obj derived, Obj cls) {
    Ref bases;
    while (derived != cls) {
        // The previous tuple may own the only reference to derived. Replace it after the read.
        bases = abstract_bases(derived);
        if (bases.get().is_unset()) return false;
        const auto& items = static_cast<Tuple*>(bases.get().object())->items;
        if (items.empty()) return false;
        if (items.size() == 1) {
            derived = items[0];
            continue;
        }
        check_native_stack(" in __issubclass__");
        for (Obj base : items)
            if (abstract_issubclass(base, cls)) return true;
        return false;
    }
    return true;
}
// check_class releases each tuple before the next check. Even a real class can have a metaclass
// property here. D-80 rejects non-class information without reading its bases.
constexpr const char* SUBCLASS_INFO = "issubclass() arg 2 must be a class, a tuple of classes, or a union";
[[gnu::cold, gnu::noinline]] void check_derived(Obj derived) {
    if (abstract_bases(derived).get().is_unset()) invalid_classinfo("issubclass() arg 1 must be a class");
}
[[noreturn, gnu::cold, gnu::noinline]] void invalid_subclass_info(Obj derived) {
    check_derived(derived);
    invalid_classinfo(SUBCLASS_INFO);
}
// Keep the int result of the abstract protocol at this boundary. GCC 16 then keeps
// real_issubclass's original prologue and tail jump for two classes.
[[gnu::cold, gnu::noinline]] int check_abstract_subclass(Obj derived, Obj cls) {
    check_derived(derived);
    if (abstract_bases(cls).get().is_unset()) invalid_classinfo(SUBCLASS_INFO);
    return abstract_issubclass(derived, cls);
}
}  // namespace

// _PyObject_RealIsInstance (object_isinstance): the type's MRO, or a proxy's __class__
bool real_isinstance(Obj inst, Obj cls) {
    if (!is_kind(cls, Kind::Class)) invalid_classinfo("isinstance() arg 2 must be a type, a tuple of types, or a union");
    auto* c = static_cast<ClassObject*>(cls.object());
    if (isinstance(inst, c)) return true;
    Ref icls;
    try {
        icls = getattr(inst, BELLA_NAME("__class__"));
    } catch (const PyError& e) {
        if (!is_attribute_error(e)) rethrow(e);
    }
    return is_kind(icls.get(), Kind::Class) && icls.get() != Obj::of(type_of(inst)) &&
           is_subclass(static_cast<ClassObject*>(icls.get().object()), c);
}
// recursive_issubclass: two classes by their MROs; anything else must be a class first
bool real_issubclass(Obj derived, Obj cls) {
    if (is_kind(cls, Kind::Class) && is_kind(derived, Kind::Class))
        return is_subclass(static_cast<ClassObject*>(derived.object()), static_cast<ClassObject*>(cls.object()));
    if (!is_kind(cls, Kind::Class)) invalid_subclass_info(derived);
    return check_abstract_subclass(derived, cls);
}

// An attribute name of a subclass of str whose __hash__ or __eq__ is its own: CPython's dict calls them in the lookup, and the
// runtime's lookups are by intern's str (the builtins getattr, hasattr, setattr, delattr and object's three methods)
void refuse_own_hash_name(Obj v) {
    if (!is_exact_str(v) && (type_lookup(type_of(v), BELLA_NAME("__hash__")) != type_lookup(types().str, BELLA_NAME("__hash__")) ||
                             type_lookup(type_of(v), BELLA_NAME("__eq__")) != type_lookup(types().str, BELLA_NAME("__eq__"))))
        throw NotImplemented("an attribute name of a subclass of str with a __hash__ or __eq__ of its own (CPython has it; the runtime does not yet)");
}
namespace {
bool own_eq(const ClassObject* c) {              // its __eq__ is from a class statement, not a built-in type's
    for (const ClassObject* k : c->mro)
        if (k->attrs.find(BELLA_NAME("__eq__")) != nullptr) return k->heap_type;
    return false;
}
}  // namespace
// and a name of such a subclass with neither, on an object whose __dict__ has a key with the name's hash and an __eq__ of its
// own: CPython hands that __eq__ the object given, where the runtime's lookup has intern's str (RL-1253). A key whose __eq__ is
// a built-in type's (another object of a subclass of str, a member of an enum) is compared by value or by identity, with
// nothing of the program's run, and the answer is the same for either
void refuse_name_beside_own_key(Obj obj, Obj name) {
    if (is_exact_str(name)) return;
    auto refuse = [&](const DictObject* d) {
        if (d == nullptr || (d->split && !d->general)) return;   // shared keys are exact strs
        const std::int64_t hash = hash_of(name);
        for (const auto& e : d->entries)
            if (!e.key.is_unset() && e.hash == hash && own_eq(type_of(e.key)))
                throw NotImplemented("an attribute name of a subclass of str, on an object whose __dict__ has a key of the program's own class with its hash (CPython has it; the runtime does not yet)");
    };
    if (obj.is_object() && obj.object()->cls->weak_proxy)                             // proxy_getattr: the object it stands for
        if (Object* reached = weak_target(weak_record(obj.object())); reached != nullptr) obj = Obj::of(reached);
    if (is_kind(obj, Kind::Method)) obj = static_cast<Method*>(obj.object())->func;   // method_getattro asks the function
    if (is_kind(obj, Kind::Module)) {
        refuse(program_dict(static_cast<Module*>(obj.object())));
    } else if (is_kind(obj, Kind::PyFunction)) {
        if (Obj d = static_cast<PyFunction*>(obj.object())->dict.get(); !d.is_unset()) refuse(static_cast<Dict*>(d.object()));
    } else {
        with_attribute_storage(obj, [&](auto* inst) { refuse(inst->dict); });
    }
}
// A store that reaches dictionary storage still needs the original key. A slot or
// a descriptor, and a hook handling the assignment itself, never make that key.
void refuse_subclass_name_store(Obj obj, Obj v) {
    if (is_exact_str(v)) return;
    if ((is_kind(obj, Kind::Instance) || is_subclass_instance(obj)) &&
        (!type_of(obj)->has_dict || is_data_descriptor(type_lookup(type_of(obj), intern(as_str(v)->text))))) return;
    throw NotImplemented("storing an attribute by a name of a subclass of str (CPython has it; the runtime does not yet)");
}
Ref getattr_given(Obj obj, const Str* given, bool suppress);   // ops.cpp
void delattr_given(Obj obj, const Str* name, const Str* given);
namespace {
Ref b_isinstance(Obj, Args a) {
    clinic(a, "isinstance", "isinstance", 2, 2);
    return Ref::steal(boolean(object_recursive_isinstance(a.pos(0), a.pos(1))));
}
const Str* attr_name(Obj of, Obj v) {
    const Str* s = as_str(v);
    if (s == nullptr) raise_new("TypeError", "attribute name must be string, not '" + name_cut(type_of(v)->name, 200) + "'");
    refuse_own_hash_name(v);
    refuse_name_beside_own_key(of, v);
    return s;
}
Ref b_getattr(Obj, Args a) {
    if (a.nkw != 0) raise_new("TypeError", "getattr() takes no keyword arguments");
    if (a.npos < 2 || a.npos > 3) raise_new("TypeError", "getattr expected 2 or 3 arguments, got " + std::to_string(a.npos));
    const Str* n = attr_name(a.pos(0), a.pos(1));
    if (a.npos == 2) return getattr_given(a.pos(0), n, false);
    Ref v = getattr_given(a.pos(0), n, true);
    return v.get().is_unset() ? Ref::share(a.pos(2)) : v;
}
Ref b_hasattr(Obj, Args a) {
    clinic(a, "hasattr", "hasattr", 2, 2);
    const Str* n = attr_name(a.pos(0), a.pos(1));
    Ref v = getattr_given(a.pos(0), n, true);
    return Ref::steal(boolean(!v.get().is_unset()));
}
// PyObject_SetAttr interns only exact strings. A Python slot gets the subclass
// object before any generic setter looks it up. type_setattro then copies it.
bool name_store_hook(Obj obj, Obj name, Obj value) {
    if (is_exact_str(name) || as_str(name) == nullptr) return false;
    bool cls = is_kind(obj, Kind::Class);
    if (!cls && !is_kind(obj, Kind::Instance) && !is_subclass_instance(obj)) return false;
    const Str* slot = value.is_unset() ? BELLA_NAME("__delattr__") : BELLA_NAME("__setattr__");
    if (type_lookup(type_of(obj), slot) == type_lookup(cls ? types().type : types().object, slot)) return false;
    if (value.is_unset()) call_special(obj, "__delattr__", {name});
    else call_special(obj, "__setattr__", {name, value});
    return true;
}
Ref b_setattr(Obj, Args a) {
    clinic(a, "setattr", "setattr", 3, 3);
    if (name_store_hook(a.pos(0), a.pos(1), a.pos(2))) return none_ref();
    const Str* n = attr_name(a.pos(0), a.pos(1));
    refuse_subclass_name_store(a.pos(0), a.pos(1));
    if (is_exact_str(a.pos(1))) setattr(a.pos(0), intern(n->text), a.pos(2));
    else invoke(type_lookup(types().object, BELLA_NAME("__setattr__")), {a.pos(0), a.pos(1), a.pos(2)});
    return none_ref();
}
Ref b_delattr(Obj, Args a) {
    clinic(a, "delattr", "delattr", 2, 2);
    if (name_store_hook(a.pos(0), a.pos(1), Obj{})) return none_ref();
    const Str* n = attr_name(a.pos(0), a.pos(1));
    const Str* key = intern(n->text);
    delattr_given(a.pos(0), key, is_exact_str(a.pos(1)) ? key : n);
    return none_ref();
}
Ref b_issubclass(Obj, Args a) {
    clinic(a, "issubclass", "issubclass", 2, 2);
    return Ref::steal(boolean(object_issubclass(a.pos(0), a.pos(1))));
}
Ref b_id(Obj, Args a) {
    onearg(a, "id");
    return object_id(a.pos(0));
}
// _PyEval_GetGlobalsFromRunningMain: e.g. sys.stderr.flush may call a builtin
// directly, both at the end of the script and again during finalization.
bool running_main = false;
[[gnu::cold, gnu::noinline]] Ref without_frame(const char* asked) {
    if (running_main) {
        Obj name = Obj::of(BELLA_NAME("__main__"));
        Obj main = dict_get(sys_modules(), name);
        if (!is_kind(main, Kind::Module) || type_of(main) != types().module) {
            bool missing = main.is_unset() || main == None();
            Ref msg = str_new(missing ? "__main__ module not found" : "invalid __main__ module");
            raise(invoke_kw(Obj::of(exception_class(missing ? "ModuleNotFoundError" : "ImportError")),
                            {msg.get()}, {BELLA_NAME("name")}, {name}).get());
        }
        return Ref::share(Obj::of(static_cast<Module*>(main.object())->dict));
    }
    // Only vars and dir go on to _PyEval_GetFrameLocals with no frame.
    if (std::strcmp(asked, "vars()") == 0 || std::strcmp(asked, "dir()") == 0)
        raise_new("SystemError", "frame does not exist");
    return none_ref();
}
Ref b_globals(Obj, Args a) {                     // globals(): the calling frame's module's namespace
    if (a.nkw != 0 || a.npos != 0) [[unlikely]] noargs(a, std::string("globals"));   // METH_NOARGS
    detail::FrameRecord* f = detail::current_frame();
    if (f == nullptr) return without_frame("globals()");
    return Ref::share(Obj::of(f->module->dict));
}
// _PyEval_GetFrameLocals: what locals(), vars() and dir() without an argument read, of the frame that called (the nearest
// one CPython has: a function of the prelude stands for C and has none). A module's body and a class's give their
// namespace itself. A function's frame gives a dict of its own each time (PEP 667: dict(frame.f_locals)), made from the
// frame's variables as they are now, in the order of the code's names, without those that are not bound; a variable shared
// with inner functions or taken from outside is its cell's value.
// A function's frame as a dict: each name CPython's code has that is bound, in CPython's order, from where the frame keeps it
// (`at`: the variable of that place among the frame's own, Code::frame_slots)
template <class At>
Ref function_locals(const Code& code, At at) {
    Ref made = dict_new();
    auto* d = static_cast<Dict*>(made.get().object());
    std::size_t i = 0;
    auto add = [&](const char* name) {
        int where = i < code.frame_slots.size() ? code.frame_slots[i] : -1;
        ++i;
        // A suspending comprehension can shadow a slot. -2-index points into
        // the tail of frame_slots at (result, private binding, fallback).
        // Unwinding sets hidden stack slots to None, normal exit clears them.
        while (where < -1) {
            const int* shadow = code.frame_slots.data() + (-2 - where);
            Obj result = at(shadow[0]);
            where = result.is_unset() || result == None() ? shadow[2] : shadow[1];
        }
        if (where < 0) return;
        Obj value = at(where / 2);
        if ((where & 1) != 0 && !value.is_unset()) value = static_cast<Cell*>(value.object())->value;
        if (value.is_unset()) return;
        dict_set(d, Obj::of(intern(name)), value);
    };
    auto among = [](const std::vector<const char*>& names, const char* name) {
        for (const char* n : names)
            if (std::strcmp(n, name) == 0) return true;
        return false;
    };
    for (const char* name : code.varnames) add(name);
    for (const char* name : code.cellvars)
        if (!among(code.varnames, name)) add(name);
    for (const char* name : code.freevars) add(name);
    return made;
}
}  // namespace
Ref frame_locals(const char* asked) {
    detail::FrameRecord* f = detail::current_frame();
    if (f == nullptr) return without_frame(asked);
    if (f->comprehensions > 0)                   // _PyFrame_HasHiddenLocals: the comprehension's variables are the frame's, for as long as it runs
        throw NotImplemented(std::string(asked) + " inside a list, set or dict comprehension (its variables are the frame's around it, PEP 709)");
    const Code& code = *f->code;
    if ((code.flags & 0x1) == 0) {               // not CO_OPTIMIZED: frame->f_locals as it is
        Obj ns = f->ns;
        if (ns.is_unset()) ns = Obj::of(f->module->locals != nullptr ? f->module->locals : f->module->dict);
        return Ref::share(ns);
    }
    return function_locals(code, [f](int slot) { return f->slots == nullptr ? Obj{} : f->slots[slot]->get(); });
}
namespace {
Ref b_locals(Obj, Args a) {
    noargs(a, "locals");                         // METH_NOARGS
    return frame_locals("locals()");
}
Ref b_vars(Obj, Args a) {
    clinic(a, "vars", "vars", 0, 1);
    if (a.npos == 0) return frame_locals("vars()");
    try {
        return getattr(a.pos(0), BELLA_NAME("__dict__"));
    } catch (const PyError& e) {
        if (!is_attribute_error(e)) rethrow(e);
        raise_new("TypeError", "vars() argument must have __dict__ attribute");
    }
}

// list, dict and tuple methods the prelude and programs call
List* list_self(Obj self) { return static_cast<List*>(self.object()); }
Ref list_append_m(Obj self, Args a) { onearg(a, "list.append"); list_append(self, a.pos(0)); return none_ref(); }
Ref list_extend_m(Obj self, Args a) { onearg(a, "list.extend"); list_extend(self, a.pos(0)); return none_ref(); }
Ref list_pop_m(Obj self, Args a) {
    clinic(a, "pop", "list.pop", 0, 1);
    auto& items = list_self(self)->items;
    std::int64_t i = a.npos ? ssize_arg(a.pos(0)) : -1;          // the argument converted first (A9-11, G9 2.10)
    if (items.empty()) raise_new("IndexError", "pop from empty list");
    if (i < 0) i += static_cast<std::int64_t>(items.size());
    if (i < 0 || i >= static_cast<std::int64_t>(items.size())) raise_new("IndexError", "pop index out of range");
    Obj v = items[static_cast<std::size_t>(i)];
    items.erase(items.begin() + i);
    return Ref::steal(v);
}
Ref list_clear_m(Obj self, Args a) {
    noargs(a, "list.clear");
    std::vector<Obj> old = std::move(list_self(self)->items);   // list_clear: emptied first, then released
    list_self(self)->items.clear();
    for (auto it = old.rbegin(); it != old.rend(); ++it) decref(*it);
    return none_ref();
}
// list___init__: keywords refused when the type's __new__ is list's own (a subclass with a __new__ of its own may take
// them, and they are then ignored), at most one argument; the list emptied, then extended by it
Ref list_init_m(Obj self, Args a) {
    // "Py_TYPE(self)->tp_new == PyList_Type.tp_new": the slot, which a __new__ once stored in the class has changed for good
    // (review A36, RL-810: `Sub(k=1)` passes after `Sub.__new__ = ...; del Sub.__new__`)
    // and a wrapper a class of the program's stores under the name leaves the slot as it was (RL-841, RL-861)
    if (a.nkw != 0 && tp_new_is(type_of(self), types().list)) raise_new("TypeError", "list() takes no keyword arguments");
    if (a.npos > 1) raise_new("TypeError", "list expected at most 1 argument, got " + std::to_string(a.npos));
    std::vector<Obj> old = std::move(list_self(self)->items);   // list_clear: emptied first, then released
    list_self(self)->items.clear();
    for (auto it = old.rbegin(); it != old.rend(); ++it) decref(*it);
    if (a.npos == 1) list_extend(self, a.pos(0));
    return none_ref();
}
Ref list_insert_m(Obj self, Args a) {
    clinic(a, "insert", "list.insert", 2, 2);
    auto& items = list_self(self)->items;
    std::int64_t i = ssize_arg(a.pos(0));
    std::int64_t n = static_cast<std::int64_t>(items.size());
    if (i < 0) i = std::max<std::int64_t>(0, i + n);
    if (i > n) i = n;
    Obj value = a.pos(1);
    items.insert(items.begin() + i, value);
    incref(value);
    return none_ref();
}
std::int64_t list_find(Obj self, Obj v) {
    auto& items = list_self(self)->items;
    for (std::size_t i = 0; i < items.size(); ++i) {
        Obj x = items[i];
        if (x == v) return static_cast<std::int64_t>(i);
        Ref hold = Ref::share(x);
        if (truth(compare(CmpOp::Eq, x, v).get())) return static_cast<std::int64_t>(i);
    }
    return -1;
}
Ref list_index_m(Obj self, Args a) {              // list_index_impl: start and stop as slice indices
    clinic(a, "index", "list.index", 1, 3);
    auto& items = list_self(self)->items;
    auto bound = [&](std::size_t k, std::int64_t dflt) {   // _PyEval_SliceIndexNotNone, the clinic's, before the body runs
        if (a.npos <= k) return dflt;
        Obj v = a.pos(k);
        if (!is_int(v) && type_lookup(type_of(v), BELLA_NAME("__index__")).is_unset())
            raise_new("TypeError", "slice indices must be integers or have an __index__ method");
        return clipped_index(v);
    };
    std::int64_t start = bound(1, 0), stop = bound(2, INT64_MAX);
    auto size = static_cast<std::int64_t>(items.size());   // list_index_impl: the length after both (RL-1169)
    if (start < 0) start = std::max<std::int64_t>(start + size, 0);
    if (stop < 0) stop = std::max<std::int64_t>(stop + size, 0);
    for (std::int64_t i = start; i < stop && i < static_cast<std::int64_t>(items.size()); ++i) {
        Ref v = Ref::share(items[static_cast<std::size_t>(i)]);
        if (v.get() == a.pos(0) || truth(compare(CmpOp::Eq, v.get(), a.pos(0)).get())) return Ref::steal(Obj::small(i));
    }
    raise_new("ValueError", "list.index(x): x not in list");
}
// list_remove_impl: each item held while it is compared, against the list as it is then; the
// match deletes the slice [i, i+1) of the list as it is after the comparison, which __eq__ may
// have shortened (list_ass_slice clamps it; G9 2.1)
Ref list_remove_m(Obj self, Args a) {
    onearg(a, "list.remove");
    auto& items = list_self(self)->items;
    for (std::size_t i = 0; i < items.size(); ++i) {
        Ref item = Ref::share(items[i]);
        bool eq = item.get() == a.pos(0) || truth(compare(CmpOp::Eq, item.get(), a.pos(0)).get());
        item = Ref{};
        if (eq) {
            if (i < items.size()) {
                Obj old = items[i];
                items.erase(items.begin() + static_cast<std::ptrdiff_t>(i));
                decref(old);
            }
            return none_ref();
        }
    }
    raise_new("ValueError", "list.remove(x): x not in list");
}
Ref list_count_m(Obj self, Args a) {             // list_count_impl: the live list, each item held (G9 2.3)
    onearg(a, "list.count");
    auto& items = list_self(self)->items;
    std::int64_t n = 0;
    for (std::size_t i = 0; i < items.size(); ++i) {
        Ref item = Ref::share(items[i]);
        if (item.get() == a.pos(0) || truth(compare(CmpOp::Eq, item.get(), a.pos(0)).get())) ++n;
    }
    return Ref::steal(Obj::small(n));
}
Ref tuple_index_m(Obj self, Args a) {             // tuple_index_impl: start and stop as slice indices
    clinic(a, "index", "tuple.index", 1, 3);
    const auto& items = static_cast<Tuple*>(self.object())->items;
    auto n = static_cast<std::int64_t>(items.size());
    auto bound = [&](std::size_t k, std::int64_t dflt) {
        if (a.npos <= k) return dflt;
        Obj v = a.pos(k);
        if (!is_int(v) && type_lookup(type_of(v), BELLA_NAME("__index__")).is_unset())
            raise_new("TypeError", "slice indices must be integers or have an __index__ method");
        return clipped_index(v);
    };
    std::int64_t start = bound(1, 0), stop = bound(2, n);
    if (start < 0) start = std::max<std::int64_t>(start + n, 0);
    if (stop < 0) stop += n;
    else if (stop > n) stop = n;
    for (std::int64_t i = start; i < stop; ++i) {
        Obj v = items[static_cast<std::size_t>(i)];
        if (v == a.pos(0) || truth(compare(CmpOp::Eq, v, a.pos(0)).get())) return Ref::steal(Obj::small(i));
    }
    raise_new("ValueError", "tuple.index(x): x not in tuple");
}
Ref tuple_getnewargs_m(Obj self, Args a) {        // tuple___getnewargs___impl: the items as a tuple, an exact one itself
    noargs(a, "tuple.__getnewargs__");
    Ref whole = is_exact_tuple(self) ? Ref::share(self) : tuple_copy(static_cast<Tuple*>(self.object())->items);
    return tuple_new({whole.get()});
}
Ref tuple_count_m(Obj self, Args a) {             // tuple_count_impl
    onearg(a, "tuple.count");
    std::int64_t n = 0;
    for (Obj v : static_cast<Tuple*>(self.object())->items)
        if (v == a.pos(0) || truth(compare(CmpOp::Eq, v, a.pos(0)).get())) ++n;
    return Ref::steal(Obj::small(n));
}
Ref list_reverse_m(Obj self, Args a) {
    noargs(a, "list.reverse");
    std::reverse(list_self(self)->items.begin(), list_self(self)->items.end());
    return none_ref();
}
Ref list_copy_m(Obj self, Args a) {
    noargs(a, "list.copy");
    Ref l = list_new({});
    for (Obj x : list_self(self)->items) list_append(l.get(), x);
    return l;
}
Ref list_len_m(Obj self, Args a) { dunder_args(self, a, "__len__", 0); return Ref::steal(Obj::small(static_cast<std::int64_t>(list_self(self)->items.size()))); }
// the built-in types' own methods do the built-in's operation, never a subclass's override, which
// may call them (dict.__getitem__(self, k) inside a __getitem__)
Ref getitem_m(Obj self, Args a) {
    dunder_args(self, a, "__getitem__", 1);
    if (is_kind(self, Kind::List)) return list_subscript(self, a.pos(0));
    return is_kind(self, Kind::Dict) ? dict_subscript(self, a.pos(0)) : getitem(self, a.pos(0));
}
Ref setitem_m(Obj self, Args a) {
    dunder_args(self, a, "__setitem__", 2);
    if (is_kind(self, Kind::Dict)) dict_set(static_cast<Dict*>(self.object()), a.pos(0), a.pos(1));
    else if (is_kind(self, Kind::List)) list_ass_subscript(self, a.pos(0), a.pos(1));
    else setitem(self, a.pos(0), a.pos(1));
    return none_ref();
}
Ref dict_delitem_m(Obj self, Args a) {
    dunder_args(self, a, "__delitem__", 1);
    if (!dict_del(static_cast<Dict*>(self.object()), a.pos(0))) {
        Ref exc = invoke(Obj::of(exception_class("KeyError")), {a.pos(0)});
        raise(exc.get());
    }
    return none_ref();
}
Ref contains_m(Obj self, Args a) {
    dunder_args(self, a, "__contains__", 1);
    if (is_kind(self, Kind::Dict)) return Ref::steal(boolean(!dict_get(static_cast<Dict*>(self.object()), a.pos(0)).is_unset()));
    if (is_kind(self, Kind::List)) return Ref::steal(boolean(list_contains(self, a.pos(0))));
    return compare(CmpOp::In, a.pos(0), self);
}
Ref iter_m(Obj self, Args a) {
    dunder_args(self, a, "__iter__", 0);
    if (is_kind(self, Kind::List)) return own(new Iterator(Iterator::ListIt, self));   // list_iter: the items, whatever a subclass says
    return is_kind(self, Kind::Dict) ? dict_iter(self) : iter(self);
}
Dict* dict_self(Obj self) { return static_cast<Dict*>(self.object()); }   // the descriptor checked the receiver
Ref dict_get_m(Obj self, Args a) {
    clinic(a, "get", "dict.get", 1, 2);
    Obj v = dict_get(dict_self(self), a.pos(0));
    return !v.is_unset() ? Ref::share(v) : a.npos > 1 ? Ref::share(a.pos(1)) : none_ref();
}
Ref dict_pop_m(Obj self, Args a) {             // pop_lock_held: an empty dict hashes nothing; one lookup
    clinic(a, "pop", "dict.pop", 1, 2);
    Dict* d = dict_self(self);
    Obj v;
    if (d->used != 0) {
        std::int64_t hash = dict_key_hash(a.pos(0));
        if (d->used != 0) v = dict_pop(d, a.pos(0), hash);   // _PyDict_Pop_KnownHash asks again: the hash may have emptied it
    }
    if (v.is_unset()) {
        if (a.npos > 1) return Ref::share(a.pos(1));
        Ref exc = invoke(Obj::of(exception_class("KeyError")), {a.pos(0)});
        raise(exc.get());
    }
    return Ref::steal(v);
}
Ref dict_len_m(Obj self, Args a) { dunder_args(self, a, "__len__", 0); return Ref::steal(Obj::small(static_cast<std::int64_t>(dict_self(self)->used))); }
Ref dict_keys_m(Obj self, Args a) {
    noargs(a, "dict.keys");
    return own(new DictView(self, DictView::Keys));
}
Ref dict_items_m(Obj self, Args a) {
    noargs(a, "dict.items");
    return own(new DictView(self, DictView::Items));
}
Ref dict_values_m(Obj self, Args a) {
    noargs(a, "dict.values");
    return own(new DictView(self, DictView::Values));
}
Ref dict_reversed_m(Obj self, Args a) {
    noargs(a, "dict.__reversed__");
    return dict_reversed(self, 0);
}
Ref view_reversed_m(Obj self, Args a) {
    noargs(a, type_of(self)->name + ".__reversed__");
    auto* view = static_cast<DictView*>(self.object());
    return dict_reversed(view->dict, view->which == DictView::Keys ? 0 : view->which == DictView::Values ? 1 : 2);
}
// frozendict's own names for what it shares with dict: the receiver's check and the messages say so
Ref frozendict_get_m(Obj self, Args a) {
    clinic(a, "get", "frozendict.get", 1, 2);
    Obj v = dict_get(static_cast<Dict*>(self.object()), a.pos(0));
    return !v.is_unset() ? Ref::share(v) : a.npos > 1 ? Ref::share(a.pos(1)) : none_ref();
}
Ref frozendict_keys_m(Obj self, Args a) {
    noargs(a, "frozendict.keys");
    return own(new DictView(self, DictView::Keys));
}
Ref frozendict_items_m(Obj self, Args a) {
    noargs(a, "frozendict.items");
    return own(new DictView(self, DictView::Items));
}
Ref frozendict_values_m(Obj self, Args a) {
    noargs(a, "frozendict.values");
    return own(new DictView(self, DictView::Values));
}
Ref frozendict_reversed_m(Obj self, Args a) {
    noargs(a, "frozendict.__reversed__");
    return dict_reversed(self, 0);
}
Ref frozendict_copy_m(Obj self, Args a) {        // frozendict_copy_impl
    noargs(a, "frozendict.copy");
    return is_exact_frozendict(self) ? Ref::share(self) : frozendict_copy(self);
}
Ref frozendict_getnewargs_m(Obj self, Args a) {  // frozendict_getnewargs: (dict(self),)
    noargs(a, "frozendict.__getnewargs__");
    Ref plain = invoke(Obj::of(types().dict), {self});
    return tuple_new({plain.get()});
}
Ref c_frozendict(Obj, Args a) {                  // frozendict_vectorcall
    if (a.npos > 1) raise_new("TypeError", "frozendict expected at most 1 argument, got " + std::to_string(a.npos));
    if (a.npos == 1 && a.nkw == 0 && is_exact_frozendict(a.pos(0))) return Ref::share(a.pos(0));
    Ref self = frozendict_empty(types().frozendict);
    if (a.npos == 1) dict_update_arg(self.get(), a.pos(0));
    for (std::size_t i = 0; i < a.nkw; ++i) dict_set(static_cast<Dict*>(self.get().object()), Obj::of(a.kwnames[i]), a.kw(i));
    return self;
}
Ref view_len_m(Obj self, Args a) {
    dunder_args(self, a, "__len__", 0);
    return Ref::steal(Obj::small(static_cast<std::int64_t>(static_cast<Dict*>(static_cast<DictView*>(self.object())->dict.object())->used)));
}
Ref view_iter_m(Obj self, Args a) {
    dunder_args(self, a, "__iter__", 0);
    return iter(self);
}
Ref view_contains_m(Obj self, Args a) {
    dunder_args(self, a, "__contains__", 1);
    return compare(CmpOp::In, a.pos(0), self);
}
Ref view_mapping(Obj self) {                     // dictview_mapping: a mappingproxy over the dict (3.10)
    return own(new Proxy(static_cast<DictView*>(self.object())->dict));
}

Ref dict_clear_m(Obj self, Args a) {
    noargs(a, "dict.clear");
    dict_clear(dict_self(self));
    return none_ref();
}
Ref dict_copy_m(Obj self, Args a) {
    noargs(a, "dict.copy");
    return dict_copy(dict_self(self));
}
Ref dict_popitem_m(Obj self, Args a) {          // the last entry; a split dict becomes ordinary first
    noargs(a, "dict.popitem");
    Dict* d = dict_self(self);
    if (d->used == 0) {
        Ref msg = str_new("popitem(): dictionary is empty");
        Ref exc = invoke(Obj::of(exception_class("KeyError")), {msg.get()});
        raise(exc.get());
    }
    dict_unsplit(d);
    auto [key, value] = dict_take_last(d);      // by index: nothing is compared (RL-298)
    Ref k = Ref::steal(key), v = Ref::steal(value);
    return tuple_new({k.get(), v.get()});
}
Ref dict_setdefault_m(Obj self, Args a) {      // one lookup, the insert where it ended (A10-6)
    clinic(a, "setdefault", "dict.setdefault", 1, 2);
    Dict* d = dict_self(self);
    std::int64_t hash = dict_key_hash(a.pos(0));
    return Ref::share(dict_setdefault(d, a.pos(0), hash, a.npos > 1 ? a.pos(1) : None()));
}
}  // namespace

void dict_update_arg(Obj self, Obj arg) {           // a mapping (keys()), else an iterable of pairs
    Dict* d = static_cast<Dict*>(self.object());
    // dict_update_arg: PyObject_GetOptionalAttr(arg, keys): a __getattr__ is asked, and what it raises
    // that is no AttributeError goes on
    if (is_kind(arg, Kind::Dict) || !optional_getattr(arg, BELLA_NAME("keys")).get().is_unset()) {
        dict_update(self, arg);
        return;
    }
    Ref it = iter(arg);
    // merge_from_seq2: what one turn holds, and the order its Fail label lets go of it in (the key, the value, the item, then
    // the sequence made of it); a turn that ends well lets go of the sequence before the item (review A36, RL-817)
    struct Turn {
        Ref item, fast, key, value;
        ~Turn() {
            key = Ref{};
            value = Ref{};
            item = Ref{};
        }
    };
    for (std::int64_t i = 0;; ++i) {
        Turn turn;
        turn.item = for_next(it.get());
        if (is_end(turn.item)) break;
        Obj item = turn.item.get();
        // PySequence_Fast(item, "object is not iterable"): an exact list or tuple as it is; of anything else an iterator,
        // and PySequence_List of that iterator, which asks it for an iterator again and for its hint, and whose list goes
        // (from the last) before the iterator when a __next__ raises. The note is _PyErr_FormatNote's
        const std::vector<Obj>* fast = is_exact_tuple(item) ? &static_cast<Tuple*>(item.object())->items
                                       : is_exact_list(item) ? &static_cast<List*>(item.object())->items : nullptr;
        if (fast == nullptr) {
            Ref pair;
            try {
                pair = iter(item);
            } catch (const PyError& e) {
                if (!isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
                Ref msg = str_new("object is not iterable");
                Ref exc = invoke(Obj::of(exception_class("TypeError")), {msg.get()});
                Ref note = str_new("Cannot convert dictionary update sequence element #" + std::to_string(i) + " to a sequence");
                Ref notes = list_new({note.get()});
                setattr(exc.get(), BELLA_NAME("__notes__"), notes.get());
                raise(exc.get());
            }
            Ref made = list_new({});
            list_extend(made.get(), pair.get());
            turn.fast = std::move(made);
            fast = &static_cast<List*>(turn.fast.get().object())->items;
        }
        if (fast->size() != 2)
            raise_new("ValueError", "dictionary update sequence element #" + std::to_string(i) + " has length " +
                                        std::to_string(fast->size()) + "; 2 is required");
        turn.key = Ref::share((*fast)[0]);
        turn.value = Ref::share((*fast)[1]);
        dict_set(d, turn.key.get(), turn.value.get());
        turn.key = Ref{};
        turn.value = Ref{};
        turn.fast = Ref{};
    }
}

namespace {
Ref dict_update_m(Obj self, Args a) {           // dict_update_arg, then the keywords
    if (a.npos > 1) raise_new("TypeError", "update expected at most 1 argument, got " + std::to_string(a.npos));
    Dict* d = dict_self(self);
    if (a.npos == 1) dict_update_arg(self, a.pos(0));
    for (std::size_t i = 0; i < a.nkw; ++i) dict_set(d, Obj::of(a.kwnames[i]), a.kw(i));
    return none_ref();
}
// _PyDict_FromKeys, for dict and for frozendict. A class that makes a frozendict gets a copy filled
// and called with it, since what it made cannot be changed: cls(fd)
Ref fromkeys_impl(Obj cls, Args a) {
    Obj value = a.npos > 1 ? a.pos(1) : None(), src = a.pos(0);
    Ref out;
    bool need_copy = false;
    if (cls == Obj::of(types().frozendict)) {
        out = frozendict_empty(types().frozendict);
    } else {
        out = invoke(cls, {});
        if (is_frozendict(out.get())) {
            need_copy = true;
            Ref copy = frozendict_empty(types().frozendict);
            dict_update_arg(copy.get(), out.get());
            out = std::move(copy);
        }
    }
    auto done = [&]() -> Ref { return need_copy ? invoke(cls, {out.get()}) : std::move(out); };
    if (!is_exact_dict(out.get()) && !is_exact_frozendict(out.get())) {   // a subclass's: PyObject_SetItem
        Ref it = iter(src);
        for (Ref k = for_next(it.get()); !is_end(k); k = next_after(k, it.get())) setitem(out.get(), k.get(), value);
        return out;
    }
    auto* d = static_cast<Dict*>(out.get().object());
    // dict_dict_fromkeys and dict_set_fromkeys: an exact dict's or set's keys with their stored
    // hashes, after one resize, read from the live table; anything else is iterated and hashed
    if (is_kind(src, Kind::Dict) && !is_subclass_instance(src)) {
        auto* from = static_cast<Dict*>(src.object());
        dict_resize_estimate(d, std::max(from->used, dict_usable(d)), from->general);
        for (std::size_t pos = 0; pos < from->entries.size(); ++pos) {
            if (from->entries[pos].key.is_unset()) continue;
            std::int64_t hash = from->entries[pos].hash;
            Ref k = Ref::share(from->entries[pos].key);
            dict_set_hashed(d, k.get(), hash, value);
        }
        return done();
    }
    if (is_kind(src, Kind::Set) && !is_subclass_instance(src)) {   // PyAnySet_CheckExact
        auto* from = static_cast<SetObject*>(src.object());
        dict_resize_estimate(d, std::max(from->used, dict_usable(d)), true);
        for (std::size_t pos = 0; pos < from->table.size(); ++pos) {
            if (from->table[pos].key.is_unset()) continue;
            std::int64_t hash = from->table[pos].hash;
            Ref k = Ref::share(from->table[pos].key);
            dict_set_hashed(d, k.get(), hash, value);
        }
        return done();
    }
    Ref it = iter(src);
    for (;;) {
        Ref k = for_next(it.get());
        if (is_end(k)) break;
        dict_set(d, k.get(), value);
    }
    return done();
}
Ref dict_fromkeys_m(Obj cls, Args a) {          // a classmethod: cls is dict or a subclass
    clinic(a, "fromkeys", "dict.fromkeys", 1, 2);
    return fromkeys_impl(cls, a);
}
Ref frozendict_fromkeys_m(Obj cls, Args a) {
    clinic(a, "fromkeys", "frozendict.fromkeys", 1, 2);
    return fromkeys_impl(cls, a);
}

Ref b_iter(Obj, Args a) {
    clinic(a, "iter", "iter", 1, 2);
    if (a.npos == 2) {
        if (!is_callable(a.pos(0))) raise_new("TypeError", "iter(v, w): v must be callable");
        return own(new CallableIteratorObject(a.pos(0), a.pos(1)));
    }
    return iter(a.pos(0));
}
Ref b_next(Obj, Args a) {
    clinic(a, "next", "next", 1, 2);
    if (Obj it = a.pos(0); it.is_object() && own_iternext_kind(it.object()->kind) && !(is_subclass_instance(it) && overrides_builtin(it, "__next__"))) {
        // builtin_next: tp_iternext; NULL with no error is the end, and with a StopIteration set it is the iterator's own
        if (a.npos < 2) {
            Ref v = own_iternext(it);
            if (!is_end(v)) return v;
            Ref exc = invoke(Obj::of(exception_class("StopIteration")), {});
            raise(exc.get());
        }
        Ref v;
        try {
            v = own_iternext(it);
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("StopIteration"))) rethrow(e);
            return Ref::share(a.pos(1));
        }
        return is_end(v) ? Ref::share(a.pos(1)) : v;
    }
    if (!is_kind(a.pos(0), Kind::Iterator)) {    // builtin_next: the __next__ the type has, even None
        if (type_lookup(type_of(a.pos(0)), BELLA_NAME("__next__")).is_unset())
            raise_new("TypeError", "'" + name_cut(type_of(a.pos(0))->name, 200) + "' object is not an iterator");
        try {
            return call_special(a.pos(0), "__next__", {});
        } catch (const PyError& e) {
            if (a.npos < 2 || !isinstance(e.exc.get(), exception_class("StopIteration"))) rethrow(e);
            return Ref::share(a.pos(1));
        }
    }
    Ref v = for_next(a.pos(0));
    if (!is_end(v)) return v;
    if (a.npos > 1) return Ref::share(a.pos(1));
    Ref exc = invoke(Obj::of(exception_class("StopIteration")), {});
    raise(exc.get());
}
Ref b_hash(Obj, Args a) {
    onearg(a, "hash");
    return int_from_i64(hash_of(a.pos(0)));
}
Ref b_abs(Obj, Args a) {                      // PyNumber_Absolute: the int's own, else __abs__ (A9-22)
    onearg(a, "abs");
    Obj v = a.pos(0);
    if (v.is_small()) return v.small_value() < 0 ? unary_neg(v) : Ref::share(v);
    if (is_kind(v, Kind::Bool)) return Ref::steal(Obj::small(static_cast<BoolObject*>(v.object())->value ? 1 : 0));
    if (is_kind(v, Kind::BigInt) || (is_kind(v, Kind::IntInstance) && !overrides_builtin(v, "__abs__"))) return big_absolute(v);   // an int subclass: int's abs, as an exact int
    bool has = false;
    Ref r = call_special(v, "__abs__", {}, &has);
    if (has) return r;
    raise_new("TypeError", "bad operand type for abs(): '" + name_cut(type_of(v)->name, 200) + "'");
}
Ref sys_exception(Obj, Args a) {                  // sys_exception_impl: what is being handled, innermost first
    noargs(a, "sys.exception");
    const auto& stack = handled_exceptions();
    return stack.empty() ? none_ref() : Ref::share(stack.back());
}
Ref sys_getframe(Obj, Args) {                     // sys._getframe: there, as in CPython; a frame object is E-02's
    throw NotImplemented("sys._getframe (a frame object: frame introspection, E-02)");
}
Ref sys_exc_info(Obj, Args a) {                   // sys_exc_info_impl: (type, value, traceback)
    noargs(a, "sys.exc_info");
    const auto& stack = handled_exceptions();
    if (stack.empty()) return tuple_new({None(), None(), None()});
    Obj exc = stack.back();
    Ref tb = exception_traceback_get(exc);        // PyException_GetTraceback: the exception's own, whatever its class defines
    return tuple_new({Obj::of(type_of(exc)), exc, tb.get()});
}
void print_traceback(Obj exc);
// Python/errors.c's UnraisableHookArgs, the structseq sys.unraisablehook is called with: made by the prelude at start-up
// (bootstrap.py's _bella_sys_surface), kept here since no module holds it
Ref& unraisable_args_type() {
    static Ref type;
    return type;
}
void write_unraisable(Obj type, Obj value, Obj tb, Obj message, Obj object);
Ref sys_unraisablehook(Obj, Args a) {             // sys_unraisablehook: the default hook, which takes that type alone (METH_O)
    onearg(a, "sys.unraisablehook");
    Obj given = a.pos(0);
    Obj wanted = unraisable_args_type().get();
    if (wanted.is_unset() || !given.is_object() || Obj::of(type_of(given)) != wanted)
        raise_new("TypeError", "sys.unraisablehook argument type must be UnraisableHookArgs");
    auto& items = static_cast<Tuple*>(given.object())->items;
    write_unraisable(items[0], items[1], items[2], items[3], items[4]);
    return none_ref();
}
Ref display_invalid_exception(Obj value);
Ref sys_excepthook(Obj, Args a) {                 // sys_excepthook_impl: PyErr_Display on stderr, for an exception with its traceback
    clinic(a, "excepthook", "sys.excepthook", 3, 3);
    Obj value = a.pos(1);
    if (!is_kind(value, Kind::Instance) || !is_subclass(type_of(value), exception_class("BaseException")))
        return display_invalid_exception(value);
    Obj tb = a.pos(2);                           // _PyErr_Display: a traceback given for a value that has none becomes the value's
    if (is_kind(tb, Kind::Traceback) && traceback_of(value).is_unset()) set_exception_field(value, "__traceback__", tb);
    print_traceback(value);
    return none_ref();
}
// sys.get_lazy_imports and get_lazy_imports_filter (Python/sysmodule.c): the mode D-18 fixes at "normal", and no filter,
// which only sys.set_lazy_imports_filter sets (E-04): CPython's answers here (Question 64, RL-1093)
Ref sys_get_lazy_imports(Obj, Args a) {
    noargs(a, "sys.get_lazy_imports");
    return Ref::share(Obj::of(BELLA_NAME("normal")));
}
Ref sys_get_lazy_imports_filter(Obj, Args a) {
    noargs(a, "sys.get_lazy_imports_filter");
    return none_ref();
}
// Python/sysmodule.c and ceval.c. Two roots on the interpreter's sole
// thread. The struct sequence type itself belongs to no module.
struct AsyncGenHooks {
    Ref type, firstiter, finalizer;
};
AsyncGenHooks& asyncgen_hooks() {
    static AsyncGenHooks hooks;
    return hooks;
}
Ref sys_get_asyncgen_hooks(Obj, Args a) {
    noargs(a, "sys.get_asyncgen_hooks");
    auto& hooks = asyncgen_hooks();
    auto field = [](Obj v) { return v.is_unset() ? None() : v; };
    Ref items = list_new({field(hooks.firstiter.get()), field(hooks.finalizer.get())});
    Ref past = list_new({});
    Obj args[] = {hooks.type.get(), items.get(), past.get()};
    return i_bella_structseq_make({}, {args, 3});
}
Ref sys_set_asyncgen_hooks(Obj, Args a) {
    // PyArg_ParseTupleAndKeywords("|OO"): the format supplies no function name.
    if (a.npos + a.nkw > 2)
        raise_new("TypeError", std::string("function takes at most 2 ") + (a.npos ? "" : "keyword ") +
                               "arguments (" + std::to_string(a.npos + a.nkw) + " given)");
    Obj first = a.npos ? a.pos(0) : Obj{};
    Obj final = a.npos > 1 ? a.pos(1) : Obj{};
    for (std::size_t i = 0; i < a.nkw; ++i) {
        const auto& key = a.kwnames[i]->text;
        if (key == "firstiter") {
            if (a.npos) raise_new("TypeError", "argument for function given by name ('firstiter') and position (1)");
            first = a.kw(i);
        } else if (key == "finalizer") {
            final = a.kw(i);
        } else {
            auto hint = keyword_suggestion(key, {"firstiter", "finalizer"});
            raise_new("TypeError", "this function got an unexpected keyword argument '" + key + "'" +
                                   (hint.empty() ? "" : ". Did you mean '" + hint + "'?"));
        }
    }
    auto validate = [](Obj v, const char* name) {
        if (!v.is_unset() && v != None() && !is_callable(v))
            raise_new("TypeError", std::string("callable ") + name + " expected, got " + name_cut(type_of(v)->name, 50));
    };
    validate(final, "finalizer");
    validate(first, "firstiter");
    // Either release can reenter set_asyncgen_hooks. Publish each new
    // value before releasing its predecessor, finalizer first.
    auto& hooks = asyncgen_hooks();
    if (!final.is_unset()) hooks.finalizer = final == None() ? Ref{} : Ref::share(final);
    if (!first.is_unset()) hooks.firstiter = first == None() ? Ref{} : Ref::share(first);
    return none_ref();
}
Ref sys_getrecursionlimit(Obj, Args a) {
    noargs(a, "sys.getrecursionlimit");
    return int_from_i64(recursion_limit());
}
Ref sys_setrecursionlimit(Obj, Args a) {          // sys_setrecursionlimit_impl
    onearg(a, "sys.setrecursionlimit");
    Ref index = int_index_of(a.pos(0));
    std::int64_t limit = 0;
    if (!int_fits_i64(index.get(), limit) || limit > INT32_MAX || limit < INT32_MIN) raise_new("OverflowError", "Python int too large to convert to C int");
    if (limit < 1) raise_new("ValueError", "recursion limit must be greater or equal than 1");
    if (recursion_depth() >= limit)
        raise_new("RecursionError", "cannot set the recursion limit to " + std::to_string(limit) + " at the recursion depth " + std::to_string(recursion_depth()) + ": the limit is too low");
    recursion_limit() = static_cast<int>(limit);
    return none_ref();
}
double& switch_interval() {
    static double value = 0.005;
    return value;
}
Ref sys_getswitchinterval(Obj, Args a) {
    noargs(a, "sys.getswitchinterval");
    return float_ref(switch_interval());
}
Ref sys_setswitchinterval(Obj, Args a) {          // sys_setswitchinterval_impl: nothing switches yet, and the value is kept
    onearg(a, "sys.setswitchinterval");
    double interval = float_as_double(a.pos(0));
    if (interval <= 0.0) raise_new("ValueError", "switch interval must be strictly positive");
    switch_interval() = interval;
    return none_ref();
}
bool& finalizing() {                             // _Py_IsInterpreterFinalizing: from the end of the pre-finalization calls on
    static bool on = false;
    return on;
}
Ref sys_is_finalizing(Obj, Args a) {
    noargs(a, "sys.is_finalizing");
    return Ref::steal(boolean(finalizing()));
}
Ref sys_getdefaultencoding(Obj, Args a) {
    noargs(a, "sys.getdefaultencoding");
    return Ref::share(Obj::of(BELLA_NAME("utf-8")));
}
Ref sys_getsizeof(Obj, Args a) {                  // sys_getsizeof, _PySys_GetSizeOf: the value is the runtime's own (the specification's "unobservable value")
    if (a.npos + a.nkw == 0) raise_new("TypeError", "getsizeof() missing required argument 'object' (pos 1)");
    if (a.npos + a.nkw > 2) raise_new("TypeError", "getsizeof() takes at most 2 arguments (" + std::to_string(a.npos + a.nkw) + " given)");
    Obj object = a.npos > 0 ? a.pos(0) : Obj{}, fallback = a.npos > 1 ? a.pos(1) : Obj{};
    bool twice = false;                          // `object` by name beside a position: refused after the missing check (RL-965)
    for (std::size_t k = 0; k < a.nkw; ++k) {
        const std::string& name = a.kwnames[k]->text;
        if (name == "object") {
            if (a.npos > 0) twice = true;
            else object = a.kw(k);
        } else if (name == "default") fallback = a.kw(k);
    }
    if (object.is_unset()) raise_new("TypeError", "getsizeof() missing required argument 'object' (pos 1)");
    if (twice) raise_new("TypeError", "argument for getsizeof() given by name ('object') and position (1)");
    for (std::size_t k = 0; k < a.nkw; ++k)
        if (a.kwnames[k]->text != "object" && a.kwnames[k]->text != "default") unexpected_keyword("getsizeof()", a.kwnames[k], {"object", "default"});
    try {
        bool has = false;
        Ref size = call_special(object, "__sizeof__", {}, &has);
        if (!has) raise_new("TypeError", "Type " + name_cut(type_of(object)->name, 100) + " doesn't define __sizeof__");
        if (!is_int(size.get())) raise_new("TypeError", "an integer is required");   // PyLong_AsSsize_t
        std::int64_t fits = 0;
        if (!int_fits_i64(size.get(), fits)) raise_new("OverflowError", "Python int too large to convert to C ssize_t");
        if (fits < 0) raise_new("ValueError", "__sizeof__() should return >= 0");
        return int_from_i64(fits);               // PyLong_FromSize_t of the size and the pre-header: the runtime puts none before an object
    } catch (const PyError& e) {                 // a TypeError, when a default was given, is the default
        if (fallback.is_unset() || !isinstance(e.exc.get(), exception_class("TypeError"))) rethrow(e);
    }
    return Ref::share(fallback);
}
Ref sys_audit(Obj, Args a) {                      // sys_audit: no hook can be added yet (sys.addaudithook stops by name), so no event is looked at
    if (a.nkw != 0) raise_new("TypeError", "sys.audit() takes no keyword arguments");
    if (a.npos == 0) raise_new("TypeError", "audit expected at least 1 argument, got 0");
    const Str* event = as_str(a.pos(0));
    if (event == nullptr) raise_new("TypeError", "audit() argument 1 must be str, not " + bad_argument_type(a.pos(0)));
    Ref encode = getattr(a.pos(0), BELLA_NAME("encode"));    // the argument's conversion: a surrogate fails it
    invoke(encode.get(), {});
    if (event->text.find('\0') != std::string::npos) raise_new("ValueError", "embedded null character");
    return none_ref();
}
// ---- the hooks, the facts of the build and the threads' exceptions (Question 76: A; case C-7-93 to C-7-95) ----
namespace {
// PyFile_WriteObject: the stream's write looked up first, then repr() or str() of the value, which is what write is given
// PyFile_WriteObject: the file's write looked up, then str() or repr() of the value, then the call; the text and the writer let
// go of before the result
void write_object(Obj value, Obj file, bool raw) {
    Ref write = getattr(file, BELLA_NAME("write"));
    Ref text = raw ? str_of(value) : repr_of(value);
    Ref done = invoke(write.get(), {text.get()});
    text = Ref{};
    write = Ref{};
}
// sys_displayhook_unencodable: the repr made again, encoded in the stream's encoding with backslashreplace, and handed to the
// stream's buffer, or, where it has none, decoded again and written to the stream
void display_unencodable(Obj out, Obj value) {
    Ref encoding = getattr(out, BELLA_NAME("encoding"));
    if (as_str(encoding.get()) == nullptr) raise_new("TypeError", "bad argument type for built-in operation");   // PyUnicode_AsUTF8
    Ref text = repr_of(value);
    Ref encode = getattr(text.get(), BELLA_NAME("encode"));
    Ref replace = str_new("backslashreplace");
    Ref encoded = invoke(encode.get(), {encoding.get(), replace.get()});
    Ref buffer = optional_getattr(out, BELLA_NAME("buffer"));
    if (!buffer.get().is_unset()) {
        Ref write = getattr(buffer.get(), BELLA_NAME("write"));
        Ref done = invoke(write.get(), {encoded.get()});
        return;
    }
    Ref decode = getattr(encoded.get(), BELLA_NAME("decode"));
    Ref strict = str_new("strict");
    Ref escaped = invoke(decode.get(), {encoding.get(), strict.get()});
    write_object(escaped.get(), out, true);
}
// builtin_print and its clinic parser (D15): the objects by position; sep, end, file and flush by keyword only, an unknown one
// named with its suggestion; flush's truth taken by the parser, before anything else. Then builtin_print_impl: the file
// (sys.stdout from sys's dict: "lost sys.stdout" when it has none, nothing at all when it is None), sep and end checked
// (PyUnicode_Check; the message has the type's tp_name, %.200s), each object written by PyFile_WriteObject (the write looked up
// each time), " " and "\n" written for a separator and an end not given (PyFile_WriteString), then the file's flush
// builtin___build_class__, called directly: a class statement is compiled, and this is the name LOAD_BUILD_CLASS finds (E-01)
Ref b_build_class(Obj, Args) {
    throw NotImplemented("builtins.__build_class__ (builtins.__build_class__ called directly: a class statement is compiled, E-01)");
}
Ref b_print(Obj, Args a) {
    Obj given[4] = {};                           // sep, end, file, flush
    if (a.nkw != 0) {
        static const std::vector<std::string> names{"sep", "end", "file", "flush"};
        std::size_t found = 0;
        for (std::size_t i = 0; i < a.nkw; ++i)
            for (std::size_t j = 0; j < names.size(); ++j)
                if (a.kwnames[i]->text == names[j]) { given[j] = a.kw(i); ++found; break; }
        if (found < a.nkw)                       // error_unexpected_keyword_arg: the first keyword it does not know
            for (std::size_t i = 0; i < a.nkw; ++i) {
                const std::string& keyword = a.kwnames[i]->text;
                if (std::find(names.begin(), names.end(), keyword) != names.end()) continue;
                std::string suggestion = keyword_suggestion(keyword, names);
                raise_new("TypeError", "print() got an unexpected keyword argument '" + keyword + "'" +
                                           (suggestion.empty() ? "" : ". Did you mean '" + suggestion + "'?"));
            }
    }
    const bool flush = !given[3].is_unset() && truth(given[3]);
    Obj sep = given[0].is_unset() || given[0] == None() ? Obj{} : given[0];
    Obj end = given[1].is_unset() || given[1] == None() ? Obj{} : given[1];
    Ref file;
    if (given[2].is_unset() || given[2] == None()) {
        Obj out = std_stream("stdout");
        if (out.is_unset()) raise_new("RuntimeError", "lost sys.stdout");
        if (out == None()) return none_ref();    // sys.stdout may be None when FILE* stdout isn't connected
        file = Ref::share(out);
    } else {
        file = Ref::share(given[2]);
    }
    auto tp_name = [](Obj v) { return name_cut(type_of(v)->name, 200); };
    if (!sep.is_unset() && !is_subclass(type_of(sep), types().str))
        raise_new("TypeError", "sep must be None or a string, not " + tp_name(sep));
    if (!end.is_unset() && !is_subclass(type_of(end), types().str))
        raise_new("TypeError", "end must be None or a string, not " + tp_name(end));
    for (std::size_t i = 0; i < a.npos; ++i) {
        if (i > 0) write_object(sep.is_unset() ? Obj::of(BELLA_NAME(" ")) : sep, file.get(), true);
        write_object(a.pos(i), file.get(), true);
    }
    write_object(end.is_unset() ? Obj::of(BELLA_NAME("\n")) : end, file.get(), true);
    if (flush) {                                 // _PyFile_Flush
        Ref method = getattr(file.get(), BELLA_NAME("flush"));
        Ref done = invoke(method.get(), {});
    }
    return none_ref();
}
}  // namespace
// sys_displayhook: the builtins module sys.modules holds, or "lost builtins module", None or not; nothing for None; for anything
// else `_` is None first (a repr that reads it finds no older value), the repr and a newline go to sys.stdout ("lost sys.stdout"
// when sys has none or None), and `_` is the value. A repr the stream cannot encode goes as display_unencodable says, the error
// let go of first
Ref sys_displayhook(Obj, Args a) {
    onearg(a, "sys.displayhook");
    Ref builtins = Ref::share(dict_get(sys_modules(), Obj::of(BELLA_NAME("builtins"))));
    if (builtins.get().is_unset()) raise_new("RuntimeError", "lost builtins module");
    Obj value = a.pos(0);
    if (value == None()) return none_ref();
    setattr(builtins.get(), BELLA_NAME("_"), None());
    Obj out = std_stream("stdout");
    if (out.is_unset() || out == None()) raise_new("RuntimeError", "lost sys.stdout");
    Ref held = Ref::share(out);
    bool unencodable = false;
    try {
        write_object(value, out, false);
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("UnicodeEncodeError"))) rethrow(e);
        unencodable = true;
    }
    if (unencodable) display_unencodable(out, value);
    Ref newline = str_new("\n");
    write_object(newline.get(), out, true);
    setattr(builtins.get(), BELLA_NAME("_"), value);
    return none_ref();
}
// sys_breakpointhook where pdb cannot be imported (D-11): nothing under PYTHONBREAKPOINT=0, CPython's warning for a hook it
// cannot import otherwise, and the program goes on. A hook PYTHONBREAKPOINT names is an import by a computed name: it stops
// by name. breakpoint() (runtime/prelude/builtins.py) calls whatever sys.breakpointhook is
Ref sys_breakpointhook(Obj, Args) {
    const char* named = std::getenv("PYTHONBREAKPOINT");   // Py_GETENV: the process's environment as it is now
    std::string_view env = named == nullptr ? std::string_view{} : std::string_view(named);
    if (env == "0") return none_ref();
    if (!env.empty()) throw NotImplemented("breakpoint() with PYTHONBREAKPOINT naming a hook (" + std::string(env) + ": an import by a computed name)");
    runtime_warn("RuntimeWarning", "Ignoring unimportable $PYTHONBREAKPOINT: \"pdb.set_trace\"");
    return none_ref();
}
// _PyThread_CurrentExceptions: each thread's identifier to what it handles (_PyErr_GetTopmostException), None for nothing; a
// program has one thread
Ref sys_current_exceptions(Obj, Args a) {
    noargs(a, "sys._current_exceptions");
    Ref out = dict_new();
    Ref ident = int_from_i64(static_cast<std::int64_t>(pthread_self()));   // threading.get_ident()'s
    const auto& stack = handled_exceptions();
    dict_set(static_cast<Dict*>(out.get().object()), ident.get(), stack.empty() ? None() : stack.back());
    return out;
}
Ref sys_is_gil_enabled(Obj, Args a) {             // a build with the GIL, as the pin's is
    noargs(a, "sys._is_gil_enabled");
    return Ref::steal(boolean(true));
}
namespace {
int& dlopen_flags() {                            // interp->dlopenflags: RTLD_NOW, as _PyInterpreterState_New sets it
    static int flags = RTLD_NOW;
    return flags;
}
}  // namespace
// No extension module is ever loaded (the closed world): the flags are kept for getdlopenflags, which is all that reads them
Ref sys_getdlopenflags(Obj, Args a) {
    noargs(a, "sys.getdlopenflags");
    return int_from_i64(dlopen_flags());
}
Ref sys_setdlopenflags(Obj, Args a) {
    onearg(a, "sys.setdlopenflags");
    dlopen_flags() = c_int_arg(a.pos(0));
    return none_ref();
}
// sys._jit's three questions: the runtime has no JIT, so none is available, enabled or running
Ref jit_is_available(Obj, Args a) {
    noargs(a, "sys._jit.is_available");
    return Ref::steal(boolean(false));
}
Ref jit_is_enabled(Obj, Args a) {
    noargs(a, "sys._jit.is_enabled");
    return Ref::steal(boolean(false));
}
Ref jit_is_active(Obj, Args a) {
    noargs(a, "sys._jit.is_active");
    return Ref::steal(boolean(false));
}
Ref sys_get_cpu_count_config(Obj, Args a) {       // config->cpu_count: PYTHON_CPU_COUNT as it was at the start, -1 without it
    noargs(a, "sys._get_cpu_count_config");
    return int_from_i64(start_up().cpu_count);
}
// _PySys_SetFlagObj: a new flags object with every field of sys.flags but the one, put in its place. What the program kept of
// the old one says what it said. The fields are read as C reads them, by their place in the object, so a sys.flags that is
// no longer the runtime's own has no answer here
ClassObject*& sys_flags_class() {
    static ClassObject* cls = nullptr;
    return cls;
}
Ref sys_getfilesystemencoding(Obj, Args a) {      // UTF-8 mode, as PEP 686 has it for the pin: no locale changes it here
    noargs(a, "sys.getfilesystemencoding");
    return Ref::share(Obj::of(BELLA_NAME("utf-8")));
}
Ref sys_getfilesystemencodeerrors(Obj, Args a) {
    noargs(a, "sys.getfilesystemencodeerrors");
    return Ref::share(Obj::of(BELLA_NAME("surrogateescape")));
}
Ref sys_intern(Obj, Args a) {                     // sys_intern_impl: the str every equal one gives; a str subclass's cannot be
    onearg(a, "sys.intern");
    const Str* s = as_str(a.pos(0));
    if (s == nullptr) raise_new("TypeError", "intern() argument must be str, not " + bad_argument_type(a.pos(0)));
    if (!is_exact_str(a.pos(0))) raise_new("TypeError", "can't intern " + name_cut(type_of(a.pos(0))->name, 400));
    return Ref::share(Obj::of(intern(std::string_view(s->text))));
}
}  // namespace
// The already loaded callable, even if a global or builtin has been rebound.
bool is_builtin_abs(Obj f) {
    if (!is_kind(f, Kind::Builtin)) return false;
    auto* b = static_cast<Builtin*>(f.object());
    return b->fn == b_abs && b->binding == Binding::Function && b->written.get().is_unset();
}
// the module of the function that called: sentinelobject.c's caller(); the prelude has no frames of CPython's
void module_started(Module* m) {
    if (runtime_namespace(m)) return;            // a prelude names itself as its C module on its first line: no program's frame
    Obj name = dict_get(m->dict, Obj::of(BELLA_NAME("__name__")));
    m->start_name = name.is_unset() ? Ref{} : Ref::share(name);
}
// The frame has its module, not its function: a function's __module__ is its module's __name__ as it was when the function was
// made, which the module's __name__ now is unless the module rebound it since its body began; then it stops (RL-1165)
void refuse_rebound_module_name(const Module* m, Obj name, const char* who) {
    Obj own = m->start_name.get();
    if (own.is_unset() || as_str(own) == nullptr) return;
    if (name.is_unset() || as_str(name) == nullptr || name_arg(name)->text != name_arg(own)->text)
        throw NotImplemented(std::string(who) + " in a module whose __name__ was rebound (a function's __module__ is the name it was made under)");
}
Ref i_bella_caller_module(Obj, Args) {
    detail::FrameRecord* f = detail::current_frame();
    while (f != nullptr && !f->code->shown) f = f->caller;
    if (f == nullptr) return none_ref();
    if (f->code->module_rebound) throw NotImplemented("sentinel() in a function whose __module__ was rebound");
    Obj name = dict_get(f->module->dict, Obj::of(BELLA_NAME("__name__")));
    refuse_rebound_module_name(f->module, name, "sentinel()");
    return name.is_unset() ? none_ref() : Ref::share(name);
}
namespace {
[[noreturn, gnu::cold, gnu::noinline]] void frame_module_arguments(Args a) {
    if (a.npos + a.nkw > 1)
        raise_new("TypeError", std::string("_getframemodulename() takes at most 1 ") + (a.npos ? "" : "keyword ") +
                               "argument (" + std::to_string(a.npos + a.nkw) + " given)");
    unexpected_keyword("_getframemodulename()", a.kwnames[0], {"depth"});
}
Ref sys_getframemodulename(Obj, Args a) {         // sys__getframemodulename_impl: the function's __module__ at that depth
    if (a.npos + a.nkw > 1) frame_module_arguments(a);
    Obj depth_arg = a.npos == 1 ? a.pos(0) : a.nkw == 1 ? a.kw(0) : Obj::small(0);
    if (a.nkw == 1 && a.kwnames[0]->text != "depth") frame_module_arguments(a);
    std::int64_t depth = clipped_index(depth_arg);
    detail::FrameRecord* f = detail::current_frame();
    while (f != nullptr && !f->code->shown) f = f->caller;
    while (f != nullptr && depth-- > 0) {
        f = f->caller;
        while (f != nullptr && !f->code->shown) f = f->caller;
    }
    if (f == nullptr) return none_ref();
    if (f->code->module_rebound) throw NotImplemented("sys._getframemodulename of a frame whose function's __module__ was rebound");
    Obj name = dict_get(f->module->dict, Obj::of(BELLA_NAME("__name__")));
    refuse_rebound_module_name(f->module, name, "sys._getframemodulename");
    return name.is_unset() ? none_ref() : Ref::share(name);
}
}  // namespace
void init_asyncgen_hooks(AsyncGenerator* g) {
    // async_gen_init_hooks: a recursive call or a retry after an exception
    // must find the generator initialized with the original finalizer.
    g->hooks_inited = true;
    auto& hooks = asyncgen_hooks();
    g->finalizer = hooks.finalizer;
    Ref first = hooks.firstiter;
    if (!first.get().is_unset()) {
        Ref result = invoke(first.get(), {Obj::of(g)});
        first = Ref{};                           // before the result, even if the hook replaced itself
    }
}
bool is_callable(Obj v) {                        // PyCallable_Check: tp_call, which slot_tp_call fills for a class that defines __call__
    Kind k = v.is_object() ? v.object()->kind : Kind::Bool;
    bool yes = k == Kind::PyFunction || k == Kind::Builtin || k == Kind::Method || k == Kind::Class || k == Kind::Function;
    if (k == Kind::Instance || (!yes && is_subclass_instance(v))) yes = v.object()->cls->has(BELLA_NAME("__call__"));   // a built-in's subclass too
    return yes;
}
namespace {
Ref b_callable(Obj, Args a) {
    onearg(a, "callable");
    return Ref::steal(boolean(is_callable(a.pos(0))));
}
Ref b_ord(Obj, Args a) {
    onearg(a, "ord");
    if (is_bytes_like(a.pos(0))) {
        const std::string& b = bytes_data(a.pos(0));
        if (b.size() != 1) raise_new("TypeError", "ord() expected a character, but string of length " + std::to_string(b.size()) + " found");
        return Ref::steal(Obj::small(static_cast<unsigned char>(b[0])));
    }
    const Str* s = as_str(a.pos(0));
    if (s == nullptr) raise_new("TypeError", "ord() expected string of length 1, but " + name_cut(type_of(a.pos(0))->name, 200) + " found");
    if (s->length != 1)
        raise_new("TypeError", "ord() expected a character, but string of length " + std::to_string(s->length) + " found");
    return Ref::steal(Obj::small(static_cast<std::int64_t>(s->at(0))));
}
Ref b_chr(Obj, Args a) {
    onearg(a, "chr");
    Ref value = int_index_of(a.pos(0));          // PyLong_AsLongAndOverflow: an int, a bool, or __index__
    std::int64_t c;
    if (!int_fits_i64(value.get(), c) || c < 0 || c > 0x10FFFF) raise_new("ValueError", "chr() arg not in range(0x110000)");
    return str_from_codepoint(static_cast<char32_t>(c));
}

// constructors of the C++ types
Ref c_str(Obj, Args a) {                         // unicode_new_impl
    if (a.nkw == 0 && a.npos > 3) raise_new("TypeError", "str expected at most 3 arguments, got " + std::to_string(a.npos));   // unicode_vectorcall
    if (a.npos + a.nkw > 3) raise_new("TypeError", std::string("str() takes at most 3 ") + (a.npos == 0 ? "keyword " : "") + "arguments (" + std::to_string(a.npos + a.nkw) + " given)");   // unicode_new, past it
    Obj x = a.npos > 0 ? a.pos(0) : Obj{}, encoding = a.npos > 1 ? a.pos(1) : Obj{}, errors = a.npos > 2 ? a.pos(2) : Obj{};
    for (std::size_t k = 0; k < a.nkw; ++k) {
        const Str* name = a.kwnames[k];
        Obj* slot = kw_is(name, BELLA_NAME("object")) ? &x : kw_is(name, BELLA_NAME("encoding")) ? &encoding : kw_is(name, BELLA_NAME("errors")) ? &errors : nullptr;
        if (slot == nullptr) unexpected_keyword("str()", name, {"object", "encoding", "errors"});
        if (!slot->is_unset())
            raise_new("TypeError", "argument for str() given by name ('" + name->text + "') and position (" +
                                       std::to_string(kw_is(name, BELLA_NAME("object")) ? 1 : kw_is(name, BELLA_NAME("encoding")) ? 2 : 3) + ")");
        *slot = a.kw(k);
    }
    if (!encoding.is_unset() && as_str(encoding) == nullptr)
        raise_new("TypeError", "str() argument 'encoding' must be str, not " + (a.nkw ? bad_argument_type(encoding) : fully_qualified_name(type_of(encoding))));
    if (!errors.is_unset() && as_str(errors) == nullptr)
        raise_new("TypeError", "str() argument 'errors' must be str, not " + (a.nkw ? bad_argument_type(errors) : fully_qualified_name(type_of(errors))));
    if (x.is_unset()) return str_new("");
    if (encoding.is_unset() && errors.is_unset()) return str_of(x);
    if (as_str(x) != nullptr) raise_new("TypeError", "decoding str is not supported");
    return str_from_bytes(x, encoding, errors);
}
Ref c_bool(Obj, Args a) {
    clinic(a, "bool", "bool", 0, 1);
    return Ref::steal(boolean(a.npos == 1 && truth(a.pos(0))));
}
Ref c_range(Obj, Args a);
// range.__new__ as tp_new_wrapper makes it of range_new: the type checked, then range's own arguments (no keywords)
Ref range_new_m(Obj self, Args a) {
    new_wrapper_class(a, static_cast<ClassObject*>(self.object()));
    return c_range(Obj{}, Args{a.data + 1, a.npos - 1, a.kwnames, a.nkw});
}
Ref c_range(Obj, Args a) {
    clinic(a, "range", "range", 1, 3);
    // range_from_array: PyNumber_Index on start, stop, step in that order
    Ref start = a.npos == 1 ? Ref::steal(Obj::small(0)) : int_index_of(a.pos(0));
    Ref stop = int_index_of(a.pos(a.npos == 1 ? 0 : 1));
    Ref step = a.npos == 3 ? int_index_of(a.pos(2)) : Ref::steal(Obj::small(1));
    return range_from_ints(start.get(), stop.get(), step.get());
}
Ref c_tuple(Obj, Args a) {
    clinic(a, "tuple", "tuple", 0, 1);
    if (a.npos == 0) return tuple_new({});
    return sequence_tuple(a.pos(0));
}
Ref c_list(Obj, Args a) {
    clinic(a, "list", "list", 0, 1);
    Ref l = list_new({});
    if (a.npos == 1) list_extend(l.get(), a.pos(0));
    return l;
}

// PyUnicode_Join: PySequence_Fast first, so the whole iterable is taken (and a list built for it asks its hint) before any
// item is looked at; then _PyUnicode_JoinArray
Ref str_join(Obj self, Args a) {
    onearg(a, "str.join");
    const Str* sep = as_str(self);
    Ref seq = sequence_fast(a.pos(0), "can only join an iterable");
    const std::vector<Obj>& items = is_kind(seq.get(), Kind::Tuple) ? static_cast<Tuple*>(seq.get().object())->items
                                                                    : static_cast<List*>(seq.get().object())->items;
    if (items.size() == 1 && is_exact_str(items[0])) return Ref::share(items[0]);   // /* Fast path: only one item */
    std::string out;
    for (std::size_t i = 0; i < items.size(); ++i) {
        const Str* s = as_str(items[i]);
        if (s == nullptr)
            raise_new("TypeError", "sequence item " + std::to_string(i) + ": expected str instance, " + name_cut(type_of(items[i])->name, 80) + " found");
        if (i > 0) out += sep->text;
        out += s->text;
    }
    return str_new(out);
}

void put(Dict* d, const char* name, Obj v) { dict_set(d, Obj::of(intern(name)), v); }
void put_builtin(Dict* d, const char* name, NativeFn fn) {
    Ref b = own(new Builtin(name, fn));
    put(d, name, b.get());
}
void method(ClassObject* c, const char* name, NativeFn fn) {
    auto* b = new Builtin(name, fn, Obj{}, Binding::Method);
    b->owner = c;
    b->flags |= IMMORTAL;
    c->attrs.set(intern(name), Obj::of(b));
}

Module* make_builtins() {
    auto* m = new Module("builtins");
    Dict* d = m->dict;
    builtins_namespace() = d;                    // the namespace a module's cells look in for what it does not bind
    put(d, "__name__", m->name.get());           // PyModule_New's names, as for sys
    put(d, "__doc__", cpython_doc("builtins"));
    for (const char* n : {"__package__", "__loader__", "__spec__"}) put(d, n, None());
    Types& t = types();
    for (auto [name, cls, ctor] : std::initializer_list<std::tuple<const char*, ClassObject*, NativeFn>>{
             {"str", t.str, c_str}, {"type", t.type, nullptr}, {"bool", t.bool_, c_bool}, {"range", t.range, c_range},
             {"tuple", t.tuple, c_tuple}, {"list", t.list, c_list}, {"int", t.int_, nullptr},
             {"object", t.object, nullptr}, {"dict", t.dict, nullptr}, {"frozendict", t.frozendict, c_frozendict}, {"float", t.float_, nullptr}, {"complex", t.complex_, nullptr},
             {"bytes", t.bytes, nullptr}, {"bytearray", t.bytearray, nullptr}}) {
        put(d, name, Obj::of(cls));
        if (ctor != nullptr) constructors()[cls] = ctor;
    }
    for (const char* n : {"BaseException", "Exception", "SystemExit", "KeyboardInterrupt", "GeneratorExit",
                          "ArithmeticError", "ZeroDivisionError", "OverflowError", "AssertionError", "AttributeError",
                          "LookupError", "IndexError", "KeyError", "NameError", "UnboundLocalError", "RuntimeError",
                          "NotImplementedError", "RecursionError", "MemoryError", "ReferenceError", "StopIteration", "TypeError", "ValueError",
                          "ImportError", "ModuleNotFoundError", "ImportCycleError", "UnicodeError", "UnicodeEncodeError",
                          "UnicodeDecodeError", "UnicodeTranslateError", "OSError", "BlockingIOError", "ConnectionError", "ChildProcessError",
                          "BrokenPipeError", "ConnectionAbortedError", "ConnectionRefusedError", "ConnectionResetError", "FileExistsError", "FileNotFoundError",
                          "IsADirectoryError", "NotADirectoryError", "InterruptedError", "PermissionError", "ProcessLookupError", "TimeoutError", "SyntaxError",
                          "IndentationError", "TabError", "_IncompleteInputError", "StopAsyncIteration", "EOFError", "PythonFinalizationError", "FloatingPointError",
                          "SystemError", "BufferError", "Warning", "UserWarning", "DeprecationWarning", "PendingDeprecationWarning", "SyntaxWarning", "RuntimeWarning",
                          "FutureWarning", "ImportWarning", "UnicodeWarning", "BytesWarning", "EncodingWarning", "ResourceWarning"})
        put(d, n, Obj::of(exception_class(n)));
    put(d, "EnvironmentError", Obj::of(exception_class("OSError")));
    put(d, "IOError", Obj::of(exception_class("OSError")));
    put(d, "None", None());
    put(d, "True", boolean(true));
    put(d, "False", boolean(false));
    put(d, "NotImplemented", Obj::of(NOTIMPLEMENTED));
    put(d, "Ellipsis", Obj::of(ELLIPSIS));
    put(d, "__debug__", boolean(true));          // config.optimization_level == 0: assertions are on (D-09)
    put_builtin(d, "len", b_len);
    put_builtin(d, "eval", b_eval);
    put_builtin(d, "exec", b_exec);
    put_builtin(d, "compile", b_compile);
    put_builtin(d, "sorted", b_sorted);
    fill_int_builtins(d);
    put_builtin(d, "repr", b_repr);
    put_builtin(d, "format", b_format);
    put_builtin(d, "ascii", b_ascii);
    put_builtin(d, "isinstance", b_isinstance);
    put_builtin(d, "iter", b_iter);
    put_builtin(d, "next", b_next);
    put_builtin(d, "aiter", builtin_aiter);
    put_builtin(d, "anext", builtin_anext);
    put_builtin(d, "hash", b_hash);
    put_builtin(d, "abs", b_abs);
    put_builtin(d, "callable", b_callable);
    put_builtin(d, "ord", b_ord);
    put_builtin(d, "chr", b_chr);
    put_builtin(d, "getattr", b_getattr);
    put_builtin(d, "hasattr", b_hasattr);
    put_builtin(d, "setattr", b_setattr);
    put_builtin(d, "delattr", b_delattr);
    put_builtin(d, "issubclass", b_issubclass);
    put_builtin(d, "id", b_id);
    put_builtin(d, "vars", b_vars);
    put_builtin(d, "__import__", b_import);
    put_builtin(d, "__lazy_import__", b_lazy_import);
    put_builtin(d, "dir", b_dir);
    put_builtin(d, "globals", b_globals);
    put_builtin(d, "locals", b_locals);
    put_iterating_builtins(d);                   // the C's min_max, sum, any and all (D13)
    put_builtin(d, "print", b_print);            // builtin_print (D15)
    put_builtin(d, "__build_class__", b_build_class);   // there, as CPython's, for LOAD_BUILD_CLASS to find (RL-1167); its call stops
    put_iterator_types(d, constructors());       // enumerate, zip, map and filter (D14)
    put_io_bases();                              // _io's base classes (D15)
    put(d, "slice", Obj::of(t.slice));
    put(d, "super", Obj::of(t.super_));
    put(d, "set", Obj::of(t.set));
    put(d, "frozenset", Obj::of(t.frozenset));
    method(t.str, "join", str_join);
    auto* maketrans = new Builtin("maketrans", str_maketrans_m, Obj{}, Binding::Function);   // a static method
    maketrans->owner = t.str;
    maketrans->flags |= IMMORTAL;
    t.str->attrs.set(BELLA_NAME("maketrans"), Obj::of(maketrans));
    for (auto [n, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"find", str_find_m}, {"rfind", str_rfind_m}, {"index", str_index_m}, {"rindex", str_rindex_m},
             {"count", str_count_m}, {"isascii", str_isascii_m}, {"startswith", str_startswith_m}, {"endswith", str_endswith_m},
             {"partition", str_partition_m}, {"rpartition", str_rpartition_m}, {"split", str_split_m},
             {"rsplit", str_rsplit_m}, {"strip", str_strip_m}, {"lstrip", str_lstrip_m}, {"rstrip", str_rstrip_m},
             {"replace", str_replace_m}, {"lower", str_lower_m}, {"casefold", str_casefold_m}, {"upper", str_upper_m}, {"swapcase", str_swapcase_m}, {"capitalize", str_capitalize_m}, {"title", str_title_m}, {"isalpha", str_isalpha_m}, {"isalnum", str_isalnum_m}, {"isdigit", str_isdigit_m}, {"isdecimal", str_isdecimal_m}, {"isnumeric", str_isnumeric_m}, {"isspace", str_isspace_m}, {"isprintable", str_isprintable_m}, {"isidentifier", str_isidentifier_m}, {"islower", str_islower_m}, {"isupper", str_isupper_m}, {"istitle", str_istitle_m}, {"center", str_center_m}, {"ljust", str_ljust_m}, {"rjust", str_rjust_m}, {"zfill", str_zfill_m}, {"removeprefix", str_removeprefix_m}, {"removesuffix", str_removesuffix_m}, {"splitlines", str_splitlines_m}, {"expandtabs", str_expandtabs_m}, {"translate", str_translate_m},
             {"__getnewargs__", str_getnewargs_m}, {"__str__", str_str_m}, {"format", str_format_m}, {"format_map", str_format_map_m},
             {"__format__", str_format_dunder}})
        method(t.str, n, fn);
    for (ClassObject* c : {t.list, t.dict, t.frozendict}) {      // tuple's and str's are slot wrappers (slots.cpp)
        method(c, "__getitem__", getitem_m);
        method(c, "__contains__", contains_m);
        method(c, "__iter__", iter_m);
    }
    // the mutable containers and the keys and items views are unhashable: __hash__ is None in their
    // dicts (PyObject_HashNotImplemented), so object.__hash__ is not found (found while fixing A10-7)
    for (ClassObject* c : {t.list, t.dict, t.set, t.dict_keys, t.dict_items}) {
        incref(None());
        decref(c->attrs.set(BELLA_NAME("__hash__"), None()));
    }
    {   // range.__new__: a function bound to the type (tp_new_wrapper)
        auto* f = new Builtin("__new__", range_new_m, Obj::of(t.range), Binding::Function);
        f->owner = t.range;
        f->flags |= IMMORTAL;
        t.range->attrs.set(BELLA_NAME("__new__"), Obj::of(f));
    }
    method(t.list, "__init__", list_init_m);
    method(t.list, "append", list_append_m);
    method(t.list, "extend", list_extend_m);
    method(t.list, "pop", list_pop_m);
    method(t.list, "__len__", list_len_m);
    method(t.list, "clear", list_clear_m);
    method(t.list, "insert", list_insert_m);
    method(t.list, "index", list_index_m);
    method(t.list, "remove", list_remove_m);
    method(t.list, "count", list_count_m);
    method(t.tuple, "index", tuple_index_m);
    method(t.tuple, "count", tuple_count_m);
    method(t.tuple, "__getnewargs__", tuple_getnewargs_m);
    method(t.list, "reverse", list_reverse_m);
    method(t.list, "copy", list_copy_m);
    method(t.list, "__setitem__", setitem_m);
    method(t.dict, "__setitem__", setitem_m);
    method(t.dict, "__len__", dict_len_m);
    method(t.dict, "__delitem__", dict_delitem_m);
    method(t.dict, "get", dict_get_m);
    method(t.dict, "pop", dict_pop_m);
    method(t.dict, "keys", dict_keys_m);
    method(t.dict, "items", dict_items_m);
    method(t.dict, "values", dict_values_m);
    method(t.dict, "__reversed__", dict_reversed_m);
    method(t.frozendict, "__len__", dict_len_m);
    method(t.frozendict, "get", frozendict_get_m);
    method(t.frozendict, "keys", frozendict_keys_m);
    method(t.frozendict, "items", frozendict_items_m);
    method(t.frozendict, "values", frozendict_values_m);
    method(t.frozendict, "__reversed__", frozendict_reversed_m);
    method(t.frozendict, "copy", frozendict_copy_m);
    method(t.frozendict, "__getnewargs__", frozendict_getnewargs_m);
    for (ClassObject* v : {t.dict_keys, t.dict_values, t.dict_items}) {
        method(v, "__len__", view_len_m);
        method(v, "__iter__", view_iter_m);
        method(v, "__reversed__", view_reversed_m);
        v->attrs.set(BELLA_NAME("mapping"), Obj::of(new GetSet("mapping", v, view_mapping, nullptr)));
        if (v != t.dict_values) {
            method(v, "__contains__", view_contains_m);
            method(v, "isdisjoint", dictview_isdisjoint_m);
        }
    }
    method(t.dict, "clear", dict_clear_m);
    method(t.dict, "copy", dict_copy_m);
    method(t.dict, "popitem", dict_popitem_m);
    method(t.dict, "setdefault", dict_setdefault_m);
    method(t.dict, "update", dict_update_m);
    {
        auto* b = new Builtin("fromkeys", dict_fromkeys_m, Obj{}, Binding::ClassMethod);
        b->owner = t.dict;
        b->flags |= IMMORTAL;
        t.dict->attrs.set(BELLA_NAME("fromkeys"), Obj::of(b));
        auto* f = new Builtin("fromkeys", frozendict_fromkeys_m, Obj{}, Binding::ClassMethod);
        f->owner = t.frozendict;
        f->flags |= IMMORTAL;
        t.frozendict->attrs.set(BELLA_NAME("fromkeys"), Obj::of(f));
    }
    return m;
}

// sys.exit(status=None, /): PyErr_SetObject(SystemExit, status): None makes it with no argument,
// a tuple with its items, anything else with itself
Ref sys_exit(Obj, Args a) {
    clinic(a, "exit", "sys.exit", 0, 1);
    Obj status = a.npos == 1 ? a.pos(0) : None();
    Obj cls = Obj::of(exception_class("SystemExit"));
    if (is_kind(status, Kind::Tuple)) {
        auto& items = static_cast<Tuple*>(status.object())->items;
        Ref exc = invoke(cls, Args{items.data(), items.size()});
        set_exception_field(exc.get(), "args", status);   // _PyErr_CreateException calls with the tuple itself: it is args, and code when it has more than one
        if (items.size() > 1) set_exception_field(exc.get(), "code", status);
        raise(exc.get());
    }
    raise_exception_object(cls, status);
}

Module* make_sys(int argc, char** argv) {
    auto* m = new Module("sys");
    Dict* d = m->dict;
    // PyModule_New's names;
    // importlib._bootstrap._setup gives the module its spec and loader
    put(d, "__name__", m->name.get());
    put(d, "__doc__", cpython_doc("sys"));
    for (const char* n : {"__package__", "__loader__", "__spec__"}) put(d, n, None());
    // stdin, stdout and stderr come when _io has: create_stdio, at the start
    // The arguments are the system's bytes, text as a file's name is (Py_DecodeLocale under D-15: UTF-8 with
    // surrogateescape, so a byte that is no UTF-8 is one lone surrogate and os.fsencode gives the bytes back). They were
    // taken as UTF-8 unread, and a byte that starts a sequence swallowed the character after it (review A85, RL-1293;
    // C-8-32). Decoded from the bytes where they lie: the types are not yet set up here, so no bytes object is made
    Ref args = list_new({});
    {
        static const std::string utf8 = "utf-8", escape = "surrogateescape";
        for (int i = 0; i < argc; ++i) {
            Ref s = unicode_decode(std::string_view(argv[i]), &utf8, &escape);
            list_append(args.get(), s.get());
        }
    }
    put(d, "argv", args.get());
    {
        Ref original = list_new({});
        for (Obj v : static_cast<List*>(args.get().object())->items) list_append(original.get(), v);
        put(d, "orig_argv", original.get());
    }
    put_builtin(d, "exit", sys_exit);
    put_builtin(d, "intern", sys_intern);
    put_builtin(d, "exc_info", sys_exc_info);
    put_builtin(d, "exception", sys_exception);
    put_builtin(d, "excepthook", sys_excepthook);
    put(d, "__excepthook__", dict_get(d, Obj::of(BELLA_NAME("excepthook"))));
    put_builtin(d, "unraisablehook", sys_unraisablehook);
    put(d, "__unraisablehook__", dict_get(d, Obj::of(BELLA_NAME("unraisablehook"))));
    put_builtin(d, "_getframemodulename", sys_getframemodulename);
    put_builtin(d, "_getframe", sys_getframe);
    put(d, "maxsize", int_from_i64(INT64_MAX).get());
    put_builtin(d, "get_asyncgen_hooks", sys_get_asyncgen_hooks);
    put_builtin(d, "set_asyncgen_hooks", sys_set_asyncgen_hooks);
    put_builtin(d, "get_coroutine_origin_tracking_depth", sys_get_coroutine_origin_tracking_depth);
    put_builtin(d, "set_coroutine_origin_tracking_depth", sys_set_coroutine_origin_tracking_depth);
    put_builtin(d, "getrecursionlimit", sys_getrecursionlimit);
    put_builtin(d, "get_lazy_imports", sys_get_lazy_imports);
    put_builtin(d, "get_lazy_imports_filter", sys_get_lazy_imports_filter);
    put_builtin(d, "setrecursionlimit", sys_setrecursionlimit);
    put_builtin(d, "getswitchinterval", sys_getswitchinterval);
    put_builtin(d, "setswitchinterval", sys_setswitchinterval);
    put_builtin(d, "is_finalizing", sys_is_finalizing);
    put_builtin(d, "getdefaultencoding", sys_getdefaultencoding);
    put_builtin(d, "getsizeof", sys_getsizeof);
    put(d, "hexversion", int_from_i64(51315440).get());
    put(d, "api_version", int_from_i64(1013).get());
    put(d, "maxunicode", int_from_i64(1114111).get());
    put(d, "byteorder", Obj::of(BELLA_NAME("little")));
    put(d, "float_repr_style", Obj::of(BELLA_NAME("short")));
    put(d, "platlibdir", Obj::of(BELLA_NAME("lib")));
    put(d, "abiflags", Obj::of(BELLA_NAME("")));
    put(d, "dont_write_bytecode", Ref::steal(boolean(false)).get());
    put(d, "pycache_prefix", None());
    if (!stdlib_dir().empty()) put(d, "_stdlib_dir", str_new(stdlib_dir()).get());   // the build's interpreter's (main_unit)
    {   // sys.path_importer_cache: the closed world's registry stands for the path finders (decision 2026-11-03), so no path entry
        // is ever looked up or cached; linecache reads it for a file it cannot find (_read_from_archive)
        Ref cache = dict_new();
        put(d, "path_importer_cache", cache.get());
    }
    put(d, "version", str_new("3.15.2 (bella) [GCC " __VERSION__ "]").get());
    put(d, "copyright", cpython_doc("sys.copyright"));
    {
        Ref empty = list_new({});
        put(d, "warnoptions", empty.get());
        Ref options = dict_new();
        put(d, "_xoptions", options.get());
        std::string executable(4096, '\0');         // D-21: there is no installation; a program is where it is
        ssize_t got = readlink("/proc/self/exe", executable.data(), executable.size());
        executable.resize(got < 0 ? 0 : static_cast<std::size_t>(got));
        std::string prefix = executable;
        for (int i = 0; i < 2; ++i) prefix = prefix.substr(0, prefix.empty() ? 0 : std::min(prefix.rfind('/'), prefix.size()));
        Ref exe = str_new(executable), root = str_new(prefix);
        put(d, "executable", exe.get());
        for (const char* n : {"prefix", "base_prefix", "exec_prefix", "base_exec_prefix"}) put(d, n, root.get());
    }
    put(d, "platform", Obj::of(BELLA_NAME("linux")));
    // the facts of the build (Question 76: A): the compiled program's own, as sys.version is. No virtual environment: the base
    // executable is the executable and there is no home, as CPython's are outside one; no macOS framework; the source's identity
    // is the implementation's name with no git tag or revision, as a CPython built outside git has
    put(d, "_base_executable", dict_get(d, Obj::of(BELLA_NAME("executable"))));
    put(d, "_framework", Obj::of(BELLA_NAME("")));
    put(d, "_home", None());
    {
        Ref git = tuple_new({Obj::of(BELLA_NAME("bella")), Obj::of(BELLA_NAME("")), Obj::of(BELLA_NAME(""))});
        put(d, "_git", git.get());
    }
    put_builtin(d, "displayhook", sys_displayhook);
    put(d, "__displayhook__", dict_get(d, Obj::of(BELLA_NAME("displayhook"))));
    put_builtin(d, "breakpointhook", sys_breakpointhook);
    put(d, "__breakpointhook__", dict_get(d, Obj::of(BELLA_NAME("breakpointhook"))));
    put_builtin(d, "_current_exceptions", sys_current_exceptions);
    put_builtin(d, "_is_gil_enabled", sys_is_gil_enabled);
    put_builtin(d, "getdlopenflags", sys_getdlopenflags);
    put_builtin(d, "setdlopenflags", sys_setdlopenflags);
    {                                            // sys._jit, a module of its own in no sys.modules: is_available, is_enabled, is_active
        Module* jit = new_module("sys._jit");
        put(jit->dict, "__doc__", cpython_doc("sys._jit"));
        put_builtin(jit->dict, "is_available", jit_is_available);
        put_builtin(jit->dict, "is_enabled", jit_is_enabled);
        put_builtin(jit->dict, "is_active", jit_is_active);
        adopt_functions(jit);
        put(d, "_jit", Obj::of(jit));
    }
    put_builtin(d, "audit", sys_audit);
    put_builtin(d, "_get_cpu_count_config", sys_get_cpu_count_config);
    {                                            // the pin's: a name here says CPython has it, and an import of one the runtime lacks stops by name
        std::vector<Obj> names;
        for (std::string_view n : cpython_names_of("builtin_module")) names.push_back(Obj::of(intern(std::string(n))));
        Ref t = tuple_steal(std::move(names));
        put(d, "builtin_module_names", t.get());
    }
    put_builtin(d, "getfilesystemencoding", sys_getfilesystemencoding);
    put_builtin(d, "getfilesystemencodeerrors", sys_getfilesystemencodeerrors);
    fill_int_sys(d);
    return m;
}

std::unordered_map<std::string, Module*>& native_modules() {
    static std::unordered_map<std::string, Module*> table;
    return table;
}

// ---- names CPython has and the runtime lacks yet ----
#include "cpython_names.inc"

namespace {
// data_descriptor_names needs the whole run beginning with "scope:" (RL-1084).
struct ScopeHash {
    using is_transparent = void;
    std::size_t operator()(std::string_view s) const noexcept { return std::hash<std::string_view>{}(s); }
};
std::span<const CPythonName> scope_entries(std::string_view scope) {
    static std::unordered_map<std::string, std::span<const CPythonName>, ScopeHash, std::equal_to<>> found;
    if (auto it = found.find(scope); it != found.end()) return it->second;
    // a key against "scope:": the scope's characters, then the colon
    auto before = [&](const CPythonName& e) {
        std::string_view head = e.key.substr(0, scope.size());
        if (head != scope) return head < scope;
        return e.key.size() == scope.size() || static_cast<unsigned char>(e.key[scope.size()]) < ':';
    };
    auto starts = [&](const CPythonName& e) { return e.key.size() > scope.size() && e.key.starts_with(scope) && e.key[scope.size()] == ':'; };
    const CPythonName* first = std::partition_point(std::begin(CPYTHON_NAMES), std::end(CPYTHON_NAMES), before);
    const CPythonName* last = std::partition_point(first, std::end(CPYTHON_NAMES), starts);
    return found.emplace(std::string(scope), std::span<const CPythonName>(first, last)).first->second;
}
}  // namespace

// Single names (RL-1084, RL-1087): index the generated rows at compile time. Most questions at startup are
// distinct, even in an empty program. FNV-1a lets us hash the same bytes in one piece here and three at lookup,
// including for a dynamically named class. Only the complete key decides a match.
constexpr std::uint32_t name_hash(std::uint32_t h, std::string_view text) {
    for (unsigned char byte : text) h = (h ^ byte) * 16777619u;
    return h;
}
struct NameIndex {
    static constexpr std::uint32_t seed = 2166136261u;
    static constexpr std::size_t capacity = std::bit_ceil(2 * std::size(CPYTHON_NAMES));
    static_assert(std::size(CPYTHON_NAMES) <= UINT16_MAX);
    std::uint16_t rows[capacity]{};   // one-based, zero ends a probe
    std::size_t longest = 0;

    constexpr NameIndex() {
        // Put the numeric type records (flags, heapflags, sizes, offsets) in
        // first. Adding a name such as final:builtin_method must not displace
        // a pattern's flag lookup. The lookup itself stays a single index.
        for (bool metadata : {true, false}) {
            for (std::size_t i = 0; i < std::size(CPYTHON_NAMES); ++i) {
                auto [key, kind] = CPYTHON_NAMES[i];
                bool numeric = !kind.empty() && (kind.front() == '-' || (kind.front() >= '0' && kind.front() <= '9'));
                if (numeric != metadata) continue;
                longest = std::max(longest, key.size());
                std::size_t slot = name_hash(seed, key) % capacity;
                while (rows[slot]) slot = (slot + 1) % capacity;
                rows[slot] = i + 1;
            }
        }
    }
};
constexpr NameIndex NAME_INDEX;

const CPythonName* cpython_find(std::string_view scope, std::string_view name) {
    if (scope.size() >= NAME_INDEX.longest || name.size() > NAME_INDEX.longest - scope.size() - 1) return nullptr;
    auto h = name_hash(name_hash(NameIndex::seed, scope), ":");
    std::size_t slot = name_hash(h, name) % NameIndex::capacity;
    while (auto row = NAME_INDEX.rows[slot]) {
        const auto& e = CPYTHON_NAMES[row - 1];
        if (e.key.size() == scope.size() + 1 + name.size() && e.key[scope.size()] == ':' &&
            e.key.starts_with(scope) && e.key.ends_with(name)) return &e;
        slot = (slot + 1) % NameIndex::capacity;
    }
    return nullptr;
}
// Names CPython has that the runtime leaves out by a registered difference or an exclusion, not for want of work: the stop
// says which entry (docs/deviations.toml, spec section 4), where any other absent name says "not yet". Sorted by key, as
// CPYTHON_NAMES is.
struct AbsentByEntry { std::string_view key, why; };
constexpr std::string_view MODULE_LOCKS = "a module lock: the import system takes none until the threads milestone, D-33";
// the names of sys that E-04 names (review F48, RL-1102: they said "not yet", and X-4-02 failed compiled for it)
constexpr std::string_view IMPORT_CUSTOMISATION = "import-system customisation: the closed world is resolved at build time, E-04";
// sys.lazy_modules holds the lazy imports not resolved yet, CPython's start's among them (Question 64, RL-1093)
constexpr std::string_view START_LAZY = "the lazy imports not resolved yet, among them those of the modules the start imports, which "
                                        "are not CPython's: D-30";
// the names the spec's exclusions name (section 11), which said "not yet" (review F48, RL-1080): E-01's __build_class__ called
// directly, E-02's bytecode side of a code object, its frame objects and their attributes (a traceback's tb_frame, the
// running threads' frames), E-03's tracing and profiling hooks, E-05's reference count
constexpr std::string_view BUILD_CLASS = "builtins.__build_class__ called directly: a class statement is compiled, E-01";
constexpr std::string_view BYTECODE = "a code object's bytecode side: a compiled program has no bytecode, E-02";
constexpr std::string_view FRAMES = "frame introspection: a compiled program has no frame objects of CPython's, E-02";
constexpr std::string_view TRACING = "tracing and profiling hooks: interpreter instrumentation, E-03";
constexpr std::string_view REFCOUNT = "CPython's internals: no CPython object graph exists, E-05";
// two numbers of CPython's own storage (Question 113, spec v1.08): the bytes its allocator reserved for a bytearray, and where
// a C type keeps its vectorcall pointer (functools.partial's and operator's three getters' member)
constexpr std::string_view STORAGE = "CPython's internals: a number of CPython's own storage, E-05";
// the names Question 76 gave to the exclusions and the async milestone (spec v0.69): the interactive interpreter's (E-01),
// instrumentation that is not tracing (E-03), and the hooks asyncio's event loop sets
constexpr std::string_view REPL = "the interactive interpreter: a compiled program has none, E-01";
constexpr std::string_view AUDIT = "audit hooks: interpreter instrumentation, E-03";
constexpr std::string_view TRAMPOLINE = "the perf trampoline: interpreter instrumentation, E-03";
constexpr std::string_view REMOTE_DEBUG = "remote debugging: interpreter instrumentation, E-03";
// a function made from a code object (types.FunctionType(code, globals), E-07): creating one is refused (refuse_construction)
constexpr std::string_view FUNCTION_FROM_CODE = "a function made from a code object: running its bytecode needs an interpreter, E-07";
constexpr AbsentByEntry ABSENT_BY_ENTRY[] = {
    {"_frozen_importlib:_BlockingOnManager", MODULE_LOCKS}, {"_frozen_importlib:_DeadlockError", MODULE_LOCKS},
    {"_frozen_importlib:_DummyModuleLock", MODULE_LOCKS},   {"_frozen_importlib:_ImportLockContext", MODULE_LOCKS},
    {"_frozen_importlib:_List", MODULE_LOCKS},              {"_frozen_importlib:_ModuleLock", MODULE_LOCKS},
    {"_frozen_importlib:_ModuleLockManager", MODULE_LOCKS}, {"_frozen_importlib:_WeakValueDictionary", MODULE_LOCKS},
    {"_frozen_importlib:_blocking_on", MODULE_LOCKS},       {"_frozen_importlib:_get_module_lock", MODULE_LOCKS},
    {"_frozen_importlib:_has_deadlocked", MODULE_LOCKS},    {"_frozen_importlib:_module_locks", MODULE_LOCKS},
    {"_frozen_importlib:_thread", MODULE_LOCKS},            {"_frozen_importlib:_weakref", MODULE_LOCKS},
    {"bytearray:__alloc__", STORAGE},
    {"code:__new__", BYTECODE},           {"code:__replace__", BYTECODE},      {"code:_co_code_adaptive", BYTECODE},
    {"code:_varname_from_oparg", BYTECODE}, {"code:co_branches", BYTECODE},    {"code:co_code", BYTECODE},
    {"code:co_consts", BYTECODE},         {"code:co_exceptiontable", BYTECODE}, {"code:co_lines", BYTECODE},
    {"code:co_linetable", BYTECODE},      {"code:co_names", BYTECODE},         {"code:co_positions", BYTECODE},
    {"code:co_stacksize", BYTECODE},      {"code:replace", BYTECODE},
    {"frame:clear", FRAMES},              {"frame:f_back", FRAMES},            {"frame:f_builtins", FRAMES},
    {"frame:f_code", FRAMES},             {"frame:f_generator", FRAMES},       {"frame:f_globals", FRAMES},
    {"frame:f_lasti", FRAMES},            {"frame:f_lineno", FRAMES},          {"frame:f_locals", FRAMES},
    {"frame:f_trace", FRAMES},            {"frame:f_trace_lines", FRAMES},     {"frame:f_trace_opcodes", FRAMES},
    {"function:__new__", FUNCTION_FROM_CODE},
    {"functools.partial:__vectorcalloffset__", STORAGE},   {"operator.attrgetter:__vectorcalloffset__", STORAGE},
    {"operator.itemgetter:__vectorcalloffset__", STORAGE}, {"operator.methodcaller:__vectorcalloffset__", STORAGE},
    {"sys:__interactivehook__", REPL}, {"sys:_baserepl", REPL}, {"sys:_clear_internal_caches", REFCOUNT},
    {"sys:_clear_type_cache", REFCOUNT}, {"sys:_current_frames", FRAMES}, {"sys:_debugmallocstats", REFCOUNT},
    {"sys:_dump_tracelets", REFCOUNT}, {"sys:_is_immortal", REFCOUNT}, {"sys:_is_interned", REFCOUNT},
    {"sys:_setprofileallthreads", TRACING}, {"sys:_settraceallthreads", TRACING},
    {"sys:activate_stack_trampoline", TRAMPOLINE}, {"sys:addaudithook", AUDIT}, {"sys:call_tracing", TRACING},
    {"sys:deactivate_stack_trampoline", TRAMPOLINE},
    {"sys:getallocatedblocks", REFCOUNT},
    {"sys:getprofile", TRACING}, {"sys:getrefcount", REFCOUNT}, {"sys:gettrace", TRACING},
    {"sys:getunicodeinternedsize", REFCOUNT}, {"sys:is_remote_debug_enabled", REMOTE_DEBUG},
    {"sys:is_stack_trampoline_active", TRAMPOLINE}, {"sys:lazy_modules", START_LAZY}, {"sys:monitoring", TRACING},
    {"sys:path_hooks", IMPORT_CUSTOMISATION}, {"sys:remote_exec", REMOTE_DEBUG},
    {"sys:set_lazy_imports", IMPORT_CUSTOMISATION},
    {"sys:set_lazy_imports_filter", IMPORT_CUSTOMISATION}, {"sys:setprofile", TRACING}, {"sys:settrace", TRACING},
    {"traceback:tb_frame", FRAMES},       {"traceback:tb_lasti", BYTECODE},
};
static_assert(std::ranges::is_sorted(ABSENT_BY_ENTRY, {}, &AbsentByEntry::key));
// the stop for a name of CPython's the runtime lacks: `scope.name (why)`
std::string absent_name(std::string_view scope, std::string_view name) {
    return std::string(scope).append(".").append(name).append(" (").append(absent_why(scope, name)).append(")");
}
// Only reached when the class lacks a name in its original table. Deleting
// an entry, even an omitted one or its replacement, lets lookup continue.
[[gnu::cold]] void refuse_omission(const ClassObject* c, const Str* name) {
    if (!c->writable_native || active_native_omission(c, name->text))
        throw NotImplemented(absent_name(c->table_key, name->text));
}
void refuse_in(const std::vector<ClassObject*>& mro, const Str* name) {
    for (const ClassObject* c : mro) {
        if ((!c->heap_type || c->prelude_class) && cpython_has(c->table_key, name->text))
            refuse_omission(c, name);
        if (c->heap_type)                        // a class of the import system's two modules: its own names are the table's too
            if (std::string scope = bootstrap_class_scope(c); !scope.empty() && cpython_has(scope, name->text))
                throw NotImplemented(absent_name(scope, name->text));
    }
}
}  // namespace
std::string_view absent_why(std::string_view scope, std::string_view name) {
    std::string key = std::string(scope).append(":").append(name);
    auto it = std::ranges::lower_bound(ABSENT_BY_ENTRY, std::string_view(key), {}, &AbsentByEntry::key);
    return it != std::end(ABSENT_BY_ENTRY) && it->key == key ? it->why : "CPython has it; the runtime does not yet";
}
bool interpreter_finalizing() { return finalizing(); }
bool callable_object(Obj v) { return is_callable(v); }
std::string& stdlib_dir() {                      // sys._stdlib_dir: where the pin's standard library is, as the build found it
    static std::string dir;
    return dir;
}
void set_stdlib_dir(const char* dir) { stdlib_dir() = dir; }

void adopt_functions(Module* m) {
    Obj name = dict_get(m->dict, Obj::of(BELLA_NAME("__name__")));
    auto& entries = m->dict->entries;
    for (auto& e : entries) {
        if (e.key.is_unset() || !is_kind(e.value, Kind::Builtin)) continue;
        auto* b = static_cast<Builtin*>(e.value.object());
        if (b->owner != nullptr || !b->self.is_unset() || b->home != nullptr) continue;
        b->home = m;
        b->module_name = Ref::share(name);
    }
}
Obj cpython_doc(std::string_view name) {
    auto it = std::lower_bound(std::begin(CPYTHON_DOCS), std::end(CPYTHON_DOCS), name,
                               [](const CPythonDoc& e, std::string_view k) { return e.name < k; });
    if (it == std::end(CPYTHON_DOCS) || it->name != name) return None();
    return Obj::of(intern(it->text));
}

std::optional<std::string_view> cpython_type_text(std::string_view scope, const ClassObject* c) {
    const CPythonName* e = cpython_find(scope, c->table_key);
    if (e == nullptr) return std::nullopt;
    return e->kind;
}
std::optional<std::int64_t> cpython_type_number(std::string_view scope, const ClassObject* c) {
    const CPythonName* e = cpython_find(scope, c->table_key);
    if (e == nullptr) return std::nullopt;
    std::int64_t value = 0;
    std::from_chars(e->kind.data(), e->kind.data() + e->kind.size(), value);
    return value;
}
std::optional<std::string_view> cpython_doc_text(std::string_view name) {
    auto it = std::lower_bound(std::begin(CPYTHON_DOCS), std::end(CPYTHON_DOCS), name,
                               [](const CPythonDoc& e, std::string_view k) { return e.name < k; });
    if (it == std::end(CPYTHON_DOCS) || it->name != name) return std::nullopt;
    return it->text;
}

bool cpython_has(std::string_view scope, std::string_view name) { return cpython_find(scope, name) != nullptr; }
// A class the prelude wrote is CPython's C type from here. The fields of the C struct have no names (RL-507; the author's
// decision of 2026-11-20): of the slots the class declares, those that are no member of CPython's type lose theirs
// (object.hpp, hide_slots), and only the prelude's own code reaches them after this (state_get, state_set, state_del).
// Every slot the class declares is a field of the struct, with a cell apart from what a class that derives from the type
// may have under the name. One that CPython's type shows as a member (partial.func, a stream's _finalizing; the names table
// says which) keeps its descriptor, which reads that cell; the class says in __readonly__ which of those have Py_READONLY
// and in __boolean__ which are a Py_T_BOOL.
// What tp_alloc leaves: a C type's object starts as a zeroed struct, and a type whose tp_new is object's has no __new__ of
// its own to set anything (six of the io types). The prelude's class says what the zeroed struct is in `__alloc__(self)`;
// the function is kept here, beside the class and under no name of it, and object's allocator calls it for an instance
// of the type or of a class that derives from it, base first.
namespace {
std::unordered_map<const ClassObject*, Ref>& allocated_states() {
    static std::unordered_map<const ClassObject*, Ref> table;
    return table;
}
}  // namespace
void allocated_state(const ClassObject* cls, Obj made) {
    for (auto k = cls->mro.rbegin(); k != cls->mro.rend(); ++k)
        if (auto found = allocated_states().find(*k); found != allocated_states().end()) invoke(found->second.get(), {made});
}
void note_prelude_class(const ClassObject* c) {
    auto* cls = const_cast<ClassObject*>(c);
    cls->prelude_class = true;
    cls->table_key = cls->name;
    cls->flags |= IMMORTAL;                      // a C type's: never let go of (the runtime keeps some by their address)
    // a type of CPython's has its own tp_new or its base's, never slot_tp_new: what its class statement noted of the __new__ it
    // was written with (as of a class of the program's, which it looked like until now) does not hold for it (RL-810, RL-841)
    cls->slot_tp_new = false;
    cls->stored_new_wrapper = false;
    static const Str* const said_alloc = intern("__alloc__");
    if (const Obj* alloc = cls->attrs.find(said_alloc); alloc != nullptr) {
        allocated_states()[cls] = Ref::share(*alloc);
        cls->del_attr(said_alloc);
    }
    std::vector<const Str*> names, members, readonly, boolean;
    for (auto [said, into] : {std::pair{BELLA_NAME("__readonly__"), &readonly}, std::pair{BELLA_NAME("__boolean__"), &boolean}})
        if (const Obj* listed = cls->attrs.find(said); listed != nullptr && is_kind(*listed, Kind::Tuple)) {
            for (Obj n : static_cast<Tuple*>(listed->object())->items) into->push_back(intern(name_arg(n)->text));
            cls->del_attr(said);
        }
    for (const Str* s : cls->own_slot_names()) {
        if (cls->hidden.contains(s)) continue;
        names.push_back(s);
        if (!cpython_attribute_kind(cls, s->text).empty()) members.push_back(s);
    }
    if (!names.empty()) hide_slots(cls, names, members, readonly, boolean);
    // The collector's view (RL-909, RL-911): a C type without Py_TPFLAGS_HAVE_GC is not tracked, and the fields its tp_traverse
    // does not visit the class names in __untraversed__
    if (auto flags = cpython_type_number("flags", cls); flags && !(*flags & (1 << 14))) cls->gc_untracked = true;
    static const Str* const said_untraversed = intern("__untraversed__");
    if (const Obj* listed = cls->attrs.find(said_untraversed); listed != nullptr && is_kind(*listed, Kind::Tuple)) {
        for (Obj n : static_cast<Tuple*>(listed->object())->items) cls->untraversed.push_back(intern(name_arg(n)->text));
        cls->del_attr(said_untraversed);
    }
    // The type's dealloc (RL-565), for a type CPython writes in C (one it writes in Python has __firstlineno__ in the names
    // table, and its objects die as any class's do). The class says the order in __release__ where it is not the common
    // one: the weak references first, the fields as the classes declare them, the dict last.
    static const Str* const said_release = intern("__release__");
    std::vector<const Str*> order;
    bool said = false;
    if (const Obj* listed = cls->attrs.find(said_release); listed != nullptr && is_kind(*listed, Kind::Tuple)) {
        for (Obj n : static_cast<Tuple*>(listed->object())->items) order.push_back(intern(name_arg(n)->text));
        cls->del_attr(said_release);
        said = true;
    }
    // A class over a built-in base with fields that adds none of its own (io.UnsupportedOperation, zlib.error: what the C
    // makes by calling type, PyErr_NewException) has no dealloc: its objects die as any class's over that base do, the
    // base's fields with them. One that adds fields would end with the base's dealloc, which set_release refuses.
    if (cpython_attribute_kind(cls, "__firstlineno__").empty()) {
        bool fields = said;
        if (!said) {
            if (cls->has_weakref) order.push_back(BELLA_NAME("__weakref__"));
            for (ClassObject* k : cls->mro)
                for (const Str* s : k->own_slot_names())
                    if (k->hidden.contains(s)) {
                        order.push_back(s);
                        fields = true;
                    }
            if (cls->has_dict) order.push_back(BELLA_NAME("__dict__"));
        }
        if (fields || cls->native_fields.empty()) set_release(cls, std::move(order));
    }
    // A static type has no __module__ in its dict: its module is its tp_name's, which type_module answers (RL-554). The names
    // table has the entry for the types that do have one (those C makes from a spec); the class statement's goes where the
    // answer stays what it was.
    static const Str* const module = intern("__module__");
    if (const Obj* m = cls->attrs.find(module); m != nullptr && as_str(*m) != nullptr && cpython_attribute_kind(cls, "__module__").empty()) {
        std::string derived = cls->name_prefix > 0 ? cls->name.substr(0, cls->name_prefix - 1) : "builtins";
        if (name_arg(*m)->text == derived) cls->del_attr(module);
    }
}
bool is_prelude_class(const ClassObject* c) { return c->prelude_class; }   // one the prelude writes for C (ops.cpp)
std::vector<std::string_view> cpython_names_of(std::string_view scope) {   // its rows, in the table's order
    std::string prefix = std::string(scope) + ":";
    std::vector<std::string_view> out;
    auto it = std::lower_bound(std::begin(CPYTHON_NAMES), std::end(CPYTHON_NAMES), std::string_view(prefix),
                               [](const CPythonName& row, std::string_view key) { return row.key < key; });
    for (; it != std::end(CPYTHON_NAMES) && it->key.starts_with(prefix); ++it) out.push_back(it->key.substr(prefix.size()));
    return out;
}
// A built-in module's names in the order CPython's namespace has them (its method table's, then what its exec slots add)
std::vector<std::string_view> cpython_order_of(std::string_view module) {
    std::vector<std::string_view> out;
    auto it = std::lower_bound(std::begin(CPYTHON_MODULE_ORDER), std::end(CPYTHON_MODULE_ORDER), module,
                               [](const CPythonOrder& row, std::string_view key) { return row.module < key; });
    for (; it != std::end(CPYTHON_MODULE_ORDER) && it->module == module; ++it) out.push_back(it->name);
    return out;
}
// A native module's namespace, once its body has filled it, laid out as CPython's is (review A46, RL-951): the names of
// CPython's module in its order, then any other in the order it came. Nothing has read the namespace yet, and its keys
// are exact strs: no code of the program's runs.
void order_as_cpython(Module* m, std::string_view module) {
    std::unordered_map<std::string_view, std::size_t> rank;
    for (std::string_view n : cpython_order_of(module)) rank.emplace(n, rank.size());
    if (rank.empty()) return;
    auto rank_of = [&](Obj key) {
        const Str* s = as_str(key);
        auto found = s == nullptr ? rank.end() : rank.find(s->text);
        return found == rank.end() ? rank.size() : found->second;
    };
    auto items = dict_take_all(m->dict);
    std::stable_sort(items.begin(), items.end(), [&](const auto& a, const auto& b) { return rank_of(a.first) < rank_of(b.first); });
    for (auto& [k, v] : items) {
        dict_set(m->dict, k, v);
        decref(k);
        decref(v);
    }
}
// A name found on a later class of the MRO that an earlier built-in type has its own of in CPython:
// a base's method would be the wrong answer (`(5).__lt__` is not object's), so it is refused (RL-310).
void refuse_shadowed(const std::vector<ClassObject*>& mro, std::size_t from, const Str* name) {
    for (auto it = mro.begin() + from, end = mro.end(); it != end; ++it) {
        const ClassObject* c = *it;
        if (c->attrs.contains(name)) return;
        if ((!c->heap_type || c->prelude_class) && cpython_has(c->table_key, name->text))
            refuse_omission(c, name);
    }
}
// A native module's names once it was filled. One of them that is absent later is one the program deleted, by `del`, delattr or
// the module's dict: absent as in CPython (AttributeError, NameError for a builtin), where a name of CPython's the module never had
// is the runtime's to write (a stop by name)
static std::unordered_map<const Module*, std::unordered_set<std::string>>& filled_names() {
    static std::unordered_map<const Module*, std::unordered_set<std::string>> table;
    return table;
}
// Exports installed during native execution are implemented even while absent before exec_builtin.
void note_deferred_export(const Module* m, const char* name) { filled_names()[m].insert(name); }
void note_filled(const Module* m) {
    auto& names = filled_names()[m];
    for (auto& e : m->dict->entries)
        if (!e.key.is_unset())
            if (const Str* k = as_str(e.key)) names.insert(k->text);
}
bool was_filled(const Module* m, std::string_view name) {
    auto it = filled_names().find(m);
    return it != filled_names().end() && it->second.contains(std::string(name));
}
void forget_filled(const Module* m) { filled_names().erase(m); }
void refuse_absent_attribute(Obj obj, const Str* name) {
    if (is_kind(obj, Kind::Module)) {
        auto* m = static_cast<Module*>(obj.object());
        const std::string& mod = name_arg(m->name.get())->text;
        auto it = native_modules().find(mod);
        bool tabled = (it != native_modules().end() && it->second == m) || is_bootstrap_prelude(m);   // its names are the table's
        if (tabled && cpython_has(mod, name->text) && !was_filled(m, name->text))
            throw NotImplemented(absent_name(mod, name->text));
    }
    if (is_kind(obj, Kind::Class)) refuse_in(static_cast<ClassObject*>(obj.object())->mro, name);
    refuse_in(type_of(obj)->mro, name);
}
// A store to one of the names the import system's text reads and the runtime's module lacks, the lock machinery's (D-33): a
// replaced `_get_module_lock` is called at the next first import under CPython, and here it would be kept and never read
// (RL-1065). Any other name is the program's to store, as `importlib/__init__.py` stores `_bootstrap_external.__file__`.
void refuse_absent_store(const Module* m, const Str* name) {
    if (!is_bootstrap_prelude(m)) return;
    const std::string& scope = name_arg(m->name.get())->text;
    std::string key = scope + ":" + name->text;
    auto it = std::ranges::lower_bound(ABSENT_BY_ENTRY, std::string_view(key), {}, &AbsentByEntry::key);
    if (it != std::end(ABSENT_BY_ENTRY) && it->key == key && dict_get(m->dict, Obj::of(name)).is_unset())
        throw NotImplemented("a store to " + absent_name(scope, name->text));
}
// A class of the program's is counted and never a C type: one test of a flag passes it. A prelude class that stands for a C
// type is asked as the static types are, as a read of the name is (refuse_in): none of the prelude's own code stores a name
// its type's C has as a member or a getset the class lacks (`functools.partial`'s `__vectorcalloffset__` was stored and
// kept, where CPython says "readonly attribute"; review F48 follow-up, RL-1108)
namespace {
// The member and getset descriptors of an immortal C type never change tables.
// Filter its run once, even when the program later assigns __name__.
const std::vector<std::string_view>& data_descriptor_names(const ClassObject* c) {
    static std::unordered_map<const ClassObject*, std::vector<std::string_view>> found;
    auto [it, made] = found.try_emplace(c);
    auto& names = it->second;
    if (made) {
        std::string_view scope = c->table_key;
        for (const CPythonName& e : scope_entries(scope))
            if (e.kind == "member_descriptor" || e.kind == "getset_descriptor") names.push_back(e.key.substr(scope.size() + 1));
    }
    return names;
}
}  // namespace
void refuse_absent_data_descriptor(Obj obj, const Str* name) {
    for (const ClassObject* c : type_of(obj)->mro) {
        if (c->heap_type && !(c->flags & IMMORTAL)) continue;
        if (!c_type(c)) continue;                // cpython_attribute_kind's test: a program's class named after a built-in is not it
        for (std::string_view n : data_descriptor_names(c))
            if (n == name->text) refuse_omission(c, name);
    }
}
std::string_view cpython_attribute_kind(const ClassObject* owner, std::string_view name) {
    if (!c_type(owner)) return {};               // a program's class named after a built-in is not that built-in
    const CPythonName* e = cpython_find(owner->table_key, name);
    return e != nullptr ? e->kind : std::string_view{};
}
bool presents_as_builtin(Obj f) { return is_kind(f, Kind::PyFunction) && f.object()->cls == types().builtin; }
bool c_type(const ClassObject* c) { return !c->heap_type || c->prelude_class; }
bool immutable_type(const ClassObject* c) {      // Py_TPFLAGS_IMMUTABLETYPE: every static type, and a type of CPython's whose flags say so (ast's node classes do not)
    if (!c_type(c)) return false;
    auto flags = cpython_type_number("flags", c);
    return !flags || (*flags & (1 << 8)) != 0;
}
void refuse_unimplemented_operator(const char* scope, Obj a, const std::string& sym, Obj b) {
    // an instance, or the built-in type under its class: a program's classes have no row, whatever their names
    auto name = [](Obj v) {
        if (is_kind(v, Kind::Instance)) return std::string("instance");
        for (const ClassObject* c : type_of(v)->mro)
            if (!c->heap_type) return c->name;
        return type_of(v)->name;
    };
    if (cpython_has(scope, name(a) + sym + name(b)))
        throw NotImplemented("'" + type_of(a)->name + "' " + sym + " '" + type_of(b)->name + "' (CPython has it; the runtime does not yet)");
}
void refuse_absent_global(const Module* m, const Str* name) {
    if (was_filled(builtins_module(), name->text)) return;   // a builtin the program deleted: NameError
    if (cpython_has("builtins", name->text) || (cpython_has("globals", name->text) && !was_filled(m, name->text)))   // nor a module's own first names
        throw NotImplemented("the name '" + name->text + "' (CPython has it; the runtime does not yet)");
}

Module* builtins_module() {
    static Module* m = make_builtins();
    return m;
}
// PyModule_New: module_init_dict's names first, as every module's namespace starts
void note_native_module(const char* name, Module* m) {
    if (m) native_modules()[name] = m;
    else native_modules().erase(name);           // a failed execution
}
Module* native_module_named(const std::string& name) {
    auto it = native_modules().find(name);
    return it == native_modules().end() ? nullptr : it->second;
}
std::string_view native_module_name(const Module* m) {
    for (const auto& [name, module] : native_modules())
        if (module == m) return name;
    return {};
}
Module* new_module(const char* name, bool counted) {
    auto* m = new Module(name, counted);
    put(m->dict, "__name__", m->name.get());
    for (const char* n : {"__doc__", "__package__", "__loader__", "__spec__"}) put(m->dict, n, None());
    return m;
}

namespace {
}  // namespace
Dict* intrinsics() {                           // what the prelude gives the runtime, not the program
    static Dict* d = [] {
        auto* x = new Dict;
        x->flags |= IMMORTAL;
        return x;
    }();
    return d;
}
namespace {
}  // namespace

namespace {
// the L1 intrinsics that are helpers of the runtime's own (eval2's intrinsic_value)
Ref i_special(Obj, Args a) {                    // _PyObject_LookupSpecial, as the with statement uses it
    positional_only(a, "special", 2, 2);
    Obj obj = a.pos(0);
    const Str* name = name_arg(a.pos(1));
    Obj found = type_lookup(type_of(obj), intern(name->text));
    if (found.is_unset())
        raise_new("TypeError", "'" + fully_qualified_name(type_of(obj)) + "' object does not support the context manager protocol");
    // bound as any attribute of the type is: a function is a method of the object, a prelude's built-in function has no
    // __get__ and stays as it is, and a descriptor's __get__ is called as a method of it (review A39, RL-877)
    if (is_kind(found, Kind::PyFunction) && !presents_as_builtin(found)) return own(new Method(found, obj));
    return descr_get(found, obj, Obj::of(type_of(obj)));
}
}  // namespace
Ref i_lookup_special(Obj, Args a) {              // _PyObject_LookupSpecial: the bound method in a tuple, or ()
    positional_only(a, "_lookup_special", 2, 2);
    const Str* name = intern(name_arg(a.pos(1))->text);
    Obj found = type_lookup(type_of(a.pos(0)), name);
    if (found.is_unset()) {
        refuse_absent_attribute(a.pos(0), name);  // CPython's type has it and the runtime lacks it: never "absent"
        return tuple_new({});
    }
    Ref bound = descr_get(found, a.pos(0), Obj::of(type_of(a.pos(0))));
    return tuple_new({bound.get()});
}
// A type's slot as the C reads it (PyIndex_Check, PyMapping_Check, a tp_as_ field, _PyType_Lookup): the type's own MRO and
// each class's own dict. A prelude that walked `type(value).__mro__` and `vars(klass)` read two attributes of a class, which
// a metaclass's property of that name answers first (RL-644); so the walk is the runtime's, in every prelude.
Ref i_has_slot(Obj, Args a) {                    // (value, name): whether a class of its type's MRO has the name
    positional_only(a, "_has_slot", 2, 2);
    return Ref::steal(boolean(!type_lookup(type_of(a.pos(0)), intern(name_arg(a.pos(1))->text)).is_unset()));
}
Ref i_type_lookup(Obj, Args a) {                 // (value, name, absent): what the type has under the name, unbound, or `absent`
    positional_only(a, "_type_lookup", 3, 3);
    Obj found = type_lookup(type_of(a.pos(0)), intern(name_arg(a.pos(1))->text));
    return Ref::share(found.is_unset() ? a.pos(2) : found);
}
// The text the C formats into a message or a repr (PyUnicode_FromFormat's %R and %S, PyUnicodeWriter_WriteRepr): PyObject_Repr
// or PyObject_Str of the object, and then the characters of what came back. A __repr__ of the program's may return an
// instance of a str subclass, whose + (or slicing, or ==) a prelude that joined the result itself would reach (RL-748's
// class): so a prelude takes the text here, an exact str
Ref i_repr_text(Obj, Args a) {
    positional_only(a, "_repr_text", 1, 1);
    Ref r = repr_of(a.pos(0));
    return is_exact_str(r.get()) ? r : str_new(name_arg(r.get())->text);
}
Ref i_str_text(Obj, Args a) {
    positional_only(a, "_str_text", 1, 1);
    Ref r = str_of(a.pos(0));
    return is_exact_str(r.get()) ? r : str_new(name_arg(r.get())->text);
}
// What CPython's C reads of an argument once it has tested its type: the object's own data, through the concrete API
// (PyUnicode_*, PyLong_As*, PyFloat_AS_DOUBLE, PyTuple_GET_ITEM, the buffer of a bytes), which calls nothing of the object's
// class. A prelude that writes len(x), x[i], x == y, bytes(x) or int(x) on the argument reaches whatever a subclass of the
// program's overrides (RL-698). So it takes the data once, and works on that:
// _own_data(x): for an instance of a subclass of str, bytes, int, float or tuple the exact base object with the same data; an
// exact one, and anything else, as it is. The mutable ones (list, dict, bytearray) are read by their base type's methods where
// the C reads them live.
Ref i_own_data(Obj, Args a) {
    positional_only(a, "_own_data", 1, 1);
    Obj v = a.pos(0);
    if (!v.is_object()) return Ref::share(v);
    switch (v.object()->kind) {
        case Kind::IntInstance: return big_plain(v);
        case Kind::FloatInstance: return float_ref(float_value(v));
        case Kind::Str: return has_attributes(v.object()) ? str_new(name_arg(v)->text) : Ref::share(v);
        case Kind::Bytes: return has_attributes(v.object()) ? bytes_new(static_cast<BytesObject*>(v.object())->data) : Ref::share(v);
        case Kind::Tuple: return has_attributes(v.object()) ? tuple_copy(static_cast<Tuple*>(v.object())->items) : Ref::share(v);
        default: return Ref::share(v);
    }
}
// _buffer_bytes(x): the octets of a bytes or a bytearray, or of an instance of a subclass of one, as an exact bytes: what a C
// function reads through Py_buffer. An exact bytes is given back as it is.
Ref i_buffer_bytes(Obj, Args a) {
    positional_only(a, "_buffer_bytes", 1, 1);
    Obj v = a.pos(0);
    if (is_kind(v, Kind::Bytes) && !has_attributes(v.object())) return Ref::share(v);
    if (is_memoryview(v)) return bytes_new(simple_view(v));   // PyObject_GetBuffer(PyBUF_SIMPLE): contiguous, or BufferError
    if (!is_kind(v, Kind::Bytes) && !is_kind(v, Kind::ByteArray))
        raise_new("TypeError", "a bytes-like object is required, not '" + name_cut(type_of(v)->name, 100) + "'");
    return bytes_new(static_cast<BytesObject*>(v.object())->data);
}
// An error that was pending while the C did something else (cleared a field, let a reference go) and then returned NULL:
// a prelude catches it, does that work after its handler has ended, and sends the same exception on as it is, with no
// context taken from what is handled around the call and no entry for the prelude's frame (RL-650).
Ref i_raise_as_is(Obj, Args a) {
    positional_only(a, "_raise_as_is", 1, 1);
    reraise_as_is(a.pos(0));
}
// PyException_SetContext, as _PyErr_ChainExceptions1 uses it: the field is stored. `error.__context__ = first` in a prelude
// is an attribute assignment, which a __setattr__ of the exception's class takes, and may refuse (RL-759)
Ref i_set_context(Obj, Args a) {
    positional_only(a, "_set_context", 2, 2);
    set_exception_field(a.pos(0), "__context__", a.pos(1));
    return none_ref();
}
// The name of a type as the C has it. `type(x).__name__` in a prelude is an attribute of a class, which its metaclass answers
// first (a property there runs); the C reads tp_name. _type_name(x) is _PyType_Name(Py_TYPE(x)), the part of tp_name after
// its last dot, which a repr shows; _class_name(cls) the same of a class itself (RL-767)
namespace {
std::string short_type_name(const ClassObject* c) {
    std::size_t dot = c->name.rfind('.');
    return dot == std::string::npos ? c->name : c->name.substr(dot + 1);
}
}  // namespace
Ref i_arg_type(Obj, Args a) {
    positional_only(a, "_arg_type", 1, 1);
    return str_new(bad_argument_type(a.pos(0)));
}
Ref i_parsed_argument_message(Obj, Args a) {
    positional_only(a, "_parsed_argument_message", 2, 2);
    return str_new(parsed_argument_message(name_arg(a.pos(0))->text, a.pos(1)));
}
Ref i_type_name(Obj, Args a) {
    positional_only(a, "_type_name", 1, 2);
    std::string name = short_type_name(type_of(a.pos(0)));
    if (a.npos == 2) name = name_cut(name, index_value(a.pos(1)));
    return str_take(std::move(name));
}
Ref i_class_name(Obj, Args a) {
    positional_only(a, "_class_name", 1, 1);
    if (!is_kind(a.pos(0), Kind::Class)) raise_new("TypeError", "_class_name: a class is wanted");
    return str_new(short_type_name(static_cast<ClassObject*>(a.pos(0).object())));
}
Ref i_type_fullname(Obj, Args a) {               // %T: PyType_GetFullyQualifiedName of the object's type
    positional_only(a, "_type_fullname", 1, 1);
    return str_new(fully_qualified_name(type_of(a.pos(0))));
}
Ref i_class_fullname(Obj, Args a) {              // %N: PyType_GetFullyQualifiedName of a class itself
    positional_only(a, "_class_fullname", 1, 1);
    if (!is_kind(a.pos(0), Kind::Class)) raise_new("TypeError", "_class_fullname: a class is wanted");
    return str_new(fully_qualified_name(static_cast<ClassObject*>(a.pos(0).object())));
}

// GET_WARNINGS_ATTR with try_import=1. Use the same private namespace and
// import policy (D-27) as the warning machinery. Once finalizing, only look
// in sys.modules, even during the first collection before modules are cleared.
Ref unawaited_hook() {
    Dict* ns = as_function(warning_function(false))->module->dict;
    Obj lookup = dict_get(ns, Obj::of(BELLA_NAME("_unawaited_hook")));
    Ref fn = invoke(lookup, {});
    if (fn.get() == dict_get(ns, Obj::of(BELLA_NAME("_ABSENT")))) return Ref{};
    return fn;
}
// _frame(n) for the _warnings prelude (setup_context): the n-th frame above the one that called into the prelude, as
// (globals, filename, lineno), or None past the outermost; a prelude's own frames are not on the chain, as C functions' are not
Ref i_warnings_frame(Obj, Args a) {
    positional_only(a, "_frame", 1, 1);
    std::int64_t depth = index_value(a.pos(0));
    detail::FrameRecord* f = detail::current_frame();
    while (f != nullptr && !f->code->shown) f = f->caller;
    while (f != nullptr && depth-- > 0) {
        f = f->caller;
        while (f != nullptr && !f->code->shown) f = f->caller;
    }
    if (f == nullptr) return none_ref();
    Ref filename = str_new(f->code->filename);
    return tuple_new({Obj::of(f->module->dict), filename.get(), Obj::small(f->line)});
}
Ref i_number_index(Obj, Args a) {                // PyNumber_Index
    positional_only(a, "_number_index", 1, 1);
    return int_index_of(a.pos(0));
}
Ref i_dict_next(Obj, Args a) {                   // PyDict_Next: (next position, key, value) or None
    positional_only(a, "_dict_next", 2, 2);
    if (!is_kind(a.pos(0), Kind::Dict)) raise_new("TypeError", "_dict_next() needs a dict");
    auto* d = static_cast<Dict*>(a.pos(0).object());
    for (std::int64_t i = index_value(a.pos(1)); i >= 0 && static_cast<std::size_t>(i) < d->entries.size(); ++i) {
        auto& e = d->entries[static_cast<std::size_t>(i)];
        if (!e.key.is_unset()) return tuple_new({Obj::small(i + 1), e.key, e.value});
    }
    return none_ref();
}

// _PyDict_Next and _PyDict_SetItem_KnownHash for a prelude: an entry with the hash the dict stores for its key, and an
// insert by that hash, so that a key is not asked for its hash again (Match.groupdict, RL-710)
Ref i_dict_next_hashed(Obj, Args a) {            // (dict, position): (next position, key, value, hash) or None
    positional_only(a, "_dict_next_hashed", 2, 2);
    if (!is_kind(a.pos(0), Kind::Dict)) raise_new("TypeError", "_dict_next_hashed() needs a dict");
    auto* d = static_cast<Dict*>(a.pos(0).object());
    for (std::int64_t i = index_value(a.pos(1)); i >= 0 && static_cast<std::size_t>(i) < d->entries.size(); ++i) {
        auto& e = d->entries[static_cast<std::size_t>(i)];
        if (!e.key.is_unset()) {
            Ref hash = int_from_i64(e.hash);
            return tuple_new({Obj::small(i + 1), e.key, e.value, hash.get()});
        }
    }
    return none_ref();
}
Ref i_dict_set_hashed(Obj, Args a) {             // (dict, key, value, hash)
    positional_only(a, "_dict_set_hashed", 4, 4);
    if (!is_kind(a.pos(0), Kind::Dict)) raise_new("TypeError", "_dict_set_hashed() needs a dict");
    dict_set_hashed(static_cast<Dict*>(a.pos(0).object()), a.pos(1), index_value(a.pos(3)), a.pos(2));
    return none_ref();
}

// PyFloat_Pack2/4/8 and PyFloat_Unpack2/4/8 (Objects/floatobject.c) for a prelude: the IEEE 754 binary16, binary32 and binary64
// forms of a double, on a platform whose doubles are little-endian IEEE (x86-64, aarch64). Pack2 is the C's software path, Pack4
// its cast with the overflow test and the NaN payload fix, Pack8 a copy.
namespace {
std::uint64_t double_bits(double x) { std::uint64_t v; std::memcpy(&v, &x, 8); return v; }
double bits_double(std::uint64_t v) { double x; std::memcpy(&x, &v, 8); return x; }

std::uint16_t float_pack2(double x) {
    unsigned sign; int e; std::uint16_t bits;
    if (x == 0.0) { sign = std::copysign(1.0, x) == -1.0; e = 0; bits = 0; }
    else if (std::isinf(x)) { sign = x < 0.0; e = 0x1f; bits = 0; }
    else if (std::isnan(x)) {
        sign = std::copysign(1.0, x) == -1.0; e = 0x1f;
        std::uint64_t v = double_bits(x) & 0xffc0000000000ULL;
        bits = static_cast<std::uint16_t>(v >> 42);           // the NaN's type and payload
        if (!bits) bits |= (1 << 9);                           // a qNaN when there is no payload
    } else {
        sign = x < 0.0;
        if (sign) x = -x;
        double f = std::frexp(x, &e);
        if (f < 0.5 || f >= 1.0) raise_new("SystemError", "frexp() result out of range");
        f *= 2.0; e--;                                         // f in [1.0, 2.0)
        if (e >= 16) raise_new("OverflowError", "float too large to pack with e format");
        else if (e < -25) { f = 0.0; e = 0; }                  // |x| < 2**-25: zero
        else if (e < -14) { f = std::ldexp(f, 14 + e); e = 0; } // |x| < 2**-14: gradual underflow
        else { e += 15; f -= 1.0; }
        f *= 1024.0;
        bits = static_cast<std::uint16_t>(f);                  // truncated, then rounded to even
        if ((f - bits > 0.5) || ((f - bits == 0.5) && (bits % 2 == 1))) {
            ++bits;
            if (bits == 1024) { bits = 0; ++e; if (e == 31) raise_new("OverflowError", "float too large to pack with e format"); }
        }
    }
    return static_cast<std::uint16_t>(bits | (e << 10) | (sign << 15));
}

std::uint32_t float_pack4(double x) {
    float y = static_cast<float>(x);
    if (std::isinf(y) && !std::isinf(x)) raise_new("OverflowError", "float too large to pack with f format");
    std::uint32_t u32; std::memcpy(&u32, &y, 4);
    if (std::isnan(x)) {                                       // a sNaN's payload survives the conversion
        std::uint64_t v = double_bits(x);
        if ((v & (1ULL << 51)) == 0 && (u32 & 0x3fffff)) u32 &= ~(1u << 22);
        if (v & (1ULL << 63)) u32 |= (1u << 31);
        u32 -= (u32 & 0x3fffff);
        u32 += static_cast<std::uint32_t>((v & 0x7ffffffffffffULL) >> 29);
        if ((v & (1ULL << 51)) == 0 && (u32 & 0x3fffff)) u32 &= ~(1u << 22);
    }
    return u32;
}

double float_unpack2(std::uint16_t bits) {
    unsigned sign = (bits >> 15) & 1; int e = (bits >> 10) & 0x1f; unsigned f = bits & 0x3ff;
    if (e == 0x1f) {
        if (f == 0) return sign ? -INFINITY : INFINITY;
        std::uint64_t v = sign ? 0xfff0000000000000ULL : 0x7ff0000000000000ULL;
        return bits_double(v + (static_cast<std::uint64_t>(f) << 42));
    }
    double x = static_cast<double>(f) / 1024.0;
    if (e == 0) e = -14; else { x += 1.0; e -= 15; }
    x = std::ldexp(x, e);
    return sign ? -x : x;
}

double float_unpack4(std::uint32_t u32) {
    float x; std::memcpy(&x, &u32, 4);
    if (std::isnan(x) && (u32 & (1u << 22)) == 0) {           // a sNaN float stays a sNaN double
        double y = x;
        return bits_double(double_bits(y) & ~(1ULL << 51));
    }
    return x;
}
}  // namespace

Ref i_float_pack(Obj, Args a) {                  // (x, size, little_endian[, cast]) -> the size bytes of PyFloat_Pack{2,4,8};
    positional_only(a, "_float_pack", 3, 4);     // cast: the C's (float)x of np_float_complex, no overflow test, no NaN fix
    double x = float_as_double(a.pos(0));
    std::int64_t size = index_value(a.pos(1));
    bool le = truth(a.pos(2));
    bool cast = a.npos > 3 && truth(a.pos(3));
    std::uint64_t v; int n;
    if (size == 2) { v = float_pack2(x); n = 2; }
    else if (size == 4 && cast) { float y = static_cast<float>(x); std::uint32_t u32; std::memcpy(&u32, &y, 4); v = u32; n = 4; }
    else if (size == 4) { v = float_pack4(x); n = 4; }
    else if (size == 8) { v = double_bits(x); n = 8; }
    else raise_new("ValueError", "_float_pack() size must be 2, 4 or 8");
    std::string out(static_cast<std::size_t>(n), '\0');
    for (int i = 0; i < n; ++i) {
        unsigned char byte = static_cast<unsigned char>((v >> (8 * i)) & 0xff);
        out[static_cast<std::size_t>(le ? i : n - 1 - i)] = static_cast<char>(byte);
    }
    return bytes_new(out);
}

Ref i_float_unpack(Obj, Args a) {                // (data, little_endian[, cast]) -> the float of PyFloat_Unpack{2,4,8}, by the
    positional_only(a, "_float_unpack", 2, 3);   // data's length; cast: the C's (double)float of nu_float_complex, a sNaN quieted
    if (!is_kind(a.pos(0), Kind::Bytes)) raise_new("TypeError", "_float_unpack() needs bytes");
    const std::string& data = bytes_data(a.pos(0));
    bool le = truth(a.pos(1));
    bool cast = a.npos > 2 && truth(a.pos(2));
    int n = static_cast<int>(data.size());
    if (n != 2 && n != 4 && n != 8) raise_new("ValueError", "_float_unpack() needs 2, 4 or 8 bytes");
    std::uint64_t v = 0;
    for (int i = 0; i < n; ++i) {
        unsigned char byte = static_cast<unsigned char>(data[static_cast<std::size_t>(le ? i : n - 1 - i)]);
        v |= static_cast<std::uint64_t>(byte) << (8 * i);
    }
    if (n == 2) return float_ref(float_unpack2(static_cast<std::uint16_t>(v)));
    if (n == 4 && cast) { float y; std::uint32_t u32 = static_cast<std::uint32_t>(v); std::memcpy(&y, &u32, 4); return float_ref(static_cast<double>(y)); }
    if (n == 4) return float_ref(float_unpack4(static_cast<std::uint32_t>(v)));
    return float_ref(bits_double(v));
}
namespace {
Ref i_set_add(Obj, Args a) {
    positional_only(a, "set_add", 2, 2);
    set_add(a.pos(0), a.pos(1));
    return none_ref();
}
Ref i_map_add(Obj, Args a) {
    positional_only(a, "map_add", 3, 3);
    setitem(a.pos(0), a.pos(1), a.pos(2));
    return none_ref();
}
// genexpr(helper, iterable): a generator expression's object. CPython 3.15's code for one takes the iterable, which stays its
// local `.0`, and calls GET_ITER before the generator is made, so the iterator is the frame's alone. The helper takes both:
// the iterable, and the iterator in a variable its outermost loop empties when it starts (RL-488)
Ref i_genexpr(Obj, Args a) {
    positional_only(a, "genexpr", 2, 2);
    Ref it = iter(a.pos(1));
    return invoke(a.pos(0), {a.pos(1), it.get()});
}
Ref i_unpack(Obj, Args a) {                     // unpack_iterable(value, before, after): a list
    positional_only(a, "unpack", 3, 3);
    std::int64_t before = a.pos(1).small_value(), after = a.pos(2).small_value();
    std::size_t n = static_cast<std::size_t>(before + (after >= 0 ? after + 1 : 0));
    std::vector<Ref> targets(n);
    unpack(a.pos(0), targets, after >= 0 ? static_cast<int>(before) : -1);
    Ref l = list_new({});
    for (Ref& t : targets) list_append(l.get(), t.get());
    return l;
}
Obj missing_sentinel() {
    static Obj m = own(new_instance(types().object)).release();
    return m;
}
Ref i_call_args_tuple(Obj, Args a) {             // _MAKE_CALLARGS_A_TUPLE: f(*value)
    positional_only(a, "call_args_tuple", 1, 1);
    Obj v = a.pos(0);
    if (is_exact_tuple(v)) return Ref::share(v);
    // _Py_Check_ArgsIterable: an __iter__, or a sequence's __getitem__
    if (type_lookup(type_of(v), BELLA_NAME("__iter__")).is_unset() && !has_sq_item(v) &&
        !is_kind(v, Kind::List) && !is_kind(v, Kind::Dict) && !is_kind(v, Kind::Set) && !is_kind(v, Kind::Range) &&
        !is_kind(v, Kind::Iterator) && !is_kind(v, Kind::DictView) && as_str(v) == nullptr)
        raise_new("TypeError", "Value after * must be an iterable, not " + name_cut(type_of(v)->name, 200));
    std::vector<Ref> items;
    Ref it = iter(v);
    for (;;) {
        Ref x = for_next(it.get());
        if (is_end(x)) break;
        items.push_back(std::move(x));
    }
    std::vector<Obj> objs;
    objs.reserve(items.size());
    for (auto& r : items) objs.push_back(r.release());
    return tuple_steal(std::move(objs));
}

Ref i_super(Obj, Args a) {                       // zero-argument super() in a function
    positional_only(a, "super", 3, 3);
    return zero_argument_super(a.pos(0), a.pos(1), a.pos(2));
}

// try/except* (the frontend's desugar-try-star): the exception being handled, CHECK_EG_MATCH (the match then handled, as
// PyErr_SetHandledException makes it), the raise that makes the match handled in the clause (it is already: compiled, the
// raise records nothing and takes no context), _PyExc_PrepReraiseStar, and RERAISE
// The call sites the compiler gives each frame, this one's first: (file, line, function) of each frame CPython has, for the
// functions an adaptation replaces where CPython walks frame objects (logging.Logger.findCaller; runtime/replaced)
Ref i_call_sites(Obj, Args a) {
    positional_only(a, "call_sites", 0, 0);
    Ref out = list_new({});
    for (detail::FrameRecord* f = detail::current_frame(); f != nullptr; f = f->caller) {
        if (!f->code->shown) continue;
        // a frame at no line (an instruction CPython gives no location, as try/except*'s own work after a clause): f_lineno None
        Ref file = str_new(f->code->filename), name = str_new(f->code->name), line = f->line < 0 ? none_ref() : int_from_i64(f->line);
        Ref site = tuple_new({file.get(), line.get(), name.get()});
        list_append(out.get(), site.get());
    }
    return out;
}
// ---- input() at a terminal and breakpoint() (runtime/prelude/builtins.py) ----
Ref i_bella_isatty(Obj, Args a) {                // isatty(fd), of a C long
    positional_only(a, "_bella_isatty", 1, 1);
    std::int64_t fd = 0;
    return Ref::steal(boolean(int_fits_i64(a.pos(0), fd) && fd >= 0 && fd <= 0x7fffffff && isatty(static_cast<int>(fd)) != 0));
}
// PyOS_Readline, which is PyOS_StdioReadline while no readline module is loaded (Parser/myreadline.c): the C stdout flushed, the
// prompt written to the C stderr, and a line read from the C stdin: its bytes with the newline, what came before the end of the
// input when that came first, nothing at the end itself. A read a signal interrupts runs the handlers that are due (my_fgets:
// PyErr_CheckSignals) and goes on unless one raised. None is the C's NULL: a SIGINT that came with a read error is taken as the
// interrupt, and builtin_input raises KeyboardInterrupt unless a handler raised something
Ref i_bella_readline(Obj, Args a) {
    positional_only(a, "_bella_readline", 1, 1);
    std::string prompt = bytes_data(a.pos(0));
    std::fflush(stdout);
    std::fputs(prompt.c_str(), stderr);
    std::fflush(stderr);
    std::string line;
    for (;;) {
        char buffer[256];
        errno = 0;
        std::clearerr(stdin);
        if (std::fgets(buffer, sizeof buffer, stdin) != nullptr) {
            line += buffer;
            if (!line.empty() && line.back() == '\n') break;
            continue;
        }
        int err = errno;
        if (std::feof(stdin)) {                  // the end of the input: what was read stands
            std::clearerr(stdin);
            break;
        }
        if (err == EINTR) {
            check_signals();
            continue;
        }
        if (interrupt_occurred()) {
            check_signals();
            return none_ref();
        }
        break;                                   // an error: what was read stands
    }
    return bytes_new(line);
}
Ref i_bella_type_name(Obj, Args a) {             // PyErr_Format's %T: PyType_GetFullyQualifiedName of the object's type
    positional_only(a, "_bella_type_name", 1, 1);
    return str_new(fully_qualified_name(type_of(a.pos(0))));
}
// The frame a traceback's entry stands for, where an adaptation walks a traceback's frames (traceback's
// _walk_tb_with_full_positions; runtime/replaced): the frame object the frame's entries share (tb_frame), a new one for an entry
// no frame made (_PyTraceback_Add's), or None for what is no traceback, CPython's walk then being the adaptation's
Ref i_traceback_frame(Obj, Args a) {
    positional_only(a, "traceback_frame", 1, 1);
    if (!is_kind(a.pos(0), Kind::Traceback)) return none_ref();
    auto* tb = static_cast<Traceback*>(a.pos(0).object());
    if (is_kind(tb->frame_obj.get(), Kind::Frame)) return tb->frame_obj;
    return own(new FrameObject(tb->code, entry_module(tb)));
}
// The code of such a frame, where an adaptation reads a frame's code (traceback's StackSummary): the code object its function's
// __code__ gives, or None for what is no frame of the runtime's (a traceback where a frame is wanted, an object of the program's
// own making), CPython's reads then being the adaptation's. Capturing the frame's locals, which CPython reads off the frame,
// stops by name (E-02)
Ref i_frame_code(Obj, Args a) {
    positional_only(a, "frame_code", 2, 2);
    if (!is_kind(a.pos(0), Kind::Frame)) return none_ref();
    if (truth(a.pos(1))) throw NotImplemented("traceback's capture_locals (the locals of a frame, E-02)");
    const Code* c = static_cast<FrameObject*>(a.pos(0).object())->code;
    if (c->object.get().is_unset()) c->object = own(new CodeObject(c));
    return c->object;
}
// The running stack as traceback.walk_stack gives it (extract_stack, format_stack and print_stack asked for no frame;
// runtime/replaced): a frame and the line it is at for each frame a traceback would show, this frame's first. Given the
// frame a signal handler was passed, the same from the frame the signal interrupted, while that arrival's handlers run;
// afterwards the lines its frames were at are gone, and the walk stops by name. None for anything else given: a frame
// with no record (a traceback entry's, one of an earlier listing) and what is no frame are CPython's walk to read.
Ref i_stack(Obj, Args a) {
    positional_only(a, "stack", 0, 1);
    detail::FrameRecord* from = detail::current_frame();
    if (a.npos == 1) {
        if (!is_kind(a.pos(0), Kind::Frame)) return none_ref();
        auto* given = static_cast<FrameObject*>(a.pos(0).object());
        if (given->record == nullptr) return none_ref();
        if (!*given->live)
            throw NotImplemented("traceback's walk of the frame a signal handler was given, after its handlers have run (the lines its frames were at then: E-02)");
        from = given->record;
    }
    Ref out = list_new({});
    for (detail::FrameRecord* f = from; f != nullptr; f = f->caller) {
        if (!f->code->shown) continue;
        Ref frame = own(new FrameObject(f->code, f->module));
        Ref line = f->line < 0 ? none_ref() : int_from_i64(f->line);   // no line: f_lineno None (try/except*'s own work)
        Ref pair = tuple_new({frame.get(), line.get()});
        list_append(out.get(), pair.get());
    }
    return out;
}
// The globals of the frame a traceback's entry stands for (unittest's TestResult; runtime/replaced): its module's dict, an empty dict
// for an entry no frame of the program's made (_PyTraceback_Add's, as CPython's has), None for what is no traceback
Ref i_traceback_globals(Obj, Args a) {
    positional_only(a, "traceback_globals", 1, 1);
    if (!is_kind(a.pos(0), Kind::Traceback)) return none_ref();
    Module* m = entry_module(static_cast<Traceback*>(a.pos(0).object()));
    return m == nullptr ? dict_new() : Ref::share(Obj::of(m->dict));
}
// The names the frame a traceback's entry stands for can see, where traceback looks for the name that was probably meant
// (_compute_suggestion_error; runtime/replaced): its f_locals, f_globals and f_builtins, or None for what is no traceback of
// the runtime's, CPython's reads then being the adaptation's. The locals are the frame's as locals() would give them: of a
// frame still running, the frame's own now; of one an exception left, what the entry of that exception took over, read
// through the frame's link when this entry is another exception's (the first of two that one frame saw); a module's body
// and a class's have their namespace. An entry no frame of the program's made has an empty dict for both, as CPython's has.
// A frame that is over and whose locals went with it, or with the entry that had them, stops by name: CPython's frame
// object would still have them (RL-222, which waits for the collector), and so would a generator's that waits.
Ref i_traceback_names(Obj, Args a) {
    positional_only(a, "traceback_names", 1, 1);
    if (!is_kind(a.pos(0), Kind::Traceback)) return none_ref();
    auto* tb = static_cast<Traceback*>(a.pos(0).object());
    Module* module = entry_module(tb);
    Ref globals = module == nullptr ? dict_new() : Ref::share(Obj::of(module->dict));
    Ref builtins = Ref::share(Obj::of(module == nullptr || module->builtins == nullptr ? builtins_module()->dict : module->builtins));
    const Code& code = *tb->code;
    detail::FrameRecord* running = nullptr;
    for (detail::FrameRecord* f = detail::current_frame(); f != nullptr && tb->frame != 0; f = f->caller)
        if (f->id == tb->frame) {
            running = f;
            break;
        }
    if (running != nullptr && running->comprehensions > 0)
        throw NotImplemented("traceback's suggestion from a frame with a list, set or dict comprehension running in it (its variables are the frame's, PEP 709)");
    const FrameObject* kept = is_kind(tb->frame_obj.get(), Kind::Frame) ? static_cast<const FrameObject*>(tb->frame_obj.get().object()) : nullptr;
    if (kept != nullptr && !kept->owned) kept = nullptr;   // its frame runs, or is a generator's that waits
    const bool is_module = std::string_view(code.name) == "<module>";
    Ref locals;
    if (module == nullptr) {
        locals = dict_new();
    } else if ((code.flags & 0x1) == 0 && is_module) {   // a module's body: its namespace, which stays; a text's own locals
        if (module->locals != nullptr)           // while the text runs, and its frame object's f_locals after (RL-945)
            locals = Ref::share(Obj::of(module->locals));
        else if (kept != nullptr && !kept->ns.get().is_unset())
            locals = kept->ns;
        else
            locals = Ref::share(Obj::of(module->dict));
    } else if (running != nullptr) {
        if ((code.flags & 0x1) == 0) locals = Ref::share(running->ns);   // a class body's namespace
        else locals = function_locals(code, [running](int slot) { return running->slots == nullptr ? Obj{} : running->slots[slot]->get(); });
    } else if (kept != nullptr) {                // the frame is over, and its frame object has what it had then
        if ((code.flags & 0x1) == 0) {
            locals = kept->ns;
        } else {
            const std::vector<Ref>& values = kept->values;
            locals = function_locals(code, [&values](int slot) { return static_cast<std::size_t>(slot) < values.size() ? values[static_cast<std::size_t>(slot)].get() : Obj{}; });
        }
    } else {
        throw NotImplemented("traceback's suggestion from the frame of a generator that waits (its variables are the generator's while it is suspended)");
    }
    if (locals.get().is_unset()) throw NotImplemented("traceback's suggestion from a class body's frame without its namespace (E-02)");
    return tuple_new({locals.get(), globals.get(), builtins.get()});
}
// frame.clear() of the frame a traceback's entry stands for (traceback.clear_frames; runtime/replaced). A frame that is over has
// given its frame object its values (take_ownership), and they go now, each slot in place, last first, then a class body's
// namespace, as frame_tp_clear releases them (a finaliser of one still finds the ones below it, RL-917). A frame still running,
// or a generator's that waits, has given none: CPython's refuses with a RuntimeError, which clear_frames ignores. True for a
// traceback's entry, False for what is none, which the adaptation then clears as CPython does
Ref i_traceback_clear(Obj, Args a) {
    positional_only(a, "traceback_clear", 1, 1);
    if (!is_kind(a.pos(0), Kind::Traceback)) return Ref::steal(boolean(false));
    auto* entry = static_cast<Traceback*>(a.pos(0).object());
    if (!is_kind(entry->frame_obj.get(), Kind::Frame)) return Ref::steal(boolean(true));
    Ref held = entry->frame_obj;                 // the frame object lives while its values go: a finaliser may reach the traceback
    auto* frame = static_cast<FrameObject*>(held.get().object());
    if (!frame->owned) return Ref::steal(boolean(true));
    detail::clear_frame_values(frame);
    return Ref::steal(boolean(true));
}
Ref i_exception(Obj, Args a) {
    positional_only(a, "exception", 0, 0);
    return handled_exception();
}
Ref i_eg_match(Obj, Args a) {
    positional_only(a, "eg_match", 2, 2);
    auto [rest, match] = eg_match(a.pos(0), a.pos(1));
    if (match.get() != None()) set_handled_exception(match.get());
    return tuple_new({rest.get(), match.get()});
}
Ref i_raise_handled(Obj, Args a) {
    positional_only(a, "raise_handled", 1, 1);
    reraise_as_is(a.pos(0));
}
}  // namespace
// PREP_RERAISE_STAR takes the original exception off the stack (CALL_INTRINSIC_2 consumes its inputs): the handler that caught
// it holds it no more, so it dies where the statement lets go of it, at no line, before the handled exception (the last match)
// is given back at POP_EXCEPT; CPython's order of the two (RL-1222's residue; the author's fix, Question 92). `caught` is that
// handler's own exception, which the emitter names (RL-1225): the catch's PyError, or a generator's row for a handler with a
// yield in it. It is let go of only while it is that original
Ref prep_reraise_star_from(PyError& caught, Obj orig, Obj raised) {
    Ref res = prep_reraise_star(orig, raised);
    if (caught.exc.get() == orig) {
        if (detail::raising_owner() == &caught) {   // its mark too: what it pointed at may die now
            detail::raising() = Obj{};
            detail::raising_owner() = nullptr;
        }
        caught.exc = Ref{};
    }
    return res;
}
namespace {
Ref i_reraise_star(Obj, Args a) {
    positional_only(a, "reraise_star", 1, 1);
    reraise_as_is(a.pos(0));
}

// LOAD_BUILD_CLASS (RL-1167): a class statement of the program's looks __build_class__ up in its frame's builtins, before its
// body and bases are evaluated: CPython's NameError where they lack it, a stop by name where they hold another (E-01: the class
// statement is compiled), else the class statement's own. The runtime's code stands for C, which makes its types without it
struct RefusedAsync : NotImplemented {
    using NotImplemented::NotImplemented;
};
Ref i_refuse_async(Obj, Args a) {
    throw RefusedAsync(name_arg(a.pos(0))->text);
}
Ref i_load_build_class(Obj, Args a) {
    if (a.npos + a.nkw != 0) raise_new("TypeError", "load_build_class takes no arguments");
    detail::FrameRecord* f = detail::current_frame();
    if (f != nullptr && f->module != nullptr && !runtime_namespace(f->module)) {
        Obj hook = dict_get(import_builtins_of(f->module), Obj::of(BELLA_NAME("__build_class__")));
        if (hook.is_unset()) raise_new("NameError", "__build_class__ not found");
        if (hook != dict_get(builtins_copy() != nullptr ? builtins_copy() : builtins_module()->dict, Obj::of(BELLA_NAME("__build_class__"))))
            throw NotImplemented("a class statement where the builtins' __build_class__ was replaced: a class statement is compiled, E-01");
    }
    return builtin("build_class");
}
// a replaced module's class given the C type's tp_name (manifest.toml [replaced], `__bella_tp_name__`; RL-1168): "module.Name",
// its __name__ what follows the module's dot, as a prelude's C type's is (name_prefix)
Ref i_set_tp_name(Obj, Args a) {
    if (a.npos != 2 || a.nkw != 0 || !is_kind(a.pos(0), Kind::Class) || as_str(a.pos(1)) == nullptr) raise_new("TypeError", "set_tp_name(cls, name)");
    auto* c = static_cast<ClassObject*>(a.pos(0).object());
    const std::string& dotted = name_arg(a.pos(1))->text;
    std::size_t dot = dotted.rfind('.');
    if (dot == std::string::npos || dotted.substr(dot + 1) != c->name) raise_new("ValueError", "set_tp_name: '" + dotted + "' does not end in the class's name");
    c->name = dotted;
    c->name_prefix = dot + 1;
    return none_ref();
}
// INTRINSIC_PRINT in the module scope of compile(..., "single"). Read sys.displayhook after evaluating the expression.
Ref i_displayhook(Obj, Args a) {
    Ref hook = Ref::share(dict_get(native_modules()["sys"]->dict, Obj::of(BELLA_NAME("displayhook"))));
    if (hook.get().is_unset()) raise_new("RuntimeError", "lost sys.displayhook");
    return invoke(hook.get(), {a.pos(0)});
}
void register_intrinsics() {
    static bool done = false;
    if (done) return;
    done = true;
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"displayhook", i_displayhook}, {"special", i_special}, {"set_add", i_set_add}, {"map_add", i_map_add}, {"genexpr", i_genexpr}, {"unpack", i_unpack},
             {"call_args_tuple", i_call_args_tuple}, {"super", i_super}, {"exception", i_exception}, {"eg_match", i_eg_match},
             {"raise_handled", i_raise_handled}, {"reraise_star", i_reraise_star},
             {"call_sites", i_call_sites}, {"traceback_frame", i_traceback_frame}, {"frame_code", i_frame_code}, {"stack", i_stack},
             {"traceback_globals", i_traceback_globals}, {"traceback_clear", i_traceback_clear}, {"traceback_names", i_traceback_names},
             {"refuse_async", i_refuse_async}, {"load_build_class", i_load_build_class}, {"set_tp_name", i_set_tp_name}, {"tp_name_of", i_tp_name}}) {
        Ref b = own(new Builtin(name, fn));
        dict_set(intrinsics(), Obj::of(intern(name)), b.get());
    }
    dict_set(intrinsics(), Obj::of(BELLA_NAME("missing")), missing_sentinel());
}
}  // namespace

namespace prelude_match { Ref module_body(Module* m); }   // runtime/prelude/match.py: MATCH_CLASS, MATCH_KEYS and the others
namespace {
// match's helpers: a module of the runtime's own, in no sys.modules, run at the first statement that needs one of them. Its
// __intrinsics__ go to the runtime, as a prelude module's do, and it is given the one primitive it needs, a class's tp_name
bool load_match(std::string_view name) {
    static constexpr std::string_view helpers[] = {"match_is_sequence", "match_is_mapping", "match_keys", "mapping_rest", "match_class"};
    if (std::ranges::find(helpers, name) == std::end(helpers)) return false;
    static const bool loaded = [] {
        Module* m = new_module("match");
        forget_module(m);
        Ref tp_name = own(new Builtin("_bella_tp_name_of", i_bella_tp_name_of));
        dict_set(m->dict, Obj::of(BELLA_NAME("_bella_tp_name_of")), tp_name.get());
        prelude_match::module_body(m);
        for (Obj n : static_cast<List*>(dict_get(m->dict, Obj::of(BELLA_NAME("__intrinsics__"))).object())->items)
            dict_set(intrinsics(), n, dict_get(m->dict, n));
        return true;
    }();
    return loaded;
}
}  // namespace

namespace {
Dict*& builtins_copy_slot() {
    static Dict* d = nullptr;                    // owned from the program's start to the end
    return d;
}
}  // namespace
Dict* builtins_copy() { return builtins_copy_slot(); }
// _PyEval_GetBuiltin: the first Python frame (skip preludes standing for C), or
// the interpreter's builtins. A staged frame can have a dictionary of its own.
Ref eval_builtin(const Str* name) {
    auto* f = detail::current_frame();
    while (f != nullptr && !f->code->shown) f = f->caller;
    Dict* d = f == nullptr ? builtins_module()->dict : import_builtins_of(f->module);
    Obj value = dict_get(d, Obj::of(name));
    if (value.is_unset()) raise_new("AttributeError", name->text);
    return Ref::share(value);
}
Ref i_eval_builtin(Obj, Args a) {
    onearg(a, "_eval_builtin");
    return eval_builtin(name_arg(a.pos(0)));
}
// What the runtime's own code calls by name: an intrinsic, else the builtin as the program began with it (the C calls the C
// function, whatever the builtins hold by then: they are None after the exit clears them)
Ref builtin(const char* name) {
    register_intrinsics();
    Obj v = dict_get(intrinsics(), Obj::of(intern(name)));
    if (v.is_unset() && builtins_copy() != nullptr) v = dict_get(builtins_copy(), Obj::of(intern(name)));
    if (v.is_unset()) v = dict_get(builtins_module()->dict, Obj::of(intern(name)));
    if (v.is_unset()) {                          // PEP 695's intrinsics are _typing's (Objects/typevarobject.c), imported at first use
        for (const char* pep695 : {"type_params", "generic_class", "typealias", "set_type_params"})
            if (std::string_view(name) == pep695) {
                Ref module_name = str_new("_typing");
                import_module_level(module_name.get(), Obj{}, Obj{}, Obj{}, 0);   // its __intrinsics__ register themselves
                v = dict_get(intrinsics(), Obj::of(intern(name)));
            }
    }
    if (v.is_unset() && load_match(name)) v = dict_get(intrinsics(), Obj::of(intern(name)));
    if (v.is_unset()) throw NotImplemented(std::string("the intrinsic '") + name + "'");
    return Ref::share(v);
}

// ---- the intrinsics L2 calls by name (Runtime ops) ----
Ref intrinsic_call(IntrinsicSite* site, const char* intrinsic, std::initializer_list<Obj> args,
                   std::initializer_list<const Str*> kwnames, std::initializer_list<Obj> kwvalues) {
    Obj f = site->value;
    Ref found;
    if (f.is_unset()) {
        found = builtin(intrinsic);
        f = found.get();
        Obj key = Obj::of(intern(intrinsic));    // kept where the table or the copy holds it: both hold it to the end
        if (dict_get(intrinsics(), key) == f || (builtins_copy() != nullptr && dict_get(builtins_copy(), key) == f)) site->value = f;
    }
    if (kwnames.size() == 0) return invoke(f, Args{std::data(args), args.size()});
    std::vector<Obj> a(args);
    a.insert(a.end(), kwvalues.begin(), kwvalues.end());
    return invoke(f, Args{a.data(), args.size(), std::data(kwnames), kwnames.size()});
}
Ref build_slice(Obj start, Obj stop, Obj step) { return own(new SliceObject(start, stop, step)); }

Ref runtime_call(const char* intrinsic, Obj ns, Module* m, std::initializer_list<Obj> args,
                 std::initializer_list<const Str*> kwnames, std::initializer_list<Obj> kwvalues) {
    std::string_view name(intrinsic);
    std::vector<Obj> a(args);
    if (name == "import_name") return import_name(a.at(0), a.at(1), a.at(2), a.at(3), m, ns);
    if (name == "import_from") return import_from(a.at(0), intern(name_arg(a.at(1))->text));
    if (name == "class_module") return load_name(ns, m, BELLA_NAME("__name__"));   // a class body's LOAD_NAME __name__ (RL-1130)
    if (name == "import_star") {
        import_star(a.at(0), ns);
        return none_ref();
    }
    if (name == "setup_annotations") {           // SETUP_ANNOTATIONS (bytecodes.c): PyMapping_GetOptionalItem on the namespace, then a
        Obj key = Obj::of(BELLA_NAME("__annotations__"));   // new dict stored unless one was found; an exact dict is asked without running code
        bool found;
        if (is_kind(ns, Kind::Dict)) found = !dict_get(static_cast<Dict*>(ns.object()), key).is_unset();
        else {
            try {
                getitem(ns, key);
                found = true;
            } catch (const PyError& e) {
                if (!isinstance(e.exc.get(), exception_class("KeyError"))) rethrow(e);
                found = false;
            }
        }
        if (!found) {
            Ref fresh = dict_new();
            setitem(ns, key, fresh.get());
        }
        return none_ref();
    }
    Ref f = builtin(intrinsic);
    std::size_t npos = a.size();
    a.insert(a.end(), kwvalues.begin(), kwvalues.end());
    std::vector<const Str*> names(kwnames);
    return invoke(f.get(), Args{a.data(), npos, names.data(), names.size()});
}

// ---- frames ----
void detail::recursion_exceeded() {             // enter_frame's (runtime.hpp)
    --recursion_depth();
    raise_new("RecursionError", "maximum recursion depth exceeded");
}
void detail::frame_stack_exceeded() {
    --recursion_depth();
    native_stack_overflow(" while calling a Python object");
}
void detail::enter_hidden_frame() { check_native_stack(" while calling a Python object"); }
// The frames of quiet code that are running, innermost last. Such a module's own text warns with a stack level that counts
// its frames (`warnings.warn(..., stacklevel=2)` in datetime.utcnow, where CPython's C says 1): the warning takes them off
namespace {
std::vector<const detail::FrameRecord*>& quiet_frames() {
    static std::vector<const detail::FrameRecord*> running;
    return running;
}
}
void detail::enter_quiet_frame(const FrameRecord* f) { quiet_frames().push_back(f); }
void detail::leave_quiet_frame() noexcept { quiet_frames().pop_back(); }
// _quiet_callers() for the _warnings prelude: how many frames of quiet code the warning was raised under with no frame of
// the program's between, which are the levels such a module's text counts for itself and CPython's C does not have
Ref i_warnings_quiet_callers(Obj, Args a) {
    positional_only(a, "_quiet_callers", 0, 0);
    const detail::FrameRecord* f = detail::current_frame();
    while (f != nullptr && !f->code->shown) f = f->caller;
    std::int64_t n = 0;
    for (auto it = quiet_frames().rbegin(); it != quiet_frames().rend() && (*it)->caller == f; ++it) ++n;
    return Ref::steal(Obj::small(n));
}

// ---- the program ----
namespace {
void print_unraisable(Obj exc);

// what a report writes to: sys.stderr's write, called for each piece, and what it raises leaves
struct ErrSink {
    Obj file;
    void write(const std::string& piece) {
        Ref write = getattr(file, BELLA_NAME("write"));
        Ref text = str_new(piece);
        Ref first = invoke(write.get(), {text.get()});
        Ref empty = str_new("");
        Ref second = invoke(write.get(), {empty.get()});
    }
    void raw(const std::string& piece) {         // PyFile_WriteString, the C's
        Ref write = getattr(file, BELLA_NAME("write"));
        Ref text = str_new(piece);
        Ref done = invoke(write.get(), {text.get()});
    }
    void object(Obj text) {                      // PyFile_WriteObject: what repr() or str() returned is what `write` is given,
        Ref write = getattr(file, BELLA_NAME("write"));   // an instance of a str subclass as itself (RL-757)
        Ref done = invoke(write.get(), {text});
    }
};
// write_unraisable_exc_file, the default hook's work on sys.stderr (nothing when sys has none, or None): a first line from
// the message and the object, then the report of the exception. CPython hands the value to the traceback module
// (_print_exception_bltin) and falls back on the class's name and the value's text when that fails, as it does for a value
// that is no exception; here the runtime's own report stands for the module's
void write_unraisable(Obj type, Obj value, Obj tb, Obj message, Obj object) {
    Obj file = std_stream("stderr");
    if (file.is_unset() || file == None()) return;
    Ref held = Ref::share(file);
    ErrSink err{file};                           // each piece a write of its own, and the first that fails ends the report: the
    bool said = !message.is_unset() && message != None();   // error leaves, and the hook's caller reports the hook (RL-730)
    if (!object.is_unset() && object != None()) {
        if (said) {
            Ref text = str_of(message);
            err.object(text.get());
            err.raw(": ");
        } else {
            err.raw("Exception ignored in: ");
        }
        bool shown = false;
        try {                                    // PyFile_WriteObject(obj, file, 0): what the repr or its write raises is cleared
            Ref text = repr_of(object);
            err.object(text.get());
            shown = true;
        } catch (const PyError&) {
        }
        if (!shown) err.raw("<object repr() failed>");
        err.raw("\n");
    } else if (said) {
        Ref text = str_of(message);
        err.object(text.get());
        err.raw(":\n");
    }
    if (is_exception_instance(value)) {          // _print_exception_bltin(value, file); when it fails, the one exception by the C
        print_unraisable(value);
        return;
    }
    if (value.is_unset() || value == None()) {   // traceback.print_exception(None)
        write_stderr("NoneType: None\n");
        return;
    }
    // a value that is no exception: the traceback given, then `module.qualname: str(value)`
    if (!tb.is_unset() && tb != None()) throw NotImplemented("sys.unraisablehook's report of a traceback given beside a value that is no exception");
    if (type.is_unset() || type == None()) return;
    if (!is_kind(type, Kind::Class)) throw NotImplemented("sys.unraisablehook with an exc_type that is no class (CPython 3.15.2 crashes there)");
    std::string text;                            // PyFile_WriteObject(value): what its str() raises is cleared (RL-518)
    try {
        Ref shown = str_of(value);
        text = name_arg(shown.get())->text;
    } catch (const PyError&) {
        text = "<exception str() failed>";
    }
    write_stderr(fully_qualified_name(static_cast<ClassObject*>(type.object())) + ": " + text + "\n");
}
// format_unraisable_v: sys.unraisablehook(UnraisableHookArgs(class, exception, traceback, message, None)). An exception with
// no traceback gets one of the frame that is running, if any. No hook, or None for one, is the default hook; a hook that
// raises (SystemExit too) or cannot be called is reported by the default hook itself, as the object, with its own exception
void format_unraisable(const std::string* context, Ref exc, Obj shown = {}) {
    // Reverse of done: decref type, value, traceback, message and hook, then clear the writer's error.
    Ref writer_error, held, message, tb, value = std::move(exc);
    Ref type = Ref::share(Obj::of(type_of(value.get())));
    tb = Ref::share(traceback_of(value.get()));
    if (!is_kind(tb.get(), Kind::Traceback)) {
        tb = none_ref();
        if (detail::current_frame() != nullptr && is_exception_instance(value.get())) {
            traceback_from_current_frame(value.get());   // _PyTraceBack_FromFrame(NULL, frame), then PyException_SetTraceback
            tb = Ref::share(traceback_of(value.get()));
        }
    }
    message = none_ref();
    if (shown.is_unset()) {
        if (context != nullptr) message = str_new(*context);
    } else {
        try {
            Ref r = repr_of(shown);
            message = str_new(*context + name_arg(r.get())->text);
        } catch (const PyError&) {               // PyUnicode_FromFormatV failed on %R (RL-705)
            message = none_ref();
        }
    }
    auto sys = native_modules().find("sys");
    Obj hook = sys != native_modules().end() && sys->second != nullptr ? dict_get(sys->second->dict, Obj::of(BELLA_NAME("unraisablehook"))) : Obj{};
    Obj object = None();
    if (!hook.is_unset() && hook != None() && !unraisable_args_type().get().is_unset()) {
        held = Ref::share(hook);                 // the hook may replace itself
        try {
            Ref fields = tuple_new({type.get(), value.get(), tb.get(), message.get(), None()});
            Ref args = invoke(unraisable_args_type().get(), {fields.get()});
            fields = Ref{};
            Ref result = invoke(held.get(), {args.get()});
            args = Ref{};
            return;
        } catch (PyError& failed) {
            // format_unraisable_v's error label (RL-1492): hook_args is gone. Drop the
            // original before fetching the hook's failure. Its frame may still own args.
            object = held.get();
            message = str_new("Exception ignored in sys.unraisablehook");
            type = Ref{};
            value = Ref{};
            tb = Ref{};
            value = take_raised(failed);
            type = Ref::share(Obj::of(type_of(value.get())));
            tb = Ref::share(traceback_of(value.get()));
        }
    }
    try {                                        // "Call the default unraisable hook (ignore failure)"
        write_unraisable(type.get(), value.get(), tb.get(), message.get(), object);
    } catch (PyError& failed) {
        writer_error = take_raised(failed);
    }
}
}  // namespace
Ref take_raised(PyError& e) {
    if (detail::raising_owner() == &e) {
        detail::raising() = Obj{};
        detail::raising_owner() = nullptr;
    }
    return std::move(e.exc);
}
void report_unraisable(const std::string& context, Ref exc) { format_unraisable(&context, std::move(exc)); }
void report_unraisable(Ref exc) { format_unraisable(nullptr, std::move(exc)); }
void report_unraisable(const char* context, Obj shown, Ref exc) {
    std::string prefix(context);
    format_unraisable(&prefix, std::move(exc), shown);
}

namespace {
// The report CPython prints for an exception (PyErr_Display): traceback.TracebackException, compact, with its defaults
// (max_group_width 15, max_group_depth 10; Lib/traceback.py, 3.15.2), file and line only (spec D-06) and without what the
// module adds to the last line (D-28). What it reads of each exception it reads by attribute access when it builds the
// exception's record, in the module's order: its str(), its __notes__ (getattr with a default), its class's __qualname__
// and __module__, a SyntaxError's fields, __suppress_context__, and, in its queue (last in, first out), __cause__,
// __context__ and a group's parts; an exception already recorded ends a chain (RL-226), and every record, a group's parts
// included, counts as recorded once built. Whatever raises on the way ends the module's report, and CPython then prints
// the exception with its C (print_plain, below): so does this one (RL-512, RL-513).
struct Record {                                  // a TracebackException
    Ref exc;
    std::string type_name;                       // exc_type_str
    std::string text;                            // _str: _safe_string(exc, 'exception')
    Ref notes;                                   // __notes__, None for none
    bool suppress = false;
    Record* cause = nullptr;
    Record* context = nullptr;
    bool group = false;
    std::vector<Record*> parts;
    bool syntax = false;                         // _is_syntax_error, with what __init__ keeps of the exception
    Ref filename, lineno, end_lineno, source, offset, end_offset, msg;
};
std::string safe_string(Obj v, const char* what, bool use_repr) {   // _safe_string: a bare except, so anything it raises
    try {
        Ref s = use_repr ? repr_of(v) : str_of(v);
        return name_arg(s.get())->text;
    } catch (const PyError&) {
        return std::string("<") + what + " " + (use_repr ? "repr" : "str") + "() failed>";
    }
}
std::string shown_text(Obj v) {                  // "{}".format(v)
    Ref s = str_of(v);
    return name_arg(s.get())->text;
}
struct Records {
    std::vector<std::unique_ptr<Record>> all;
    std::unordered_set<const Object*> seen;      // _seen
    Record* make(Obj exc) {                       // TracebackException.__init__, as far as the report reads it
        if (!is_kind(exc, Kind::Instance) || !is_subclass(type_of(exc), exception_class("BaseException")))
            raise_new("AttributeError", "'" + name_cut(type_of(exc)->name, 100) + "' object has no attribute '__traceback__'");   // a group's part that is no exception
        seen.insert(exc.object());
        auto r = std::make_unique<Record>();
        r->exc = Ref::share(exc);
        r->text = safe_string(exc, "exception", false);
        try {                                    // getattr(exc_value, '__notes__', None); what else it raises becomes the note
            Ref notes = optional_getattr(exc, BELLA_NAME("__notes__"));
            r->notes = notes.get().is_unset() ? none_ref() : std::move(notes);
        } catch (const PyError& e) {
            if (!isinstance(e.exc.get(), exception_class("Exception"))) rethrow(e);
            Ref text = str_new("Ignored error getting __notes__: " + safe_string(e.exc.get(), "__notes__", true));
            r->notes = list_new({text.get()});
        }
        // exc_type.__qualname__ and exc_type.__module__, as attributes (a metaclass may answer: RL-519), then exc_type_str
        Obj type = Obj::of(type_of(exc));
        Ref qualname = getattr(type, BELLA_NAME("__qualname__"));
        Ref module = getattr(type, BELLA_NAME("__module__"));
        const Str* mod = as_str(module.get());
        if (mod != nullptr && (mod->text == "__main__" || mod->text == "builtins")) {
            r->type_name = shown_text(qualname.get());
        } else {
            const Str* qual = as_str(qualname.get());
            if (qual == nullptr) raise_new("TypeError", "can only concatenate str (not \"" + name_cut(type_of(qualname.get())->name, 200) + "\") to str");
            r->type_name = (mod != nullptr ? mod->text : std::string("<unknown>")) + "." + qual->text;
        }
        if (is_subclass(type_of(exc), exception_class("SyntaxError"))) {
            r->syntax = true;
            r->filename = getattr(exc, BELLA_NAME("filename"));
            Ref lno = getattr(exc, BELLA_NAME("lineno"));
            r->lineno = lno.get() == None() ? none_ref() : str_of(lno.get());
            Ref end_lno = getattr(exc, BELLA_NAME("end_lineno"));
            r->end_lineno = end_lno.get() == None() ? none_ref() : str_of(end_lno.get());
            r->source = getattr(exc, BELLA_NAME("text"));
            r->offset = getattr(exc, BELLA_NAME("offset"));
            r->end_offset = getattr(exc, BELLA_NAME("end_offset"));
            r->msg = getattr(exc, BELLA_NAME("msg"));
            Ref metadata = optional_getattr(exc, BELLA_NAME("_metadata"));
            if (!metadata.get().is_unset() && truth(metadata.get()))
                throw NotImplemented("the report of a SyntaxError that carries the parser's _metadata (its keyword suggestion needs a parser, E-01)");
        }
        Ref suppress = getattr(exc, BELLA_NAME("__suppress_context__"));
        r->suppress = truth(suppress.get());
        all.push_back(std::move(r));
        return all.back().get();
    }
};
bool is_exception_value(Obj v) { return is_kind(v, Kind::Instance) && is_subclass(type_of(v), exception_class("BaseException")); }
Record* build_records(Records& rs, Obj exc) {
    Record* top = rs.make(exc);
    std::vector<std::pair<Record*, Ref>> queue{{top, Ref::share(exc)}};
    while (!queue.empty()) {
        auto [te, e] = std::move(queue.back());
        queue.pop_back();
        Ref cause = getattr(e.get(), BELLA_NAME("__cause__"));
        Record* c = nullptr;
        if (is_exception_value(cause.get()) && !rs.seen.contains(cause.get().object())) c = rs.make(cause.get());
        Ref suppress = getattr(e.get(), BELLA_NAME("__suppress_context__"));
        bool need_context = c == nullptr && !truth(suppress.get());   // compact
        Ref context = getattr(e.get(), BELLA_NAME("__context__"));
        Record* x = nullptr;
        if (need_context && is_exception_value(context.get()) && !rs.seen.contains(context.get().object())) x = rs.make(context.get());
        Ref parts;
        if (is_exception_group(e.get())) {       // `for e in exc_value.exceptions`: whatever it is, iterated (RL-512)
            Ref given = getattr(e.get(), BELLA_NAME("exceptions"));
            parts = invoke(Obj::of(types().list), {given.get()});
            te->group = true;
            for (Obj part : static_cast<List*>(parts.get().object())->items) te->parts.push_back(rs.make(part));
        }
        te->cause = c;
        te->context = x;
        if (c != nullptr) queue.emplace_back(c, Ref::share(cause.get()));
        if (x != nullptr) queue.emplace_back(x, Ref::share(context.get()));
        if (te->group) {
            auto& items = static_cast<List*>(parts.get().object())->items;
            for (std::size_t i = 0; i < te->parts.size(); ++i) queue.emplace_back(te->parts[i], Ref::share(items[i]));
        }
    }
    return top;
}
bool notes_sequence(Obj notes) {                 // isinstance(notes, collections.abc.Sequence) and not a str or bytes
    if (is_kind(notes, Kind::Str) || is_kind(notes, Kind::Bytes)) return false;
    if (is_kind(notes, Kind::List) || is_kind(notes, Kind::Tuple) || is_kind(notes, Kind::Range) || is_kind(notes, Kind::ByteArray)) return true;
    Dict* modules = sys_modules();
    Obj abc = dict_get(modules, Obj::of(BELLA_NAME("_collections_abc")));
    if (abc.is_unset() || !is_kind(abc, Kind::Module)) {
        // nothing registered anything with the ABCs: a type of the runtime's is one when CPython registers it, and a class of the
        // program's could only be one by deriving from Sequence, which needs the module
        return false;
    }
    Ref sequence = getattr(abc, BELLA_NAME("Sequence"));
    return instance_of(notes, sequence.get());
}
// The report's writer: `print(line, file=file, end="")` for each piece traceback yields, so the file is given the piece and
// then an empty string, and is not flushed (RL-516). What the file raises is the report's failure
struct PrintContext {                            // _ExceptionPrintContext
    int depth = 0;
    bool need_close = false;
    std::string indent() const { return std::string(2 * depth, ' '); }
};
void emit(ErrSink& err, const PrintContext& ctx, std::string_view text, char margin = '|') {   // textwrap.indent of one piece, every line
    std::string prefix = ctx.indent();
    if (ctx.depth) prefix += std::string(1, margin) + " ";
    std::string out;
    std::size_t at = 0;
    while (at < text.size()) {
        std::size_t nl = text.find('\n', at);
        std::size_t stop = nl == std::string_view::npos ? text.size() : nl + 1;
        out += prefix;
        out += text.substr(at, stop - at);
        at = stop;
    }
    err.write(out);
}
constexpr std::size_t RECURSIVE_CUTOFF = 3;      // _RECURSIVE_CUTOFF, TB_RECURSIVE_CUTOFF
std::string repeated_line(std::size_t count) {
    count -= RECURSIVE_CUTOFF;
    return "  [Previous line repeated " + std::to_string(count) + " more time" + (count > 1 ? "s" : "") + "]\n";
}
// StackSummary._extract_from_extended_frame_gen for the built-in report: sys.tracebacklimit, less than zero as zero, keeps
// the newest entries, cut as the module's slice `frames[len(frames) - limit:]` cuts them: a limit between the number of
// entries and twice that number leaves fewer (measured on 3.15.2). A limit that is no int fails there (RL-511)
std::vector<const Traceback*> stack_entries(Obj tb) {
    std::vector<const Traceback*> all;
    for (Obj t = tb; is_kind(t, Kind::Traceback); t = static_cast<Traceback*>(t.object())->next.get()) all.push_back(static_cast<Traceback*>(t.object()));
    Module* sys = native_module_named("sys");
    Obj limit = sys == nullptr ? Obj{} : dict_get(sys->dict, Obj::of(BELLA_NAME("tracebacklimit")));
    if (limit.is_unset() || limit == None()) return all;
    Ref zero = int_from_i64(0);
    Ref negative = compare(CmpOp::Lt, limit, zero.get());
    std::int64_t n = 0;
    if (!truth(negative.get())) {
        if (!is_int(limit)) raise_new("TypeError", "slice indices must be integers or None or have an __index__ method");
        if (!int_fits_i64(limit, n)) return all;
    }
    std::int64_t size = static_cast<std::int64_t>(all.size()), start = size - n;
    if (start < 0) start = std::max<std::int64_t>(start + size, 0);
    all.erase(all.begin(), all.begin() + start);
    return all;
}
void emit_stack(ErrSink& err, const PrintContext& ctx, const std::vector<const Traceback*>& entries) {   // StackSummary.format: file and line (D-06)
    const Traceback* last = nullptr;
    std::size_t count = 0;
    for (const Traceback* e : entries) {
        if (last == nullptr || std::string_view(last->code->filename) != e->code->filename || last->line != e->line ||
            std::string_view(last->code->name) != e->code->name) {
            if (count > RECURSIVE_CUTOFF) emit(err, ctx, repeated_line(count));
            last = e;
            count = 0;
        }
        if (++count > RECURSIVE_CUTOFF) continue;
        emit(err, ctx, std::string("  File \"") + e->code->filename + "\", line " + std::to_string(e->line) + ", in " + e->code->name + "\n");
    }
    if (count > RECURSIVE_CUTOFF) emit(err, ctx, repeated_line(count));
}
// _format_syntax_error: where the problem was found, from the exception's own fields (RL-515)
void emit_syntax_error(ErrSink& err, const PrintContext& ctx, const Record& r) {
    std::string suffix;
    if (r.lineno.get() != None()) {
        std::string name = truth(r.filename.get()) ? shown_text(r.filename.get()) : std::string("<string>");
        emit(err, ctx, "  File \"" + name + "\", line " + name_arg(r.lineno.get())->text + "\n");
    } else if (r.filename.get() != None()) {
        suffix = " (" + shown_text(r.filename.get()) + ")";
    }
    if (const Str* text = as_str(r.source.get())) {
        std::u32string all;
        for (std::size_t i = 0; i < text->length; ++i) all.push_back(text->at(i));
        std::u32string rtext = all;
        while (!rtext.empty() && rtext.back() == U'\n') rtext.pop_back();
        std::size_t lead = 0;
        while (lead < rtext.size() && (rtext[lead] == U' ' || rtext[lead] == U'\n' || rtext[lead] == U'\f')) ++lead;
        std::u32string ltext = rtext.substr(lead);
        auto utf8 = [](std::u32string_view cps) {
            std::string out;
            for (char32_t c : cps) Str::append_utf8(out, c);
            return out;
        };
        std::int64_t spaces = static_cast<std::int64_t>(lead);
        Obj offset_given = r.offset.get();
        if (offset_given == None()) {
            emit(err, ctx, "    " + utf8(ltext) + "\n");
        } else if (is_int(offset_given)) {
            auto small = [](Obj v) {             // a column: what does not fit is as far as any line goes
                std::int64_t x = 0;
                if (!int_fits_i64(v, x)) {
                    Ref zero = int_from_i64(0);
                    Ref negative = compare(CmpOp::Lt, v, zero.get());
                    x = truth(negative.get()) ? INT64_MIN / 4 : INT64_MAX / 4;
                }
                return std::clamp<std::int64_t>(x, INT64_MIN / 4, INT64_MAX / 4);
            };
            std::int64_t offset = small(offset_given), end_offset;
            Ref same_line = compare(CmpOp::Eq, r.lineno.get(), r.end_lineno.get());
            if (truth(same_line.get())) {
                Obj end_given = r.end_offset.get();
                bool usable = false;
                if (is_int(end_given)) {
                    Ref zero = int_from_i64(0);
                    Ref nonzero = compare(CmpOp::Ne, end_given, zero.get());
                    usable = truth(nonzero.get());
                }
                end_offset = usable ? small(end_given) : offset;
            } else {
                end_offset = static_cast<std::int64_t>(rtext.size()) + 1;
            }
            std::int64_t whole = static_cast<std::int64_t>(all.size());
            if (whole != 0 && offset > whole) offset = whole + 1;
            if (whole != 0 && end_offset > whole) end_offset = whole + 1;
            if (offset >= end_offset || end_offset < 0) end_offset = offset + 1;
            std::int64_t colno = offset - 1 - spaces, end_colno = end_offset - 1 - spaces;
            emit(err, ctx, "    " + utf8(ltext) + "\n");
            if (colno >= 0) {
                std::string carets = "    ";
                for (std::int64_t i = 0; i < colno && i < static_cast<std::int64_t>(ltext.size()); ++i)
                    Str::append_utf8(carets, unicode_is_space(static_cast<std::uint32_t>(ltext[static_cast<std::size_t>(i)])) ? ltext[static_cast<std::size_t>(i)] : U' ');
                if (end_colno > colno) carets += std::string(static_cast<std::size_t>(end_colno - colno), '^');
                emit(err, ctx, carets + "\n");
            }
        }
    }
    std::string msg = truth(r.msg.get()) ? shown_text(r.msg.get()) : std::string("<no detail available>");
    emit(err, ctx, r.type_name + ": " + msg + suffix + "\n");
}
void emit_exception_only(ErrSink& err, const PrintContext& ctx, const Record& r) {   // format_exception_only(), depth 0
    if (r.syntax) emit_syntax_error(err, ctx, r);
    else emit(err, ctx, r.text.empty() ? r.type_name + "\n" : r.type_name + ": " + r.text + "\n");
    auto note_lines = [&](const std::string& note) {   // _format_note: each line a piece of its own
        std::size_t at = 0;
        while (true) {
            std::size_t nl = note.find('\n', at);
            emit(err, ctx, note.substr(at, nl == std::string::npos ? std::string::npos : nl - at) + "\n");
            if (nl == std::string::npos) break;
            at = nl + 1;
        }
    };
    Obj notes = r.notes.get();
    if (notes != None() && notes_sequence(notes)) {
        Ref it = iter(notes);                    // `for note in self.__notes__`: each is printed before the next is asked for
        for (Ref note = for_next(it.get()); !is_end(note); note = next_after(note, it.get())) note_lines(safe_string(note.get(), "note", false));
    } else if (notes != None()) {
        note_lines(safe_string(notes, "__notes__", true));
    }
}
void format_record(ErrSink& err, PrintContext& ctx, Record* top) {   // TracebackException.format(chain=True)
    static const char* const CAUSE = "\nThe above exception was the direct cause of the following exception:\n\n";
    static const char* const CONTEXT = "\nDuring handling of the above exception, another exception occurred:\n\n";
    static constexpr int MAX_WIDTH = 15, MAX_DEPTH = 10;
    std::vector<std::pair<const char*, Record*>> output;
    for (Record* exc = top; exc != nullptr;) {
        const char* msg = nullptr;
        Record* next = nullptr;
        if (exc->cause != nullptr) {
            msg = CAUSE;
            next = exc->cause;
        } else if (exc->context != nullptr && !exc->suppress) {
            msg = CONTEXT;
            next = exc->context;
        }
        output.emplace_back(msg, exc);
        exc = next;
    }
    for (auto it = output.rbegin(); it != output.rend(); ++it) {
        if (it->first != nullptr) emit(err, ctx, it->first);
        Record* exc = it->second;
        std::vector<const Traceback*> stack = stack_entries(traceback_of(exc->exc.get()));   // exc.stack: empty is no stack
        if (!exc->group) {
            if (!stack.empty()) {
                emit(err, ctx, "Traceback (most recent call last):\n");
                emit_stack(err, ctx, stack);
            }
            emit_exception_only(err, ctx, *exc);
            continue;
        }
        if (ctx.depth > MAX_DEPTH) {
            emit(err, ctx, "... (max_group_depth is " + std::to_string(MAX_DEPTH) + ")\n");
            continue;
        }
        bool toplevel = ctx.depth == 0;
        if (toplevel) ++ctx.depth;
        if (!stack.empty()) {
            emit(err, ctx, "Exception Group Traceback (most recent call last):\n", toplevel ? '+' : '|');
            emit_stack(err, ctx, stack);
        }
        emit_exception_only(err, ctx, *exc);
        int num = static_cast<int>(exc->parts.size());
        int n = num <= MAX_WIDTH ? num : MAX_WIDTH + 1;
        ctx.need_close = false;
        for (int i = 0; i < n; ++i) {
            bool last = i == n - 1;
            if (last) ctx.need_close = true;     // the closing frame may be added by a recursive call
            bool truncated = i >= MAX_WIDTH;
            std::string title = truncated ? "..." : std::to_string(i + 1);
            err.write(ctx.indent() + (i == 0 ? "+-" : "  ") + "+---------------- " + title + " ----------------\n");
            ++ctx.depth;
            if (!truncated) {
                format_record(err, ctx, exc->parts[i]);
            } else {
                int remaining = num - MAX_WIDTH;
                emit(err, ctx, "and " + std::to_string(remaining) + " more exception" + (remaining > 1 ? "s" : "") + "\n");
            }
            if (last && ctx.need_close) {
                err.write(ctx.indent() + "+------------------------------------\n");
                ctx.need_close = false;
            }
            --ctx.depth;
        }
        if (toplevel) ctx.depth = 0;
    }
}
// What _PyErr_Display prints itself when the traceback module's report failed (Python/pythonrun.c: print_exception_recursive,
// print_exception; Python/traceback.c: _PyTraceBack_Print): the chain by the exceptions' own fields, each traceback with the
// C's reading of sys.tracebacklimit (an int: nothing at all for zero or less, the newest that many; else the newest 1000),
// repeated entries folded, then the class and str() of the value. A group is printed as any exception and notes are not
// printed. Each piece is a write of its own, as the C makes them
template<bool unraisable_syntax = false>
void print_plain_one(ErrSink& err, Obj value, bool past_traceback = false) {  // print_exception
    if (!is_exception_value(value)) {
        err.raw("TypeError: print_exception(): Exception expected for value, ");
        err.raw(type_of(value)->name);
        err.raw(" found\n");
        return;
    }
    if (!unraisable_syntax && is_subclass(type_of(value), exception_class("SyntaxError")))
        throw NotImplemented("the report of a SyntaxError by CPython's C, after its traceback module failed on the exception");
    Obj tb = exception_field(value, "__traceback__");
    try {
    if (is_kind(tb, Kind::Traceback)) {
        std::vector<const Traceback*> all;
        for (Obj t = tb; is_kind(t, Kind::Traceback); t = static_cast<Traceback*>(t.object())->next.get()) all.push_back(static_cast<Traceback*>(t.object()));
        Module* sys = native_module_named("sys");
        Obj given = sys == nullptr ? Obj{} : dict_get(sys->dict, Obj::of(BELLA_NAME("tracebacklimit")));
        std::int64_t limit = 1000;               // PyTraceBack_LIMIT
        bool print = true;
        if (!given.is_unset() && is_int(given)) {
            if (!int_fits_i64(given, limit)) {
                Ref zero = int_from_i64(0);
                Ref negative = compare(CmpOp::Lt, given, zero.get());
                print = !truth(negative.get());
                limit = INT64_MAX;
            } else if (limit <= 0) {
                print = false;
            }
        }
        if (print) {
            err.raw("Traceback (most recent call last):\n");
            std::size_t skip = static_cast<std::int64_t>(all.size()) > limit ? all.size() - static_cast<std::size_t>(limit) : 0;
            const Traceback* last = nullptr;
            std::size_t count = 0;
            for (std::size_t i = skip; i < all.size(); ++i) {
                const Traceback* e = all[i];
                if (last == nullptr || std::string_view(last->code->filename) != e->code->filename || last->line != e->line ||
                    std::string_view(last->code->name) != e->code->name) {
                    if (count > RECURSIVE_CUTOFF) err.raw(repeated_line(count));
                    last = e;
                    count = 0;
                }
                if (++count > RECURSIVE_CUTOFF) continue;
                err.raw(std::string("  File \"") + e->code->filename + "\", line " + std::to_string(e->line) + ", in " + e->code->name + "\n");
            }
            if (count > RECURSIVE_CUTOFF) err.raw(repeated_line(count));
        }
    }
    } catch (const PyError& e) {                 // write_unraisable_exc_file: "continue even if writing the traceback failed"
        if (!past_traceback) rethrow(e);
    }
    ClassObject* type = type_of(value);          // print_exception_message
    const Str* mod = nullptr;
    Ref module;
    try {
        module = getattr(Obj::of(type), BELLA_NAME("__module__"));
        mod = as_str(module.get());
    } catch (const PyError&) {
    }
    if (past_traceback) {
        // write_unraisable_exc_file's own lines, which differ from print_exception_message in three places: "<unknown>" has
        // no dot, the colon is written whatever the value's text is, and the text (or the words for a str() that failed)
        // is a write of its own after it (RL-760)
        if (mod == nullptr) {
            err.raw("<unknown>");
        } else if (mod->text != "builtins" && mod->text != "__main__") {
            Ref shown = str_of(module.get());
            err.object(shown.get());
            err.raw(".");
        }
        err.raw(type->qualname);
        err.raw(": ");
        bool written = false;
        try {
            Ref s = str_of(value);
            err.object(s.get());
            written = true;
        } catch (const PyError&) {
        }
        if (!written) err.raw("<exception str() failed>");
        err.raw("\n");
        return;
    }
    if (mod == nullptr) {
        err.raw("<unknown>.");
    } else if (mod->text != "builtins" && mod->text != "__main__") {
        err.raw(mod->text);
        err.raw(".");
    }
    err.raw(type->qualname);                     // PyType_GetQualName: the class's own
    try {
        Ref s = str_of(value);
        const std::string& text = name_arg(s.get())->text;
        if (!text.empty()) err.raw(": ");
        err.raw(text);
    } catch (const PyError&) {
        err.raw(": <exception str() failed>");
    }
    err.raw("\n");
}
// Only write_unraisable_exc_file prints a SyntaxError like any other exception. Select that
// specialization here so print_exception keeps its unconditional SyntaxError check.
[[gnu::cold, gnu::noinline]] void print_unraisable_one(ErrSink& err, Obj value) {
    if (is_subclass(type_of(value), exception_class("SyntaxError"))) print_plain_one<true>(err, value, true);
    else print_plain_one(err, value, true);
}
void print_plain(ErrSink& err, Obj value, std::unordered_set<const Object*>& seen) {   // print_exception_recursive
    seen.insert(value.object());                 // print_exception_cause_and_context
    if (is_exception_value(value)) {
        Obj cause = exception_field(value, "__cause__");
        Obj other;
        const char* message = nullptr;
        if (!cause.is_unset() && cause != None()) {
            if (!seen.contains(cause.object())) {
                other = cause;
                message = "The above exception was the direct cause of the following exception:\n";
            }
        } else {
            Obj suppress = exception_field(value, "__suppress_context__");
            Obj context = exception_field(value, "__context__");
            if ((suppress.is_unset() || !truth(suppress)) && !context.is_unset() && context != None() && !seen.contains(context.object())) {
                other = context;
                message = "During handling of the above exception, another exception occurred:\n";
            }
        }
        if (message != nullptr) {                // print_chained
            print_plain(err, other, seen);
            err.raw("\n");
            err.raw(message);
            err.raw("\n");
        }
    }
    print_plain_one(err, value);
}
// write_unraisable_exc_file tries to import traceback._print_exception_bltin. A None entry
// halts the import (_find_and_load). After finalize_modules disables the finders, only
// a cached module can still be imported (_find_spec).
bool traceback_can_load() {
    return !shutting_down() && dict_get(native_module_named("sys")->dict, Obj::of(BELLA_NAME("meta_path"))) != None();
}
bool traceback_available() {
    Obj module = dict_get(sys_modules(), Obj::of(BELLA_NAME("traceback")));
    if (!module.is_unset()) return module != None();
    return traceback_can_load();
}
// _PyErr_Display tries traceback._print_exception_bltin(value) first. Use the
// program's module when supplied or compiled in, including import's __spec__ check.
[[gnu::cold]] bool try_invalid_printer(Obj file, Obj value) {
    Ref module = import_display_traceback();
    if (!module.get().is_unset()) {
        Ref printer = getattr(module.get(), BELLA_NAME("_print_exception_bltin"));
        module = Ref{};                          // PyImport_ImportModuleAttr releases it before the call
        if (!is_callable(printer.get())) return false;
        Ref result = invoke(printer.get(), {value});
        printer = Ref{};                         // before the result, as in Python/pythonrun.c
        return true;
    }
    // The runtime's own report when the program does not hold traceback.
    // _parse_value_tb accepts None, otherwise it tests isinstance before formatting the error.
    if (!traceback_can_load()) return false;
    if (value == None()) {
        write_object(str_new("NoneType: None\n").get(), file, true);
        write_object(Obj::of(BELLA_NAME("")), file, true);   // TracebackException.print uses end=""
        return true;
    }
    if (instance_of(value, Obj::of(exception_class("BaseException")))) {
        getattr(value, BELLA_NAME("__traceback__"));
        throw NotImplemented("sys.excepthook with a proxy for an exception that supplies a traceback");
    }
    Ref name = getattr(Obj::of(type_of(value)), BELLA_NAME("__name__"));
    Ref word = object_format(name.get(), BELLA_NAME(""));
    name = Ref{};                                // FORMAT_SIMPLE consumes its input before BUILD_STRING
    return false;
}
[[gnu::cold, gnu::noinline]] Ref display_invalid_exception(Obj value) {
    HoldLooks hold;
    Obj file = std_stream("stderr");
    if (file.is_unset())
        throw NotImplemented("the report of an exception after sys.stderr was deleted (CPython writes the object's address and reference count to the C stream)");
    if (file == None()) return none_ref();
    Ref held = Ref::share(file);
    try {
        if (try_invalid_printer(file, value)) return none_ref();
    } catch (const PyError&) {
        // _PyErr_Display clears traceback's error.
    }
    try {
        // print_exception_invalid_type: each PyFile_WriteString gets and releases its own writer.
        write_object(str_new("TypeError: print_exception(): Exception expected for value, ").get(), file, true);
        write_object(str_new(type_of(value)->name).get(), file, true);
        write_object(str_new(" found\n").get(), file, true);
    } catch (const PyError&) {
        throw NotImplemented("the report of an exception when sys.stderr cannot be written (CPython writes the object's address and reference count to the C stream)");
    }
    try {
        Ref result = invoke(getattr(file, BELLA_NAME("flush")).get(), {});
    } catch (const PyError&) {
    }
    return none_ref();
}
// PyErr_Display. `chain` is false for the unraisable hook's own fallback, which prints the one exception
template<bool try_traceback = true>
void print_traceback(Obj exc, bool chain) {
    HoldLooks hold;                              // the report stands for traceback's Python: no check of the C's own in it (D-25 (f))
    if (native_module_named("sys") == nullptr) { // before there is a sys there is no report to make: the C stream has the class
        err_stream().write(std::string(type_of(exc)->name) + "\n");
        return;
    }
    Obj file = std_stream("stderr");
    if (file.is_unset())
        throw NotImplemented("the report of an exception after sys.stderr was deleted (CPython writes the object's address and reference count to the C stream)");
    if (file == None()) return;
    Ref held = Ref::share(file);
    ErrSink err{file};
    try {
        if constexpr (try_traceback) {
            Records rs;
            Record* top = build_records(rs, exc);    // TracebackException(...): nothing is written while it is made
            PrintContext ctx;
            format_record(err, ctx, top);            // written as it is formatted: what was written stays when a later piece fails
            return;
        }
    } catch (const PyError&) {
        // "traceback module failed, fall back to pure C": the error is cleared
    }
    try {
        std::unordered_set<const Object*> seen;
        if (chain) print_plain(err, exc, seen);
        else print_unraisable_one(err, exc);
    } catch (const PyError& e) {
        if (!chain) rethrow(e);                  // write_unraisable_exc_file failed: the hook has failed, and its caller reports that (RL-730)
        throw NotImplemented("the report of an exception when sys.stderr cannot be written (CPython writes the object's address and reference count to the C stream)");
    }
    try {                                        // _PyFile_Flush, its error dropped by PyErr_Display and returned by the unraisable hook
        Ref flush = getattr(file, BELLA_NAME("flush"));
        Ref done = invoke(flush.get(), {});
    } catch (const PyError& e) {
        if (!chain) rethrow(e);
    }
}
void print_traceback(Obj exc) { print_traceback(exc, true); }

// Keep the import check out of PyErr_Display. A failed import and a failed display
// both reach the same unchained fallback, including its writes and flush.
[[gnu::cold, gnu::noinline]] void print_unraisable(Obj exc) {
    HoldLooks hold;
    bool available = false;
    try {
        available = traceback_available();
    } catch (const PyError&) {
        // Clear the import error before writing the fallback.
    }
    if (available) print_traceback(exc, false);
    else print_traceback<false>(exc, false);
}

// Keep the owning Ref and its cleanup entirely off the successful call paths.
[[gnu::cold, gnu::noinline]] void report_failed_call(const char* context, Obj shown, PyError& e) {
    report_unraisable(context, shown, take_raised(e));
}

// a finaliser's exception is reported and dropped; the exception being propagated, if any,
// stays the one frame records attach to (A9-4)
// slot_tp_finalize's lookup_maybe_method and call_unbound_noarg: a function, or a method of a built-in type, is called with
// the object; anything else the class has under __del__ is bound by its own __get__, if it has one, and called with nothing
// (a staticmethod, a classmethod, another descriptor, a builtin function, None: RL-597). A binding that raises leaves no
// finaliser to call, and its error goes when the exception that was in flight is put back.
void call_finalizer(Obj fn, Obj self) {
    Obj saved = detail::raising();
    const void* owner = detail::raising_owner();
    auto restore = [&] {
        detail::raising() = saved;
        detail::raising_owner() = owner;
    };
    bool unbound = (is_kind(fn, Kind::PyFunction) && !presents_as_builtin(fn)) ||
                   (is_kind(fn, Kind::Builtin) && static_cast<Builtin*>(fn.object())->self.is_unset() &&
                    static_cast<Builtin*>(fn.object())->binding == Binding::Method);
    Ref del = Ref::share(fn);
    try {
        if (!unbound) {
            try {
                del = descr_get(fn, self, Obj::of(type_of(self)));
            } catch (const PyError&) {
                return restore();
            }
        }
        try {
            Ref r = unbound ? invoke(fn, {self}) : invoke(del.get(), Args{});
        } catch (PyError& e) {
            report_failed_call("Exception ignored while calling deallocator ", del.get(), e);
        }
    } catch (const NotImplemented& e) {          // a refusal in a finaliser still stops the program
        stop_where_nothing_leaves(e, dynamic_cast<const RefusedAsync*>(&e) != nullptr);
    }
    restore();
}
const bool finalizer_hook_installed = (finalizer_hook() = call_finalizer, true);
[[gnu::cold, gnu::noinline]] void report_failed_weakref(Obj fn, Obj holder, PyError& e) {
    // handle_weakref_callbacks (gc.c) leaves the callback attached. PyObject_ClearWeakRefs
    // detaches it before handle_callback, even during a collection (object.hpp).
    report_failed_call(weak_record(holder.object())->callback != 0
                       ? "Exception ignored on calling weakref callback "
                       : "Exception ignored while calling weakref callback ", fn, e);
}
// handle_callback: what a weak reference's callback raises is reported, and goes no further
void call_weakref_callback(Obj fn, Obj holder) {
    Obj saved = detail::raising();
    const void* owner = detail::raising_owner();
    const Obj args[] = {holder};
    try {
        Ref r = invoke(fn, Args{args, 1});
    } catch (PyError& e) {
        report_failed_weakref(fn, args[0], e);
    } catch (const NotImplemented& e) {          // a refusal in a callback still stops the program
        stop_where_nothing_leaves(e, dynamic_cast<const RefusedAsync*>(&e) != nullptr);
    }
    detail::raising() = saved;
    detail::raising_owner() = owner;
}
const bool weakref_hook_installed = (weakref_callback_hook() = call_weakref_callback, true);

// ---- Py_FinalizeEx from _PySignal_Fini on (C-9-13; RL-514, the author's decision of 2026-11-20: exact, with the collector) ----
// CPython takes the program apart in steps, and a finaliser sees the step it runs in:
//   PyGC_Collect, if the collector is enabled, with everything whole; _PyImport_FiniExternal: sys.path_importer_cache and
//   sys.path_hooks are None. finalize_modules: builtins._ and sys's special names go and the standard streams are put back
//   (finalize_modules_delete_special); each module of sys.modules, in order, is replaced by None, and one nothing else holds
//   goes, with its namespace if nothing else holds that (finalize_remove_modules); sys.modules is emptied; the builtins get back
//   what they had before the program (finalize_restore_builtins); a collection; each module still alive, last imported first,
//   has its names set to None (finalize_modules_clear_weaklist), then sys's and the builtins' (finalize_clear_sys_builtins_dict);
//   a last collection. finalize_interp_clear: the thread's state (the context), the codec registry; the interpreter's last
//   collection; then gc's lists and the warning filters, whose cycles no collection meets any more.
// The program's modules and classes are counted (Question 36, C-9-14; C-3-12), so what goes at each step goes by the counts and
// the collector, as in CPython. The runtime's own modules (sys, builtins, CPython's C ones and the preludes') are immortal: what
// they hold is held, as the interpreter's state holds it in CPython, and the runtime's own code keeps working with their
// namespaces after the program's view of them is cleared.
namespace {
// A module finalize_remove_modules met, held weakly (STORE_MODULE_WEAKREF): one of the program's by its serial number, which no
// module made later shares, while it lives; one of the runtime's own always. CPython's weak reference is one of the module's
// (weakref.getweakrefcount sees it), so its basic one is made too, once the program has loaded _weakref: before that nothing
// the program can run counts a module's weak references
struct MetModule {
    Module* module;
    std::uint64_t serial;                        // 0: one of the runtime's own
    Ref weak;
};
Ref basic_weak_reference(Module* m) {            // PyWeakref_NewRef(mod, NULL): the shared one if it has one
    Module* w = native_module_named("_weakref");
    if (w == nullptr) return Ref{};
    Obj type = dict_get(w->dict, Obj::of(BELLA_NAME("ref")));
    if (!is_kind(type, Kind::Class)) return Ref{};
    if (Object* found = weak_basic(m, WeakKind::BasicRef)) return Ref::share(Obj::of(found));
    Ref self = own(new_instance(static_cast<ClassObject*>(type.object())));
    weak_link(self.get().object(), m, Obj{}, WeakKind::BasicRef);
    return self;
}
Module* still_alive(const MetModule& met) {
    if (met.serial == 0) return met.module;
    return live_module(met.serial);
}
// _PyModule_ClearDict: the names with one underscore first, then every other but __builtins__, each set to None in the dict's
// order as it stands (what a value let go of runs may change the dict). The set is PyDict_SetItem's: a key that is not an exact
// str is hashed (its class's __hash__ runs) and looked up, and a failure is reported as ignored (RL-931)
void clear_module_dict(Dict* d) {
    for (int pass = 0; pass < 2; ++pass)
        for (std::size_t i = 0; i < d->entries.size(); ++i) {
            if (d->entries[i].key.is_unset() || d->entries[i].value == None()) continue;
            const Str* k = as_str(d->entries[i].key);
            if (k == nullptr) continue;
            bool one_underscore = !k->text.empty() && k->text[0] == '_' && (k->text.size() < 2 || k->text[1] != '_');
            if (pass == 0 ? !one_underscore : k->text == "__builtins__") continue;
            Ref key = Ref::share(d->entries[i].key);
            if (type_of(key.get()) == types().str) {
                decref(std::exchange(d->entries[i].value, None()));   // its hash is the stored one: nothing runs but the value's release
                continue;
            }
            try {
                dict_set(d, key.get(), None());
            } catch (PyError& e) {
                report_unraisable("Exception ignored while clearing module dict", take_raised(e));
            }
        }
}
// _PyGC_CollectNoFail: gc.c's sequence, whatever gc.enable said and with no gc.callbacks
void collect_at_exit() { collect_cycles(); }
// What a built-in module's prelude holds under a name of its interpreter's state, let go of. The prelude runs in a namespace of
// its own (imports.cpp's fill_in_python), the module the program sees having what it exports
void release_state(const char* module, std::initializer_list<const char*> names) {
    Module* m = nullptr;
    for (Module* h : hidden_modules())
        if (name_arg(h->name.get())->text == module) m = h;
    if (m == nullptr) return;
    for (const char* n : names)
        if (!dict_get(m->dict, Obj::of(intern(n))).is_unset()) put(m->dict, n, None());
}
// The program's view of the import system's two namespaces, which the runtime's code keeps: what each held when the program
// started. What the program stored there since is let go of when they are wiped, as CPython's wiping lets go of it (RL-926)
std::unordered_map<Module*, Ref>& namespaces_at_start() {
    static std::unordered_map<Module*, Ref> kept;
    return kept;
}
// The import system's classes are heap types in CPython, which die with their module at the exit and let go of what a program
// stored on them (a function of the main module, and through it the module's globals). Here they are the runtime's and live
// on: each one's attributes as the start left them, and at the wiping of its module what differs is put back and what the
// program added is let go of (review F48, RL-1041). The types the runtime writes for CPython's C (bootstrap_c.py) are no heap
// types and are left as they are
struct ClassAtStart {
    Module* module;
    ClassObject* cls;
    std::vector<std::pair<const Str*, Ref>> attrs;
};
std::vector<ClassAtStart>& classes_at_start() {
    static std::vector<ClassAtStart> kept;
    return kept;
}
void note_classes_at_start(Module* m) {
    std::unordered_set<const ClassObject*> seen;
    for (const auto& e : m->dict->entries) {
        if (e.key.is_unset() || !is_kind(e.value, Kind::Class)) continue;
        auto* c = static_cast<ClassObject*>(e.value.object());
        if (!c->heap_type || !seen.insert(c).second) continue;
        ClassAtStart kept{m, c, {}};
        for (auto [n, v] : c->attrs.items()) kept.attrs.emplace_back(n, Ref::share(v));
        classes_at_start().push_back(std::move(kept));
    }
}
void release_program_class_values(const Module* m) {
    for (ClassAtStart& kept : classes_at_start()) {
        if (kept.module != m) continue;
        std::unordered_map<const Str*, Obj> was;
        for (auto& [n, v] : kept.attrs) was.emplace(n, v.get());
        for (auto [n, v] : kept.cls->attrs.items()) {   // a copy: a finaliser the release runs may store on the class again
            auto it = was.find(n);
            if (it == was.end()) {
                if (kept.cls->attrs.contains(n)) kept.cls->del_attr(n);
            } else if (it->second != v) {
                kept.cls->set_attr(n, it->second);
            }
        }
    }
}
// module_dealloc's release of the dict of a C module CPython frees after its wiping: the entries _PyModule_ClearDict leaves,
// those whose key is no str, go with the dict, nothing compared (dict_dealloc). The module lives on here (D-19), so they are
// taken out of it, each found by its index as dict_take_last finds an entry, so that no key's __eq__ or __hash__ runs; what
// a value's finaliser does to the dict is read again at the next index (RL-1072)
void release_other_keys(Dict* d) {
    for (std::size_t ix = 0; ix < d->entries.size(); ++ix) {
        if (d->entries[ix].key.is_unset() || as_str(d->entries[ix].key) != nullptr || d->indices.empty()) continue;
        auto [k, v] = dict_remove_at(d, ix);
        decref(k);
        decref(v);
    }
}
// _PyModule_ClearDict over such a namespace: in its two passes, each value that is not the one the program started with goes,
// the runtime's own put back (a name it did not have is None, as CPython's is)
void release_program_values(Dict* d, Dict* start) {
    for (int pass = 0; pass < 2; ++pass)
        for (std::size_t i = 0; i < d->entries.size(); ++i) {
            if (d->entries[i].key.is_unset()) continue;
            const Str* k = as_str(d->entries[i].key);
            if (k == nullptr) continue;
            bool one_underscore = !k->text.empty() && k->text[0] == '_' && (k->text.size() < 2 || k->text[1] != '_');
            if (pass == 0 ? !one_underscore : k->text == "__builtins__") continue;
            Obj was = dict_get(start, d->entries[i].key);
            Obj put_back = was.is_unset() ? None() : was;
            if (d->entries[i].value == put_back) continue;
            incref(put_back);
            decref(std::exchange(d->entries[i].value, put_back));
        }
}
}  // namespace
void finalize_at_exit(const std::unordered_set<Module*>& runtime_own, int& status) {
    std::unordered_set<Module*> own = runtime_own;  // sys, builtins, the prelude's, CPython's C modules: never freed
    for (Module* m : made_native_modules()) own.insert(m);
    for (Module* m : hidden_modules()) own.insert(m);
    Module* sys = native_modules()["sys"];
    Module* builtins = builtins_module();
    if (gc_is_enabled()) run_collection();       // PyGC_Collect
    put(sys->dict, "path_importer_cache", None());   // _PyImport_FiniExternal
    put(sys->dict, "path_hooks", None());
    // finalize_modules_delete_special: what a finaliser sees of sys from here on
    put(builtins->dict, "_", None());
    for (const char* n : {"path", "argv", "ps1", "ps2", "last_exc", "last_type", "last_value", "last_traceback",
                          "__interactivehook__", "meta_path"})
        put(sys->dict, n, None());
    for (auto [name, original] : std::initializer_list<std::pair<const char*, const char*>>{{"stdin", "__stdin__"}, {"stdout", "__stdout__"}, {"stderr", "__stderr__"}}) {
        Obj value = dict_get(sys->dict, Obj::of(intern(original)));
        put(sys->dict, name, value.is_unset() ? None() : value);
    }
    shutting_down() = true;
    // finalize_remove_modules: each module of sys.modules, in its order, kept weakly as it is met (one a finaliser adds on the way
    // too, RL-935), then replaced by None: the entry was one of its references, and it goes when its last does (an alias keeps
    // it, RL-936). A key that is not an exact str is hashed, which may run anything; a set that fails is reported, and the next
    // entry follows (RL-934)
    Dict* modules = sys_modules();
    std::vector<MetModule> weaklist;
    for (std::size_t i = 0; i < modules->entries.size(); ++i) {
        if (modules->entries[i].key.is_unset() || !is_kind(modules->entries[i].value, Kind::Module)) continue;
        auto* m = static_cast<Module*>(modules->entries[i].value.object());
        weaklist.push_back({m, own.contains(m) ? 0 : m->serial, own.contains(m) ? Ref{} : basic_weak_reference(m)});
        Ref key = Ref::share(modules->entries[i].key);
        try {
            dict_set(modules, key.get(), None());
        } catch (PyError& e) {
            report_unraisable("Exception ignored while removing modules", take_raised(e));
        }
    }
    dict_clear(modules);                         // finalize_clear_modules_dict
    if (Dict* copy = builtins_copy(); copy != nullptr) {   // finalize_restore_builtins
        Ref was = dict_copy(builtins->dict);
        dict_clear(builtins->dict);
        try {
            for (std::size_t i = 0; i < copy->entries.size(); ++i)
                if (!copy->entries[i].key.is_unset()) dict_set(builtins->dict, copy->entries[i].key, copy->entries[i].value);
        } catch (PyError& e) {
            report_unraisable("Exception ignored while restoring builtins", take_raised(e));
        }
    }
    collect_at_exit();
    // finalize_modules can find a module cycle while builtins are intact.
    finalize_asyncio_caches();
    dump_gc_shutdown_stats();                    // _PyGC_DumpShutdownStats, "before it's too late" for the warnings (RL-923)
    // finalize_modules_clear_weaklist: the modules still alive, last imported first, but builtins and sys, each held while its
    // names are set to None (_PyModule_Clear: a namespace a collection took is no more). A built-in module's prelude runs in a
    // namespace of its own, so the one the program sees is cleared as CPython's; the import system's two, whose code is the
    // runtime's too, keep their namespace for it and show the program a copy with its names None, and what the program stored
    // in them goes as it goes in CPython's wiping (RL-926)
    for (auto it = weaklist.rbegin(); it != weaklist.rend(); ++it) {
        Module* m = still_alive(*it);
        if (m == nullptr || m == sys || m == builtins || m->dict == sys->dict || m->dict == builtins->dict) continue;
        if (runtime_own.contains(m)) {           // a prelude's module, which the runtime's own code runs in
            if (m->program_view != nullptr) continue;
            m->program_view = static_cast<Dict*>(dict_copy(m->dict).release().object());
            clear_module_dict(m->program_view);
            if (auto start = namespaces_at_start().find(m); start != namespaces_at_start().end())
                release_program_values(m->dict, static_cast<Dict*>(start->second.get().object()));
            release_program_class_values(m);
        } else {                                 // a module of the program's, or one of CPython's C modules
            Ref held = (m->flags & IMMORTAL) ? Ref{} : Ref::share(Obj::of(m));
            if (m->holds_namespace) clear_module_dict(m->dict);
            if (m->flags & IMMORTAL) release_other_keys(m->dict);   // what the module's dealloc would let go of (RL-1072)
        }
    }
    weaklist.clear();                            // Py_DECREF(weaklist)
    // finalize_clear_sys_builtins_dict. The runtime's own code keeps the builtins it had: its modules get a copy of their own
    {
        Ref kept = dict_copy(builtins->dict);
        for (Module* m : own)
            if (m->builtins == nullptr && m != builtins && m != sys) {
                m->builtins = static_cast<Dict*>(kept.get().object());
                incref(kept.get());
            }
    }
    clear_module_dict(sys->dict);
    clear_module_dict(builtins->dict);
    collect_at_exit();                           // "Collect garbage once more"
    // _Py_Finalize's second flush_std_files, on what sys.stdout and sys.stderr are now: None, unless a finaliser of the last
    // collections put a stream there; its failure is status 120 as the first's (RL-925)
    if (!flush_std_stream("stdout", true)) status = 120;
    if (!flush_std_stream("stderr", false)) status = 120;
    // finalize_interp_clear (_PyInterpreterState_Clear): the thread's state (the context), the codec registry (_PyCodec_Fini), the
    // three lists of at-fork handlers (which logging, threading and random fill when imported: what they reach is finalised by
    // the collection after, RL-1070), then the interpreter's last collection, then gc's lists (_PyGC_Fini: the garbage first; the
    // gc prelude binds the same two lists, RL-928) and the warnings' state (_PyWarnings_Fini)
    // PyThreadState_Clear releases the running loop and task, then the hooks, then the context.
    clear_asyncio_thread();
    asyncgen_hooks().firstiter = Ref{};
    asyncgen_hooks().finalizer = Ref{};
    release_state("_contextvars", {"_current"});
    release_state("_codecs", {"_search_path", "_search_cache", "_error_registry", "_library"});
    release_state("posix", {"_before_forkers", "_after_forkers_parent", "_after_forkers_child"});
    // _PyAtExit_Fini: what was registered after the last round goes uncalled, its arguments with it (RL-1071)
    release_state("atexit", {"_callbacks"});
    // a C module's state, which CPython frees with the module (m_clear) and here stays with the immortal module (D-19): what
    // only it holds of the program's is finalised by the collection after, as D-07 promises (RL-987): the dialects csv keeps
    // (a subclass of _csv.Dialect is kept as itself) and the formats struct's cache keeps (a str subclass's object as itself)
    release_state("_csv", {"_dialects"});
    release_state("_struct", {"_cache"});
    clear_asyncio_tasks();
    collect_at_exit();
    release_gc_lists();
    release_state("gc", {"garbage", "callbacks"});
    release_state("_warnings", {"filters", "_onceregistry", "_defaultaction", "_state"});
    // interpreter_clear's last steps: PyDict_Clear(interp->sysdict) (Python/pystate.c:924), after the last collection, so what
    // a late finaliser stored in sys goes now, by its count (RL-987)
    dict_clear(sys->dict);
    finalize_asyncio_caches();
}

// _Py_HandleSystemExitAndKeyboardInterrupt: the exit status a SystemExit asks for: its `code`
// attribute (a subclass may have its own), read as parse_exit_code reads it: None is 0, an int that
// int truncated to a C int; anything else is printed, as is the exception if it has no such
// attribute, and is 1. Nothing that goes wrong printing it changes that.
int exit_status(Obj exc) {
    Ref code;
    try {
        code = getattr(exc, BELLA_NAME("code"));
    } catch (const PyError&) {
    }
    if (!code.get().is_unset()) {
        if (code.get() == None()) return 0;
        // parse_exit_code: (int)PyLong_AsLongLong, and -1 for what that cannot hold
        std::int64_t value;
        if (is_int(code.get())) return int_fits_i64(code.get(), value) ? static_cast<int>(value) : -1;
    }
    // handle_system_exit: the code's text to sys.stderr, or to the C stream when the program has none (RL-517); the new line
    // by PySys_WriteStderr, which takes the C stream too when sys.stderr cannot be written
    Obj file = std_stream("stderr");
    bool to_c = file.is_unset() || file == None();
    try {
        Ref text = str_of(code.get().is_unset() ? exc : code.get());
        if (to_c) err_stream().write(name_arg(text.get())->text);
        else write_stderr(name_arg(text.get())->text);
    } catch (const PyError&) {
    }
    if (to_c) {
        err_stream().write("\n");
        err_stream().flush();
    } else {
        write_stderr("\n");
    }
    return 1;
}

// CPython's main module (pymain_run_file, add_main_module): module_init_dict's names, then
// __builtins__ (the module), __file__, and the loader replacing the None in __loader__
Module* make_main(const char* main_file) {
    Module* main = new_module("__main__", true);   // a module of the program's: counted (Question 36)
    put(main->dict, "__builtins__", Obj::of(builtins_module()));
    Ref file = str_new(main_file);
    put(main->dict, "__file__", file.get());
    dict_set(sys_modules(), Obj::of(BELLA_NAME("__main__")), Obj::of(main));
    return main;
}
}  // namespace

// signal_install_handlers (Python/pylifecycle.c): CPython ignores SIGPIPE and SIGXFSZ when it starts, so a write to a pipe nobody
// reads, or past the file size limit, is an OSError the program can catch and not the end of the process (case C-7-73). What a
// program starts inherits both, as what CPython starts does.
static void ignore_what_cpython_ignores() {
    std::signal(SIGPIPE, SIG_IGN);
    std::signal(SIGXFSZ, SIG_IGN);
}

// Py_ExitStatusException of a _PyStatus_ERR once the core is up (fatal_error, Python/pylifecycle.c): two lines on descriptor
// 2; the pending exception through sys.stderr, which until the three streams exist is a printer on descriptor 2 that writes
// UTF-8 at once (PyFile_NewStdPrinter; _Py_FatalError_PrintExc); when the exception has no traceback, an empty line and the
// thread's line with no frame beneath it (_Py_FatalError_DumpTracebacks, write_thread_id); exit(1)
namespace {
[[noreturn]] void fatal_while_starting(const char* function, const char* message, Obj exc) {
    auto direct = [](const std::string& text) {
        for (std::size_t done = 0; done < text.size();) {
            ssize_t n = ::write(2, text.data() + done, text.size() - done);
            if (n <= 0) break;
            done += static_cast<std::size_t>(n);
        }
    };
    direct(std::string("Fatal Python error: ") + function + ": " + message + "\nPython runtime state: core initialized\n");
    bool has_traceback = !exc.is_unset() && is_kind(traceback_of(exc), Kind::Traceback);
    try {
        if (!exc.is_unset() && fcntl(2, F_GETFD) >= 0) {       // a status with no exception (a directory as standard input) prints none
            Ref fd = int_from_i64(2), name = str_new("<stderr>"), mode = str_new("wb"), encoding = str_new("utf-8"), errors = str_new("backslashreplace");
            Ref printer = invoke(io_hooks().std_stream.get(), {fd.get(), name.get(), mode.get(), encoding.get(), errors.get(), boolean(false)});
            ErrSink err{printer.get()};
            std::unordered_set<const Object*> seen;
            print_plain(err, exc, seen);
        }
    } catch (const PyError&) {                   // what the printer cannot write is not written
    }
    if (!has_traceback) {
        char line[64] = "", name[100] = "";
        std::snprintf(line, sizeof line, "\nCurrent thread 0x%016lx", static_cast<unsigned long>(pthread_self()));
        std::string text = line;
        if (pthread_getname_np(pthread_self(), name, sizeof name) == 0 && name[0] != '\0') text += std::string(" [") + name + "]";
        direct(text + " (most recent call first):\n");
    }
    std::_Exit(1);
}
}  // namespace

void sys_set_flag(std::size_t pos, Obj value) {
    auto* sys_dict = native_modules()["sys"]->dict;
    Obj old = dict_get(sys_dict, Obj::of(BELLA_NAME("flags")));
    if (old.is_unset()) raise_new("RuntimeError", "lost sys.flags");
    if (type_of(old) != sys_flags_class())
        throw NotImplemented("a field of sys.flags set when sys.flags is no longer the object the program started with (CPython reads the fields from the object's memory, whatever it is)");
    auto* was = static_cast<TupleInstance*>(old.object());
    auto* made = new TupleInstance(type_of(old));
    Ref flags = own(made);
    made->items.reserve(was->items.size());
    for (std::size_t i = 0; i < was->items.size(); ++i) {
        Obj field = i == pos ? value : was->items[i];
        incref(field);
        made->items.push_back(field);
    }
    Ref past = Ref::share(was->fields[0]);
    made->fields[0] = past.release();
    put(sys_dict, "flags", flags.get());
}
// CPython compiles the main program at each start, under the limit of digits the environment gave: its parser makes a
// SyntaxError of the first decimal literal longer than the limit (_PyPegen_number_token: the conversion's ValueError and
// " - Consider hexadecimal...", the literal's line, no column), which ends the program before its first statement. A
// compiled program converted its literals at the build, so its start looks at those the build noted (RL-555, C-8-18).
namespace {
std::span<const LongLiteral>& long_literals() {
    static std::span<const LongLiteral> literals;
    return literals;
}
const LongLiteral* refused_literal() {           // the first in the text that is longer than the limit the environment gave
    int limit = max_str_digits();
    if (limit <= 0) return nullptr;
    for (const LongLiteral& literal : long_literals())
        if (literal.digits > limit) return &literal;
    return nullptr;
}
void refuse_long_literal(const char* main_file, const LongLiteral& literal) {
    Ref message = str_new("Exceeds the limit (" + std::to_string(max_str_digits()) +
                          " digits) for integer string conversion: value has " + std::to_string(literal.digits) +
                          " digits; use sys.set_int_max_str_digits() to increase the limit" +
                          " - Consider hexadecimal for huge integer literals to avoid decimal conversion limits.");
    Ref file = str_new(main_file), line = int_from_i64(literal.line), text = str_new(literal.text);
    Ref where = build_tuple({file.get(), line.get(), Obj::small(0), text.get(), line.get(), Obj::small(0)});
    Ref exc = invoke(Obj::of(exception_class("SyntaxError")), {message.get(), where.get()});
    raise(exc.get());
}
// The same compile warns of what it finds doubtful in the text, each time (pyrun_file; the tokenizer's and the parser's
// PyErr_WarnExplicitObject, the code generator's _PyErr_EmitSyntaxWarning): warn_explicit(message, category, the file, the
// line, module "__main__", no registry), so each is shown under the filters a program starts with, by `warnings` if the
// program holds it (which is imported for it, and reads the line through linecache) and by the C's own two lines if not
// (D-27). The build asked CPython's compiler which, and in what order (RL-572, C-8-19); a literal the parser refuses ends
// the compile where it is, after the warnings given until then.
std::span<const CompilerWarning>& compiler_warnings() {
    static std::span<const CompilerWarning> warnings;
    return warnings;
}
void warn_as_the_compiler(const char* main_file, const CompilerWarning& warning) {
    Obj category = Obj::of(exception_class(warning.category));
    try {
        Ref message = str_new(warning.message), file = str_new(main_file), line = int_from_i64(warning.line);
        invoke(warning_function(true), {message.get(), category, file.get(), line.get(), Obj::of(BELLA_NAME("__main__"))});
    } catch (const PyError& e) {
        // Filters that make the warning an error: CPython's compiler puts a SyntaxError in its place, with words and a
        // place of its own. No program starts with such filters yet (PYTHONWARNINGS is not read, D-18)
        if (exception_matches(e.exc.get(), category))
            throw NotImplemented("a warning of the compiler's for the main program's text that the warning filters make an error");
        rethrow(e);
    }
}
void as_compiled_at_each_start(const char* main_file) {
    // A refused literal has its own list: the warnings until the parser met it and then the tokenizer's of the rest of the
    // text, which CPython reads on to look for a tokenizer's error (_PyPegen_tokenize_full_source_to_check_for_errors); not
    // the first ones of the whole compile's (RL-611)
    const LongLiteral* refused = refused_literal();
    std::span<const CompilerWarning> warnings = refused != nullptr
        ? std::span<const CompilerWarning>(refused->warned, static_cast<size_t>(refused->warned_count)) : compiler_warnings();
    // CPython reads the limit when its parser meets each literal, and what shows a warning before that may change it (a
    // warnings.py of the program's own, imported for the first one). Where each literal stands among the warnings is not
    // noted, so a start whose limit is another after a warning than before it stops by name (RL-605)
    int limit = max_str_digits();
    for (const CompilerWarning& warning : warnings) {
        warn_as_the_compiler(main_file, warning);
        if (!long_literals().empty() && max_str_digits() != limit)
            throw NotImplemented("the limit of digits changed while the compiler's warnings of the main program's text were given, "
                                 "and the text has a literal a limit can refuse");
    }
    if (refused != nullptr) refuse_long_literal(main_file, *refused);
}
}  // namespace
void set_long_literals(std::span<const LongLiteral> literals) { long_literals() = literals; }
void set_compiler_warnings(std::span<const CompilerWarning> warnings) { compiler_warnings() = warnings; }

namespace {
int run_program(int argc, char** argv, ModuleBody main_body, const char* main_file, const char* program_dir,
                std::initializer_list<PreludeModule> prelude, std::span<const ModuleEntry> modules);
}  // namespace
// The program, on the stack the policy gives it (core.cpp on_main_stack; Question 28, 2026-11-22)
int run_main(int argc, char** argv, ModuleBody main_body, const char* main_file, const char* program_dir,
             std::initializer_list<PreludeModule> prelude, std::span<const ModuleEntry> modules) {
    struct Start {
        int argc;
        char** argv;
        ModuleBody main_body;
        const char* main_file;
        const char* program_dir;
        std::initializer_list<PreludeModule> prelude;
        std::span<const ModuleEntry> modules;
    } start{argc, argv, main_body, main_file, program_dir, prelude, modules};
    return on_main_stack([](void* given) {
        auto* s = static_cast<Start*>(given);
        return run_program(s->argc, s->argv, s->main_body, s->main_file, s->program_dir, s->prelude, s->modules);
    }, &start);
}
namespace {
// sys.meta_path's finders as the start made them. CPython's _find_spec reads sys.meta_path (_bootstrap.py:1142), raises
// ImportError for None, and asks each finder of the list as it stands; the closed world's registry stands for these three,
// so an import that would search a list the program changed stops by name (E-04, Question 55). A list put back as it was,
// the same finders in their order, is the start's; None is CPython's ImportError, whoever set it (the exit does, RL-987)
std::vector<Ref>& start_finders() {
    static auto* finders = new std::vector<Ref>();   // held to the end of the process, never released by an exit's destructors
    return *finders;
}
Ref i_bella_meta_path_is_none(Obj, Args a) {
    positional_only(a, "_bella_meta_path_is_none", 0, 0);
    const std::vector<Ref>& start = start_finders();
    if (start.empty()) return Ref::steal(boolean(false));   // the start's own imports, before the list is made
    Obj now = dict_get(native_modules()["sys"]->dict, Obj::of(BELLA_NAME("meta_path")));
    if (now == None()) return Ref::steal(boolean(true));
    bool same = !now.is_unset() && is_exact_list(now) && static_cast<List*>(now.object())->items.size() == start.size();
    for (std::size_t i = 0; same && i < start.size(); ++i) same = static_cast<List*>(now.object())->items[i] == start[i].get();
    if (!same)
        throw NotImplemented("an import with sys.meta_path changed (import-system customisation: the closed world is resolved at "
                             "build time, E-04)");
    return Ref::steal(boolean(false));
}

int run_program(int argc, char** argv, ModuleBody main_body, const char* main_file, const char* program_dir,
                std::initializer_list<PreludeModule> prelude, std::span<const ModuleEntry> modules) {
    int status = 0;
    measure_native_stack();                      // the main thread's bounds, before anything recurses (RL-624)
    // What the environment said, before anything else: a value CPython refuses ends the program here (core.cpp). Without
    // buffered streams the C library's three are unbuffered too (config_init_stdio)
    if (!start_up().buffered_stdio) {
        std::setvbuf(stdin, nullptr, _IONBF, BUFSIZ);
        std::setvbuf(stdout, nullptr, _IONBF, BUFSIZ);
        std::setvbuf(stderr, nullptr, _IONBF, BUFSIZ);
    }
    bool interrupted = false;                    // _PyRuntime.signals.unhandled_keyboard_interrupt: the process ends by SIGINT
    Module* main_module = nullptr;               // the program's __main__, once made
    Ref main_held;                               // _PyRun_SimpleFile's `main_module`: held while the program runs
    std::unordered_set<Module*> runtime_own;
    // An exception nothing caught, as Modules/main.c's pymain_exit_err_print takes it. _Py_HandleSystemExitAndKeyboardInterrupt
    // first: a KeyboardInterrupt is noted, for the way the process ends, and reported like any other; a SystemExit is its
    // status and no report. Then _PyErr_PrintEx: sys.last_exc and its three older names, then sys.excepthook(class,
    // exception, traceback). Without a hook CPython says so and writes the report; a hook that raises is reported with the
    // original after it (a KeyboardInterrupt of its own is noted too: handle_system_exit), and one that exits ends the
    // program there (Py_Exit): its status, no SIGINT whatever was noted, and no look after the program
    auto report_uncaught = [&](const PyError& e) {
        if (isinstance(e.exc.get(), exception_class("KeyboardInterrupt"))) {
            interrupted = true;
        } else if (isinstance(e.exc.get(), exception_class("SystemExit"))) {
            status = exit_status(e.exc.get());
            return;
        }
        Obj raised = e.exc.get();
        Ref kind = Ref::share(Obj::of(type_of(raised)));
        Obj its = traceback_of(raised);
        Ref tb = is_kind(its, Kind::Traceback) ? Ref::share(its) : none_ref();
        auto* sys_dict = native_modules()["sys"]->dict;
        put(sys_dict, "last_exc", raised);
        put(sys_dict, "last_type", kind.get());
        put(sys_dict, "last_value", raised);
        put(sys_dict, "last_traceback", tb.get());
        status = 1;
        Ref hook = Ref::share(dict_get(sys_dict, Obj::of(BELLA_NAME("excepthook"))));
        if (hook.get().is_unset()) {
            write_stderr("sys.excepthook is missing\n");
            print_traceback(raised);
            return;
        }
        try {
            invoke(hook.get(), {kind.get(), raised, tb.get()});
        } catch (const PyError& failed) {
            if (isinstance(failed.exc.get(), exception_class("KeyboardInterrupt"))) {
                interrupted = true;
            } else if (isinstance(failed.exc.get(), exception_class("SystemExit"))) {
                status = exit_status(failed.exc.get());
                interrupted = false;
                running_main = false;           // Py_Exit from inside the report: no look after the program
                return;
            }
            write_stderr("Error in sys.excepthook:\n");
            print_traceback(failed.exc.get());
            write_stderr("\nOriginal exception was:\n");
            print_traceback(raised);
        }
    };
    // an allocation failure no built-in or operator turned into a MemoryError on its way out of the program: reported as an
    // uncaught MemoryError (RL-1136), its traceback empty
    auto report_no_memory = [&]() {
        try {
            raise_no_memory();
        } catch (const PyError& m) {
            flush_io();
            report_uncaught(m);
        }
    };
    try {
        try {
            ignore_what_cpython_ignores();
            set_locale_from_environment();   // _PyPreConfig: the LC_CTYPE locale, before anything reads the environment
            native_modules()["builtins"] = builtins_module();
            Module* sys = make_sys(argc, argv);
            native_modules()["sys"] = sys;
            init_types();
            init_imports(sys);
            register_modules(modules, program_dir);
            runtime_own = {builtins_module(), sys};
            Module* bootstrap = nullptr;
            Module* external = nullptr;
            ModuleBody external_body = nullptr;
            for (const PreludeModule& pm_entry : prelude) {
                if (std::string_view(pm_entry.name) == "_frozen_importlib:c") {   // bootstrap_c.py: the types CPython writes in C
                    pm_entry.body(stand_ins_over(bootstrap));   // kept in bootstrap's namespace, run through a module of their own
                    continue;                                   // that finds a builtin as the program started with it (RL-1106)
                }
                // each prelude module runs as the module it names: `builtins` (its classes say so in
                // __module__) or `_frozen_importlib` (bootstrap.py). Its __all__ goes into builtins,
                // its __intrinsics__ to the runtime only, and its __type_methods__ onto the C++ types
                // (the containers' repr). It is given the runtime's primitives it needs (_dict_next,
                // and bootstrap.py's), which no program can name.
                Module* pm = new_module(pm_entry.name);
                runtime_own.insert(pm);
                note_runtime_namespace(pm);
                {
                    Ref walk = own(new Builtin("_dict_next", i_dict_next));
                    put(pm->dict, "_dict_next", walk.get());
                    Ref lookup = own(new Builtin("_lookup_special", i_lookup_special));
                    put(pm->dict, "_lookup_special", lookup.get());
                    Ref slot = own(new Builtin("_has_slot", i_has_slot));          // a type's slot and what its MRO holds, read
                    put(pm->dict, "_has_slot", slot.get());                        // as the C reads them (RL-644)
                    Ref of_type = own(new Builtin("_type_lookup", i_type_lookup));
                    put(pm->dict, "_type_lookup", of_type.get());
                    Ref as_is = own(new Builtin("_raise_as_is", i_raise_as_is));
                    put(pm->dict, "_raise_as_is", as_is.get());
                    for (auto [n, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
                             {"_set_context", i_set_context}, {"_arg_type", i_arg_type}, {"_type_name", i_type_name}, {"_class_name", i_class_name},
                             {"_class_fullname", i_class_fullname}, {"_type_fullname", i_type_fullname},
                             {"_is_c_type", i_is_c_type}, {"_own_dict", i_own_dict}, {"_tp_init_is", i_tp_init_is}, {"_tp_new_is", i_tp_new_is},
                             {"_eval_builtin", i_eval_builtin}, {"_sequence_size", i_sequence_size}, {"_sequence_repeat", i_sequence_repeat}, {"_method_new", i_method_new}, {"_star_tuple", i_star_tuple},
                             {"_bella_export", i_bella_export}, {"_is_view", i_is_view}, {"_view_ok", i_view_ok}}) {
                        Ref b = own(new Builtin(n, fn));   // a chained error's context, and a type's name as the C has it (RL-759, RL-767)
                        put(pm->dict, n, b.get());
                    }
                    Ref repr_text = own(new Builtin("_repr_text", i_repr_text));   // %R and %S: the characters of a repr or a str
                    put(pm->dict, "_repr_text", repr_text.get());                   // (RL-748's class)
                    Ref str_text = own(new Builtin("_str_text", i_str_text));
                    put(pm->dict, "_str_text", str_text.get());
                    Ref own_data = own(new Builtin("_own_data", i_own_data));       // an argument's own data, as the C reads it
                    put(pm->dict, "_own_data", own_data.get());                     // (RL-698)
                    Ref buffer_bytes = own(new Builtin("_buffer_bytes", i_buffer_bytes));
                    put(pm->dict, "_buffer_bytes", buffer_bytes.get());
                    Ref index = own(new Builtin("_number_index", i_number_index));
                    put(pm->dict, "_number_index", index.get());
                    Ref sequence = own(new Builtin("_sequence_check", i_sequence_check));
                    put(pm->dict, "_sequence_check", sequence.get());
                    Ref tp_name = own(new Builtin("_tp_name", i_tp_name));
                    put(pm->dict, "_tp_name", tp_name.get());
                    Ref alloc = own(new Builtin("_bella_new_instance", i_bella_new_instance));
                    put(pm->dict, "_bella_new_instance", alloc.get());
                    Ref held = own(new Builtin("_held_once", i_held_once));        // enumerate and zip use their result tuple
                    put(pm->dict, "_held_once", held.get());                       // again while nothing else holds it (RL-551)
                    Ref recycle = own(new Builtin("_tuple_set", i_tuple_set));
                    put(pm->dict, "_tuple_set", recycle.get());
                    Ref unpack = own(new Builtin("_unpack_keywords", i_unpack_keywords));   // _PyArg_UnpackKeywords, as every prelude has it
                    put(pm->dict, "_unpack_keywords", unpack.get());
                }
                if (std::string_view(pm_entry.name) == "builtins")   // builtins.py: input()
                    for (auto [n, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
                             {"_bella_isatty", i_bella_isatty}, {"_bella_readline", i_bella_readline}, {"_bella_type_name", i_bella_type_name},
                             {"_bella_refuse", i_bella_refuse}, {"_bella_holds", i_bella_holds}}) {   // memoryview.py: struct, where it compares
                        Ref b = own(new Builtin(n, fn));
                        put(pm->dict, n, b.get());
                    }
                if (std::string_view(pm_entry.name) == "_frozen_importlib") {
                    bootstrap = pm;
                    set_bootstrap_module(pm);
                    for (auto [n, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
                             {"_bella_find", i_bella_find}, {"_bella_exec", i_bella_exec},
                             {"_bella_is_builtin", i_bella_is_builtin}, {"_bella_plain_name", i_bella_plain_name},
                             {"_bella_native_module", i_bella_native_module}, {"_bella_refuse", i_bella_refuse}, {"_bella_meta_path_is_none", i_bella_meta_path_is_none},
                             {"_bella_import_warning", i_bella_import_warning}, {"_bella_set_lazy_attributes", i_bella_set_lazy_attributes},
                             {"_bella_shutting_down", i_bella_shutting_down}, {"_bella_ga_get", i_bella_ga_get}, {"_bella_caller_module", i_bella_caller_module},
                             {"_bella_structseq_finish", i_bella_structseq_finish}, {"_bella_structseq_make", i_bella_structseq_make}, {"_bella_type_itemsize", i_bella_type_itemsize}, {"_bella_pickle_short", i_bella_pickle_short}, {"_bella_no_tp_new", i_bella_no_tp_new},
                             {"_bella_tp_name_of", i_bella_tp_name_of}, {"_bella_instance_dict", i_bella_instance_dict}, {"_bella_structseq_hidden", i_bella_structseq_hidden},
                             {"_bella_keyword_suggestion", i_keyword_suggestion}}) {
                        Ref b = own(new Builtin(n, fn));
                        put(pm->dict, n, b.get());
                    }
                }
                if (std::string_view(pm_entry.name) == "_frozen_importlib_external") {   // bootstrap_external.py: _set_bootstrap_module's work, its primitives
                    put(pm->dict, "_bootstrap", Obj::of(bootstrap));
                    {                            // `import posix as _os`, as a lazy import the first use makes (the body's text says why)
                        Ref os = lazy_import_of("posix");
                        put(pm->dict, "_os", os.get());
                    }
                    for (auto [n, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{{"_bella_refuse", i_bella_refuse}, {"_cpython_table", i_cpython_table},
                                                                                                       {"_bella_discover", i_bella_discover}}) {
                        Ref b = own(new Builtin(n, fn));
                        put(pm->dict, n, b.get());
                    }
                }
                if (std::string_view(pm_entry.name) == "_frozen_importlib_external") {
                    // its body reads the build's constants through int and str methods, which init_bigint and the others install
                    // after this loop: it runs then (below); the module is in sys.modules from here, as CPython's frozen one is
                    external = pm;
                    set_external_module(pm);
                    external_body = pm_entry.body;
                    dict_set(sys_modules(), Obj::of(intern(pm_entry.name)), Obj::of(pm));
                    put(bootstrap->dict, "_bootstrap_external", Obj::of(pm));
                    continue;
                }
                pm_entry.body(pm);
                if (std::string_view(pm_entry.name) == "_frozen_importlib")   // in sys.modules, as CPython's frozen module is: importlib's package imports it by name
                    dict_set(sys_modules(), Obj::of(intern(pm_entry.name)), Obj::of(pm));
                Obj all = dict_get(pm->dict, Obj::of(BELLA_NAME("__all__")));
                if (!all.is_unset())
                    for (Obj n : static_cast<List*>(all.object())->items) {
                        Obj v = dict_get(pm->dict, n);
                        if (is_kind(v, Kind::Class)) {
                            note_prelude_class(static_cast<ClassObject*>(v.object()));
                            forget_python_origin(static_cast<ClassObject*>(v.object()));
                            static_cast<ClassObject*>(v.object())->has_weakref = cpython_has("weakref", static_cast<ClassObject*>(v.object())->name);
                            if (static_cast<ClassObject*>(v.object())->name == "memoryview") {   // the type the runtime's buffers ask for
                                types().memoryview = static_cast<ClassObject*>(v.object());
                                types().memoryview->final_type = cpython_has("final", "memoryview");
                                view_of_memory_function() = Ref::share(dict_get(pm->dict, Obj::of(BELLA_NAME("_view_of_memory"))));
                            }
                        }
                        if (is_kind(v, Kind::PyFunction)) v.object()->cls = types().builtin;   // print is a builtin
                        dict_set(builtins_module()->dict, n, v);
                    }
                if (Obj hidden = dict_get(pm->dict, Obj::of(BELLA_NAME("__hidden_classes__"))); !hidden.is_unset())
                    for (Obj n : static_cast<List*>(hidden.object())->items) {
                        auto* c = static_cast<ClassObject*>(dict_get(pm->dict, n).object());
                        const Obj* own_module = c->attrs.find(BELLA_NAME("__module__"));   // a type of another module's (string.templatelib.Template)
                        if (own_module != nullptr && as_str(*own_module) != nullptr && name_arg(*own_module)->text != "builtins") {
                            present_native_class(c, name_arg(*own_module)->text);
                        } else {
                            note_prelude_class(c);
                            forget_python_origin(c);
                            present_methods(c);
                            c->final_type = cpython_has("final", c->name);
                            c->has_weakref = cpython_has("weakref", c->name);
                        }
                        c->disallow_instantiation = cpython_attribute_kind(c, "__new__").empty();
                    }
                Obj intr = dict_get(pm->dict, Obj::of(BELLA_NAME("__intrinsics__")));
                if (!intr.is_unset())
                    for (Obj n : static_cast<List*>(intr.object())->items) dict_set(intrinsics(), n, dict_get(pm->dict, n));
                if (!all.is_unset())                 // now that the builtins have what a class's __new__ is wrapped in, and the runtime
                    for (Obj n : static_cast<List*>(all.object())->items)   // the prelude's own descriptor class (_GetSet)
                        if (Obj v = dict_get(pm->dict, n); is_kind(v, Kind::Class)) {
                            present_methods(static_cast<ClassObject*>(v.object()));
                            present_builtin_class(static_cast<ClassObject*>(v.object()));
                        }
                Obj tm = dict_get(pm->dict, Obj::of(BELLA_NAME("__type_methods__")));
                if (is_kind(tm, Kind::Dict))
                    for (auto& e : static_cast<Dict*>(tm.object())->entries) {
                        if (e.key.is_unset()) continue;
                        Obj cls = is_kind(e.key, Kind::Class) ? e.key : dict_get(builtins_module()->dict, e.key);   // a type, or a builtin's name
                        for (auto& m : static_cast<Dict*>(e.value.object())->entries)
                            if (!m.key.is_unset()) {
                                static_cast<ClassObject*>(cls.object())->set_attr(intern(name_arg(m.key)->text), m.value);
                                present_type_method(static_cast<ClassObject*>(cls.object()), intern(name_arg(m.key)->text));   // CPython's slot wrapper
                            }
                    }
            }
            init_slots();
            init_bigint();
            init_float();
            init_complex();
            init_generator();
            init_anext_awaitable();
            // sys's named tuples, which are made in Python: before the second import module's body, whose imports are the
            // first to run CPython's text (_verbose_message reads sys.flags)
            if (bootstrap != nullptr) {
                char buffer[64] = "";
                confstr(_CS_GNU_LIBPTHREAD_VERSION, buffer, sizeof buffer);
                std::int64_t randomized = !start_up().use_hash_seed || start_up().hash_seed != 0;   // config.use_hash_seed == 0 || config.hash_seed != 0
                Ref version = str_new(buffer), flag = int_from_i64(randomized), digits = int_from_i64(start_up().int_max_str_digits);
                Ref surface = invoke(dict_get(bootstrap->dict, Obj::of(BELLA_NAME("_bella_sys_surface"))), {version.get(), flag.get(), digits.get()});
                auto* sys_dict = native_modules()["sys"]->dict;
                Ref names = list_new({});
                for (std::string_view n : cpython_names_of("stdlib")) list_append(names.get(), Obj::of(intern(std::string(n))));
                Ref stdlib = invoke(Obj::of(types().frozenset), {names.get()});
                put(sys_dict, "stdlib_module_names", stdlib.get());
                for (auto& e : static_cast<Dict*>(surface.get().object())->entries) {
                    if (e.key.is_unset()) continue;
                    if (name_arg(e.key)->text == "_bella_unraisable_args") unraisable_args_type() = Ref::share(e.value);   // no module's
                    else if (name_arg(e.key)->text == "_bella_asyncgen_hooks") asyncgen_hooks().type = Ref::share(e.value);
                    else dict_set(sys_dict, e.key, e.value);
                    if (name_arg(e.key)->text == "flags") sys_flags_class() = type_of(e.value);
                }
            }
            if (external != nullptr) {
                external_body(external);         // bootstrap_external.py, now that int and str have their methods
                // sys.meta_path: the finders the import system stands for, as CPython's _install and _install_external_importers
                // list them; the closed world's registry does their search, and a program reads the list (importlib.invalidate_caches)
                // but may not change it (E-04: an import that would search a changed list stops, i_bella_meta_path_is_none).
                // sys.path_hooks stays absent: CPython's holds zipimport's class, which phase 1 lacks
                Ref finders = list_new({dict_get(bootstrap->dict, Obj::of(BELLA_NAME("BuiltinImporter"))), dict_get(bootstrap->dict, Obj::of(BELLA_NAME("FrozenImporter"))),
                                        dict_get(external->dict, Obj::of(BELLA_NAME("PathFinder")))});
                put(sys->dict, "meta_path", finders.get());
                for (Obj f : static_cast<List*>(finders.get().object())->items) start_finders().push_back(Ref::share(f));
            }
            for (ClassObject* c : builtin_types())    // every file's methods made, those that are slot wrappers say so
                for (auto& [name, v] : c->attrs.items())
                    if (is_kind(v, Kind::Builtin)) {
                        auto* b = static_cast<Builtin*>(v.object());
                        if (b->self.is_unset() && b->binding == Binding::Method && cpython_attribute_kind(c, name->text) == "wrapper_descriptor") {
                            b->cls = types().wrapper_descriptor;
                            if (b->owner == nullptr) b->owner = c;
                        }
                    }
            for (ClassObject* c : builtin_types()) present_descriptor_kinds(c);   // members and getsets as the names table has them
            for (ClassObject* c : exception_classes()) present_descriptor_kinds(c);
            adopt_functions(builtins_module());
            adopt_functions(native_modules()["sys"]);
            auto own_doc = [](ClassObject* c) {       // the built-in types' docstrings, as their own: None for a type without one
                if (c->attrs.contains(BELLA_NAME("__doc__"))) return;   // (type_dict_set_doc), which hides object's from its instances
                if (Obj doc = cpython_doc("type:" + c->name); doc != None() && !name_arg(doc)->text.empty()) c->set_attr(BELLA_NAME("__doc__"), doc);
                else if (cpython_attribute_kind(c, "__doc__") == "NoneType") c->set_attr(BELLA_NAME("__doc__"), None());
            };
            for (ClassObject* c : builtin_types()) own_doc(c);
            for (ClassObject* c : builtin_types()) mark_cmethods(c);   // the C++ types' own METH_METHOD methods (_io's bases, RL-1178)
            for (ClassObject* c : exception_classes()) own_doc(c);
            if (bootstrap != nullptr) present_as_c_types(bootstrap);
            // importlib._bootstrap._setup: the built-in modules' specs and loaders
            {
                Ref names = tuple_new({Obj::of(BELLA_NAME("builtins")), Obj::of(BELLA_NAME("sys"))});
                Ref setup = builtin("_setup");
                invoke(setup.get(), {names.get()});
            }
            ensure_codecs();                     // _PyCodec_InitRegistry: the registry, then `encodings` imported, which registers its search
            invoke(codec_hooks().start.get(), {});
            {                                    // init_set_builtins_open: builtins.open is _io.open
                Ref io_name = str_new("_io");
                import_module_level(io_name.get(), Obj{}, Obj{}, Obj{}, 0);
                if (!io_hooks().open.get().is_unset()) put(builtins_module()->dict, "open", io_hooks().open.get());
            }
            // _PySignal_Init, between the encodings and the standard streams as in init_interp_main: _signal is among sys.modules
            // from here on, its table says what the program was started with, and SIGINT raises KeyboardInterrupt (an exact
            // build, and unless whoever started the program had SIGINT ignored)
            signals_init();
            {                                    // create_stdio: the three descriptors as _io objects; one that is not open is None (is_valid_fd)
                auto* sys_dict = native_modules()["sys"]->dict;
                // config_init_stdio_encoding: PYTHONIOENCODING is "encoding[:errors]"; an encoding alone makes the errors strict, and
                // what it leaves unset is UTF-8 (D-15) with surrogateescape; stderr's errors are always backslashreplace
                std::string encoding = "utf-8", errors = "surrogateescape";
                if (const char* opt = std::getenv("PYTHONIOENCODING"); opt != nullptr && *opt != '\0') {
                    std::string_view given(opt);
                    std::size_t colon = given.find(':');
                    std::string_view enc = given.substr(0, colon), err = colon == std::string_view::npos ? std::string_view{} : given.substr(colon + 1);
                    if (!enc.empty()) {
                        encoding = std::string(enc);
                        errors = "strict";
                    }
                    if (!err.empty()) errors = std::string(err);
                }
                // The variable's bytes are text as the file system's are (CONFIG_SET_BYTES_STR: UTF-8 with surrogateescape)
                auto text_of = [](const std::string& bytes) -> Ref {
                    Ref raw = bytes_new(bytes), utf8 = str_new("utf-8"), escape = str_new("surrogateescape");
                    return str_from_bytes(raw.get(), utf8.get(), escape.get());
                };
                // init_stdio_encoding: the encoding becomes the name its codec has for itself (config_get_codec_name: latin-1 is
                // iso8859-1, UTF8 is utf-8). A name that is no encoding ends the program here, as CPython ends; so does one outside
                // the codecs a program has, which D-20 has as not installed. The registry is asked as _PyCodec_Lookup asks it: a
                // codec that is no text encoding (rot13, hex, zlib) is found here, by the name it has for itself, and refused
                // where the streams are made (init_sys_streams, below), as CPython refuses it
                Ref encoding_name;
                try {
                    bool utf8 = true;            // encode_wstr_utf8, strictly: the variable's bytes were not UTF-8
                    try {
                        Ref raw = bytes_new(encoding), codec = str_new("utf-8"), strict = str_new("strict");
                        Ref checked = str_from_bytes(raw.get(), codec.get(), strict.get());
                    } catch (const PyError&) {
                        utf8 = false;
                    }
                    if (!utf8) raise_new("RuntimeError", "cannot encode stdio_encoding");
                    Ref given = text_of(encoding);
                    Ref codec = invoke(codec_hooks().lookup.get(), {given.get()});
                    encoding_name = getattr(codec.get(), BELLA_NAME("name"));
                    if (!is_kind(encoding_name.get(), Kind::Str)) raise_new("TypeError", std::string("a bytes-like object is required, not '") + name_cut(type_of(encoding_name.get())->name, 100) + "'");
                } catch (const PyError& e) {
                    fatal_while_starting("init_stdio_encoding", "failed to get the Python codec name of the stdio encoding", e.exc.get());
                }
                Obj buffered = boolean(start_up().buffered_stdio);   // PYTHONUNBUFFERED
                auto make = [&](int fd, const char* name, const char* mode, const std::string& errs) -> Ref {
                    if (fcntl(fd, F_GETFD) < 0) return none_ref();
                    Ref fdo = int_from_i64(fd), n = str_new(name), m = str_new(mode), e = text_of(errs);
                    return invoke(io_hooks().std_stream.get(), {fdo.get(), n.get(), m.get(), encoding_name.get(), e.get(), buffered});
                };
                {                                // init_sys_streams' first check: a directory as standard input, before any stream (RL-557)
                    struct stat sb;
                    if (fstat(0, &sb) == 0 && S_ISDIR(sb.st_mode))
                        fatal_while_starting("init_sys_streams", "<stdin> is a directory, cannot continue", Obj{});
                }
                try {                            // init_sys_streams: a stream that cannot be made ends the program (errors that are no text, say)
                    Ref in = make(0, "<stdin>", "rb", errors);
                    put(sys_dict, "__stdin__", in.get());
                    put(sys_dict, "stdin", in.get());
                    Ref out = make(1, "<stdout>", "wb", errors);
                    put(sys_dict, "__stdout__", out.get());
                    put(sys_dict, "stdout", out.get());
                    Ref err = make(2, "<stderr>", "wb", "backslashreplace");
                    put(sys_dict, "stderr", err.get());
                    put(sys_dict, "__stderr__", err.get());
                } catch (const PyError& e) {
                    fatal_while_starting("init_sys_streams", "can't initialize sys standard streams", e.exc.get());
                }
                // _PySys_SetPreliminaryStderr gave `stderr` and `__stderr__` their places in sys right after `modules`, long before
                // the other four: the exit clears sys in its order (C-9-13), so the standard error is None before the standard
                // output is let go of, and what the output's close says goes nowhere
                {
                    std::vector<std::pair<Obj, Obj>> items = dict_take_all(sys_dict);
                    auto value_of = [&](const char* n) {
                        for (auto& [k, v] : items)
                            if (as_str(k) != nullptr && name_arg(k)->text == n) return v;
                        return Obj{};
                    };
                    bool placed = false;
                    auto place = [&] {
                        for (const char* e : {"stderr", "__stderr__"}) dict_set(sys_dict, Obj::of(intern(e)), value_of(e));
                        placed = true;
                    };
                    for (auto& [k, v] : items) {
                        const std::string& n = name_arg(k)->text;
                        if (n == "stderr" || n == "__stderr__") continue;
                        dict_set(sys_dict, k, v);
                        if (n == "modules") place();
                    }
                    if (!placed) place();
                    for (auto& [k, v] : items) {
                        decref(k);
                        decref(v);
                    }
                }
            }
            // sys's and builtins' namespaces laid out as CPython's are once start-up has filled them, as a native module's is when
            // made (RL-951's rule, which their being made before the import system had left out: RL-1061): CPython's names in its
            // order, which has stderr and __stderr__ after modules as above, then any other in the order it came. No code of the
            // program's has run, and the copies of them start-up keeps are made below
            order_as_cpython(native_modules()["sys"], "sys");
            order_as_cpython(builtins_module(), "builtins");
            hide_bootstrap_names();              // start-up is over: what the two import-system modules hold beyond CPython's names
            Module* main = make_main(main_file);
            main_module = main;
            main_held = Ref::share(Obj::of(main));
            if (bootstrap != nullptr) {
                Obj loader_class = dict_get(bootstrap->dict, Obj::of(BELLA_NAME("SourceFileLoader")));
                Ref file = str_new(main_file);
                Ref loader = invoke(loader_class, {Obj::of(BELLA_NAME("__main__")), file.get()});
                put(main->dict, "__loader__", loader.get());
            }
            // pymain_check_signals before the program (Modules/main.c:737, Py_MakePendingCalls): a signal that came while the
            // runtime started. If its handler raises, that is reported below and the program is not run
            look_for_signals_now();
            running_main = true;
            {   // pycore_init_builtins' interp->builtins_copy, which finalize_restore_builtins puts back at exit: the builtins as they
                // were before init_set_builtins_open (no `open`) and before the import system named their module (C-9-13)
                Ref copy = dict_copy(builtins_module()->dict);
                auto* d = static_cast<Dict*>(copy.get().object());
                dict_del(d, Obj::of(BELLA_NAME("open")));
                for (const char* n : {"__package__", "__loader__", "__spec__"}) put(d, n, None());
                builtins_copy_slot() = static_cast<Dict*>(copy.release().object());
            }
            settle_start_builtins();             // what the runtime's own Python finds a builtin in from here on (RL-1106)
            {   // _PySys_Create's interp->sysdict_copy (Python/sysmodule.c:4377): sys's dict as its method table made it, which
                // holds each of sys's functions whatever the program deletes from sys; held to the end, as the builtins' copy is
                // (D-19; RL-1105)
                static Dict* sys_functions = static_cast<Dict*>(dict_new().release().object());
                for (const auto& e : native_modules()["sys"]->dict->entries)
                    if (!e.key.is_unset() && (is_kind(e.value, Kind::Builtin) || is_kind(e.value, Kind::PyFunction)))
                        dict_set(sys_functions, e.key, e.value);
            }
            for (Module* m : runtime_own) {          // the import system's two namespaces as the program finds them (RL-926)
                const std::string& name = name_arg(m->name.get())->text;
                if (name == "_frozen_importlib" || name == "_frozen_importlib_external") {
                    namespaces_at_start()[m] = dict_copy(m->dict);
                    note_classes_at_start(m);
                }
            }
            note_filled(builtins_module());        // from here on a name missing from them is one the program deleted
            note_filled(native_modules()["sys"]);
            note_filled(main);
            as_compiled_at_each_start(main_file);
            main_body(main);
            flush_io();
        } catch (const PyError& e) {
            flush_io();                          // before the report (RL-227)
            report_uncaught(e);
        } catch (const std::bad_alloc&) {       // an allocation the host could not give, where no built-in or operator turned it
            report_no_memory();                  // into a MemoryError on the way (RL-1136): reported as an uncaught MemoryError
        } catch (const std::length_error&) {
            report_no_memory();
        }
        // _PyRun_SimpleFile's `done:`: the __file__ it set is taken out of the program's globals again, after the
        // report of an uncaught exception and before anything that runs at exit (an atexit callback, a __del__) (RL-501)
        if (main_module != nullptr) dict_del(main_module->dict, Obj::of(BELLA_NAME("__file__")));
        main_module = nullptr;                   // and its `main_module` let go of (Py_XDECREF(main_module))
        main_held = Ref{};
        // pymain_check_signals again (Modules/main.c:757), however the program ended: a handler whose signal no look has met
        // yet runs now, with no frame (None), before threading's shutdown and atexit. What it raises is reported as an
        // uncaught exception is, and its status replaces the program's (SystemExit(9) is 9, anything else 1)
        if (running_main) {
            try {
                look_for_signals_now();
            } catch (const PyError& e) {
                report_uncaught(e);
            }
        }
        running_main = false;                    // _PyInterpreterState_SetNotRunningMain, before pre-finalization
        // Py_FinalizeEx, on every way out of the program but a refusal. First make_pre_finalization_calls, while the
        // program is whole: threading._shutdown if threading is among sys.modules (wait_for_thread_shutdown; what it
        // raises is reported as ignored), then atexit's handlers (_PyAtExit_Call: the prelude's, there once atexit was
        // imported), in its loop: again while a round leaves callbacks, which a finaliser the round's clear ran registered
        // (RL-1071; a handler's own registration goes with the list, and no thread is left to wait for).
        // Then flush_std_files, whose failure is exit status 120 (reported as an exception ignored), and the modules'
        // globals go (spec section 9)
        if (sys_modules() != nullptr) {
            for (bool again = true; again;) {
                try {
                    if (Obj threading = dict_get(sys_modules(), Obj::of(BELLA_NAME("threading"))); !threading.is_unset()) {
                        Ref shutdown = getattr(threading, BELLA_NAME("_shutdown"));
                        invoke(shutdown.get(), {});
                    }
                } catch (PyError& e) {
                    report_unraisable("Exception ignored on threading shutdown", take_raised(e));
                }
                finish_pending_calls();          // _Py_FinishPendingCalls: a failed wakeup write's report still queued is printed before atexit
                again = false;
                if (Obj handlers = dict_get(intrinsics(), Obj::of(BELLA_NAME("_atexit_call"))); !handlers.is_unset())
                    again = is_true(invoke(handlers, {}));
            }
            finalizing() = true;                 // _PyInterpreterState_SetFinalizing, after the pre-finalization calls (RL-927)
            if (!flush_std_stream("stdout", true)) status = 120;
            if (!flush_std_stream("stderr", false)) status = 120;
            // _PySignal_Fini, between flush_std_files and finalize_modules: the handlers go (a handler's own finaliser runs
            // here, and getsignal says None inside it), a signal Python handled is the default's again and ends the process
            // if it comes during the teardown, an ignored one stays ignored
            signals_fini();
            // finalize_modules, the second flush_std_files on what sys then has (None unless a late finaliser put a stream
            // there, RL-925), then finalize_interp_clear. What the finalisers wrote to the original stream leaves when that
            // stream is finalised (iobase_finalize), where a failure is dropped (RL-532)
            finalize_at_exit(runtime_own, status);
        }
    } catch (const NotImplemented& e) {
        try {
            flush_std_stream("stdout");
        } catch (const NotImplemented&) {
        }
        err_stream().write(std::string(dynamic_cast<const RefusedAsync*>(&e) ? "bella: refused: " : "bella: not implemented: ") + e.what() + "\n");
        err_stream().flush();
        return 70;
    }
    out_stream().flush();
    err_stream().flush();
    // Py_RunMain, after Py_FinalizeEx: "if (unhandled_keyboard_interrupt) exitcode = exit_sigint()". Whatever the status was
    // (120 too), the process ends by SIGINT's default action, so that what started it knows of the ^C; 130 if it is still here
    return interrupted ? exit_by_sigint() : status;
}
}  // namespace

}  // namespace bella
