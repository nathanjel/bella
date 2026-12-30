// Modules/_asynciomodule.c. Publish the accelerator before importing the
// package that uses it.
#include "bella/runtime.hpp"
#include <list>
#include <unordered_map>

namespace bella {

bool interpreter_finalizing();
bool is_context(Obj value);                     // imports.cpp: the original _contextvars.Context
Ref task_send(Obj coro, bool& returned);         // generator.cpp: native PyIter_Send
Ref copy_current_context();                     // imports.cpp: the original _contextvars.copy_context
Ref future_throw_exception(Args a, Obj& future); // generator.cpp: normalize, detach and restore
[[noreturn]] void raise_exception_object(Obj cls, Obj value);  // generator.cpp: PyErr_SetObject
void note_deferred_export(const Module*, const char*);  // call.cpp
bool set_discard_key(SetObject* s, Obj key);     // set.cpp: PySet_Discard

namespace {

Ref generic_new(Obj self, Args a);
Ref future_init(Obj self, Args a);
Ref future(Obj type, Args a) {
    Ref obj = own(new_instance(static_cast<ClassObject*>(type.object())));
    future_init(obj.get(), a);
    return obj;
}

// PyType_FromMetaclass makes new types even on a retry after a failed
// module_init. The package can still hold the first ones.
ClassObject* spec(const char* name, ClassObject* base, NativeFn ctor = nullptr, std::vector<std::string> fields = {}) {
    auto* c = make_class({.name = std::string("_asyncio.") + name, .bases = {base},
                          .slots = fields, .hidden = fields, .static_type = true});
    c->name_prefix = std::string_view("_asyncio.").size();
    c->qualname = name;
    c->heap_type = true;
    c->final_type = cpython_has("final", c->name);
    c->has_weakref = cpython_has("weakref", c->name);
    c->has_dict = ctor != nullptr;
    c->release_managed_dict = c->has_dict;       // Future_spec and Task_spec: Py_TPFLAGS_MANAGED_DICT
    if (!fields.empty()) {
        auto release = c->hidden_fields;
        if (c->has_weakref) release.insert(release.begin(), BELLA_NAME("__weakref__"));
        if (c->has_dict) release.push_back(BELLA_NAME("__dict__"));
        set_release(c, std::move(release));
    }
    note_prelude_class(c);                       // a heap type with C slots and flags
    if (ctor) {
        register_constructor(c, ctor);
        auto* f = new Builtin("__new__", generic_new, Obj::of(c));
        f->owner = c;
        f->flags |= IMMORTAL;
        c->attrs.set(BELLA_NAME("__new__"), Obj::of(f));
    }
    return c;
}

void method(ClassObject* c, const char* name, NativeFn fn, Builtin::Bound bound = Builtin::Bound::Ordinary) {
    auto kind = cpython_attribute_kind(c, name);
    auto* f = new Builtin(name, fn, Obj{}, kind == "classmethod_descriptor" ? Binding::ClassMethod : Binding::Method);
    f->owner = c;
    f->bound = bound;
    if (kind == "wrapper_descriptor") f->cls = types().wrapper_descriptor;
    f->flags |= IMMORTAL;
    c->attrs.set(intern(name), Obj::of(f));
}

void finish(ClassObject* c) {
    c->attrs.set(BELLA_NAME("__doc__"), None());
    c->attrs.set(BELLA_NAME("__module__"), Obj::of(BELLA_NAME("_asyncio")));
    present_builtin_class(c);
    mark_cmethods(c);
}

struct State {
    ClassObject *step_wrapper = nullptr, *future_iter = nullptr, *future = nullptr, *task = nullptr;
    std::uint64_t task_counter = 0;
    Ref package, coroutine_types, context_kwname;
    Ref get_event_loop_policy, future_repr, invalid_state_error, cancelled_error;
    Ref task_repr, task_get_stack, task_print_stack, iscoroutine, extract_stack;
    Ref non_asyncio_tasks, non_asyncio_eager_tasks;
};

// Only interpreter shutdown may drop these references. In particular a
// finalizer can refill a slot that PyThreadState_Clear has already cleared.
template<class T> union ProcessState {
    T value;
    constexpr ProcessState() : value{} {}
    ~ProcessState() {}
};

// An importer can retain a failed module, including its partially filled
// cache, through a successful retry. Native modules live for the program.
auto& states() {
    static ProcessState<std::unordered_map<Module*, State>> modules;
    return modules.value;
}

State& state(Module* m) {
    auto& modules = states();
    auto it = modules.find(m);
    if (it == modules.end()) throw NotImplemented("_asyncio module state after module_clear");
    return it->second;
}

// Future and Task have PyType_GenericNew. An explicit call checks
// the subtype only. The type call also binds __init__'s arguments.
Ref generic_new(Obj self, Args a) {
    auto* c = static_cast<ClassObject*>(self.object());
    auto* cls = new_wrapper_class(a, c);
    return own(new_instance(cls));
}

// _PyThreadStateImpl, independent of the module (even on import retry).
// The threaded core can give each thread its own instance here. Unset is
// C NULL: _enter_task(loop, None) still enters a task.
struct Running {
    Ref loop, task;
};

Running& running() {
    static constinit ProcessState<Running> current;
    return current.value;
}

Ref or_none(const Ref& value) {
    return value.get().is_unset() ? none_ref() : value;
}

Ref get_running_loop() {
    if (running().loop.get().is_unset()) raise_new("RuntimeError", "no running event loop");
    return running().loop;
}

Ref get_event_loop(State& s) {
    if (!running().loop.get().is_unset()) return running().loop;
    Ref policy = invoke(s.get_event_loop_policy.get(), {});
    return invoke(getattr(policy.get(), BELLA_NAME("get_event_loop")).get(), {});
}

// FutureObj_HEAD. A hidden field has no Python descriptor. Its number stays
// fixed in derived classes, including Task. The reference fields are in
// FutureObj_clear order, between the weakrefs and the managed dict.
enum Field { Loop, Callback, Context, Callbacks, Result, Exception, ExceptionTb, SourceTb,
             Message, CancelledExc, AwaitedBy, Status, Log, Blocking, WaiterSet, IsTask };

void unregister_task(Object* obj);

struct Future {
    Obj self;
    explicit Future(Obj obj) : self(obj) {}
    Obj& operator[](Field i) const { return static_cast<Instance*>(self.object())->cell(i); }
    bool has(Field i) const { return !(*this)[i].is_unset(); }
    Ref read(Field i) const { return Ref::share(has(i) ? (*this)[i] : None()); }
    Ref take(Field i) const { return Ref::steal(std::exchange((*this)[i], Obj{})); }
    void put(Field i, Obj v = {}) const {
        incref(v);
        decref(std::exchange((*this)[i], v));
    }
    void flag(Field i, bool value) const { put(i, value ? boolean(true) : Obj{}); }
    bool cancelled() const { return (*this)[Status] == Obj::of(BELLA_NAME("CANCELLED")); }
    void ensure() const {
        if (!has(Loop)) raise_new("RuntimeError", "Future object is not initialized.");
    }
    State& module() const {
        for (auto& [m, s] : states())
            if (s.future && is_subclass(type_of(self), s.future)) return s;
        throw ModelError("Future without _asyncio state");
    }
    [[noreturn]] void invalid(const char* msg = "invalid state") const {
        raise_exception_object(module().invalid_state_error.get(), str_new(msg).get());
    }
    void pending() const {
        ensure();
        if (has(Status)) invalid();
    }
    Ref cancelled_error(Obj cls = {}) const {
        if (has(CancelledExc)) return take(CancelledExc);
        if (cls.is_unset()) cls = module().cancelled_error.get();
        return !has(Message) || (*this)[Message] == None() ? invoke(cls, {}) : invoke(cls, {(*this)[Message]});
    }
    Ref result(bool exception = false) const {
        if (!has(Loop)) invalid("Future object is not initialized.");
        if (cancelled()) {
            Obj cls = module().cancelled_error.get();
            raise_exception_object(cls, cancelled_error(cls).get());
        }
        if (!has(Status)) invalid(exception ? "Exception is not set." : "Result is not set.");
        put(Log);
        if (exception) return read(Exception);
        if (has(Exception)) {
            set_exception_field((*this)[Exception], "__traceback__", (*this)[ExceptionTb]);
            put(ExceptionTb);
            raise_exception_object({}, (*this)[Exception]);
        }
        return read(Result);
    }
    void soon(Obj fn, Obj ctx) const {
        // PyObject_VectorcallMethod releases the method before the handle.
        Ref handle = invoke_kw(getattr((*this)[Loop], BELLA_NAME("call_soon")).get(),
                               {fn, self, ctx}, {BELLA_NAME("context")});
    }
    void schedule() const {
        // All successful completions, including explicit Future methods on
        // a Task, arrive here after replacing any cancellation message.
        unregister_task(self.object());
        // Transfer each batch before calling into Python. While callback0
        // is scheduled the rest are still visible, even removable.
        if (has(Callback)) {
            Ref fn = take(Callback), ctx = take(Context);
            try {
                soon(fn.get(), ctx.get());
            } catch (const PyError& e) {
                fn = Ref{};
                ctx = Ref{};
                put(Callbacks);
                rethrow(e);
            }
            fn = Ref{};
        }
        if (has(Callbacks)) {
            Ref rest = take(Callbacks);
            for (Obj pair : static_cast<List*>(rest.get().object())->items) {
                auto& items = static_cast<Tuple*>(pair.object())->items;
                soon(items[0], items[1]);
            }
        }
    }
};

Ref future_init(Obj self, Args a) {
    Obj loop = None();
    if (!a.npos && a.nkw == 1 && a.kwnames[0] == BELLA_NAME("loop")) loop = a.kw(0);
    else if (a.npos || a.nkw) {
        Ref args = clinic_unpack("Future", {"loop"}, 0, 0, 0, a);
        loop = static_cast<List*>(args.get().object())->items[0];
    }
    Future f(self);
    if (f.has(Loop)) raise_new("RuntimeError", type_of(self)->name + " object is already initialized");
    f.put(Status);
    f.put(Log);
    f.put(Blocking);
    f.put(WaiterSet);
    f.put(IsTask);
    if (loop == None()) f[Loop] = get_event_loop(f.module()).release();
    else f.put(Loop, loop);
    bool debug;
    {
        Ref answer = invoke(getattr(f[Loop], BELLA_NAME("get_debug")).get(), {});
        debug = truth(answer.get());
    }
    if (debug && !interpreter_finalizing()) f[SourceTb] = invoke(f.module().extract_stack.get(), {}).release();
    return none_ref();
}

void wrapper_args(const char* name, Args a) {
    if (a.nkw) raise_new("TypeError", std::string("wrapper ") + name + "() takes no keyword arguments");
    if (a.npos) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
}

Ref future_finalize(Obj self, Args a) {
    wrapper_args("__del__", a);
    Future f(self);
    if (!f.has(Log)) return none_ref();
    f.put(Log);
    // PyError owns the raised exception during unwinding. The handled
    // exception (sys.exception()) stays visible to the handler.
    Ref context = dict_new();
    auto* d = static_cast<Dict*>(context.get().object());
    auto* cls = type_of(self);
    Ref msg = str_new(cls->name.substr(cls->name_prefix) + " exception was never retrieved");
    dict_set(d, Obj::of(BELLA_NAME("message")), msg.get());
    dict_set(d, Obj::of(BELLA_NAME("exception")), f[Exception]);
    dict_set(d, Obj::of(BELLA_NAME("future")), self);
    if (f.has(SourceTb)) dict_set(d, Obj::of(BELLA_NAME("source_traceback")), f[SourceTb]);
    Ref handler;
    try {
        handler = getattr(f[Loop], BELLA_NAME("call_exception_handler"));
        invoke(handler.get(), {context.get()});
    } catch (PyError& e) {
        if (!handler.get().is_unset())
            report_unraisable("Exception ignored while calling asyncio function ", handler.get(), take_raised(e));
    }
    return none_ref();
}

Ref complete(Obj self, Args a, bool error) {
    if (a.npos != 1 || a.nkw)
        clinic_unpack(error ? "set_exception" : "set_result", {""}, 1, 1, 1, a);
    Future f(self);
    f.pending();
    Obj v = a.pos(0);
    if (error) {
        Ref exc;
        if (is_kind(v, Kind::Class) && is_subclass(static_cast<ClassObject*>(v.object()), exception_class("BaseException"))) {
            exc = invoke(v, {});
            if (f.has(Status)) {
                exc = Ref{};
                f.invalid();
            }
        } else exc = Ref::share(v);
        if (!is_exception_instance(exc.get())) {
            exc = Ref{};
            raise_new("TypeError", "invalid exception object");
        }
        if (isinstance(exc.get(), exception_class("StopIteration"))) {
            Ref msg = str_new("StopIteration interacts badly with generators and cannot be raised into a Future");
            Ref wrapped = invoke(Obj::of(exception_class("RuntimeError")), {msg.get()});
            set_exception_field(wrapped.get(), "__cause__", exc.get());
            set_exception_field(wrapped.get(), "__context__", exc.get());
            set_exception_field(wrapped.get(), "__suppress_context__", boolean(true));
            exc = std::move(wrapped);
        }
        f[Exception] = exc.release();
        f.put(ExceptionTb, traceback_of(f[Exception]));
    } else f.put(Result, v);
    f.put(Status, Obj::of(BELLA_NAME("FINISHED")));
    f.schedule();
    if (error) f.flag(Log, true);
    return none_ref();
}

Ref future_cancel(Obj self, Args a) {
    Ref args = clinic_unpack("cancel", {"msg"}, 0, 0, 1, a);
    Obj msg = static_cast<List*>(args.get().object())->items[0];
    Future f(self);
    f.ensure();
    f.put(Log);
    if (f.has(Status)) return Ref::steal(boolean(false));
    f.put(Status, Obj::of(BELLA_NAME("CANCELLED")));
    f.put(Message, msg == absent() ? None() : msg);
    f.schedule();
    return Ref::steal(boolean(true));
}

Ref add_callback(Obj self, Args a) {
    Obj ctx = absent();
    if (a.npos != 1 || a.nkw) {
        Ref args = clinic_unpack("add_done_callback", {"", "context"}, 1, 1, 1, a);
        ctx = static_cast<List*>(args.get().object())->items[1];
    }
    Ref copy;
    if (ctx == absent()) {
        copy = copy_current_context();
        ctx = copy.get();
    }
    Future f(self);
    Obj fn = a.pos(0);
    if (!f.has(Loop)) raise_new("RuntimeError", "uninitialized Future object");
    if (f.has(Status)) f.soon(fn, ctx);
    else if (!f.has(Callback) && !f.has(Callbacks)) {
        f.put(Callback, fn);
        f.put(Context, ctx);
    } else {
        Ref pair = tuple_new({fn, ctx});
        if (!f.has(Callbacks)) f[Callbacks] = list_new({pair.get()}).release();
        else list_append(f[Callbacks], pair.get());
    }
    return none_ref();
}

Ref callbacks(Obj self) {
    Future f(self);
    f.ensure();
    if (!f.has(Callback) && !f.has(Callbacks)) return none_ref();
    Ref result = list_new({});
    if (f.has(Callback)) list_append(result.get(), tuple_new({f[Callback], f[Context]}).get());
    if (f.has(Callbacks)) list_extend(result.get(), f[Callbacks]);
    return result;
}

Ref remove_callback(Obj self, Args a) {
    if (a.npos != 1 || a.nkw) clinic_unpack("remove_done_callback", {""}, 1, 1, 1, a);
    Future f(self);
    f.ensure();
    auto matches = [&](Obj cb) { return cb == a.pos(0) || truth(compare(CmpOp::Eq, cb, a.pos(0)).get()); };
    int first = 0;
    if (f.has(Callback) && matches(f.read(Callback).get())) {
        f.put(Callback);
        f.put(Context);
        first = 1;
    }
    if (!f.has(Callbacks)) return int_from_i64(first);
    // Equality can recursively add, remove or schedule. Hold the pair,
    // re-read the list and its length after every comparison.
    auto items = [&]() -> auto& { return static_cast<List*>(f[Callbacks].object())->items; };
    auto match_pair = [&](const Ref& pair) { return matches(static_cast<Tuple*>(pair.get().object())->items[0]); };
    auto n = items().size();
    if (n == 1) {
        if (match_pair(Ref::share(items()[0]))) {
            f.put(Callbacks);
            ++first;
        }
        return int_from_i64(first);
    }
    Ref kept = list_new({});
    for (std::size_t i = 0; f.has(Callbacks) && i < items().size(); ++i) {
        Ref pair = Ref::share(items()[i]);
        if (!match_pair(pair)) list_append(kept.get(), pair.get());
    }
    auto size = static_cast<List*>(kept.get().object())->items.size();
    if (!size || !f.has(Callbacks)) {
        f.put(Callbacks);
        return int_from_i64(n + first);
    }
    auto count = static_cast<std::int64_t>(items().size()) - static_cast<std::int64_t>(size);
    if (count) f.put(Callbacks, kept.get());
    return int_from_i64(count + first);
}

void change_waiter(Future f, Obj waiter, bool add) {
    if (!f.has(AwaitedBy)) {
        if (add) f.put(AwaitedBy, waiter);
    } else if (f.has(WaiterSet)) {
        if (add) set_add(f[AwaitedBy], waiter);
        else set_discard_key(static_cast<SetObject*>(f[AwaitedBy].object()), waiter);
    } else if (add) {
        Ref group = build_set({});
        set_add(group.get(), waiter);
        set_add(group.get(), f[AwaitedBy]);
        f.put(AwaitedBy, group.get());
        f.flag(WaiterSet, true);
    } else if (f[AwaitedBy] == waiter) f.put(AwaitedBy);
}

Ref waiters(Obj self) {
    Future f(self);
    if (!f.has(AwaitedBy)) return none_ref();
    if (f.has(WaiterSet)) return invoke(Obj::of(types().frozenset), {f[AwaitedBy]});
    Ref one = tuple_new({f[AwaitedBy]});
    return invoke(Obj::of(types().frozenset), {one.get()});
}

Ref new_iterator(Obj self) {
    Future f(self);
    f.ensure();
    Ref it = own(new_instance(f.module().future_iter));
    static_cast<Instance*>(it.get().object())->cell(0) = Ref::share(self).release();
    return it;
}

Obj& iter_future(Obj it) { return static_cast<Instance*>(it.object())->cell(0); }
void release_future(Obj it) { decref(std::exchange(iter_future(it), Obj{})); }

Ref iter_send(Obj it, bool& returned) {
    Ref held = Ref::share(iter_future(it));
    if (held.get().is_unset()) raise(invoke(Obj::of(exception_class("StopIteration")), {}).get());
    Future f(held.get());
    if (!f.has(Status)) {
        if (f.has(Blocking)) raise_new("RuntimeError", "await wasn't used with future");
        f.flag(Blocking, true);
        return held;
    }
    returned = true;
    return f.result();
}

Ref iter_next(Obj self) {
    bool returned = false;
    Ref value = iter_send(self, returned);
    if (!returned) return value;
    throw PyError(invoke(Obj::of(exception_class("StopIteration")), {value.get()}));
}

ClassObject* future_iter_type() {
    auto* c = spec("FutureIter", types().object, nullptr, {"future"});
    method(c, "__getattribute__", object_getattribute);
    method(c, "__iter__", [](Obj self, Args a) {
        wrapper_args("__iter__", a);
        return Ref::share(self);
    });
    method(c, "__next__", [](Obj self, Args a) {
        wrapper_args("__next__", a);
        return iter_next(self);
    });
    method(c, "send", [](Obj self, Args a) {
        onearg(a, "FutureIter.send");
        return iter_next(self);
    });
    method(c, "throw", [](Obj self, Args a) -> Ref {
        Ref exc = future_throw_exception(a, iter_future(self));
        throw PyError(std::move(exc));
    });
    method(c, "close", [](Obj self, Args a) {
        noargs(a, "FutureIter.close");
        release_future(self);
        return none_ref();
    });
    finish(c);
    return c;
}

void check_store(Obj self, const char* name, Obj v) {
    if (v.is_unset()) raise_new("AttributeError", std::string("attribute '") + name + "' of '" +
                                type_of(self)->name + "' objects cannot be deleted");
}

// METH_NOARGS diagnostics use the descriptor's owner on a direct
// method call and the actual receiver's qualname on a bound function.
enum class Query { Result, Cancelled, Done, CancelError };

template<Query query, bool bound = false>
Ref query_future(Obj self, Args a) {
    if (a.npos || a.nkw) {
        const char* method = query == Query::Result ? ".result" : query == Query::Done ? ".done" :
                             query == Query::Cancelled ? ".cancelled" : "._make_cancelled_error";
        noargs(a, (bound ? type_of(self)->qualname : std::string("Future")) + method);
    }
    Future f(self);
    if constexpr (query == Query::Result) return f.result();
    if constexpr (query == Query::Done) return Ref::steal(boolean(f.has(Status)));
    if constexpr (query == Query::Cancelled) return Ref::steal(boolean(f.cancelled()));
    return f.cancelled_error();
}

ClassObject* future_type() {
    auto* c = spec("Future", types().object, future,
                   {"fut_loop", "fut_callback0", "fut_context0", "fut_callbacks", "fut_result", "fut_exception",
                    "fut_exception_tb", "fut_source_tb", "fut_cancel_msg", "fut_cancelled_exc", "fut_awaited_by",
                    "fut_state", "fut_log_tb", "fut_blocking", "fut_awaited_by_is_set", "fut_is_task"});
    method(c, "__repr__", [](Obj self, Args a) {
        wrapper_args("__repr__", a);
        Future f(self);
        f.ensure();
        return invoke(f.module().future_repr.get(), {self});
    });
    method(c, "__iter__", [](Obj self, Args a) {
        wrapper_args("__iter__", a);
        return new_iterator(self);
    });
    method(c, "__init__", future_init);
    method(c, "__del__", future_finalize);
    method(c, "__await__", [](Obj self, Args a) {
        wrapper_args("__await__", a);
        return new_iterator(self);
    });
    method(c, "result", query_future<Query::Result>, Builtin::Bound::FutureQuery);
    method(c, "exception", [](Obj self, Args a) {
        if (a.npos || a.nkw) raise_new("TypeError", "exception() takes no arguments");
        return Future(self).result(true);
    });
    method(c, "set_result", [](Obj self, Args a) { return complete(self, a, false); });
    method(c, "set_exception", [](Obj self, Args a) { return complete(self, a, true); });
    method(c, "add_done_callback", add_callback);
    method(c, "remove_done_callback", remove_callback);
    method(c, "cancel", future_cancel);
    method(c, "cancelled", query_future<Query::Cancelled>, Builtin::Bound::FutureQuery);
    method(c, "done", query_future<Query::Done>, Builtin::Bound::FutureQuery);
    method(c, "get_loop", [](Obj self, Args a) {
        if (a.npos || a.nkw) raise_new("TypeError", "get_loop() takes no arguments");
        Future f(self);
        f.ensure();
        return f.read(Loop);
    });
    method(c, "_make_cancelled_error", query_future<Query::CancelError>, Builtin::Bound::FutureQuery);
    method(c, "__class_getitem__", [](Obj self, Args a) {
        onearg(a, static_cast<ClassObject*>(self.object())->qualname + ".__class_getitem__");
        return generic_alias(self, a.pos(0));
    });

    auto field = [c](const char* name, Ref (*get)(Obj), void (*set)(Obj, Obj) = nullptr) {
        auto* d = new GetSet(name, c, get, set);
        d->deletable = set != nullptr;
        d->flags |= IMMORTAL;
        c->attrs.set(intern(name), Obj::of(d));
    };
    field("_state", [](Obj self) {
        Future f(self);
        f.ensure();
        return f.has(Status) ? f.read(Status) : Ref::share(Obj::of(BELLA_NAME("PENDING")));
    });
    field("_asyncio_future_blocking", [](Obj self) { return Ref::steal(boolean(Future(self).has(Blocking))); },
          [](Obj self, Obj v) {
              check_store(self, "_asyncio_future_blocking", v);
              Future f(self);
              f.ensure();
              f.flag(Blocking, truth(v));
          });
    field("_loop", [](Obj self) { return Future(self).read(Loop); });
    field("_callbacks", callbacks);
    field("_result", [](Obj self) { Future f(self); f.ensure(); return f.read(Result); });
    field("_exception", [](Obj self) { Future f(self); f.ensure(); return f.read(Exception); });
    field("_log_traceback", [](Obj self) {
        Future f(self);
        f.ensure();
        return Ref::steal(boolean(f.has(Log)));
    }, [](Obj self, Obj v) {
        check_store(self, "_log_traceback", v);
        if (truth(v)) raise_new("ValueError", "_log_traceback can only be set to False");
        Future(self).put(Log);
    });
    field("_source_traceback", [](Obj self) { return Future(self).read(SourceTb); });
    field("_cancel_message", [](Obj self) { return Future(self).read(Message); }, [](Obj self, Obj v) {
        check_store(self, "_cancel_message", v);
        Future(self).put(Message, v);
    });
    field("_asyncio_awaited_by", waiters);
    finish(c);
    return c;
}

// TaskObj. The first sixteen cells belong to Future. TaskObj_clear
// releases those, including the managed dict, before the task's fields.
struct Task : Future {
    using Future::Future;
    Obj& context() const { return cell(0); }
    Obj& coro() const { return cell(1); }
    Obj& name() const { return cell(2); }
    Obj& waiter() const { return cell(3); }
    Obj& must_cancel() const { return cell(4); }
    Obj& log_pending() const { return cell(5); }
    Obj& requests() const { return cell(6); }
    int count() const { return requests().is_unset() ? 0 : static_cast<int>(requests().small_value()); }
    Obj& cell(int i) const { return static_cast<Instance*>(self.object())->cell(IsTask + 1 + i); }
};

Ref nullable(Obj v) { return Ref::share(v.is_unset() ? None() : v); }
Obj default_none(Obj v) { return v == absent() ? None() : v; }
std::string task_repr_text(Obj v) { return name_arg(repr_of(v).get())->text; }

// A thread's pending list owns no references, Python weakrefs included.
// Use the heap's death notification after the last chance of resurrection,
// before weak callbacks. A Python subtype can replace __del__ altogether.
struct TaskList {
    std::list<Object*> order;
    std::unordered_map<Object*, std::list<Object*>::iterator> index;

