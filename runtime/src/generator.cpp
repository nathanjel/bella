// runtime/src/generator.cpp -- generators, from Objects/genobject.c. The body is the state machine the emitter writes
// (pipeline/backend/cpp.py, `generator`): one resume runs it from g->pc to the next yield, with everything that must
// outlive the C++ stack in g->slots. What is here is the object and its protocol: send, throw, close, yield from and
// finalisation on the last reference.
#include "bella/runtime.hpp"

#include <cstdio>
#include <cstdlib>

namespace bella {
namespace {
const Str* N(const char* s) { return intern(s); }
Generator* gen_self(Obj v) { return static_cast<Generator*>(v.object()); }
void wrapper_args(Args a, const char* name, std::size_t n) {     // wrapper_call, check_num_args
    if (a.nkw != 0) raise_new("TypeError", std::string("wrapper ") + name + "() takes no keyword arguments");
    if (a.npos != n)
        raise_new("TypeError", "expected " + std::to_string(n) + " argument" + (n == 1 ? "" : "s") + ", got " + std::to_string(a.npos));
}

// The iterator and (for an indexed receiver) the iterable together represent one stack entry,
// above the temporaries of the suspended statement. END_SEND and exception unwinding both pop it.
void pop_delegate(Generator* g) {
    g->delegate = Ref{};
    g->delegate_shown = Ref{};
}

void clear_frame(Generator* g) {                 // gen_clear_frame: the frame's values last to first, then its function
    g->state = GenState::Finished;
    // _PyFrame_ClearExceptCode: a frame object held by something else takes the frame's values, its stack values with them
    // (take_ownership copies the whole frame); no f_back, the frame's previous being gone (gen_clear_frame). One held by
    // nothing else dies first. A frame that ended in a resume has handed its frame object on already (detail::frame_ends)
    if (!g->resumed.frame_obj.get().is_unset()) {
        Ref held = std::move(g->resumed.frame_obj);
        if (held.get().object()->refs > 1) {
            std::vector<Ref*> values;
            try {
                values.reserve(g->slots.size() + 2);
                for (Ref& r : g->slots) values.push_back(&r);
                // A finalizer can get here still delegating if the generator ignored GeneratorExit.
                if (!g->delegate.get().is_unset()) {
                    values.push_back(&g->delegate_shown);
                    values.push_back(&g->delegate);
                }
            } catch (...) {
                values.clear();
            }
            detail::take_ownership(static_cast<FrameObject*>(held.get().object()), values.data(), values.size(), Obj{}, nullptr);
        }
    }
    pop_delegate(g);
    for (auto it = g->slots.rbegin(); it != g->slots.rend(); ++it) *it = Ref{};
    g->sent = Ref{};
    g->pending = Ref{};
    for (Obj e : g->handled) decref(e);
    g->handled.clear();
    g->errors.clear();
    g->function = Ref{};
}
void restore_handled(Generator* g) {             // gen_send_ex2: this frame's exc_info above the caller's
    if (g->handled.empty()) return;             // save_handled left handling at zero
    auto& stack = handled_exceptions();
    stack.insert(stack.end(), g->handled.begin(), g->handled.end());
    g->handling = g->handled.size();
    g->handled.clear();
}
void save_handled(Generator* g) {                // and off again when it leaves
    if (!g->handling) return;                    // restore_handled emptied the saved stack
    auto& stack = handled_exceptions();
    g->handled.assign(stack.end() - static_cast<std::ptrdiff_t>(g->handling), stack.end());
    stack.resize(stack.size() - g->handling);
    g->handling = 0;
}

// gen_send_ex2: one resume. A value yielded, or, with `returned` set, what the frame returned
Ref resume(Generator* g, bool& returned) {
    restore_handled(g);
    g->state_before_resume = g->state;
    g->state = GenState::Executing;
    Ref value;
    try {
        value = g->resume(g);
        save_handled(g);                         // a failed copy still owns the frame's exceptions on the stack
    } catch (...) {
        auto& stack = handled_exceptions();
        for (std::size_t i = 0; i < g->handling; ++i) {
            decref(stack.back());
            stack.pop_back();
        }
        g->handling = 0;
        clear_frame(g);
        throw;
    }
    if (g->pc == GEN_RETURNED) {
        returned = true;
        clear_frame(g);
        return value;
    }
    g->state = GenState::Suspended;
    return value;
}
[[noreturn]] void already_executing(Generator* g) {
    if (g->kind == Kind::AsyncGenerator) raise_new("ValueError", "async generator already executing");
    raise_new("ValueError", g->kind == Kind::Coroutine ? "coroutine already executing" : "generator already executing");
}
[[noreturn]] void reuse_error() { raise_new("RuntimeError", "cannot reuse already awaited coroutine"); }

// _PyErr_WarnUnawaitedCoroutine. A hook that failed with RuntimeWarning
// has already warned. For any other failure report it and still try the C path.
void unawaited(Generator* g) {
    Obj self = Obj::of(g);
    constexpr const char* context = "Exception ignored while finalizing coroutine ";
    Ref hook;
    try {
        hook = unawaited_hook();
        if (!hook.get().is_unset()) {
            invoke(hook.get(), {self});
            return;
        }
    } catch (PyError& e) {
        // An error looking up the helper has not warned, even if it is
        // itself a RuntimeWarning. Only an error from the call can have.
        bool warned = !hook.get().is_unset() && isinstance(e.exc.get(), exception_class("RuntimeWarning"));
        hook = Ref{};
        report_unraisable(context, self, take_raised(e));
        if (warned) return;
    }
    try {
        Ref name = str_of(g->qualname.get());
        Ref message = str_new("coroutine '" + name_arg(name.get())->text + "' was never awaited");
        invoke(warning_function(false), {message.get(), Obj::of(exception_class("RuntimeWarning")), Obj::small(1), self});
    } catch (PyError& e) {
        report_unraisable(context, self, take_raised(e));
    }
}

// Like cr_origin_or_finalizer, this survives close and return. It cannot
// participate in a cycle (only tuples, strings and integers, gen_traverse).
struct TrackedCoroutine : Generator {
    using Generator::Generator;
    Ref origin;
};
int origin_depth = 0;                            // the single interpreter thread

Ref compute_origin() {
    std::vector<Obj> sites;
    for (auto* f = detail::current_frame(); f && sites.size() < static_cast<std::size_t>(origin_depth); f = f->caller) {
        if (!f->code->shown) continue;
        Ref file = str_new(f->code->filename);
        Ref site = tuple_new({file.get(), Obj::small(f->line), Obj::of(f->code->name_object())});
        sites.push_back(site.release());
    }
    return tuple_steal(std::move(sites));
}

// gen_send_ex: `arg` unset for gen_iternext. Unset back: an exhausted generator, asked by __next__
// Keep the constant, unset argument in gen_next visible here. With the
// additional athrow continuation GCC outlined that path on every next().
[[gnu::always_inline]] inline Ref send_ex(Generator* g, Obj arg, bool& returned) {
    if (g->state == GenState::Created && !arg.is_unset() && arg != None())
        raise_new("TypeError", g->kind == Kind::AsyncGenerator ?
                  "can't send non-None value to a just-started async generator" :
                  "can't send non-None value to a just-started generator");
    if (g->state == GenState::Executing) already_executing(g);
    if (g->state == GenState::Finished) {
        if (!arg.is_unset()) {
            returned = true;
            return none_ref();
        }
        return Ref{};
    }
    g->sent = arg.is_unset() ? none_ref() : Ref::share(arg);
    return resume(g, returned);
}
[[noreturn]] void set_stop_iteration(Obj value) {   // PyErr_SetNone, or _PyGen_SetStopIterationValue: never as a tuple's items
    if (value == None()) {
        Ref stop = invoke(Obj::of(exception_class("StopIteration")), {});
        raise(stop.get());
    }
    throw PyError(invoke(Obj::of(exception_class("StopIteration")), {value}));
}
Ref returned_or_value(Ref result, bool returned) {  // gen_send: its return is StopIteration's value
    if (returned) set_stop_iteration(result.get());
    return result;
}

bool is_exception_class(Obj v) { return is_kind(v, Kind::Class) && is_subclass(static_cast<ClassObject*>(v.object()), exception_class("BaseException")); }
// _PyErr_CreateException: the class called with the value, which is no argument, a tuple's items or the one argument
Ref create_exception(Obj typ, Obj val) {
    Ref made;
    if (val.is_unset() || val == None()) {
        made = invoke(typ, {});
    } else if (is_kind(val, Kind::Tuple)) {      // PyTuple_Check: a subclass's instance too
        made = call_ex(typ, val, Obj{});
    } else {
        made = invoke(typ, {val});
    }
    if (!is_exception_instance(made.get())) {
        Ref shown = repr_of(typ);
        raise_new("TypeError", "calling " + name_arg(shown.get())->text + " should have returned an instance of BaseException, not " + type_of(made.get())->name);
    }
    return made;
}
// PyErr_NormalizeException, shared by gen_set_exception and FutureIter_throw.
// A failed check or construction replaces the input triple and restarts.
// A missing traceback leaves the previous one in force (errors.c:470).
Ref normalize_throw(Obj& typ, Obj val, Ref& saved_type, Ref& saved_tb) {
    Ref failure;
    for (int depth = 1; ; ++depth) {
        try {
            if (!val.is_unset() && is_exception_instance(val) && object_issubclass(Obj::of(type_of(val)), typ)) {
                typ = Obj::of(type_of(val));
                return Ref::share(val);
            }
            return create_exception(typ, val);
        } catch (const PyError& e) {
            saved_type = Ref{};
            failure = Ref{};
            if (depth == 32) {                   // Py_NORMALIZE_RECURSION_LIMIT
                try {
                    raise_new("RecursionError", "maximum recursion depth exceeded while normalizing an exception");
                } catch (const PyError& limit) {
                    failure = limit.exc;
                }
            } else {
                failure = e.exc;
            }
            val = failure.get();
            typ = Obj::of(type_of(val));
            // The input arguments live through restore. A restart's class
            // can lose its last owner when a different value replaces failure.
            saved_type = Ref::share(typ);
            if (Obj tb = traceback_of(val); !tb.is_unset()) saved_tb = Ref::share(tb);
        }
    }
}
// Keep the replacement triple through Py_CLEAR(future) and PyErr_Restore.
// Restore can construct again (RL-480), without a normalization restart.
Ref throw_class(Obj typ, Obj val, Obj tb, Obj* future) {
    Ref saved_type, saved_tb;
    Ref exc = normalize_throw(typ, val, saved_type, saved_tb);
    if (future) decref(std::exchange(*future, Obj{}));
    if (Obj::of(type_of(exc.get())) != typ) {
        try {
            exc = create_exception(typ, exc.get());
        } catch (const PyError& e) {
            if (future) rethrow(e);
            return e.exc;                        // goes straight into the generator
        }
    }
    if (!saved_tb.get().is_unset()) tb = saved_tb.get();
    if (!tb.is_unset()) set_exception_field(exc.get(), "__traceback__", tb);
    return exc;
}
// gen_set_exception: what throw(typ, val, tb) raises in the generator. What cannot be thrown fails here, in the caller, and
// the generator stays where it was: a third argument that is no traceback, an instance with a value beside it, what is no
// exception. A class is made of the value as PyErr_NormalizeException makes it (the value itself when it is an instance of
// the class), and when the making fails, what it raised is thrown in its place, with the traceback given if it has none
Ref exception_of(Obj typ, Obj val = Obj{}, Obj tb = Obj{}) {
    if (!tb.is_unset() && tb == None()) tb = Obj{};
    if (!tb.is_unset() && !is_kind(tb, Kind::Traceback)) raise_new("TypeError", "throw() third argument must be a traceback object");
    if (is_exception_class(typ)) return throw_class(typ, val, tb, nullptr);
    if (!is_exception_instance(typ))
        raise_new("TypeError", "exceptions must be classes or instances deriving from BaseException, not " + type_of(typ)->name);
    if (!val.is_unset() && val != None()) raise_new("TypeError", "instance exception may not have a separate value");
    Ref exc = Ref::share(typ);
    if (!tb.is_unset()) set_exception_field(exc.get(), "__traceback__", tb);   // PyErr_Restore with a traceback: the exception's own from here
    return exc;
}
Ref throw_current(Generator* g) {                 // gen_throw_current_exception
    bool returned = false;
    Ref result = resume(g, returned);
    if (returned && g->kind == Kind::AsyncGenerator)
        raise(invoke(Obj::of(exception_class("StopAsyncIteration")), {}).get());
    return returned_or_value(std::move(result), returned);
}
bool matches_exit(Obj typ) {                      // PyErr_GivenExceptionMatches(typ, GeneratorExit): a class's or an instance's
    ClassObject* e = exception_class("GeneratorExit");
    if (is_exception_class(typ)) return is_subclass(static_cast<ClassObject*>(typ.object()), e);
    return is_exception_instance(typ) && is_subclass(type_of(typ), e);
}
// gen_close_iter: its close(), whatever it is; an AttributeError means it has none
void close_iter(Obj yf) {
    if (is_kind(yf, Kind::Generator) || is_kind(yf, Kind::Coroutine)) {
        gen_close(gen_self(yf));
        return;
    }
    Ref meth;
    try {
        meth = optional_getattr(yf, BELLA_NAME("close"));
    } catch (PyError& e) {                 // PyErr_FormatUnraisable, and no close is called (RL-481)
        report_unraisable("Exception ignored while closing generator ", yf, take_raised(e));
        return;
    }
    if (!meth.get().is_unset()) Ref ignored = invoke(meth.get(), {});
}
// gen_set_exception as _gen_throw calls it: with the frame marked as executing, so that the making of the exception cannot
// close or resume the generator it is for (a call of the class's __init__ that tries gets "generator already executing",
// which is then what is thrown in; RL-454). The state is put back whether it fails or not
void pend_exception(Generator* g, GenState back, Obj typ, Obj val, Obj tb) {
    g->state = GenState::Executing;
    try {
        g->pending = exception_of(typ, val, tb);
    } catch (...) {
        g->state = back;
        throw;
    }
    g->state = back;
}
// "Link frame into the stack to enable complete backtraces": while what a generator delegates to is thrown into, the
// generator's frame is the running one, so the stack listed there has it and a warning there is charged to its line (RL-456)
struct LinkedFrame {
    detail::FrameRecord record;
    explicit LinkedFrame(Generator* g) : record{g->code, g->module, detail::current_frame(), g->line} { detail::current_frame() = &record; }
    ~LinkedFrame() { detail::current_frame() = record.caller; }
    LinkedFrame(const LinkedFrame&) = delete;
    LinkedFrame& operator=(const LinkedFrame&) = delete;
};
Ref gen_throw_impl(Generator* g, Obj typ, Obj val = Obj{}, Obj tb = Obj{}, bool close_on_exit = true) {   // _gen_throw
    if (g->state == GenState::Executing) already_executing(g);
    if (g->state == GenState::Finished) {
        if (g->kind == Kind::Coroutine) reuse_error();
        throw PyError(exception_of(typ, val, tb));
    }
    if (g->delegate.get().is_unset() || g->state != GenState::Suspended) {
        pend_exception(g, g->state, typ, val, tb);
        return throw_current(g);
    }
    Ref yf = g->delegate;
    g->state = GenState::Executing;
    if (close_on_exit && matches_exit(typ)) {
        bool failed = false;
        try {
            close_iter(yf.get());
        } catch (const PyError& e) {
            g->pending = e.exc;
            failed = true;
        }
        yf = Ref{};
        if (!failed) pend_exception(g, GenState::Suspended, typ, val, tb);
        g->state = GenState::Suspended;
        return throw_current(g);
    }
    Ref ret;
    Ref meth;
    bool has_throw = true;
    bool failed = false;
    bool native = is_kind(yf.get(), Kind::Generator) || is_kind(yf.get(), Kind::Coroutine);
    if (!native) {
        try {                                    // the lookup's own error is the caller's, and the generator stays suspended (RL-455)
            meth = optional_getattr(yf.get(), BELLA_NAME("throw"));
        } catch (...) {
            g->state = GenState::Suspended;
            throw;
        }
        has_throw = !meth.get().is_unset();
    }
    try {
        LinkedFrame linked(g);
        if (native) {
            ret = gen_throw_impl(gen_self(yf.get()), typ, val, tb, close_on_exit);
        } else if (has_throw) {                      // PyObject_CallFunctionObjArgs(meth, typ, val, tb, NULL): as many as were given
            if (val.is_unset()) ret = invoke(meth.get(), {typ});
            else if (tb.is_unset()) ret = invoke(meth.get(), {typ, val});
            else ret = invoke(meth.get(), {typ, val, tb});
        }
    } catch (const PyError& e) {
        g->pending = e.exc;
        failed = true;
    }
    // _gen_throw releases the bound method and its receiver while still executing. Only
    // the frame's stack entry should survive into throw_current, even on a missing throw.
    meth = Ref{};
    yf = Ref{};
    if (failed) {
        g->state = GenState::Suspended;
        return throw_current(g);
    }
    if (!has_throw) {                            // throw_here
        pend_exception(g, GenState::Suspended, typ, val, tb);
        return throw_current(g);
    }
    g->state = GenState::Suspended;
    return ret;
}

Ref iter_slot(Obj self, Args a) { wrapper_args(a, "__iter__", 0); return Ref::share(self); }
Ref next_slot(Obj self, Args a) {                 // gen_iternext, as tp_iternext's wrapper says: StopIteration
    wrapper_args(a, "__next__", 0);
    Ref v = gen_next(self);
    if (is_end(v)) set_stop_iteration(None());
    return v;
}
Ref send_m(Obj self, Args a) {                    // gen_send
    onearg(a, "generator.send");
    bool returned = false;
    Ref result = send_ex(gen_self(self), a.pos(0), returned);
    return returned_or_value(std::move(result), returned);
}
Ref close_m(Obj self, Args a) {
    noargs(a, "generator.close");
    return gen_close(gen_self(self));
}
Ref throw_m(Obj self, Args a) {                   // gen_throw
    if (a.nkw != 0) raise_new("TypeError", "generator.throw() takes no keyword arguments");
    if (a.npos < 1) raise_new("TypeError", "throw expected at least 1 argument, got 0");
    if (a.npos > 3) raise_new("TypeError", "throw expected at most 3 arguments, got " + std::to_string(a.npos));
    if (a.npos > 1) warn_ex("DeprecationWarning", "the (type, exc, tb) signature of throw() is deprecated, use the single-arg signature instead.");
    return gen_throw_impl(gen_self(self), a.pos(0), a.npos > 1 ? a.pos(1) : Obj{}, a.npos > 2 ? a.pos(2) : Obj{});
}
// Share the body of tp_finalize without going through the method wrapper
// (argument checks and a Python return value) on every suspended drop.
[[gnu::always_inline]] inline void finalize_body(Generator* g) {
    if (g->state == GenState::Finished) return;
    if (g->kind == Kind::AsyncGenerator && !g->async_closed) {
        Obj hook = static_cast<AsyncGenerator*>(g)->finalizer.get();
        if (!hook.is_unset()) {
            try {
                invoke(hook, {Obj::of(g)});
            } catch (PyError& e) {
                report_unraisable("Exception ignored while finalizing generator ", Obj::of(g), take_raised(e));
            }
            return;
        }
    }
    if (g->kind == Kind::Coroutine && g->state == GenState::Created) {
        unawaited(g);
        return;
    }
    try {
        gen_close(g);
    } catch (PyError& e) {
        report_unraisable("Exception ignored while closing generator ", Obj::of(g), take_raised(e));
    }
}
Ref del_m(Obj self, Args a) {                     // tp_finalize's wrapper
    wrapper_args(a, "__del__", 0);
    finalize_body(gen_self(self));
    return none_ref();
}
Ref repr_slot(Obj self, Args a) {
    wrapper_args(a, "__repr__", 0);
    const std::string buf = address_text(self);
    const char* prefix = is_kind(self, Kind::Coroutine) ? "<coroutine object " :
                         is_kind(self, Kind::AsyncGenerator) ? "<async_generator object " : "<generator object ";
    return str_new(prefix + name_arg(gen_self(self)->qualname.get())->text + " at " + buf + ">");
}
Ref get_name(Obj self) { return gen_self(self)->name; }
void set_name(Obj self, Obj v) {
    if (v.is_unset() || as_str(v) == nullptr) raise_new("TypeError", "__name__ must be set to a string object");
    gen_self(self)->name = Ref::share(v);
}
Ref get_qualname(Obj self) { return gen_self(self)->qualname; }
void set_qualname(Obj self, Obj v) {
    if (v.is_unset() || as_str(v) == nullptr) raise_new("TypeError", "__qualname__ must be set to a string object");
    gen_self(self)->qualname = Ref::share(v);
}
Ref get_running(Obj self) { return Ref::steal(boolean(gen_self(self)->state == GenState::Executing)); }
Ref get_suspended(Obj self) { return Ref::steal(boolean(gen_self(self)->state == GenState::Suspended)); }
Ref get_yieldfrom(Obj self) {
    Generator* g = gen_self(self);
    if (g->state != GenState::Suspended || g->delegate.get().is_unset()) return none_ref();
    return g->delegate_shown.get().is_unset() ? g->delegate : g->delegate_shown;
}
Ref get_state(Obj self) {
    switch (gen_self(self)->state) {
        case GenState::Created: return Ref::share(Obj::of(BELLA_NAME("GEN_CREATED")));
        case GenState::Suspended: return Ref::share(Obj::of(BELLA_NAME("GEN_SUSPENDED")));
        case GenState::Executing: return Ref::share(Obj::of(BELLA_NAME("GEN_RUNNING")));
        default: return Ref::share(Obj::of(BELLA_NAME("GEN_CLOSED")));
    }
}
Ref cr_state(Obj self) {
    switch (gen_self(self)->state) {
        case GenState::Created: return Ref::share(Obj::of(BELLA_NAME("CORO_CREATED")));
        case GenState::Suspended: return Ref::share(Obj::of(BELLA_NAME("CORO_SUSPENDED")));
        case GenState::Executing: return Ref::share(Obj::of(BELLA_NAME("CORO_RUNNING")));
        default: return Ref::share(Obj::of(BELLA_NAME("CORO_CLOSED")));
    }
}
Ref cr_origin(Obj self) {
    auto* g = gen_self(self);
    return g->has_origin ? static_cast<TrackedCoroutine*>(g)->origin : none_ref();
}
Ref cr_frame(Obj) { throw NotImplemented("coroutine.cr_frame (E-02)"); }
Ref coro_send_ex(Generator* g, Obj arg, bool& returned) {
    if (g->state == GenState::Finished) reuse_error();
    if (g->state == GenState::Created && arg != None())
        raise_new("TypeError", "can't send non-None value to a just-started coroutine");
    return send_ex(g, arg, returned);
}
Ref coro_send(Generator* g, Obj arg) {
    bool returned = false;
    Ref result = coro_send_ex(g, arg, returned);
    return returned_or_value(std::move(result), returned);
}
Ref coro_send_m(Obj self, Args a) {
    onearg(a, "coroutine.send");
    return coro_send(gen_self(self), a.pos(0));
}
Ref await_slot(Obj self, Args a) {
    wrapper_args(a, "__await__", 0);
    return own(new AsyncDriver(Kind::CoroutineWrapper, types().coroutine_wrapper, self));
}
Obj wrapped(Obj self) { return static_cast<AsyncDriver*>(self.object())->owner.get(); }
Ref wrapper_next(Obj self, Args a) {
    wrapper_args(a, "__next__", 0);
    return coro_send(gen_self(wrapped(self)), None());
}
Ref wrapper_send(Obj self, Args a) {
    if (a.nkw || a.npos != 1) [[unlikely]] onearg(a, "coroutine_wrapper.send");
    return coro_send(gen_self(wrapped(self)), a.pos(0));
}
Ref wrapper_throw(Obj self, Args a) { return throw_m(wrapped(self), a); }
Ref wrapper_close(Obj self, Args a) { return close_m(wrapped(self), a); }

Ref aiter_slot(Obj self, Args a) {
    wrapper_args(a, "__aiter__", 0);
    return Ref::share(self);
}
// The ownership of a wrapped value crosses just the resume call. The payload
// is the returned Ref and the tag lives in the suspended async frame.
Ref ag_running(Obj self) { return Ref::steal(boolean(gen_self(self)->async_running)); }
Ref ag_state(Obj self) {
    switch (gen_self(self)->state) {
        case GenState::Created: return Ref::share(Obj::of(BELLA_NAME("AGEN_CREATED")));
        case GenState::Suspended: return Ref::share(Obj::of(BELLA_NAME("AGEN_SUSPENDED")));
        case GenState::Executing: return Ref::share(Obj::of(BELLA_NAME("AGEN_RUNNING")));
        default: return Ref::share(Obj::of(BELLA_NAME("AGEN_CLOSED")));
    }
}
Ref ag_frame(Obj) { throw NotImplemented("async_generator.ag_frame (E-02)"); }
inline void first_method(Obj self) {
    auto* g = static_cast<AsyncGenerator*>(self.object());
    if (!g->hooks_inited) [[unlikely]] init_asyncgen_hooks(g);
}
Ref ag_athrow(Obj self, Args a) {
    if (a.nkw) raise_new("TypeError", "athrow() takes no keyword arguments");
    // async_gen_athrow warns before async_gen_athrow_new unpacks the tuple.
    if (a.npos > 1) warn_ex("DeprecationWarning", "the (type, exc, tb) signature of athrow() is deprecated, use the single-arg signature instead.");
    first_method(self);                         // async_gen_athrow_new checks arity after the hooks
    if (!a.npos) raise_new("TypeError", "athrow expected at least 1 argument, got 0");
    if (a.npos > 3) raise_new("TypeError", "athrow expected at most 3 arguments, got " + std::to_string(a.npos));
    return own(new AsyncThrow(self, a.pos(0), a.npos > 1 ? a.pos(1) : Obj{}, a.npos > 2 ? a.pos(2) : Obj{}));
}
Ref ag_aclose(Obj self, Args a) {
    noargs(a, "async_generator.aclose");
    first_method(self);
    return own(new AsyncThrow(self));
}
Ref anext_slot(Obj self, Args a) {
    wrapper_args(a, "__anext__", 0);
    first_method(self);
    return own(new AsyncSend(self, None()));
}
Ref asend_m(Obj self, Args a) {
    onearg(a, "async_generator.asend");
    first_method(self);
    return own(new AsyncSend(self, a.pos(0)));
}
Ref async_await(Obj self, Args a) {
    wrapper_args(a, "__await__", 0);
    return Ref::share(self);
}

bool async_end(const PyError& e) {
    return isinstance(e.exc.get(), exception_class("StopAsyncIteration")) ||
           isinstance(e.exc.get(), exception_class("GeneratorExit"));
}

// async_gen_asend_send and async_gen_asend_throw. An outstanding drive
// owns ag_running across an inner await, even if its driver is dropped.
// SEND supplies completed to take the item directly. The public methods
// set StopIteration with one argument even for None, unlike gen_send.
Ref async_drive(Obj self, Obj arg, const Args* thrown = nullptr, bool* completed = nullptr) {
    auto* driver = static_cast<AsyncSend*>(self.object());
    Generator* g = gen_self(driver->owner.get());
    if (driver->state == AsyncSend::Closed)
        raise_new("RuntimeError", "cannot reuse already awaited __anext__()/asend()");
    if (driver->state == AsyncSend::Init) {
        if (g->async_running) {
            driver->state = AsyncSend::Closed;
            raise_new("RuntimeError", "anext(): asynchronous generator is already running");
        }
        if (arg == None()) arg = driver->value.get();
        driver->state = AsyncSend::Iter;
        g->async_running = true;
    } else if (!thrown) {
        g->async_running = true;
    }
    g->async_yield = false;
    Ref item;
    try {
        bool returned = false;
        Ref result = thrown ? throw_m(driver->owner.get(), *thrown) : send_ex(g, arg, returned);
        if (returned) raise(invoke(Obj::of(exception_class("StopAsyncIteration")), {}).get());
        if (!g->async_yield) return result;
        item = completed ? std::move(result) : invoke(Obj::of(exception_class("StopIteration")), {result.get()});
    } catch (const PyError& e) {
        if (async_end(e)) g->async_closed = true;
        g->async_running = false;
        driver->state = AsyncSend::Closed;
        rethrow(e);
    }
    g->async_running = false;
    driver->state = AsyncSend::Closed;
    if (!completed) throw PyError(std::move(item));
    *completed = true;
    return item;
}
Ref async_next_send(Obj self, Args a) {
    onearg(a, "async_generator_asend.send");
    return async_drive(self, a.pos(0));
}
Ref async_next_next(Obj self, Args a) {
    wrapper_args(a, "__next__", 0);
    return async_drive(self, None());
}
Ref async_next_throw(Obj self, Args a) {
    if (a.nkw) raise_new("TypeError", "async_generator_asend.throw() takes no keyword arguments");
    return async_drive(self, Obj{}, &a);
}

// A closed frame and a successful aclose end with a plain StopIteration.
Ref empty_completion(bool* completed) {
    if (!completed) set_stop_iteration(None());
    *completed = true;
    return none_ref();
}

// async_gen_athrow_send and async_gen_athrow_throw. Only send checks the
// frame and ag_closed. A throw into the driver replaces the initial
// injection, and uses the ordinary generator.throw delegation rules.
Ref athrow_drive(Obj self, Obj arg, const Args* thrown = nullptr, bool* completed = nullptr) {
    auto* driver = static_cast<AsyncThrow*>(self.object());
    Generator* g = gen_self(driver->owner.get());
    if (driver->state == AsyncThrow::Closed)
        raise_new("RuntimeError", "cannot reuse already awaited aclose()/athrow()");
    if (!thrown && g->state == GenState::Finished) {
        driver->state = AsyncThrow::Closed;
        return empty_completion(completed);
    }
    bool initial = driver->state == AsyncThrow::Init;
    bool closing = driver->closing();
    if (initial) {
        if (g->async_running) {
            driver->state = AsyncThrow::Closed;
            raise_new("RuntimeError", closing ? "aclose(): asynchronous generator is already running" :
                                                "athrow(): asynchronous generator is already running");
        }
        if (!thrown) {
            if (g->async_closed) {
                driver->state = AsyncThrow::Closed;
                raise(invoke(Obj::of(exception_class("StopAsyncIteration")), {}).get());
            }
            if (arg != None()) raise_new("RuntimeError", "can't send non-None value to a just-started coroutine");
            if (closing) g->async_closed = true;
        }
        driver->state = AsyncThrow::Iter;
        g->async_running = true;
    }

    // Only the already-iterating send of athrow returns unwrap_value
    // directly, keeping the driver in ITER across *both* stops.
    bool finish = initial || closing || thrown;
    g->async_yield = false;
    Ref result;
    try {
        if (thrown) {
            result = throw_m(driver->owner.get(), *thrown);
        } else if (initial) {
            Obj typ = closing ? Obj::of(exception_class("GeneratorExit")) : driver->typ.get();
            result = gen_throw_impl(g, typ, driver->value.get(), driver->traceback.get(), false);
        } else {
            bool returned = false;
            result = send_ex(g, arg, returned);
            if (returned) raise(invoke(Obj::of(exception_class("StopAsyncIteration")), {}).get());
        }
        if (!g->async_yield) return result;
        if (!closing) {
            if (!completed) result = invoke(Obj::of(exception_class("StopIteration")), {result.get()});
        } else if (!thrown) {
            result = Ref{};                     // send drops a rejected yield before releasing the drive
        }
    } catch (const PyError& e) {
        g->async_running = false;
        if (finish) driver->state = AsyncThrow::Closed;
        if (!async_end(e)) rethrow(e);
        if (!closing) {
            g->async_closed = true;
            rethrow(e);
        }
        // aclose converts either termination to a plain StopIteration.
        return empty_completion(completed);
    }
    g->async_running = false;
    if (finish) driver->state = AsyncThrow::Closed;
    if (!closing) {
        if (!completed) throw PyError(std::move(result));
        *completed = true;
        return result;
    }
    result = Ref{};                             // throw drops a rejected yield after releasing the drive
    raise_new("RuntimeError", "async generator ignored GeneratorExit");
}
Ref athrow_send(Obj self, Args a) {
    onearg(a, "async_generator_athrow.send");
    return athrow_drive(self, a.pos(0));
}
Ref athrow_next(Obj self, Args a) {
    wrapper_args(a, "__next__", 0);
    return athrow_drive(self, None());
}
Ref athrow_throw(Obj self, Args a) {
    if (a.nkw) raise_new("TypeError", "async_generator_athrow.throw() takes no keyword arguments");
    return athrow_drive(self, Obj{}, &a);
}

Ref driver_close(Obj self, Args a) {
    bool asend = is_kind(self, Kind::AsyncNext);
    noargs(a, asend ? "async_generator_asend.close" : "async_generator_athrow.close");
    if (static_cast<AsyncGenDriver*>(self.object())->state == AsyncGenDriver::Closed) return none_ref();
    Obj exit = Obj::of(exception_class("GeneratorExit"));
    Args thrown{&exit, 1};
    try {
        if (asend) async_drive(self, Obj{}, &thrown);
        else athrow_drive(self, Obj{}, &thrown);
    } catch (const PyError& e) {
        if (isinstance(e.exc.get(), exception_class("StopIteration")) || async_end(e)) return none_ref();
        rethrow(e);
    }
    // A yielded await token leaves this very driver in ITER.
    raise_new("RuntimeError", "coroutine ignored GeneratorExit");
}

// _PyErr_WarnUnawaitedAgenMethod uses the generator as source and formats
// its current qualname with %R. It never consults _warn_unawaited_coroutine.
void warn_driver(AsyncGenDriver* driver) {
    if (driver->state != AsyncGenDriver::Init) return;
    Obj source = driver->owner.get();
    try {
        Ref name = repr_of(gen_self(source)->qualname.get());
        const char* method = driver->kind == Kind::AsyncNext ? "asend" :
                             static_cast<AsyncThrow*>(driver)->closing() ? "aclose" : "athrow";
        Ref message = str_new(std::string("coroutine method '") + method + "' of " + name_arg(name.get())->text + " was never awaited");
        invoke(warning_function(false), {message.get(), Obj::of(exception_class("RuntimeWarning")), Obj::small(1), source});
    } catch (PyError& e) {
        report_unraisable("Exception ignored while finalizing async generator ", source, take_raised(e));
    }
}
Ref driver_del(Obj self, Args a) {
    wrapper_args(a, "__del__", 0);
    warn_driver(static_cast<AsyncGenDriver*>(self.object()));
    return none_ref();
}
void driver_finalize(Object* o) {
    o->flags |= FINALIZED;
    Obj saved = detail::raising();
    const void* owner = detail::raising_owner();
    try {
        warn_driver(static_cast<AsyncGenDriver*>(o));
    } catch (const NotImplemented& e) {
        stop_where_nothing_leaves(e);
    }
    detail::raising() = saved;
    detail::raising_owner() = owner;
}
void method(ClassObject* c, const char* name, NativeFn fn) {
    auto* f = new Builtin(name, fn, Obj{}, Binding::Method);
    f->owner = c;
    f->flags |= IMMORTAL;
    c->attrs.set(intern(name), Obj::of(f));
}
}  // namespace

// PyIter_Send(coro, Py_None, &result) for _asyncio.Task. Keep a normal
// return distinct from an error, including an escaping StopIteration.
Ref task_send(Obj coro, bool& returned) {
    auto* g = gen_self(coro);
    if (g->kind == Kind::Coroutine) return coro_send_ex(g, None(), returned);
    return send_ex(g, None(), returned);
}

// _PyErr_SetObject. Even the value's own class can reject it via its
// metaclass. An error in that check escapes without a normalization note.
[[noreturn]] void raise_exception_object(Obj cls, Obj value) {
    Obj actual = Obj::of(type_of(value));
    if (cls.is_unset()) {
        cls = actual;                            // PyExceptionInstance_Class of a checked instance
    } else {
        static auto* const base = exception_class("BaseException");
        if (!is_kind(cls, Kind::Class) || !is_subclass(static_cast<ClassObject*>(cls.object()), base))
            raise_new("SystemError", "_PyErr_SetObject: exception " + name_arg(repr_of(cls).get())->text +
                                     " is not a BaseException subclass");
    }
    if (actual == cls && type_of(cls) == types().type) raise(value);
    if (is_exception_instance(value) && object_issubclass(actual, cls)) raise(value);
    Ref fixed;
    try {
        fixed = create_exception(cls, value);
    } catch (const PyError& e) {
        try {
            std::string note;
            {
                Ref args;
                try {
                    args = repr_of(value);
                } catch (const PyError&) {
                    args = str_new("<unknown>");
                }
                // %S calls PyObject_Str even on a str subclass returned by repr.
                note = "Normalization failed: type=" + static_cast<ClassObject*>(cls.object())->name +
                       " args=" + name_arg(str_of(args.get()).get())->text;
            }
            add_note(e.exc.get(), note);
        } catch (const PyError&) {}              // errors.c keeps the original failure
        rethrow(e);
    }
    raise(fixed.get());
}

// FutureIter_throw: validation and normalization precede Py_CLEAR(future),
// but PyErr_Restore (including a second construction) follows it.
Ref future_throw_exception(Args a, Obj& future) {
    if (a.nkw) raise_new("TypeError", "FutureIter.throw() takes no keyword arguments");
    if (!a.npos) raise_new("TypeError", "throw expected at least 1 argument, got 0");
    if (a.npos > 3) raise_new("TypeError", "throw expected at most 3 arguments, got " + std::to_string(a.npos));
    if (a.npos > 1) warn_ex("DeprecationWarning", "the (type, exc, tb) signature of throw() is deprecated, use the single-arg signature instead.");
    Obj typ = a.pos(0), val = a.npos > 1 ? a.pos(1) : None(), tb = a.npos > 2 ? a.pos(2) : None();
    if (tb != None() && !is_kind(tb, Kind::Traceback)) raise_new("TypeError", "throw() third argument must be a traceback");
    if (is_exception_class(typ)) return throw_class(typ, val, tb == None() ? Obj{} : tb, &future);
    if (!is_exception_instance(typ))
        raise_new("TypeError", "exceptions must be classes deriving BaseException or instances of such a class");
    if (val != None()) raise_new("TypeError", "instance exception may not have a separate value");
    Ref exc = Ref::share(typ), saved_tb;
    typ = Obj::of(type_of(exc.get()));
    if (tb == None()) saved_tb = Ref::share(traceback_of(exc.get()));
    decref(std::exchange(future, Obj{}));
    if (Obj::of(type_of(exc.get())) != typ) exc = create_exception(typ, exc.get());
    if (!saved_tb.get().is_unset()) tb = saved_tb.get();
    if (tb != None()) set_exception_field(exc.get(), "__traceback__", tb);
    return exc;
}

Generator::Generator(PyFunction* fn, const Code& c, Ref (*r)(Generator*), std::size_t nslots, std::size_t nints, std::size_t nerrors)
    : Object(Kind::Generator), code(&c), module(fn->module), resume(r), slots(nslots), ints(nints, 0), errors(nerrors), line(c.first_line),
      function(Ref::share(Obj::of(fn))), name(fn->name), qualname(fn->qualname) {
    cls = types().generator;
}
Ref make_generator(PyFunction* fn, const Code&, Ref (*r)(Generator*), std::size_t nslots, std::size_t nints, std::size_t nerrors) {
    return own(new Generator(fn, *fn->code, r, nslots, nints, nerrors));
}
Ref sys_get_coroutine_origin_tracking_depth(Obj, Args a) {
    noargs(a, "sys.get_coroutine_origin_tracking_depth");
    return int_from_i64(origin_depth);
}
Ref sys_set_coroutine_origin_tracking_depth(Obj, Args a) {
    if (a.npos + a.nkw > 1)
        raise_new("TypeError", std::string("set_coroutine_origin_tracking_depth() takes at most 1 ") +
                  (a.npos ? "" : "keyword ") + "argument (" + std::to_string(a.npos + a.nkw) + " given)");
    if (!a.npos && (!a.nkw || !kw_is(a.kwnames[0], BELLA_NAME("depth"))))
        raise_new("TypeError", "set_coroutine_origin_tracking_depth() missing required argument 'depth' (pos 1)");
    Ref index = int_index_of(a.npos ? a.pos(0) : a.kw(0));
    std::int64_t depth = 0;
    if (!int_fits_i64(index.get(), depth) || depth > INT32_MAX || depth < INT32_MIN)
        raise_new("OverflowError", "Python int too large to convert to C int");
    if (depth < 0) raise_new("ValueError", "depth must be >= 0");
    origin_depth = static_cast<int>(depth);
    return none_ref();
}
Ref make_coroutine(PyFunction* fn, const Code& c, Ref (*r)(Generator*), std::size_t nslots, std::size_t nints, std::size_t nerrors) {
    Generator* g;
    if (origin_depth) [[unlikely]] {
        Ref origin = compute_origin();
        auto* tracked = new TrackedCoroutine(fn, c, r, nslots, nints, nerrors);
        tracked->origin = std::move(origin);
        tracked->has_origin = true;
        g = tracked;
    } else {
        g = new Generator(fn, c, r, nslots, nints, nerrors);
    }
    g->kind = Kind::Coroutine;
    g->cls = types().coroutine;
    g->state = GenState::Finished;                // arm the warning only when the factory's bind has succeeded
    return own(g);
}
Ref make_async_generator(PyFunction* fn, const Code& c, Ref (*r)(Generator*), std::size_t nslots, std::size_t nints, std::size_t nerrors) {
    auto* g = new AsyncGenerator(fn, c, r, nslots, nints, nerrors);
    g->kind = Kind::AsyncGenerator;
    g->cls = types().async_generator;
    return own(g);
}
Ref gen_next(Obj gen) {                           // gen_iternext: unset when it ended with None
    bool returned = false;
    Ref result = send_ex(gen_self(gen), Obj{}, returned);
    if (returned) {
        if (result.get() != None()) set_stop_iteration(result.get());
        return Ref{};
    }
    return result;
}
Ref gen_close(Generator* g) {                     // gen_close
    if (g->state == GenState::Created) {
        clear_frame(g);
        return none_ref();
    }
    if (g->state == GenState::Finished) return none_ref();
    if (g->state == GenState::Executing) already_executing(g);
    bool delegating = !g->delegate.get().is_unset();
    bool failed = false;
    if (delegating) {
        Ref yf = g->delegate;
        g->state = GenState::Executing;
        try {
            close_iter(yf.get());
        } catch (const PyError& e) {
            g->pending = e.exc;
            failed = true;
        }
        g->state = GenState::Suspended;
    }
    // RESUME after a yield at exception depth 1: nothing could catch it, so the frame is simply cleared
    if (!delegating && g->handler == 0) {
        clear_frame(g);
        return none_ref();
    }
    if (!failed) {
        g->pending = invoke(Obj::of(exception_class("GeneratorExit")), {});
        // PyErr_SetNone(PyExc_GeneratorExit): set while the caller's exception is the one being handled, which it so takes
        // as its context; the generator's own, if it is in a handler, replaces it when the exception is raised there (RL-678)
        auto& stack = handled_exceptions();
        if (!stack.empty()) set_exception_field(g->pending.get(), "__context__", stack.back());
    }
    bool returned = false;
    Ref value;
    try {
        value = resume(g, returned);
    } catch (const PyError& e) {
        if (isinstance(e.exc.get(), exception_class("GeneratorExit"))) return none_ref();
        rethrow(e);
    }
    if (returned) return value;
    if (g->kind == Kind::AsyncGenerator) {
        value = Ref{};
        raise_new("RuntimeError", "async generator ignored GeneratorExit");
    }
    raise_new("RuntimeError", "generator ignored GeneratorExit");
}
// _PyGen_FetchStopIterationValue: the value the exception's struct holds, not an attribute named `value`, which a class
// deriving from StopIteration may define as it likes (review A35, RL-779)
static Ref stop_iteration_value(Obj exc) {
    Obj v = exception_field(exc, "value");
    return v.is_unset() ? none_ref() : Ref::share(v);
}
void gen_raise_pending(Generator* g) {
    if (g->pending.get().is_unset()) return;
    Ref exc = std::move(g->pending);
    g->pending = Ref{};
    if (!g->delegate.get().is_unset()) {          // CLEANUP_THROW: its StopIteration is the delegation's end
        if (isinstance(exc.get(), exception_class("StopIteration"))) {
            g->sent = stop_iteration_value(exc.get());   // the receiver's finalizer can change exc.value
            g->delegate_ended = true;
            pop_delegate(g);
            return;
        }
        pop_delegate(g);
    }
    g->thrown_unstarted = g->state_before_resume == GenState::Created;   // no try of the frame's covers its first instruction
    if (g->handling != 0) raise_exception_object({}, exc.get());   // _PyErr_ChainStackItem: this frame's own exception only
    throw PyError(std::move(exc));
}
void gen_delegate_to(Generator* g, Obj iterable) {   // GET_YIELD_FROM_ITER
    // _PyEval_GetIter checks only a native coroutine. A marked generator
    // remains its own iterator even for an ordinary yield from.
    if (is_kind(iterable, Kind::Coroutine)) {
        if (!(g->code->flags & 0x100))
            raise_new("TypeError", "cannot 'yield from' a coroutine object in a non-coroutine generator");
        g->delegate = Ref::share(iterable);
    } else {
        g->delegate = iter(iterable);
    }
    // _PyEval_GetIter: exact list, tuple, str and bytes stay on the stack with an index, with no iterator to show
    bool virtual_iterator = is_exact_list(iterable) || is_exact_tuple(iterable) || is_exact_str(iterable) ||
                            (is_kind(iterable, Kind::Bytes) && !has_attributes(iterable.object()));
    g->delegate_shown = virtual_iterator ? Ref::share(iterable) : Ref{};
    g->sent = none_ref();
}
// LOAD_SPECIAL for async with, using the same binding as i_special.
Ref async_special(Obj obj, Obj method) {
    auto* cls = type_of(obj);
    const Str* name = name_arg(method);
    Obj found = type_lookup(cls, intern(name->text));
    if (found.is_unset()) {
        auto descriptor = [cls](const char* key) {
            Obj v = type_lookup(cls, intern(key));
            return !v.is_unset() && !type_lookup(type_of(v), BELLA_NAME("__get__")).is_unset();
        };
        std::string message = "'" + fully_qualified_name(cls) + "' object does not support the asynchronous "
                              "context manager protocol (missed " + name->text + " method)";
        if (descriptor("__enter__") && descriptor("__exit__"))
            message += " but it supports the context manager protocol. Did you mean to use 'with'?";
        raise_new("TypeError", message);
    }
    if (is_kind(found, Kind::PyFunction) && !presents_as_builtin(found)) return own(new Method(found, obj));
    return descr_get(found, obj, Obj::of(cls));
}

// slot_am_generic. Only AttributeError from binding a descriptor counts
// as a missing method. An error from the call itself passes through.
Ref async_slot(Obj source, const Str* name) {
    // The final async_generator type always uses anext_slot. Keep its
    // first-iteration hook and call_builtin's memory error boundary.
    if (is_kind(source, Kind::AsyncGenerator) && name == BELLA_NAME("__anext__"))
        return no_memory_as_error([&] { return anext_slot(source, {}); });
    auto* cls = type_of(source);
    Obj f = type_lookup(cls, name);
    if (f.is_unset()) return Ref{};
    if ((is_kind(f, Kind::PyFunction) && !presents_as_builtin(f)) ||
        (is_kind(f, Kind::Builtin) && static_cast<Builtin*>(f.object())->self.is_unset() &&
         static_cast<Builtin*>(f.object())->binding == Binding::Method)) {
        Ref held = Ref::share(f);
        return invoke(f, {source});
    }
    Ref bound;
    try {
        bound = bind_found(f, source, Obj::of(cls));
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("AttributeError"))) rethrow(e);
    }
    if (bound.get().is_unset())
        raise_new("AttributeError", "object " + name_cut(type_of(source)->name, 50) + " does not have " + name->text + " method");
    return invoke(bound.get(), {});
}

