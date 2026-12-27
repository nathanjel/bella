// Modules/_queuemodule.c, on one thread. The executor puts a work item on
// this queue *before* asking threading.Thread.start to run a worker.
#include "bella/runtime.hpp"
#include <cmath>
#include <memory>
#include <new>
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

// The single hidden field owns this ring. Neither a list's traversal in
// physical order nor its reverse release would give RingBuf_At order.
struct Ring : Native {
    static constexpr int ring_tag = 1;
    static constexpr std::size_t minimum = 8;
    Instance* owner;  // uncounted, only a weak-list key at teardown
    std::unique_ptr<Obj[]> items;
    std::size_t capacity = 0, head = 0, count = 0;

    explicit Ring(Instance* q) : Native(nullptr), owner(q) {
        tag = ring_tag;
        resize(minimum);
    }

    // Capacity is a power of two. The next put is at offset count.
    Obj& at(std::size_t offset) { return items[(head + offset) & (capacity - 1)]; }
    void resize(std::size_t n) {
        std::unique_ptr<Obj[]> next(new (std::nothrow) Obj[n]);
        if (!next) {
            if (n < capacity) return;  // shrinking is optional
            raise_new("MemoryError", "");
        }
        for (std::size_t i = 0; i < count; ++i) next[i] = at(i);
        items = std::move(next);
        capacity = n;
        head = 0;
    }
    Ref put(Obj item) {
        if (count == capacity) resize(2 * capacity);
        incref(item);
        at(count++) = item;
        return none_ref();
    }
    Ref take() {
        if (!count) {
            for (auto* s = states; s; s = s->previous)
                if (is_subclass(owner->cls, s->type)) raise(invoke(s->empty.get(), {}).get());
            throw ModelError("SimpleQueue without module state");
        }
        if (capacity > minimum && count < capacity / 4) resize(capacity / 2);
        Obj item = std::exchange(items[head], Obj{});
        head = (head + 1) & (capacity - 1);
        --count;
        return Ref::steal(item);
    }
    void clear() {
        // RingBuf_Fini detaches the storage before invoking any finalisers.
        auto old = std::move(items);
        auto n = std::exchange(count, 0);
        auto start = std::exchange(head, 0);
        auto cap = std::exchange(capacity, 0);
        for (std::size_t i = 0; i < n; ++i) decref(old[(start + i) & (cap - 1)]);
    }
};

Ring& ring(Obj self) {
    return *static_cast<Ring*>(static_cast<Instance*>(self.object())->cell(0).object());
}

void register_ring() {
    // Keep Native's ordinary destruction for untagged objects. The ring
    // has no other owner, so the queue's tp_clear also releases it.
    static const Destroyer plain = destroyer(Kind::Native);
    static const auto traverse = detail::traverser(Kind::Native);
    destroyer(Kind::Native) = [](Object* o) {
        if (static_cast<Native*>(o)->tag != Ring::ring_tag) return plain(o);
        auto* r = static_cast<Ring*>(o);
        // PyWeakref_GetRef already fails at refcount zero, but callbacks
        // wait until after RingBuf_Fini. Use the same zero-count guard as
        // deferred deallocation while the queue waits for its items to die.
        // If this release was itself deferred the owner may be gone.
        auto it = heap().weak_lists.find(r->owner);
        Object* target = it == heap().weak_lists.end() ? nullptr : it->second.front()->target;
        bool pending = target && (target->flags & DEAD);
        if (pending) target->flags |= PUT_OFF;
        r->clear();
        if (pending) target->flags &= static_cast<std::uint16_t>(~PUT_OFF);
        detail::free_object(r);
    };
    detail::traverser(Kind::Native) = [](Object* o, std::vector<Object*>& out) {
        if (static_cast<Native*>(o)->tag != Ring::ring_tag) {
            if (traverse) traverse(o, out);
            return;
        }
        auto* r = static_cast<Ring*>(o);
        for (std::size_t i = 0; i < r->count; ++i) detail::visit(r->at(i), out);
    };
    // DEBUG_SAVEALL keeps the queue, which still owns its ring. Its
    // internal storage is not itself a Python object for gc.garbage.
    static const auto save = detail::collector().save_garbage;
    if (save) detail::collector().save_garbage = [](Object* o) {
        if (o->kind == Kind::Native && static_cast<Native*>(o)->tag == Ring::ring_tag) return;
        save(o);
    };
}

