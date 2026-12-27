// Modules/_asynciomodule.c. Publish the accelerator before importing the
// package that uses it. No task, future or running loop operation yet.
#include "bella/runtime.hpp"
#include <unordered_map>

namespace bella {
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
State& state(Module* m) {
    static std::unordered_map<Module*, State> modules;
    return modules[m];
}

}  // namespace

void fill_asyncio(Module* m) {
    auto put = [m](const char* name, Obj v) { dict_set(m->dict, Obj::of(intern(name)), v); };
    put("__doc__", cpython_doc("_asyncio"));
#define OP(N, CHECK) put(#N, own(new Builtin(#N, [](Obj, Args a) -> Ref { CHECK; throw NotImplemented("_asyncio." #N); })).get())
#define TASK_OP(N) OP(N, clinic_unpack(#N, {"task"}, 0, 1, 1, a))
#define LOOP_TASK_OP(N) OP(N, clinic_unpack(#N, {"loop", "task"}, 0, 2, 2, a))
    OP(current_task, clinic_unpack("current_task", {"loop"}, 0, 0, 1, a));
    OP(get_event_loop, noargs(a, "_asyncio.get_event_loop"));
    OP(get_running_loop, noargs(a, "_asyncio.get_running_loop"));
    OP(_get_running_loop, noargs(a, "_asyncio._get_running_loop"));
    OP(_set_running_loop, onearg(a, "_asyncio._set_running_loop"));
    TASK_OP(_register_task);
    TASK_OP(_register_eager_task);
    TASK_OP(_unregister_task);
    TASK_OP(_unregister_eager_task);
    LOOP_TASK_OP(_enter_task);
    LOOP_TASK_OP(_leave_task);
    LOOP_TASK_OP(_swap_current_task);
    OP(all_tasks, clinic_unpack("all_tasks", {"loop"}, 0, 0, 1, a));
    OP(future_add_to_awaited_by, clinic(a, "future_add_to_awaited_by", "_asyncio.future_add_to_awaited_by", 2, 2));
    OP(future_discard_from_awaited_by, clinic(a, "future_discard_from_awaited_by", "_asyncio.future_discard_from_awaited_by", 2, 2));
#undef LOOP_TASK_OP
#undef TASK_OP
#undef OP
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