// GET_AITER checks the slot without binding a descriptor or awaiting the result.
Ref async_iter(Ref source) {
    Ref it = async_slot(source.get(), BELLA_NAME("__aiter__"));
    if (it.get().is_unset())
        raise_new("TypeError", "'async for' requires an object with __aiter__ method, got " + name_cut(type_of(source.get())->name, 100));
    source = Ref{};   // its finaliser may install or remove __anext__
    if (type_lookup(type_of(it.get()), BELLA_NAME("__anext__")).is_unset())
        raise_new("TypeError", "'async for' received an object from __aiter__ that does not implement __anext__: " +
                               name_cut(type_of(it.get())->name, 100));
    return it;
}

namespace {
// _PyCoro_GetAwaitableIter. Only GET_AWAITABLE checks for a suspended child
// already in delegation. GET_ANEXT chains errors from this conversion alone.
bool is_coroutine_or_marked(Obj v) {
    return is_kind(v, Kind::Coroutine) || (is_kind(v, Kind::Generator) && (gen_self(v)->code->flags & 0x100));
}
}  // namespace
Ref await_iterator(Obj operand, const char* method) {
    if (is_coroutine_or_marked(operand)) return Ref::share(operand);
    // These final types have an identity __await__ and a fixed __next__.
    // A coroutine_wrapper is an iterator but has no __await__ of its own.
    if (is_kind(operand, Kind::AsyncNext) || is_kind(operand, Kind::AsyncThrow) || is_kind(operand, Kind::ANextAwaitable))
        return Ref::share(operand);
    Ref it = async_slot(operand, BELLA_NAME("__await__"));
    if (it.get().is_unset()) {
        if (method)
            raise_new("TypeError", std::string("'async with' received an object from ") + method +
                                   " that does not implement __await__: " + name_cut(type_of(operand)->name, 100));
        raise_new("TypeError", "'" + name_cut(type_of(operand)->name, 100) + "' object can't be awaited");
    }
    bool coro = is_coroutine_or_marked(it.get());
    if (coro || (!is_kind(it.get(), Kind::Iterator) && type_lookup(type_of(it.get()), BELLA_NAME("__next__")).is_unset()))
        raise_new("TypeError", fully_qualified_name(type_of(operand)) + ".__await__() must return an iterator, not " +
                               (coro ? "coroutine" : fully_qualified_name(type_of(it.get()))));
    return it;
}

