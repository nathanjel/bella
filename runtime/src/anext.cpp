// The asynchronous iteration builtins (Python/bltinmodule.c) and the
// default-bearing awaitable (Objects/iterobject.c).
#include "bella/runtime.hpp"

namespace bella {

Ref builtin_aiter(Obj, Args a) {
    onearg(a, "aiter");
    Obj source = a.pos(0);
    Ref it = async_slot(source, BELLA_NAME("__aiter__"));
    if (it.get().is_unset())
        raise_new("TypeError", "'" + name_cut(type_of(source)->name, 200) + "' object is not an async iterable");
    // PyAIter_Check checks for the slot without invoking its descriptor.
    if (type_lookup(type_of(it.get()), BELLA_NAME("__anext__")).is_unset())
        raise_new("TypeError", fully_qualified_name(type_of(source)) + ".__aiter__() must return an async iterator, not " +
                               fully_qualified_name(type_of(it.get())));
    return it;
}

Ref builtin_anext(Obj, Args a) {
    clinic(a, "anext", "anext", 1, 2);
    Ref result = async_slot(a.pos(0), BELLA_NAME("__anext__"));
    if (result.get().is_unset())
        raise_new("TypeError", "'" + name_cut(type_of(a.pos(0))->name, 200) + "' object is not an async iterator");
    if (a.npos == 1) return result;
    return own(new ANextAwaitable(std::move(result), a.pos(1)));
}

namespace {
// anextawaitable_getiter converts anew for every step. A native coroutine
// needs its __await__ wrapper here, even though SEND can drive it directly.
Ref get_iterator(Obj wrapped) {
    Ref it = await_iterator(wrapped, nullptr);
    if (is_kind(it.get(), Kind::Coroutine)) return async_slot(it.get(), BELLA_NAME("__await__"));
    return it;
}

Ref step(Obj self, const Str* method, Args args) {
    auto* proxy = static_cast<ANextAwaitable*>(self.object());
    Ref it = get_iterator(proxy->wrapped.get());
    try {
        if (method == nullptr) {
            Ref value = iternext(it.get());
            if (!is_end(value)) return value;
            // A native iterator may signal exhaustion without an exception.
            Ref stop = invoke(Obj::of(exception_class("StopIteration")), {});
            raise(stop.get());
        }
        Ref fn = getattr(it.get(), method);
        if (!is_callable(fn.get()))
            raise_new("TypeError", "attribute of type '" + name_cut(type_of(fn.get())->name, 200) + "' is not callable");
        return invoke(fn.get(), args);
    } catch (const PyError& e) {
        it = Ref{};
        if (!isinstance(e.exc.get(), exception_class("StopAsyncIteration"))) rethrow(e);
    }
    // _PyGen_SetStopIterationValue: one argument even for None or a tuple.
    throw PyError(invoke(Obj::of(exception_class("StopIteration")), {proxy->fallback.get()}));
}

Ref await_slot(Obj self, Args a) {
    dunder_args(self, a, "__await__", 0);
    return Ref::share(self);
}
Ref iter_slot(Obj self, Args a) {
    dunder_args(self, a, "__iter__", 0);
    return Ref::share(self);
}
Ref next_slot(Obj self, Args a) {
    dunder_args(self, a, "__next__", 0);
    return step(self, nullptr, {});
}
Ref send_m(Obj self, Args a) {
    onearg(a, "anext_awaitable.send");
    // PyObject_CallMethod(..., "O", arg) unpacks a tuple. For throw the
    // tuple is the entire METH_VARARGS argument list, already unpacked.
    if (is_kind(a.pos(0), Kind::Tuple)) {
        const auto& items = static_cast<Tuple*>(a.pos(0).object())->items;
        return step(self, BELLA_NAME("send"), {items.data(), items.size()});
    }
    return step(self, BELLA_NAME("send"), {a.data, 1});
}
Ref throw_m(Obj self, Args a) {
    if (a.nkw) raise_new("TypeError", "throw() takes no keyword arguments");
    return step(self, BELLA_NAME("throw"), {a.data, a.npos});
}
Ref close_m(Obj self, Args a) {
    noargs(a, "anext_awaitable.close");
    return step(self, BELLA_NAME("close"), {});
}
}  // namespace

void init_anext_awaitable() {
    ClassObject* cls = types().anext_awaitable;
    for (auto [name, fn] : std::initializer_list<std::pair<const char*, NativeFn>>{
             {"__await__", await_slot}, {"__iter__", iter_slot}, {"__next__", next_slot},
             {"send", send_m}, {"throw", throw_m}, {"close", close_m}}) {
        auto* method = new Builtin(name, fn, Obj{}, Binding::Method);
        method->owner = cls;
        method->flags |= IMMORTAL;
        cls->attrs.set(intern(name), Obj::of(method));
    }
}
}  // namespace bella