Ref make_queue(Obj type, Args a) {
    auto* cls = static_cast<ClassObject*>(type.object());
    if (tp_init_is(cls, types().object)) {
        if (a.npos) raise_new("TypeError", "SimpleQueue() takes no positional arguments");
        if (a.nkw) raise_new("TypeError", "SimpleQueue() takes no keyword arguments");
    }
    auto* q = new_instance(cls);
    Ref result = own(q);
    q->cell(0) = own(new Ring(q)).release();
    return result;
}

Ref queue_new(Obj type, Args a) {
    auto* cls = new_wrapper_class(a, static_cast<ClassObject*>(type.object()));
    return make_queue(Obj::of(cls), {a.data + 1, a.npos - 1, a.kwnames, a.nkw});
}

Ref put(Obj self, Args a) {
    Ref bound = clinic_unpack("put", {"item", "block", "timeout"}, 0, 1, 3, a);
    auto& args = static_cast<List*>(bound.get().object())->items;
    if (args[1] != absent()) truth(args[1]);
    return ring(self).put(args[0]);
}

Ref put_nowait(Obj self, Args a) {
    Ref bound = clinic_unpack("put_nowait", {"item"}, 0, 1, 1, a);
    return ring(self).put(static_cast<List*>(bound.get().object())->items[0]);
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
    Ring& q = ring(self);
    if (block && args[1] != absent() && args[1] != None()) {
        Time ns = timeout_ns(args[1]);
        if (ns < 0) raise_new("ValueError", "'timeout' must be a non-negative number");
        if (q.count == 0 && ns) {
            timespec now;
            clock_gettime(CLOCK_MONOTONIC, &now);
            Time end;
            if (__builtin_add_overflow(now.tv_sec * second + now.tv_nsec, ns, &end)) end = INT64_MAX;
            timespec deadline{end / second, end % second};
            while (q.count == 0 && clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &deadline, nullptr) == EINTR)
                look_for_signals();
        }
    } else if (block && q.count == 0) {
        // The same untimed park as _thread._wait. On EINTR the primitive
        // runs pending calls. A handler can raise, put, or leave us waiting.
        look_if_lean();
        const Obj wait[] = {Obj::of(BELLA_NAME("wait")), Obj::small(-1)};
        while (q.count == 0) i_signals({}, {wait, 2});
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
                          .slots = std::vector<std::string>{"items"}, .hidden = {"items"}, .static_type = true});
    c->name_prefix = 7;
    c->qualname = "SimpleQueue";
    c->heap_type = true;
    c->has_weakref = true;
    c->has_dict = false;
    note_prelude_class(c);
    set_release(c, {BELLA_NAME("items"), BELLA_NAME("__weakref__")});
    register_constructor(c, make_queue);
    auto* f = new Builtin("__new__", queue_new, Obj::of(c));
    f->owner = c;
    f->flags |= IMMORTAL;
    c->attrs.set(BELLA_NAME("__new__"), Obj::of(f));
    method(c, "empty", [](Obj self, Args a) {
        noargs(a, "SimpleQueue.empty");
        return Ref::steal(boolean(ring(self).count == 0));
    });
    method(c, "get", get);
    method(c, "get_nowait", [](Obj self, Args a) {
        if (a.npos || a.nkw) raise_new("TypeError", "get_nowait() takes no arguments");
        return ring(self).take();
    });
    method(c, "put", put);
    method(c, "put_nowait", put_nowait);
    method(c, "qsize", [](Obj self, Args a) {
        noargs(a, "SimpleQueue.qsize");
        return Ref::steal(Obj::small(ring(self).count));
    });
    method(c, "__sizeof__", [](Obj self, Args a) {
        noargs(a, "SimpleQueue.__sizeof__");
        return Ref::steal(Obj::small(72 + 8 * ring(self).capacity));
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
    if (!states) register_ring();
    auto* cls = queue_type();
    states = new State{cls, std::move(empty), states};
    dict_set(m->dict, Obj::of(BELLA_NAME("__doc__")), cpython_doc("_queue"));
    dict_set(m->dict, Obj::of(BELLA_NAME("Empty")), states->empty.get());
    dict_set(m->dict, Obj::of(BELLA_NAME("SimpleQueue")), Obj::of(cls));
}
}  // namespace bella
