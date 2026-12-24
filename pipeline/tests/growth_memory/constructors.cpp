// RL-1418. Fail one allocation in the runtime itself. Include the implementation
// for its private put_value, so the linker need not extract datetime.o.
#include "datetime.cpp"
#include <cassert>

using namespace bella;

// GNU ld --wrap for operator new(size_t). Fail the requested size, or the next
// allocation after a known one (the namespace before module registration).
static std::size_t fail_size, after_size;
extern "C" void* __real__Znwm(std::size_t);
extern "C" void* __wrap__Znwm(std::size_t size) {
    if (fail_size && (fail_size == size || fail_size == SIZE_MAX)) {
        fail_size = 0;
        throw std::bad_alloc();
    }
    if (after_size && after_size == size) {
        after_size = 0;
        fail_size = SIZE_MAX;
    }
    return __real__Znwm(size);
}

static void failure(ClassObject& c, auto construct) {
    auto refs = c.refs;
    auto left = c.keys->left;
    auto living = containers_alive;
    try {
        construct();
        assert(false);
    } catch (const std::bad_alloc&) {
        assert(!fail_size && !after_size);
        assert(c.refs == refs && c.keys->left == left);
        assert(containers_alive == living);
    }
}

int main() {
    types();
    ClassObject c;
    c.flags &= ~IMMORTAL;
    c.refs = 1;
    c.has_dict = true;
    c.keys = std::make_shared<SharedKeys>();
    c.shadowed.resize(37);
    auto fields = [&](auto construct) {
        fail_size = c.field_count() * sizeof(Obj);
        failure(c, construct);
    };
    fields([&] { DictInstance obj(&c); });
    fields([&] { IntInstance obj(&c, 1); });
    fields([&] { FloatInstance obj(&c, 1); });
    fields([&] { TupleInstance obj(&c); });
    fields([&] { ListInstance obj(&c); });
    fields([&] { SetInstance obj(&c, false); });
    fields([&] { SetInstance obj(&c, true); });
    fields([&] { BytesInstance obj(&c, Kind::Bytes, ""); });
    fields([&] { BytesInstance obj(&c, Kind::ByteArray, ""); });
    fields([&] { StrInstance obj(&c, ""); });
    fields([&] { ComplexInstance obj(&c, 1, 0); });
    fields([&] { Extensible obj(Kind::Zip, types().zip_, &c); });
    fields([&] { Extensible obj(Kind::IOBase, &c, &c, true); });

    // RL-1435. A whole lifetime leaves the count of live containers where it was: a float's or a complex's subclass
    // instance is counted by its final kind, not by its base's.
    auto lifetime = [&](auto construct) {
        auto living = containers_alive;
        construct();
        assert(containers_alive == living);
    };
    lifetime([&] { DictInstance obj(&c); });
    lifetime([&] { IntInstance obj(&c, 1); });
    lifetime([&] { FloatInstance obj(&c, 1); });
    lifetime([&] { TupleInstance obj(&c); });
    lifetime([&] { ListInstance obj(&c); });
    lifetime([&] { SetInstance obj(&c, false); });
    lifetime([&] { SetInstance obj(&c, true); });
    lifetime([&] { BytesInstance obj(&c, Kind::Bytes, ""); });
    lifetime([&] { BytesInstance obj(&c, Kind::ByteArray, ""); });
    lifetime([&] { StrInstance obj(&c, ""); });
    lifetime([&] { ComplexInstance obj(&c, 1, 0); });

    c.shadowed.resize(Instance::MOST_PLACES + 1);
    after_size = sizeof(Instance) + c.field_count() * sizeof(Obj);
    failure(c, [&] { delete new_instance(&c); });

    intern("m");
    assert(all_modules().capacity() == 0);
    for (bool counted : {true, false}) {
        after_size = sizeof(Dict);
        // The fresh dict must have lost its last count too (containers_alive).
        failure(c, [&] { Module m("m", counted); });
    }

    intern("resolution");
    ClassObject owner;
    fail_size = SIZE_MAX;
    failure(c, [&] { put_value(&owner, "resolution", Ref::share(Obj::of(&c))); });
    assert(owner.attrs.items().empty());
}