void gen_await(Generator* g, Obj operand, const char* method) {
    Ref it = await_iterator(operand, method);
    if (is_kind(it.get(), Kind::Coroutine)) {
        Generator* child = gen_self(it.get());
        if (child->state == GenState::Suspended && !child->delegate.get().is_unset())
            raise_new("RuntimeError", "coroutine is being awaited already");
    }
    g->delegate = std::move(it);
    g->sent = none_ref();
}

void gen_anext(Generator* g, Obj iterator, int) {
    Ref next = async_slot(iterator, BELLA_NAME("__anext__"));
    if (next.get().is_unset())
        raise_new("TypeError", "'async for' requires an iterator with __anext__ method, got " + name_cut(type_of(iterator)->name, 100));
    try {
        g->delegate = await_iterator(next.get(), nullptr);
    } catch (const PyError& cause) {
        Ref text = str_new("'async for' received an invalid object from __anext__: " + name_cut(type_of(next.get())->name, 100));
        Ref exc = invoke(Obj::of(exception_class("TypeError")), {text.get()});
        set_exception_field(exc.get(), "__cause__", cause.exc.get());
        set_exception_field(exc.get(), "__suppress_context__", boolean(true));
        set_exception_field(exc.get(), "__context__", cause.exc.get());
        // _PyErr_FormatFromCause has chained it already. This is a new
        // exception at GET_ANEXT, so ordinary unwinding records this frame.
        throw PyError(std::move(exc));
    }
    g->sent = none_ref();
}
bool is_future_iter(Obj it);                     // asyncio.cpp
Ref future_iter_send(Obj it, bool& returned);
namespace {
bool is_driver(Obj it) {
    return is_kind(it, Kind::AsyncNext) || is_kind(it, Kind::AsyncThrow) ||
           is_kind(it, Kind::CoroutineWrapper) || is_kind(it, Kind::ANextAwaitable) ||
           (is_kind(it, Kind::Instance) && is_future_iter(it));
}

// SEND on the final driver types. Unset means __next__, distinct
// from send(None) when an anext proxy has unpacked a one-element tuple.
Ref driver_step(Obj it, Obj arg, bool& returned) {
    Obj sent = arg.is_unset() ? None() : arg;
    if (is_kind(it, Kind::AsyncNext)) return async_drive(it, sent, nullptr, &returned);
    if (is_kind(it, Kind::AsyncThrow)) return athrow_drive(it, sent, nullptr, &returned);
    if (is_kind(it, Kind::CoroutineWrapper)) return coro_send_ex(gen_self(wrapped(it)), sent, returned);

    if (is_kind(it, Kind::Instance)) return future_iter_send(it, returned);

    // anext.cpp's get_iterator and step: conversion happens afresh and
    // outside the catch. Only StopAsyncIteration from the step selects
    // the default. Drop a temporary before inspecting a Python exception.
    auto* proxy = static_cast<ANextAwaitable*>(it.object());
    Ref inner = await_iterator(proxy->wrapped.get(), nullptr);
    if (is_kind(inner.get(), Kind::Coroutine)) inner = await_slot(inner.get(), {});
    try {
        Args args{&arg, 1};
        if (is_kind(arg, Kind::Tuple)) {
            const auto& items = static_cast<Tuple*>(arg.object())->items;
            args = Args{items.data(), items.size()};
        }
        Obj target = inner.get();
        if (args.npos == 1) {
            if (is_driver(target)) return driver_step(target, args.pos(0), returned);
            if (is_kind(target, Kind::Generator))
                return send_ex(gen_self(target), arg.is_unset() ? None() : args.pos(0), returned);
        }
        if (arg.is_unset()) {
            Ref value = iternext(target);
            if (!is_end(value)) return value;
            returned = true;
            return none_ref();
        }
        Ref fn = getattr(target, BELLA_NAME("send"));
        if (!is_callable(fn.get()))
            raise_new("TypeError", "attribute of type '" + name_cut(type_of(fn.get())->name, 200) + "' is not callable");
        return invoke(fn.get(), args);
    } catch (const PyError& e) {
        inner = Ref{};
        if (!isinstance(e.exc.get(), exception_class("StopAsyncIteration"))) rethrow(e);
    }
    returned = true;
    return proxy->fallback;
}
}  // namespace

