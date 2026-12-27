// Modules/_queuemodule.c, on one thread. The executor puts a work item on
// this queue *before* asking threading.Thread.start to run a worker.
#include "bella/runtime.hpp"
#include <cmath>
#include <time.h>

namespace bella {
namespace {

// Keep the owning module's Empty even if Python rebinds _queue.Empty.
// Like the native types, these module states live for the interpreter.
struct State {
    ClassObject* type;
    Ref empty;
    State* previous;
};
State* states = nullptr;

Ref make_queue(Obj type, Args a) {
    auto* cls = static_cast<ClassObject*>(type.object());
    if (tp_init_is(cls, types().object)) {
        if (a.npos) raise_new("TypeError", "SimpleQueue() takes no positional arguments");
        if (a.nkw) raise_new("TypeError", "SimpleQueue() takes no keyword arguments");
    }
    auto* q = new_instance(cls);
    Ref result = own(q);
    q->cell(0) = list_new({}).release();
    q->cell(1) = Obj::small(8);
    return result;
}

Ref queue_new(Obj type, Args a) {
    auto* cls = new_wrapper_class(a, static_cast<ClassObject*>(type.object()));
    return make_queue(Obj::of(cls), {a.data + 1, a.npos - 1, a.kwnames, a.nkw});
}

// The list owns the references in reverse order so its destruction drops
// the oldest first (RingBuf_Fini). Ring capacity is visible in __sizeof__.
struct Queue {
    Instance* q;
    std::vector<Obj>& items;
    explicit Queue(Obj self) : q(static_cast<Instance*>(self.object())),
        items(static_cast<List*>(q->cell(0).object())->items) {}
    std::size_t capacity() const { return q->cell(1).small_value(); }
    Ref put(Obj item) {
        items.insert(items.begin(), item);
        incref(item);
        if (items.size() > capacity()) q->cell(1) = Obj::small(2 * capacity());
        return none_ref();
    }
    Ref take() {
        if (items.empty()) {
            for (auto* s = states; s; s = s->previous)
                if (is_subclass(q->cls, s->type)) raise(invoke(s->empty.get(), {}).get());
            throw ModelError("SimpleQueue without module state");
        }
        if (capacity() > 8 && items.size() < capacity() / 4) q->cell(1) = Obj::small(capacity() / 2);
        Ref result = Ref::steal(items.back());
        items.pop_back();
        return result;
    }
};

Ref put(Obj self, Args a) {
    Ref bound = clinic_unpack("put", {"item", "block", "timeout"}, 0, 1, 3, a);
    auto& args = static_cast<List*>(bound.get().object())->items;
    if (args[1] != absent()) truth(args[1]);
    return Queue(self).put(args[0]);
}

Ref put_nowait(Obj self, Args a) {
    Ref bound = clinic_unpack("put_nowait", {"item"}, 0, 1, 1, a);
    return Queue(self).put(static_cast<List*>(bound.get().object())->items[0]);
}

using Time = std::int64_t;
constexpr Time second = 1000000000;

Time timeout_ns(Obj value) {
    // _PyTime_ROUND_CEILING differs from ROUND_TIMEOUT for negative fractions.
    if (is_int(value) || !type_lookup(type_of(value), BELLA_NAME("__index__")).is_unset())
        return pytime_nanoseconds(value, second);
    double ns = std::ceil(float_as_double(value) * second);
    if (std::isnan(ns)) raise_new("ValueError", "Invalid value NaN (not a number)");
    if (!(ns >= -0x1p63 && ns < 0x1p63)) raise_new("OverflowError", "timestamp out of range for C PyTime_t");
    return static_cast<Time>(ns);
}

Ref get(Obj self, Args a) {
    Ref bound = clinic_unpack("get", {"block", "timeout"}, 0, 0, 2, a);
    auto& args = static_cast<List*>(bound.get().object())->items;
    bool block = args[0] == absent() || truth(args[0]);
    Queue q(self);
    if (block && args[1] != absent() && args[1] != None()) {
        Time ns = timeout_ns(args[1]);
        if (ns < 0) raise_new("ValueError", "'timeout' must be a non-negative number");
        if (q.items.empty() && ns) {
            timespec now;
            clock_gettime(CLOCK_MONOTONIC, &now);
            Time end;
            if (__builtin_add_overflow(now.tv_sec * second + now.tv_nsec, ns, &end)) end = INT64_MAX;
            timespec deadline{end / second, end % second};
            while (q.items.empty() && clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &deadline, nullptr) == EINTR)
                look_for_signals();
        }
    } else if (block && q.items.empty()) {
        throw NotImplemented("_queue.SimpleQueue.get on an empty queue (the threads milestone, [P2+])");
    }
    return q.take();
}

void method(ClassObject* c, const char* name, NativeFn fn, Binding kind = Binding::Method) {
    auto* f = new Builtin(name, fn, Obj{}, kind);
    f->owner = c;
    f->flags |= IMMORTAL;
    c->attrs.set(intern(name), Obj::of(f));
}

ClassObject* queue_type() {
    auto* c = make_class({.name = "_queue.SimpleQueue", .bases = {types().object},
                          .slots = std::vector<std::string>{"items", "capacity"}, .hidden = {"items", "capacity"}, .static_type = true});
    c->name_prefix = 7;
    c->qualname = "SimpleQueue";
    c->heap_type = true;
    c->has_weakref = true;
    c->has_dict = false;
    set_release(c, {BELLA_NAME("items"), BELLA_NAME("capacity"), BELLA_NAME("__weakref__")});
    note_prelude_class(c);
    register_constructor(c, make_queue);
    auto* f = new Builtin("__new__", queue_new, Obj::of(c));
    f->owner = c;
    f->flags |= IMMORTAL;
    c->attrs.set(BELLA_NAME("__new__"), Obj::of(f));
    method(c, "empty", [](Obj self, Args a) {
        noargs(a, "SimpleQueue.empty");
        return Ref::steal(boolean(Queue(self).items.empty()));
    });
    method(c, "get", get);
    method(c, "get_nowait", [](Obj self, Args a) {
        if (a.npos || a.nkw) raise_new("TypeError", "get_nowait() takes no arguments");
        return Queue(self).take();
    });
    method(c, "put", put);
    method(c, "put_nowait", put_nowait);
    method(c, "qsize", [](Obj self, Args a) {
        noargs(a, "SimpleQueue.qsize");
        return Ref::steal(Obj::small(Queue(self).items.size()));
    });
    method(c, "__sizeof__", [](Obj self, Args a) {
        noargs(a, "SimpleQueue.__sizeof__");
        return Ref::steal(Obj::small(72 + 8 * Queue(self).capacity()));
    });
    method(c, "__class_getitem__", [](Obj self, Args a) {
        onearg(a, "SimpleQueue.__class_getitem__");
        return generic_alias(self, a.pos(0));
    }, Binding::ClassMethod);
    c->attrs.set(BELLA_NAME("__doc__"), cpython_doc("type:_queue.SimpleQueue"));
    c->attrs.set(BELLA_NAME("__module__"), Obj::of(BELLA_NAME("_queue")));
    present_builtin_class(c);
    mark_cmethods(c);
    return c;
}

}  // namespace

void fill_queue(Module* m) {
    Ref bases = tuple_new({Obj::of(exception_class("Exception"))});
    Ref ns = dict_new();
    auto* d = static_cast<Dict*>(ns.get().object());
    dict_set(d, Obj::of(BELLA_NAME("__module__")), Obj::of(BELLA_NAME("_queue")));
    dict_set(d, Obj::of(BELLA_NAME("__doc__")), Obj::of(BELLA_NAME("Exception raised by Queue.get(block=0)/get_nowait().")));
    Ref empty = invoke(Obj::of(types().type), {Obj::of(BELLA_NAME("Empty")), bases.get(), ns.get()});
    auto* cls = queue_type();
    states = new State{cls, std::move(empty), states};
    dict_set(m->dict, Obj::of(BELLA_NAME("__doc__")), cpython_doc("_queue"));
    dict_set(m->dict, Obj::of(BELLA_NAME("Empty")), states->empty.get());
    dict_set(m->dict, Obj::of(BELLA_NAME("SimpleQueue")), Obj::of(cls));
}
}  // namespace bella