    void remove(Object* task) {
        auto it = index.find(task);
        if (it == index.end()) return;
        order.erase(it->second);
        index.erase(it);
    }
    void add(Object* task) {
        auto [it, added] = index.try_emplace(task);
        if (!added) return;
        try {
            it->second = order.insert(order.end(), task);
        } catch (...) {
            index.erase(it);
            throw;
        }
    }
    void append_to(Obj tasks) {
        // Snapshot first. Only all_tasks can filter, since even a finished
        // task can be registered again and a subtype can override done.
        for (Object* task : order)
            if (!(task->flags & PUT_OFF)) list_append(tasks, Obj::of(task));
    }
};

TaskList& native_tasks() {
    static ProcessState<TaskList> tasks;
    return tasks.value;
}

void unregister_task(Object* obj) {
    // Skip the registry lookup for objects without room for Task's fields,
    // including plain Futures. IsTask itself can be clear on a registered
    // Task initialized through Future.__init__.
    if (obj->kind == Kind::Instance && static_cast<Instance*>(obj)->cells > IsTask + 1)
        native_tasks().remove(obj);
}

void register_native(Task t) {
    if (!heap().on_death) heap().on_death = unregister_task;
    native_tasks().add(t.self.object());
}

Ref task_step(Task t, Obj exc);
Ref task_wakeup(Obj self, Args a);

Ref step_self(Obj self) {
    return nullable(static_cast<Instance*>(self.object())->cell(0));
}

ClassObject* step_wrapper_type() {
    auto* c = spec("TaskStepMethWrapper", types().object, nullptr, {"sw_task", "sw_arg"});
    method(c, "__call__", [](Obj self, Args a) {
        if (a.nkw) raise_new("TypeError", "function takes no keyword arguments");
        if (a.npos) raise_new("TypeError", "function takes no positional arguments");
        auto* wrapper = static_cast<Instance*>(self.object());
        if (wrapper->cell(0).is_unset()) throw NotImplemented("uninitialized _asyncio.TaskStepMethWrapper.__call__");
        return task_step(Task(wrapper->cell(0)), wrapper->cell(1));
    });
    method(c, "__getattribute__", object_getattribute);
    auto* d = new GetSet("__self__", c, step_self, nullptr);
    d->flags |= IMMORTAL;
    c->attrs.set(BELLA_NAME("__self__"), Obj::of(d));
    finish(c);
    return c;
}

void task_call_step_soon(Task t, Obj exc = {}) {
    Ref cb = own(new_instance(t.module().step_wrapper));
    auto* wrapper = static_cast<Instance*>(cb.get().object());
    wrapper->cell(0) = Ref::share(t.self).release();
    wrapper->cell(1) = Ref::share(exc).release();
    Ref handle = invoke_kw(getattr(t[Loop], BELLA_NAME("call_soon")).get(),
                           {cb.get(), t.context()}, {BELLA_NAME("context")});
}

void task_set_error_soon(Task t, const std::string& msg) {
    Ref error = invoke(Obj::of(exception_class("RuntimeError")), {str_new(msg).get()});
    task_call_step_soon(t, error.get());
}

bool is_coroutine(State& s, Obj value) {
    if (is_kind(value, Kind::Coroutine)) return true;
    if (s.coroutine_types.get().is_unset() || s.iscoroutine.get().is_unset())
        throw NotImplemented("_asyncio.Task coroutine check during module initialization");
    auto* cache = static_cast<SetObject*>(s.coroutine_types.get().object());
    if (set_contains(cache, Obj::of(type_of(value)))) return true;
    if (!truth(invoke(s.iscoroutine.get(), {value}).get())) return false;
    if (cache->used < 100) set_add(s.coroutine_types.get(), Obj::of(type_of(value)));
    return true;
}

void task_name(Task t, Obj name) {
    Ref text = is_exact_str(name) ? Ref::share(name) : str_of(name);
    decref(std::exchange(t.name(), text.release()));
}

Ref task_init(Obj self, Args a) {
    Ref args = clinic_unpack("Task", {"coro", "loop", "name", "context", "eager_start"}, 0, 1, 1, a);
    auto& items = static_cast<List*>(args.get().object())->items;
    Obj coro = items[0], loop = default_none(items[1]), name = default_none(items[2]), context = default_none(items[3]);
    if (items[4] != absent() && truth(items[4])) throw NotImplemented("_asyncio.Task eager_start=True");
    const Str* keyword = BELLA_NAME("loop");
    future_init(self, Args{&loop, 0, &keyword, 1});
    Task t(self);
    t.flag(IsTask, true);
    auto& s = t.module();
    if (!is_coroutine(s, coro)) {
        t.log_pending() = Obj{};
        raise_new("TypeError", "a coroutine was expected, got " + task_repr_text(coro));
    }
    if (context == None()) t.context() = copy_current_context().release();
    else if (!is_context(context)) {
        t.log_pending() = Obj{};
        Ref type = i_type_fullname({}, Args{&context, 1});
        raise_new("TypeError", "a contextvars.Context was expected, got " + name_arg(type.get())->text);
    } else t.context() = Ref::share(context).release();
    t.must_cancel() = Obj{};
    t.log_pending() = boolean(true);
    t.requests() = Obj::small(0);
    t.coro() = Ref::share(coro).release();
    if (name == None()) {
        decref(std::exchange(t.name(), int_from_words(false, {++s.task_counter}).release()));
    } else {
        try {
            task_name(t, name);
        } catch (const PyError& e) {
            // __init__ stores even a failed PyObject_Str (NULL). In
            // contrast, set_name leaves the previous name alone.
            decref(std::exchange(t.name(), Obj{}));
            rethrow(e);
        }
    }
    task_call_step_soon(t);
    register_native(t);
    return none_ref();
}

Ref task(Obj type, Args a) {
    Ref obj = own(new_instance(static_cast<ClassObject*>(type.object())));
    task_init(obj.get(), a);
    return obj;
}

Ref task_finalize(Obj self, Args a) {
    wrapper_args("__del__", a);
    Task t(self);
    if (!t.has(Status) && !t.log_pending().is_unset() && t.has(Loop)) {
        Ref msg = str_new("Task was destroyed but it is pending!");
        Ref context = dict_new();
        auto* d = static_cast<Dict*>(context.get().object());
        dict_set(d, Obj::of(BELLA_NAME("message")), msg.get());
        dict_set(d, Obj::of(BELLA_NAME("task")), self);
        if (t.has(SourceTb)) dict_set(d, Obj::of(BELLA_NAME("source_traceback")), t[SourceTb]);
        // TaskObj_finalize uses GetAttr / CallOneArg, keeping the handler
        // through result disposal and through unraisable reporting.
        Ref handler;
        try {
            handler = getattr(t[Loop], BELLA_NAME("call_exception_handler"));
            invoke(handler.get(), {context.get()});
        } catch (PyError& e) {
            if (!handler.get().is_unset())
                report_unraisable("Exception ignored while calling asyncio function ", handler.get(), take_raised(e));
        }
    }
    return future_finalize(self, {});
}

Ref task_cancel(Obj self, Args a) {
    Ref args = clinic_unpack("cancel", {"msg"}, 0, 0, 1, a);
    Obj msg = default_none(static_cast<List*>(args.get().object())->items[0]);
    Task t(self);
    t.put(Log);
    if (t.has(Status)) return Ref::steal(boolean(false));
    t.requests() = Obj::small(static_cast<int>(static_cast<unsigned>(t.count()) + 1));
    if (!t.waiter().is_unset()) {
        Ref answer = invoke(getattr(t.waiter(), BELLA_NAME("cancel")).get(), {msg});
        if (truth(answer.get())) return Ref::steal(boolean(true));
    }
    t.must_cancel() = boolean(true);
    t.put(Message, msg);
    return Ref::steal(boolean(true));
}

// Both METH_NOARGS and METH_O report the defining class on a direct
// call, but the receiver's qualname when a subclass binds the descriptor.
enum class TaskOp { Result, Cancelled, Done, SetResult, SetException, Cancelling, Uncancel,
                    CancelError, GetName, SetName, GetCoro, GetContext };

template<TaskOp op, bool bound = false>
Ref task_method(Obj self, Args a) {
    constexpr bool one = op == TaskOp::SetResult || op == TaskOp::SetException || op == TaskOp::SetName;
    if (a.nkw || a.npos != one) {
        static constexpr const char* names[] = {".result", ".cancelled", ".done", ".set_result", ".set_exception",
            ".cancelling", ".uncancel", "._make_cancelled_error", ".get_name", ".set_name", ".get_coro", ".get_context"};
        auto name = (bound ? type_of(self)->qualname : std::string("Task")) + names[static_cast<int>(op)];
        if (one) onearg(a, name);
        else noargs(a, name);
    }
    Task t(self);
    if constexpr (op == TaskOp::Result) return t.result();
    if constexpr (op == TaskOp::Cancelled) return Ref::steal(boolean(t.cancelled()));
    if constexpr (op == TaskOp::Done) return Ref::steal(boolean(t.has(Status)));
    if constexpr (op == TaskOp::SetResult) raise_new("RuntimeError", "Task does not support set_result operation");
    if constexpr (op == TaskOp::SetException) raise_new("RuntimeError", "Task does not support set_exception operation");
    if constexpr (op == TaskOp::Uncancel) {
        if (t.count() > 0) {
            t.requests() = Obj::small(t.count() - 1);
            if (!t.count()) t.must_cancel() = Obj{};
        }
    }
    if constexpr (op == TaskOp::Cancelling || op == TaskOp::Uncancel) return int_from_i64(t.count());
    if constexpr (op == TaskOp::CancelError) return t.cancelled_error();
    if constexpr (op == TaskOp::GetName) {
        if (!t.name().is_unset() && type_of(t.name()) == types().int_) {
            Ref name = str_of(t.name());
            decref(std::exchange(t.name(), str_new("Task-" + name_arg(name.get())->text).release()));
        }
        return nullable(t.name());
    }
    if constexpr (op == TaskOp::SetName) {
        task_name(t, a.pos(0));
        return none_ref();
    }
    if constexpr (op == TaskOp::GetCoro) return nullable(t.coro());
    if constexpr (op == TaskOp::GetContext) return nullable(t.context());
}

ClassObject* task_type(ClassObject* base) {
    // TaskObj_traverse visits the context before the coroutine. TaskObj_clear
    // does the reverse, after FutureObj_clear.
    auto* c = spec("Task", base, task, {"task_context", "task_coro", "task_name", "task_fut_waiter",
                                      "task_must_cancel", "task_log_destroy_pending", "task_num_cancels_requested"});
    auto order = *base->release;
    auto first = order.size();
    order.insert(order.end(), c->hidden_fields.begin() + base->hidden_fields.size(), c->hidden_fields.end());
    std::swap(order[first], order[first + 1]);
    set_release(c, std::move(order));
    method(c, "__repr__", [](Obj self, Args a) {
        wrapper_args("__repr__", a);
        return invoke(Task(self).module().task_repr.get(), {self});
    });
    method(c, "__iter__", [](Obj self, Args a) {
        wrapper_args("__iter__", a);
        return new_iterator(self);
    });
    method(c, "__init__", task_init);
    method(c, "__del__", task_finalize);
    method(c, "__await__", [](Obj self, Args a) {
        wrapper_args("__await__", a);
        return new_iterator(self);
    });
    method(c, "result", task_method<TaskOp::Result>, Builtin::Bound::FutureQuery);
    method(c, "exception", [](Obj self, Args a) {
        if (a.npos || a.nkw) raise_new("TypeError", "exception() takes no arguments");
        return Task(self).result(true);
    });
    method(c, "add_done_callback", add_callback);
    method(c, "remove_done_callback", remove_callback);
    method(c, "cancelled", task_method<TaskOp::Cancelled>, Builtin::Bound::FutureQuery);
    method(c, "done", task_method<TaskOp::Done>, Builtin::Bound::FutureQuery);
    method(c, "set_result", task_method<TaskOp::SetResult>, Builtin::Bound::FutureQuery);
    method(c, "set_exception", task_method<TaskOp::SetException>, Builtin::Bound::FutureQuery);
    method(c, "cancel", task_cancel);
    method(c, "cancelling", task_method<TaskOp::Cancelling>, Builtin::Bound::FutureQuery);
    method(c, "uncancel", task_method<TaskOp::Uncancel>, Builtin::Bound::FutureQuery);
    method(c, "get_stack", [](Obj self, Args a) {
        Ref args = clinic_unpack("get_stack", {"limit"}, 0, 0, 0, a);
        Obj limit = default_none(static_cast<List*>(args.get().object())->items[0]);
        return invoke(Task(self).module().task_get_stack.get(), {self, limit});
    });
    method(c, "print_stack", [](Obj self, Args a) {
        Ref args = clinic_unpack("print_stack", {"limit", "file"}, 0, 0, 0, a);
        auto& items = static_cast<List*>(args.get().object())->items;
        return invoke(Task(self).module().task_print_stack.get(), {self, default_none(items[0]), default_none(items[1])});
    });
    method(c, "_make_cancelled_error", task_method<TaskOp::CancelError>, Builtin::Bound::FutureQuery);
    method(c, "get_name", task_method<TaskOp::GetName>, Builtin::Bound::FutureQuery);
    method(c, "set_name", task_method<TaskOp::SetName>, Builtin::Bound::FutureQuery);
    method(c, "get_coro", task_method<TaskOp::GetCoro>, Builtin::Bound::FutureQuery);
    method(c, "get_context", task_method<TaskOp::GetContext>, Builtin::Bound::FutureQuery);
    method(c, "__class_getitem__", [](Obj self, Args a) {
        onearg(a, static_cast<ClassObject*>(self.object())->qualname + ".__class_getitem__");
        return generic_alias(self, a.pos(0));
    });
    auto field = [c](const char* name, Ref (*get)(Obj), void (*set)(Obj, Obj) = nullptr) {
        auto* d = new GetSet(name, c, get, set);
        d->deletable = set != nullptr;
        d->flags |= IMMORTAL;
        c->attrs.set(intern(name), Obj::of(d));
    };
    field("_log_destroy_pending", [](Obj self) { return Ref::steal(boolean(!Task(self).log_pending().is_unset())); },
          [](Obj self, Obj v) {
              check_store(self, "_log_destroy_pending", v);
              Task(self).log_pending() = truth(v) ? boolean(true) : Obj{};
          });
    field("_must_cancel", [](Obj self) { return Ref::steal(boolean(!Task(self).must_cancel().is_unset())); });
    field("_coro", [](Obj self) { return nullable(Task(self).coro()); });
    field("_fut_waiter", [](Obj self) { return nullable(Task(self).waiter()); });
    finish(c);
    return c;
}

Ref loop_arg(const char* name, Args a) {
    Ref args = clinic_unpack(name, {"loop"}, 0, 0, 1, a);
    Obj loop = static_cast<List*>(args.get().object())->items[0];
    return loop == absent() || loop == None() ? get_running_loop() : Ref::share(loop);
}

enum class Change { Enter, Leave, Swap };

Ref change_task(Change op, Obj loop, Obj task) {
    auto& ts = running();
    auto show = [](Obj v) { return name_arg(repr_of(v).get())->text; };
    if (ts.loop.get() != loop)
        raise_new("RuntimeError", "loop " + show(loop) + " is not the running loop");
    if (op == Change::Swap) {
        Ref previous = std::move(ts.task);
        if (task != None()) ts.task = Ref::share(task);
        return or_none(previous);
    }
    bool enter = op == Change::Enter;
    if (enter ? !ts.task.get().is_unset() : ts.task.get() != task) {
        // %R can call back into the module. Hold the original task and
        // evaluate the two representations in format order.
        Ref current = or_none(ts.task);
        auto requested = show(task);
        if (enter)
            raise_new("RuntimeError", "Cannot enter into task " + requested +
                      " while another task " + show(current.get()) + " is being executed.");
        raise_new("RuntimeError", "Invalid attempt to leave task " + requested +
                  " while task " + show(current.get()) + " is entered.");
    }
    ts.task = enter ? Ref::share(task) : Ref{};
    return none_ref();
}

// Only calls from Python need argument parsing. task_step already has
// the loop and task, as in the direct enter_task / leave_task calls in C.
Ref change_task(Change op, const char* name, Args a) {
    Ref args = clinic_unpack(name, {"loop", "task"}, 0, 2, 2, a);
    auto& items = static_cast<List*>(args.get().object())->items;
    return change_task(op, items[0], items[1]);
}

Ref registration(State& s, const char* name, Args a, bool eager, bool add) {
    Ref args = clinic_unpack(name, {"task"}, 0, 1, 1, a);
    Obj task = static_cast<List*>(args.get().object())->items[0];
    if (is_subclass(type_of(task), s.task)) {
        if (add && eager) throw NotImplemented("_asyncio._register_eager_task for a native Task");
        if (add) register_native(Task(task));
        else native_tasks().remove(task.object());
        return none_ref();
    }
    if (eager) {
        Obj tasks = s.non_asyncio_eager_tasks.get();
        if (add) set_add(tasks, task);
        else set_discard_key(static_cast<SetObject*>(tasks.object()), task);
    } else {
        // PyObject_CallMethodOneArg releases the callable before its caller drops the result.
        auto* attr = add ? BELLA_NAME("add") : BELLA_NAME("discard");
        Ref ignored = invoke(getattr(s.non_asyncio_tasks.get(), attr).get(), {task});
    }
    return none_ref();
}

Ref future_loop(State& s, Obj task) {
    if (type_of(task) == s.future || type_of(task) == s.task) return Future(task).read(Loop);
    Ref method = optional_getattr(task, BELLA_NAME("get_loop"));
    if (!method.get().is_unset()) return invoke(method.get(), {});
    return getattr(task, BELLA_NAME("_loop"));
}

Ref all_tasks(State& s, Obj loop) {
    // Snapshot eager first, including duplicates across the two collections.
    Ref tasks = list_new({});
    list_extend(tasks.get(), s.non_asyncio_eager_tasks.get());
    list_extend(tasks.get(), s.non_asyncio_tasks.get());
    native_tasks().append_to(tasks.get());
    Ref result = build_set({});
    for (Obj task : static_cast<List*>(tasks.get().object())->items) {
        if (type_of(task) == s.task) {
            Task t(task);
            if (!t.has(Status) && t[Loop] == loop) set_add(result.get(), task);
            continue;
        }
        // CallMethodNoArgs releases the method before Py_IsTrue. The result
        // goes at the end of the if, before even looking up get_loop.
        if (Ref done = invoke(getattr(task, BELLA_NAME("done")).get(), {}); is_true_obj(done.get())) continue;
        Ref owner = future_loop(s, task);
        if (owner.get() == loop) set_add(result.get(), task);
    }
    return result;
}

bool exact_future(State& s, Obj value) {
    auto* cls = type_of(value);
    return cls == s.future || cls == s.task;
}

void task_suspend(Task t, Ref result, bool exact) {
    Obj waiter = result.get();
    auto& s = t.module();
    if (isinstance(waiter, s.future)) change_waiter(Future(waiter), t.self, true);
    if (exact) Future(waiter).put(Blocking);
    else setattr(waiter, BELLA_NAME("_asyncio_future_blocking"), boolean(false));

    Ref wakeup = own(new Builtin("task_wakeup", task_wakeup, t.self));
    Obj args[] = {wakeup.get(), t.context()};
    const Str* keyword = BELLA_NAME("context");
    Args a{args, 1, &keyword, 1};
    Ref answer;
    if (exact) answer = add_callback(waiter, a);
    else answer = invoke(getattr(waiter, BELLA_NAME("add_done_callback")).get(), a);
    wakeup = Ref{};
    answer = Ref{};
    t.waiter() = result.release();
    if (!t.must_cancel().is_unset()) {
        // cancel's lookup can replace the message.
        Ref msg = t.read(Message);
        Ref cancelled = invoke(getattr(waiter, BELLA_NAME("cancel")).get(), {msg.get()});
        msg = Ref{};
        bool accepted = truth(cancelled.get());
        cancelled = Ref{};  // __del__ can cancel again before we clear the flag.
        if (accepted) t.must_cancel() = Obj{};
    }
}

void task_handle_result(Task t, Ref result) {
    Obj value = result.get();
    if (value == t.self)
        return task_set_error_soon(t, "Task cannot await on itself: " + task_repr_text(t.self));
    if (value == None()) return task_call_step_soon(t);

    auto& s = t.module();
    bool exact = exact_future(s, value);
    bool blocking, same_loop;
    if (exact) {
        Future f(value);
        same_loop = f[Loop] == t[Loop];
        blocking = f.has(Blocking);
    } else {
        Ref attr = optional_getattr(value, BELLA_NAME("_asyncio_future_blocking"));
        if (attr.get().is_unset() || attr.get() == None()) {
            if (real_isinstance(value, Obj::of(types().generator))) {
                auto task = task_repr_text(t.self);
                return task_set_error_soon(t, "yield was used instead of yield from for generator in task " +
                                           task + " with " + task_repr_text(value));
            }
            return task_set_error_soon(t, "Task got bad yield: " + task_repr_text(value));
        }
        blocking = truth(attr.get());
        attr = Ref{};
        same_loop = future_loop(s, value).get() == t[Loop];
    }
    if (!same_loop) {
        auto task = task_repr_text(t.self);
        return task_set_error_soon(t, "Task " + task + " got Future " + task_repr_text(value) +
                                   " attached to a different loop");
    }
    if (!blocking) {
        auto task = task_repr_text(t.self);
        return task_set_error_soon(t, "yield was used instead of yield from in task " +
                                   task + " with " + task_repr_text(value));
    }
    task_suspend(t, std::move(result), exact);
}

// The native send slot already distinguishes PYGEN_RETURN and PYGEN_ERROR.
// Only a method call or tp_iternext turns StopIteration into a return here.
Ref task_resume(Obj coro, Obj exc, bool& returned) {
    if (exc.is_unset() && (is_kind(coro, Kind::Coroutine) || is_kind(coro, Kind::Generator)))
        return task_send(coro, returned);
    try {
        if (!exc.is_unset()) return invoke(getattr(coro, BELLA_NAME("throw")).get(), {exc});
        if (!type_lookup(type_of(coro), BELLA_NAME("__next__")).is_unset()) {
            Ref next = iternext(coro);
            if (!is_end(next)) return next;
            returned = true;
            return none_ref();
        }
        return invoke(getattr(coro, BELLA_NAME("send")).get(), {None()});
    } catch (const PyError& e) {
        if (!isinstance(e.exc.get(), exception_class("StopIteration"))) rethrow(e);
        returned = true;
        return nullable(exception_field(e.exc.get(), "value"));
    }
}

Ref task_step_impl(Task t, Obj exc) {
    auto& s = t.module();
    if (t.has(Status)) {
        auto task = task_repr_text(t.self);
        auto error = task_repr_text(exc.is_unset() ? None() : exc);
        Ref msg = str_new("__step(): already done: " + task + " " + error);
        raise_exception_object(s.invalid_state_error.get(), msg.get());
    }
    Ref cancel;
    if (!t.must_cancel().is_unset()) {
        if (exc.is_unset() || !exception_matches(exc, s.cancelled_error.get())) {
            cancel = t.cancelled_error();
            exc = cancel.get();
        }
        t.must_cancel() = Obj{};
    }
    decref(std::exchange(t.waiter(), Obj{}));
    if (t.coro().is_unset()) raise_new("RuntimeError", "uninitialized Task object");

    bool returned = false;
    Ref result;
    try {
        result = task_resume(t.coro(), exc, returned);
    } catch (const PyError& e) {
        cancel = Ref{};
        Obj error = e.exc.get();
        if (exception_matches(error, s.cancelled_error.get())) {
            t.put(CancelledExc, error);
            return future_cancel(t.self, {});
        }
        complete(t.self, Args{&error, 1}, true);
        if (isinstance(error, exception_class("KeyboardInterrupt")) || isinstance(error, exception_class("SystemExit")))
            rethrow(e);
        return none_ref();
    }
    cancel = Ref{};
    if (!returned) {
        task_handle_result(t, std::move(result));
        return none_ref();
    }

    if (!t.must_cancel().is_unset()) {
        t.must_cancel() = Obj{};
        Obj msg = t[Message];
        future_cancel(t.self, Args{&msg, 1});
    } else {
        Obj value = result.get();
        complete(t.self, Args{&value, 1}, false);
    }
    return none_ref();
}

Ref task_step(Task t, Obj exc) {
    change_task(Change::Enter, t[Loop], t.self);
    Ref result;
    try {
        result = task_step_impl(t, exc);
    } catch (const PyError& e) {
        try {
            change_task(Change::Leave, t[Loop], t.self);
        } catch (const PyError& leave) {
            if (leave.exc.get() != e.exc.get())
                set_exception_field(leave.exc.get(), "__context__", e.exc.get());
            rethrow(leave);
        }
        rethrow(e);
    }
    change_task(Change::Leave, t[Loop], t.self);
    return result;
}

Ref task_wakeup(Obj self, Args a) {
    if (a.npos != 1 || a.nkw) onearg(a, type_of(self)->qualname + ".task_wakeup");
    Task t(self);
    auto& s = t.module();
    Obj waiter = a.pos(0);
    if (isinstance(waiter, s.future)) change_waiter(Future(waiter), self, false);
    Ref error;
    try {
        if (exact_future(s, waiter)) {
            // future_get_result passes a stored exception directly to
            // task_step, without raising it in the callback first.
            Future f(waiter);
            if (f.has(Exception)) {
                f.put(Log);
                set_exception_field(f[Exception], "__traceback__", f[ExceptionTb]);
                error = f.read(Exception);
                f.put(ExceptionTb);
            } else f.result();
        } else {
            Ref value = invoke(getattr(waiter, BELLA_NAME("result")).get(), {});
        }
    } catch (const PyError& e) {
        error = e.exc;
    }
    return task_step(t, error.get());
}

// _PyTask calls these on suspension and wakeup. CPython records an edge
// only if both endpoints are instances of the native Future hierarchy.
Ref awaited_by(State& s, const char* name, Args a) {
    std::string qualified = std::string("_asyncio.") + name;
    clinic(a, name, qualified, 2, 2);
    if (is_subclass(type_of(a.pos(0)), s.future) && is_subclass(type_of(a.pos(1)), s.future))
        change_waiter(Future(a.pos(0)), a.pos(1), qualified == "_asyncio.future_add_to_awaited_by");
    return none_ref();
}

}  // namespace

void bind_task_method(Builtin* bound) {
#define BIND(OP) if (bound->fn == task_method<TaskOp::OP>) { bound->fn = task_method<TaskOp::OP, true>; return; }
    BIND(Result)
    BIND(Cancelled)
    BIND(Done)
    BIND(SetResult)
    BIND(SetException)
    BIND(Cancelling)
    BIND(Uncancel)
    BIND(CancelError)
    BIND(GetName)
    BIND(SetName)
    BIND(GetCoro)
    BIND(GetContext)
#undef BIND
}

void bind_future_method(Builtin* bound) {
    if (bound->fn == query_future<Query::Result>) bound->fn = query_future<Query::Result, true>;
    else if (bound->fn == query_future<Query::Cancelled>) bound->fn = query_future<Query::Cancelled, true>;
    else if (bound->fn == query_future<Query::Done>) bound->fn = query_future<Query::Done, true>;
    else if (bound->fn == query_future<Query::CancelError>) bound->fn = query_future<Query::CancelError, true>;
    else bind_task_method(bound);                // a Task's methods carry the same flag
}

// Only an exact FutureIter has this am_send slot. A failed import can
// leave an earlier generation of the immutable type in use.
bool is_future_iter(Obj it) {
    for (auto& [m, s] : states())
        if (type_of(it) == s.future_iter) return true;
    return false;
}

Ref future_iter_send(Obj it, bool& returned) { return iter_send(it, returned); }

// PyThreadState_Clear releases both before the async generator hooks.
// A C++ static destructor would run after the last cycle collection.
void clear_asyncio_thread() {
    running().loop = Ref{};
    running().task = Ref{};
}

// The eager set alone owns tasks. CPython can finalize them in the
// collection in finalize_modules and their replacements in interpreter_clear.
// Here native state survives both (D-19). Release both groups of roots
// before the last collection, leaving the registry usable by finalizers.
void clear_asyncio_tasks() {
    for (auto& [module, s] : states()) {
        Obj eager = s.non_asyncio_eager_tasks.get();
        if (eager.is_unset()) continue;
        auto* tasks = static_cast<SetObject*>(eager.object());
        set_clear(tasks);
        if (tasks->used) set_clear(tasks);
    }
}

// A late finalizer can still use every cache, including the weak registry
// from a finalizer of one of its members. Keep the module intact (D-19).
// Run the collector's weak-reference and finalizer passes for what only these
// cache references hold (D-04, D-07), in module_clear order. The trial discounts exactly those
// references and restores the counts before any program code runs.
void finalize_asyncio_caches() {
    std::vector<Object*> roots;
    for (auto& [module, s] : states()) {
        for (auto* cache : {&s.package, &s.extract_stack, &s.future_repr, &s.get_event_loop_policy,
                            &s.iscoroutine, &s.task_get_stack, &s.task_print_stack, &s.task_repr,
                            &s.invalid_state_error, &s.cancelled_error, &s.non_asyncio_tasks,
                            &s.coroutine_types, &s.context_kwname})
            detail::visit(cache->get(), roots);
    }
    if (roots.empty()) return;
    detail::GcList unreachable;
    {
        // The trial itself borrows the count word. Save original counts
        // before any discounts, including for repeated cache entries.
        struct RestoreCounts {
            std::vector<std::pair<Object*, std::uint32_t>> saved;
            ~RestoreCounts() {
                for (auto [root, refs] : saved) root->refs = refs;
            }
        } restore;
        restore.saved.reserve(roots.size());
        for (auto* root : roots) restore.saved.emplace_back(root, root->refs);
        for (auto* root : roots) --root->refs;
        detail::trial_deletion<true>(roots, unreachable);
    }
    auto& gc = detail::collector();
    gc.collecting = true;
    // A collection's order (PEP 442, which D-04 keeps): a weak reference with a
    // callback whose referent the trial found is cleared before the finalisers,
    // and its callback is called unless the reference is itself among what was
    // found. One without a callback is still live in a finaliser.
    detail::GcList survivors;
    detail::handle_weakref_callbacks(unreachable, survivors);
    detail::finalize_garbage(unreachable);
    detail::list_release(unreachable);
    detail::list_release(survivors);
    gc.collecting = false;
}

void fill_asyncio(Module* m) {
    note_deferred_export(m, "Future");
    note_deferred_export(m, "Task");
    auto put = [m](const char* name, Obj v) { dict_set(m->dict, Obj::of(intern(name)), v); };
    put("__doc__", cpython_doc("_asyncio"));
    // Pass this particular module as m_self, including for functions
    // retained across a failed module_init and a subsequent retry.
    auto op = [&](const char* name, NativeFn fn) {
        auto* b = new Builtin(name, fn, Obj::of(m));
        b->home = m;
        b->module_name = Ref::share(m->name.get());
        put(name, own(b).get());
    };
    op("current_task", [](Obj, Args a) {
        Ref loop = loop_arg("current_task", a);
        return running().loop.get() == loop.get() ? or_none(running().task) : none_ref();
    });
    op("get_event_loop", [](Obj self, Args a) {
        noargs(a, "_asyncio.get_event_loop");
        return get_event_loop(state(static_cast<Module*>(self.object())));
    });
    op("get_running_loop", [](Obj, Args a) {
        noargs(a, "_asyncio.get_running_loop");
        return get_running_loop();
    });
    op("_get_running_loop", [](Obj, Args a) {
        noargs(a, "_asyncio._get_running_loop");
        return or_none(running().loop);
    });
    op("_set_running_loop", [](Obj, Args a) {
        onearg(a, "_asyncio._set_running_loop");
        running().loop = a.pos(0) == None() ? Ref{} : Ref::share(a.pos(0));
        return none_ref();
    });
#define REGISTER(N, EAGER, ADD) op(#N, [](Obj self, Args a) { return registration(state(static_cast<Module*>(self.object())), #N, a, EAGER, ADD); })
    REGISTER(_register_task, false, true);
    REGISTER(_register_eager_task, true, true);
    REGISTER(_unregister_task, false, false);
    REGISTER(_unregister_eager_task, true, false);
#undef REGISTER
    op("_enter_task", [](Obj, Args a) { return change_task(Change::Enter, "_enter_task", a); });
    op("_leave_task", [](Obj, Args a) { return change_task(Change::Leave, "_leave_task", a); });
    op("_swap_current_task", [](Obj, Args a) { return change_task(Change::Swap, "_swap_current_task", a); });
    op("all_tasks", [](Obj self, Args a) {
        return all_tasks(state(static_cast<Module*>(self.object())), loop_arg("all_tasks", a).get());
    });
    op("future_add_to_awaited_by", [](Obj self, Args a) {
        return awaited_by(state(static_cast<Module*>(self.object())), "future_add_to_awaited_by", a);
    });
    op("future_discard_from_awaited_by", [](Obj self, Args a) {
        return awaited_by(state(static_cast<Module*>(self.object())), "future_discard_from_awaited_by", a);
    });
    (void)states()[m];    // the one place that makes the module's state: exec_asyncio fills it, a lookup elsewhere never makes one
}

// module_init. In package-first order asyncio.events is still executing and
// asyncio has no events attribute. In native-first order the first import
// completes the package, including all four imports of this very module.
void exec_asyncio(Module* m) {
    auto& s = state(m);
    s.step_wrapper = step_wrapper_type();
    s.future_iter = future_iter_type();
    s.future = future_type();
    s.task = task_type(s.future);
    dict_set(m->dict, Obj::of(BELLA_NAME("Future")), Obj::of(s.future));
    dict_set(m->dict, Obj::of(BELLA_NAME("Task")), Obj::of(s.task));
    s.package = native_import("asyncio");
    s.coroutine_types = build_set({});
    s.context_kwname = tuple_new({Obj::of(BELLA_NAME("context"))});
    Ref mod;
    auto load = [&](const char* name) {
        mod = Ref{};
        mod = native_import(name);
    };
    load("asyncio.events");
    s.get_event_loop_policy = getattr(mod.get(), BELLA_NAME("_get_event_loop_policy"));
    load("asyncio.base_futures");
    s.future_repr = getattr(mod.get(), BELLA_NAME("_future_repr"));
    load("asyncio.exceptions");
    s.invalid_state_error = getattr(mod.get(), BELLA_NAME("InvalidStateError"));
    s.cancelled_error = getattr(mod.get(), BELLA_NAME("CancelledError"));
    load("asyncio.base_tasks");
    s.task_repr = getattr(mod.get(), BELLA_NAME("_task_repr"));
    s.task_get_stack = getattr(mod.get(), BELLA_NAME("_task_get_stack"));
    s.task_print_stack = getattr(mod.get(), BELLA_NAME("_task_print_stack"));
    load("asyncio.coroutines");
    s.iscoroutine = getattr(mod.get(), BELLA_NAME("iscoroutine"));
    load("traceback");
    s.extract_stack = getattr(mod.get(), BELLA_NAME("extract_stack"));
    load("weakref");
    s.non_asyncio_tasks = invoke(getattr(mod.get(), BELLA_NAME("WeakSet")).get(), {});
    s.non_asyncio_eager_tasks = build_set({});
}

}  // namespace bella