// SEND: one step of `yield from` or `await`. Unset back: the delegation ended, and g->sent is its value
Ref gen_delegate_step(Generator* g) {
    if (g->delegate_ended) {
        g->delegate_ended = false;
        return Ref{};
    }
    try {
        Ref sent = std::move(g->sent);
        Obj yf = g->delegate.get();              // the executing frame owns it until END_SEND or unwind
        if (is_kind(yf, Kind::Generator) || is_kind(yf, Kind::Coroutine)) {   // PyIter_Send: gen_am_send
            if (is_kind(yf, Kind::Coroutine) && gen_self(yf)->state == GenState::Finished) reuse_error();
            bool returned = false;
            Ref value = send_ex(gen_self(yf), sent.get(), returned);
            if (!returned) return value;
            g->sent = std::move(value);
        } else if (is_kind(yf, Kind::Iterator) && sent.get() == None()) {   // tp_iternext, which says no value
            Ref value = for_next(yf);
            if (!is_end(value)) return value;
            g->sent = none_ref();
        } else if (is_driver(yf)) {
            bool returned = false;
            Ref value = no_memory_as_error([&] {
                return driver_step(yf, sent.get() == None() ? Obj{} : sent.get(), returned);
            });
            if (!returned) return value;
            sent = Ref{};
            g->sent = std::move(value);
        } else {
            if (sent.get() == None() && !type_lookup(type_of(yf), BELLA_NAME("__next__")).is_unset())
                return call_special(yf, "__next__", {});
            Obj receiver = g->delegate_shown.get().is_unset() ? yf : g->delegate_shown.get();
            return invoke(getattr(receiver, BELLA_NAME("send")).get(), {sent.get()});
        }
    } catch (const PyError& e) {                  // _PyGen_FetchStopIterationValue
        // FutureIter.am_send signals completion only via returned. Even
        // StopIteration from this slot is PYGEN_ERROR (PyIter_Send).
        Obj yf = g->delegate.get();
        if (!isinstance(e.exc.get(), exception_class("StopIteration")) ||
            (is_kind(yf, Kind::Instance) && is_future_iter(yf))) {
            pop_delegate(g);
            rethrow(e);
        }
        g->sent = stop_iteration_value(e.exc.get());
    }
    pop_delegate(g);
    return Ref{};
}
[[noreturn]] void gen_uncaught(Generator* g, PyError& e) {   // INTRINSIC_STOPITERATION_ERROR: PEP 479
    if (g->thrown_unstarted) rethrow(e);
    const char* text;
    if (isinstance(e.exc.get(), exception_class("StopIteration"))) {
        text = g->kind == Kind::Coroutine ? "coroutine raised StopIteration" :
               g->kind == Kind::AsyncGenerator ? "async generator raised StopIteration" : "generator raised StopIteration";
    } else if (g->kind == Kind::AsyncGenerator && isinstance(e.exc.get(), exception_class("StopAsyncIteration"))) {
        text = "async generator raised StopAsyncIteration";
    } else {
        rethrow(e);
    }
    Ref message = str_new(text);
    Ref error = invoke(Obj::of(exception_class("RuntimeError")), {message.get()});
    setattr(error.get(), BELLA_NAME("__cause__"), e.exc.get());
    setattr(error.get(), BELLA_NAME("__context__"), e.exc.get());
    // RERAISE, which does not pass the `error:` label: the generator's frame adds no entry to the error made here, so its
    // traceback starts at the caller, and the StopIteration behind it has the generator's (RL-452). The frame recorded `e`
    // when it arrived, and the new error is marked as that frame's own
    throw PyError(std::move(error), e.recorded);
}
void gen_caught(Generator* g, int k, const PyError& e) { g->errors[static_cast<std::size_t>(k)] = std::make_unique<PyError>(e); }
void gen_handling_push(Generator* g, int k) {     // the except clause's PUSH_EXC_INFO
    Obj exc = g->errors[static_cast<std::size_t>(k)]->exc.get();
    handled_exceptions().push_back(exc);
    incref(exc);
    ++g->handling;
}
void gen_handling_pop(Generator* g, int k) {      // POP_EXCEPT
    // what the clause caught goes first, then the exception being handled: the same object but where try/except* has made
    // its last match the one handled, and there CPython's PREP_RERAISE_STAR has taken the original off the stack before
    // POP_EXCEPT gives the match back (RL-1222's residue, Question 92)
    g->errors[static_cast<std::size_t>(k)].reset();
    Obj exc = handled_exceptions().back();
    handled_exceptions().pop_back();
    --g->handling;
    decref(exc);
}
[[noreturn]] void gen_rethrow(Generator* g, int k) {
    std::unique_ptr<PyError> taken = std::move(g->errors[static_cast<std::size_t>(k)]);
    throw PyError(taken->exc, taken->recorded);
}
// _PyGen_Finalize. Both callers hold the generator across the warning or close.
[[gnu::always_inline]] static inline void finish_generator(Object* o) {
    auto* g = static_cast<Generator*>(o);
    if (g->state == GenState::Finished) return;
    Obj saved = detail::raising();
    const void* owner = detail::raising_owner();
    try {
        finalize_body(g);
    } catch (const NotImplemented& e) {
        stop_where_nothing_leaves(e);
    }
    detail::raising() = saved;
    detail::raising_owner() = owner;
}
void gen_finalize(Object* o) {
    o->flags |= FINALIZED;                       // finalize_garbage sets the flag before the call
    finish_generator(o);
}
const bool gen_finalizer_registered = (detail::finalizer(Kind::Coroutine) = detail::finalizer(Kind::AsyncGenerator) =
                                       detail::finalizer(Kind::Generator) = gen_finalize, true);
