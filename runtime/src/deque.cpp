// The hot operations of Modules/_collectionsmodule.c on _collections.py's
// existing storage. The leftmost item is last so that list deallocation
// releases the elements left to right. The cells below start contain None.
#include "bella/runtime.hpp"

#include <algorithm>

namespace bella {
namespace {
struct Deque {
    Obj self;
    Ref storage;
    std::vector<Obj>& items;
    std::size_t start;

    explicit Deque(Obj d)
        : self(d), storage(state_get(d, BELLA_NAME("_a_items"))),
          items(static_cast<List*>(storage.get().object())->items),
          start(static_cast<std::size_t>(index_value(state_get(d, BELLA_NAME("_b_start")).get()))) {}

    void changed() const {
        Ref state = state_get(self, BELLA_NAME("_d_state"));
        state_set(self, BELLA_NAME("_d_state"), int_add_i64(state.get(), 1).get());
    }

    Ref popleft() {
        if (items.size() == start) raise_new("IndexError", "pop from an empty deque");
        Ref item = Ref::steal(items.back());
        items.pop_back();
        changed();
        return item;
    }

    void append(Obj item) {
        if (!start) {                             // _d_right_cell
            start = std::max<std::size_t>(8, items.size());
            items.insert(items.begin(), start, None());
        }
        --start;
        state_set(self, BELLA_NAME("_b_start"), int_from_i64(static_cast<std::int64_t>(start)).get());
        incref(item);
        items[start] = item;                      // the old None is immortal
        auto limit = index_value(state_get(self, BELLA_NAME("_c_maxlen")).get());
        if (limit >= 0 && items.size() - start > static_cast<std::size_t>(limit))
            popleft();                            // update state once, before releasing the evicted item
        else
            changed();
    }
};

Ref deque_len(Obj self, Args a) {
    if (a.nkw) raise_new("TypeError", "wrapper __len__() takes no keyword arguments");
    if (a.npos) raise_new("TypeError", "expected 0 arguments, got " + std::to_string(a.npos));
    Deque d(self);
    return int_from_i64(static_cast<std::int64_t>(d.items.size() - d.start));
}

Ref deque_append(Obj self, Args a) {
    if (a.nkw || a.npos != 1) onearg(a, "deque.append");
    Deque(self).append(a.pos(0));
    return none_ref();
}

Ref deque_popleft(Obj self, Args a) {
    if (a.nkw || a.npos) noargs(a, "deque.popleft");
    return Deque(self).popleft();
}
}  // namespace

// Both the class body and the prelude's other operations use these same
// descriptors. fill_collections sets their owner once the class exists.
void put_deque_methods(Dict* ns) {
    auto put = [&](const char* alias, const char* name, NativeFn fn) {
        Ref method = own(new Builtin(name, fn, Obj{}, Binding::Method));
        dict_set(ns, Obj::of(intern(alias)), method.get());
    };
    put("_d_size", "__len__", deque_len);
    put("_d_append", "append", deque_append);
    put("_d_popleft", "popleft", deque_popleft);
}
}  // namespace bella
