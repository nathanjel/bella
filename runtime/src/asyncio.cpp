// Modules/_asynciomodule.c. Publish the accelerator before importing the
// package that uses it. Native Future and Task construction still stops.
#include "bella/runtime.hpp"
#include <unordered_map>

namespace bella {

bool set_discard_key(SetObject* s, Obj key);     // set.cpp: PySet_Discard

namespace {

// Both types have PyType_GenericNew. An explicit call of __new__ checks the
// subtype only. A call of the type itself also binds __init__'s arguments.
Ref generic_new(Obj self, Args a) {
    auto* c = static_cast<ClassObject*>(self.object());
    new_wrapper_class(a, c);
    throw NotImplemented(c->name + ".__new__");
}

Ref future(Obj, Args a) {
    clinic_unpack("Future", {"loop"}, 0, 0, 0, a);
    throw NotImplemented("_asyncio.Future.__new__");
}

Ref task(Obj, Args a) {
    Ref args = clinic_unpack("Task", {"coro", "loop", "name", "context", "eager_start"}, 0, 1, 1, a);
    Obj eager = static_cast<List*>(args.get().object())->items[4];
    if (eager != absent()) truth(eager);
    throw NotImplemented("_asyncio.Task.__new__");
}

// PyType_FromMetaclass makes new types even on a retry after a failed
// module_init. The package can still hold the first ones.
ClassObject* spec(const char* name, ClassObject* base, NativeFn ctor = nullptr) {
    auto* c = make_class({.name = std::string("_asyncio.") + name, .bases = {base}, .static_type = true});
    c->name_prefix = std::string_view("_asyncio.").size();
    c->qualname = name;
    c->heap_type = true;
    c->final_type = cpython_has("final", c->name);
    c->has_weakref = cpython_has("weakref", c->name);
    c->has_dict = ctor != nullptr;
    note_prelude_class(c);                       // a heap type with C slots and flags
    if (ctor) {
        register_constructor(c, ctor);
        auto* f = new Builtin("__new__", generic_new, Obj::of(c));
        f->owner = c;
        f->flags |= IMMORTAL;
        c->attrs.set(BELLA_NAME("__new__"), Obj::of(f));
    } else {
        c->disallow_instantiation = true;
    }
    return c;
}

void method(ClassObject* c, const char* name, NativeFn fn) {
    auto kind = cpython_attribute_kind(c, name);
    auto* f = new Builtin(name, fn, Obj{}, kind == "classmethod_descriptor" ? Binding::ClassMethod : Binding::Method);
    f->owner = c;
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

// Keep the C slot, method and getset order in vars(type).
#define METHOD(T, N) method(c, #N, [](Obj, Args) -> Ref { throw NotImplemented("_asyncio." #T "." #N); })
#define FIELD(T, N, SET) c->attrs.set(BELLA_NAME(#N), Obj::of(new GetSet(#N, c, \
    [](Obj) -> Ref { throw NotImplemented("_asyncio." #T "." #N); }, SET)))
#define READONLY(T, N) FIELD(T, N, nullptr)
#define WRITABLE(T, N) FIELD(T, N, [](Obj, Obj) { throw NotImplemented("_asyncio." #T "." #N); })

ClassObject* step_wrapper_type() {
    auto* c = spec("TaskStepMethWrapper", types().object);
    METHOD(TaskStepMethWrapper, __call__);
    METHOD(TaskStepMethWrapper, __getattribute__);
    READONLY(TaskStepMethWrapper, __self__);
    finish(c);
    return c;
}

ClassObject* future_iter_type() {
    auto* c = spec("FutureIter", types().object);
    METHOD(FutureIter, __getattribute__);
    METHOD(FutureIter, __iter__);
    METHOD(FutureIter, __next__);
    METHOD(FutureIter, send);
    METHOD(FutureIter, throw);
    METHOD(FutureIter, close);
    finish(c);
    return c;
}

ClassObject* future_type() {
    auto* c = spec("Future", types().object, future);
    METHOD(Future, __repr__);
    METHOD(Future, __iter__);
    METHOD(Future, __init__);
    METHOD(Future, __del__);
    METHOD(Future, __await__);
    METHOD(Future, result);
    METHOD(Future, exception);
    METHOD(Future, set_result);
    METHOD(Future, set_exception);
    METHOD(Future, add_done_callback);
    METHOD(Future, remove_done_callback);
    METHOD(Future, cancel);
    METHOD(Future, cancelled);
    METHOD(Future, done);
    METHOD(Future, get_loop);
    METHOD(Future, _make_cancelled_error);
    method(c, "__class_getitem__", [](Obj self, Args a) -> Ref {
        onearg(a, static_cast<ClassObject*>(self.object())->qualname + ".__class_getitem__");
        throw NotImplemented("_asyncio.Future.__class_getitem__");
    });
    READONLY(Future, _state);
    WRITABLE(Future, _asyncio_future_blocking);
    READONLY(Future, _loop);
    READONLY(Future, _callbacks);
    READONLY(Future, _result);
    READONLY(Future, _exception);
    WRITABLE(Future, _log_traceback);
    READONLY(Future, _source_traceback);
    WRITABLE(Future, _cancel_message);
    READONLY(Future, _asyncio_awaited_by);
    finish(c);
    return c;
}

ClassObject* task_type(ClassObject* base) {
    auto* c = spec("Task", base, task);
    METHOD(Task, __repr__);
    METHOD(Task, __iter__);
    METHOD(Task, __init__);
    METHOD(Task, __del__);
    METHOD(Task, __await__);
    METHOD(Task, result);
    METHOD(Task, exception);
    METHOD(Task, add_done_callback);
    METHOD(Task, remove_done_callback);
    METHOD(Task, cancelled);
    METHOD(Task, done);
    METHOD(Task, set_result);
    METHOD(Task, set_exception);
    METHOD(Task, cancel);
    METHOD(Task, cancelling);
    METHOD(Task, uncancel);
    METHOD(Task, get_stack);
    METHOD(Task, print_stack);
    METHOD(Task, _make_cancelled_error);
    METHOD(Task, get_name);
    METHOD(Task, set_name);
    METHOD(Task, get_coro);
    METHOD(Task, get_context);
    method(c, "__class_getitem__", [](Obj self, Args a) -> Ref {
        onearg(a, static_cast<ClassObject*>(self.object())->qualname + ".__class_getitem__");
        throw NotImplemented("_asyncio.Task.__class_getitem__");
    });
    WRITABLE(Task, _log_destroy_pending);
    READONLY(Task, _must_cancel);
    READONLY(Task, _coro);
    READONLY(Task, _fut_waiter);
    finish(c);
    return c;
}
#undef METHOD
#undef FIELD
#undef READONLY
#undef WRITABLE

struct State {
    ClassObject *step_wrapper, *future_iter, *future, *task;
    Ref package, coroutine_types, context_kwname;
    Ref get_event_loop_policy, future_repr, invalid_state_error, cancelled_error;
    Ref task_repr, task_get_stack, task_print_stack, iscoroutine, extract_stack;
    Ref non_asyncio_tasks, non_asyncio_eager_tasks;
};

// An importer can retain a failed module, including its partially filled
// cache, through a successful retry. Native modules live for the program.
auto& states() {
    static std::unordered_map<Module*, State> modules;
    return modules;
}

State& state(Module* m) { return states()[m]; }

// _PyThreadStateImpl, independent of the module (even on import retry).
// The threaded core can give each thread its own instance here. Unset is
// C NULL: _enter_task(loop, None) still enters a task.
struct Running {
    Ref loop, task;
};

Running& running() {
    static Running current;
    return current;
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

Ref loop_arg(const char* name, Args a) {
    Ref args = clinic_unpack(name, {"loop"}, 0, 0, 1, a);
    Obj loop = static_cast<List*>(args.get().object())->items[0];
    return loop == absent() || loop == None() ? get_running_loop() : Ref::share(loop);
}

enum class Change { Enter, Leave, Swap };

Ref change_task(Change op, const char* name, Args a) {
    Ref args = clinic_unpack(name, {"loop", "task"}, 0, 2, 2, a);
    auto& items = static_cast<List*>(args.get().object())->items;
    Obj loop = items[0], task = items[1];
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

Ref registration(State& s, const char* name, Args a, bool eager, bool add) {
    Ref args = clinic_unpack(name, {"task"}, 0, 1, 1, a);
    Obj task = static_cast<List*>(args.get().object())->items[0];
    if (is_subclass(type_of(task), s.task)) {
        // Both sorts of native task use the thread's intrusive list.
        throw NotImplemented("_asyncio.Task.__new__");
    }
    if (eager) {
        Obj tasks = s.non_asyncio_eager_tasks.get();
        if (add) set_add(tasks, task);
        else set_discard_key(static_cast<SetObject*>(tasks.object()), task);
    } else {
        Ref method = getattr(s.non_asyncio_tasks.get(), add ? BELLA_NAME("add") : BELLA_NAME("discard"));
        invoke(method.get(), {task});
    }
    return none_ref();
}

Ref future_loop(State& s, Obj task) {
    if (type_of(task) == s.future) throw NotImplemented("_asyncio.Future.__new__");
    Ref method = optional_getattr(task, BELLA_NAME("get_loop"));
    if (!method.get().is_unset()) return invoke(method.get(), {});
    return getattr(task, BELLA_NAME("_loop"));
}

Ref all_tasks(State& s, Obj loop) {
    // Snapshot eager first, including duplicates across the two collections.
    // The native task lists are empty until Task can be constructed.
    Ref tasks = list_new({});
    list_extend(tasks.get(), s.non_asyncio_eager_tasks.get());
    list_extend(tasks.get(), s.non_asyncio_tasks.get());
    Ref result = build_set({});
    for (Obj task : static_cast<List*>(tasks.get().object())->items) {
        if (type_of(task) == s.task) throw NotImplemented("_asyncio.Task.__new__");
        // add_one_task tests Py_IsTrue, without a truth conversion.
        if (is_true_obj(invoke(getattr(task, BELLA_NAME("done")).get(), {}).get())) continue;
        Ref owner = future_loop(s, task);
        if (owner.get() == loop) set_add(result.get(), task);
    }
    return result;
}

// _PyTask calls these on suspension and wakeup. CPython records an edge
// only if both endpoints are instances of the native Future hierarchy.
Ref awaited_by(State& s, const char* name, Args a) {
    std::string qualified = std::string("_asyncio.") + name;
    clinic(a, name, qualified, 2, 2);
    if (is_subclass(type_of(a.pos(0)), s.future) && is_subclass(type_of(a.pos(1)), s.future))
        throw NotImplemented(qualified);
    return none_ref();
}

}  // namespace

// PyThreadState_Clear releases both before the async generator hooks.
// A C++ static destructor would run after the last cycle collection.
void clear_asyncio_thread() {
    running().loop = Ref{};
    running().task = Ref{};
}

// module_clear: of the two registries only the eager set owns its tasks.
// Release them with the runtime's other native caches (D-07, D-19).
void clear_asyncio_tasks() {
    for (auto& [module, s] : states()) {
        Obj eager = s.non_asyncio_eager_tasks.get();
        if (!eager.is_unset()) set_clear(static_cast<SetObject*>(eager.object()));
    }
}

void fill_asyncio(Module* m) {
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
    auto& s = state(m);
    s.step_wrapper = step_wrapper_type();
    s.future_iter = future_iter_type();
    s.future = future_type();
    s.task = task_type(s.future);
    put("Future", Obj::of(s.future));
    put("Task", Obj::of(s.task));
}

// module_init. In package-first order asyncio.events is still executing and
// asyncio has no events attribute. In native-first order the first import
// completes the package, including all four imports of this very module.
void exec_asyncio(Module* m) {
    auto& s = state(m);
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