void gen_die(Object* o) {                         // gen_dealloc: finalised once; a close may resurrect it
    auto* g = static_cast<Generator*>(o);
    if (g->state != GenState::Finished && (o->flags & FINALIZED) == 0) {
        o->flags &= ~DEAD;
        o->refs = 1;
        finish_generator(o);                     // a recorded warning owns its source, still in Created
        o->flags |= FINALIZED;                   // PyObject_CallFinalizer sets the flag after the call
        if (--o->refs != 0) {                    // revived by its close: the release left it above nought (a candidate)
            detail::released_above_nought(o);
            return;
        }
        o->flags |= DEAD;
    }
    if (o->kind == Kind::AsyncGenerator) static_cast<AsyncGenerator*>(g)->finalizer = Ref{};
    if (g->state != GenState::Finished) clear_frame(g);
    g->name = Ref{};
    g->qualname = Ref{};
    if (g->has_origin) [[unlikely]] detail::free_object(static_cast<TrackedCoroutine*>(g));
    else if (o->kind == Kind::AsyncGenerator) detail::free_object(static_cast<AsyncGenerator*>(g));
    else detail::free_object(g);
}
template<class Driver>
static void driver_die(Object* o) {
    auto* driver = static_cast<Driver*>(o);
    if (driver->state == Driver::Init && !(o->flags & FINALIZED)) {
        o->flags &= ~DEAD;
        o->refs = 1;
        driver_finalize(o);
        if (--o->refs != 0) {
            detail::released_above_nought(o);
            return;
        }
        o->flags |= DEAD;
    }
    driver->owner = Ref{};                       // both drivers release their generator before the arguments
    detail::free_object(driver);
}
void asend_die(Object* o) { driver_die<AsyncSend>(o); }
void athrow_die(Object* o) { driver_die<AsyncThrow>(o); }
void init_generator() {
    detail::finalizer(Kind::AsyncNext) = detail::finalizer(Kind::AsyncThrow) = driver_finalize;
    ClassObject* c = types().generator;
    method(c, "__iter__", iter_slot);
    method(c, "__next__", next_slot);
    method(c, "send", send_m);
    method(c, "throw", throw_m);
    method(c, "close", close_m);
    method(c, "__del__", del_m);
    method(c, "__repr__", repr_slot);
    ClassObject* coro = types().coroutine;
    method(coro, "__await__", await_slot);
    method(coro, "send", coro_send_m);
    method(coro, "throw", throw_m);
    method(coro, "close", close_m);
    method(coro, "__del__", del_m);
    method(coro, "__repr__", repr_slot);
    ClassObject* w = types().coroutine_wrapper;
    method(w, "__iter__", iter_slot);
    method(w, "__next__", wrapper_next);
    method(w, "send", wrapper_send);
    method(w, "throw", wrapper_throw);
    method(w, "close", wrapper_close);
    ClassObject* ag = types().async_generator;
    method(ag, "__aiter__", aiter_slot);
    method(ag, "__anext__", anext_slot);
    method(ag, "asend", asend_m);
    method(ag, "athrow", ag_athrow);
    method(ag, "aclose", ag_aclose);
    method(ag, "__repr__", repr_slot);
    method(ag, "__del__", del_m);
    for (auto [name, get] : std::initializer_list<std::pair<const char*, Ref (*)(Obj)>>{
             {"ag_running", ag_running}, {"ag_suspended", get_suspended}, {"ag_await", get_yieldfrom},
             {"ag_state", ag_state}, {"ag_frame", ag_frame}})
        ag->attrs.set(N(name), Obj::of(new GetSet(name, ag, get, nullptr)));
    for (auto* driver : {types().async_next, types().async_throw}) {
        bool asend = driver == types().async_next;
        method(driver, "__iter__", iter_slot);
        method(driver, "__await__", async_await);
        method(driver, "__next__", asend ? async_next_next : athrow_next);
        method(driver, "send", asend ? async_next_send : athrow_send);
        method(driver, "throw", asend ? async_next_throw : athrow_throw);
        method(driver, "close", driver_close);
        method(driver, "__del__", driver_del);
    }
    for (auto* cls : {c, coro, types().async_generator}) {
      for (auto [name, get, set] : std::initializer_list<std::tuple<const char*, Ref (*)(Obj), void (*)(Obj, Obj)>>{
             {"__name__", get_name, set_name}, {"__qualname__", get_qualname, set_qualname}}) {
        auto* d = new GetSet(name, cls, get, set);
        d->deletable = true;
        cls->attrs.set(N(name), Obj::of(d));
      }
    }
    for (auto [name, get] : std::initializer_list<std::pair<const char*, Ref (*)(Obj)>>{
             {"cr_running", get_running}, {"cr_suspended", get_suspended}, {"cr_await", get_yieldfrom},
             {"cr_state", cr_state}, {"cr_origin", cr_origin}, {"cr_frame", cr_frame}})
        coro->attrs.set(N(name), Obj::of(new GetSet(name, coro, get, nullptr)));
    for (auto [name, get] : std::initializer_list<std::pair<const char*, Ref (*)(Obj)>>{
             {"gi_running", get_running}, {"gi_suspended", get_suspended}, {"gi_yieldfrom", get_yieldfrom}, {"gi_state", get_state}})
        c->attrs.set(N(name), Obj::of(new GetSet(name, c, get, nullptr)));
}
}  // namespace bella
