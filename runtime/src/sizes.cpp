// The compiled program's own sizes (spec section 2: `sys.getsizeof` values and the `__sizeof__` they are made from are the
// program's own, not CPython's; the author's Questions 35 and 41, both A). An object's size is its struct and the storage it
// owns: a vector's capacity, a string's text past the short-string buffer inside it, a table, and a class's attribute
// storage beside a built-in's data (with the names not promoted, while no __dict__ shows them). The objects it refers to
// are their own, as under CPython. An immediate int occupies its word. types.cpp gives it as object.__sizeof__ and as the
// __sizeof__ of the types CPython gives one of their own; call.cpp's sys.getsizeof adds nothing, the runtime putting no
// header before an object.
#include <unordered_map>
#include <unordered_set>

#include "bella/runtime.hpp"

namespace bella {
std::size_t abc_data_size(const Object* o);       // runtime/src/abc.cpp: _abc_data's struct is its own

namespace {
template <class T> std::size_t heap(const std::vector<T>& v) { return v.capacity() * sizeof(T); }
template <class T> std::size_t heap(const std::optional<std::vector<T>>& v) { return v ? heap(*v) : 0; }
// libstdc++'s short string (up to 15 bytes) is inside the struct; a longer one is its capacity and the NUL on the heap
std::size_t heap(const std::string& s) { return s.capacity() > 15 ? s.capacity() + 1 : 0; }
template <class K, class V> std::size_t heap(const std::unordered_map<K, V>& m) {   // the buckets, and a node for each entry
    return m.bucket_count() * sizeof(void*) + m.size() * (sizeof(std::pair<const K, V>) + sizeof(void*));
}
template <class K> std::size_t heap(const std::unordered_set<K>& m) {
    return m.bucket_count() * sizeof(void*) + m.size() * (sizeof(K) + sizeof(void*));
}
template <class M> std::size_t names(const M& m) {   // its entries in order and its index of them
    return m.size() * (sizeof(std::pair<const Str*, Obj>) + sizeof(std::pair<const Str* const, std::size_t>) + 2 * sizeof(void*));
}
std::size_t table(const DictObject* d) { return heap(d->entries) + heap(d->indices); }
// a class's attribute storage beside a built-in's data: its fields, and the names not promoted while no __dict__ shows them
template <class T> std::size_t cells(const T* o) { return heap(o->fields) + heap(o->order); }
std::size_t cells(const Instance* o) {            // in its block, the places' room with them; the order by name apart
    std::size_t places = o->cells > Instance::MOST_PLACES ? 0 : o->cls->promoted_fields.size();
    return o->cells * sizeof(Obj) + places * sizeof(std::uint16_t) + (o->mixed != nullptr ? sizeof(*o->mixed) + heap(*o->mixed) : 0);
}
template <class T> std::size_t attributes(const T* o) {
    std::size_t n = cells(o);
    if (o->dict != nullptr && !o->exposed()) n += sizeof(DictObject) + table(o->dict);
    return n;
}
// an extensible kind's object: its struct holds the storage, which a program's subclass fills
std::size_t extension(const Object* o) {
    return (o->flags & HAS_ATTRIBUTES) != 0 ? attributes(static_cast<const Extensible*>(o)) : 0;
}
template <class Plain, class WithAttributes, class Storage>
std::size_t either(const Object* o, Storage storage) {   // a built-in kind's struct, or the one a program's subclass makes
    if (o->flags & HAS_ATTRIBUTES) {
        const auto* w = static_cast<const WithAttributes*>(o);
        return sizeof(WithAttributes) + storage(static_cast<const Plain*>(w)) + attributes(w);
    }
    return sizeof(Plain) + storage(static_cast<const Plain*>(o));
}
std::size_t class_size(const ClassObject* c) {
    return sizeof(ClassObject) + heap(c->name) + heap(c->qualname) + heap(c->bases) + heap(c->mro) + heap(c->subclasses)
         + names(c->attrs) + heap(c->slots) + heap(c->promoted) + heap(c->slot_fields) + heap(c->promoted_fields)
         + heap(c->native) + heap(c->native_fields) + heap(c->field_index) + heap(c->hidden) + heap(c->hidden_fields)
         + heap(c->state_index) + heap(c->shadowed) + heap(c->release) + heap(c->untraversed);
}
}  // namespace

std::size_t own_size(Obj v) {
    if (v.is_float_word()) return sizeof(Float);     // what one that is an object has
    if (!v.is_object()) return sizeof(Obj);
    const Object* o = v.object();
    switch (o->kind) {
        case Kind::Str:
            return either<Str, StrInstance>(o, [](const Str* s) { return heap(s->text) + heap(s->units); });
        case Kind::Dict:
            return either<DictObject, DictInstance>(o, [](const DictObject* d) { return table(d); });
        case Kind::Tuple:
            return either<Tuple, TupleInstance>(o, [](const Tuple* t) { return heap(t->items); });
        case Kind::List:
            return either<List, ListInstance>(o, [](const List* l) { return heap(l->items); });
        case Kind::Set:
            return either<SetObject, SetInstance>(o, [](const SetObject* s) { return heap(s->table); });
        case Kind::Bytes:
        case Kind::ByteArray:
            return either<BytesObject, BytesInstance>(o, [](const BytesObject* b) { return heap(b->data); });
        case Kind::Instance: {
            const auto* i = static_cast<const Instance*>(o);
            return sizeof(Instance) + attributes(i);
        }
        case Kind::IntInstance: {
            const auto* i = static_cast<const IntInstance*>(o);
            return sizeof(IntInstance) + heap(i->limbs) + attributes(i);
        }
        case Kind::FloatInstance: return sizeof(FloatInstance) + attributes(static_cast<const FloatInstance*>(o));
        case Kind::ComplexInstance: return sizeof(ComplexInstance) + attributes(static_cast<const ComplexInstance*>(o));
        case Kind::BigInt: return sizeof(BigInt) + heap(static_cast<const BigInt*>(o)->limbs);
        case Kind::Float: return sizeof(Float);
        case Kind::Complex: return sizeof(Complex);
        case Kind::Bool: return sizeof(BoolObject);
        case Kind::Singleton: return sizeof(Singleton);
        case Kind::Class: return class_size(static_cast<const ClassObject*>(o));
        case Kind::Function: return sizeof(Function);
        case Kind::SlotDescriptor: return sizeof(SlotDescriptor);
        case Kind::Marker: return sizeof(Marker);
        case Kind::Cell: return sizeof(Cell);
        case Kind::PyFunction: return sizeof(PyFunction) + heap(static_cast<const PyFunction*>(o)->closure);
        case Kind::Builtin: return sizeof(Builtin) + heap(static_cast<const Builtin*>(o)->name);
        case Kind::Method: return sizeof(Method);
        case Kind::Module: return sizeof(Module);
        case Kind::Range: return sizeof(Range);
        case Kind::Iterator: return sizeof(Iterator);
        case Kind::Traceback: return sizeof(Traceback);
        case Kind::Native: return sizeof(Native);
        case Kind::GetSet: return sizeof(GetSet);
        case Kind::Slice: return sizeof(SliceObject);
        case Kind::Proxy: return sizeof(Proxy);
        case Kind::DictView: return sizeof(DictView);
        case Kind::Super: return sizeof(SuperObject);
        case Kind::LazyImport: return sizeof(LazyImport);
        case Kind::AbcData: return abc_data_size(o);
        case Kind::Poll: case Kind::Epoll: return select_object_size(o);
        case Kind::CodeKind: return sizeof(CodeObject);   // the code's record is the compiled program's, shared by its functions
        case Kind::Frame: return sizeof(FrameObject) + heap(static_cast<const FrameObject*>(o)->values);
        case Kind::CoroutineWrapper: return sizeof(AsyncDriver);
        case Kind::AsyncNext: return sizeof(AsyncSend);
        case Kind::AsyncThrow: return sizeof(AsyncThrow);
        case Kind::ANextAwaitable: return sizeof(ANextAwaitable);
        case Kind::Coroutine: case Kind::AsyncGenerator: case Kind::Generator: {
            const auto* g = static_cast<const Generator*>(o);
            return sizeof(Generator) + heap(g->slots) + heap(g->ints) + heap(g->errors) + heap(g->handled);
        }
        case Kind::CallableIterator: return sizeof(CallableIteratorObject);
        case Kind::Reversed: return sizeof(ReversedObject) + extension(o);
        case Kind::Chain: return sizeof(ChainObject) + extension(o);
        case Kind::Pairwise: return sizeof(PairwiseObject) + extension(o);
        case Kind::Combinations: return sizeof(CombinationsObject) + extension(o) + heap(static_cast<const CombinationsObject*>(o)->indices);
        case Kind::Product: return sizeof(ProductObject) + extension(o) + heap(static_cast<const ProductObject*>(o)->indices);
        case Kind::Permutations: {
            auto* p = static_cast<const PermutationsObject*>(o);
            return sizeof(PermutationsObject) + extension(o) + heap(p->indices) + heap(p->cycles);
        }
        case Kind::Enumerate: return sizeof(EnumerateObject) + extension(o);
        case Kind::Zip: return sizeof(ZipObject) + extension(o);
        case Kind::Map: return sizeof(MapObject) + extension(o);
        case Kind::FilterFalse: case Kind::Filter: return sizeof(FilterObject) + extension(o);
        case Kind::IOBase: return sizeof(IOBaseObject) + extension(o);
        case Kind::StringIO: return sizeof(StringIOObject) + extension(o);
        case Kind::FileIO: return sizeof(FileIOObject) + extension(o);
        case Kind::Buffered: {                   // and its buffer, as _io__Buffered___sizeof___impl counts it
            auto* b = static_cast<const BufferedObject*>(o);
            return sizeof(BufferedObject) + extension(o) + (b->buffer.is_unset() ? 0 : static_cast<std::size_t>(b->buffer_size));
        }
        case Kind::BufferedRWPair: return sizeof(BufferedRWPairObject) + extension(o);
        case Kind::TextIO: return sizeof(TextIOObject) + extension(o);
        case Kind::Socket: return socket_object_size() + extension(o);
        case Kind::NLDecoder: return sizeof(NLDecoderObject) + extension(o);
        case Kind::Delta: return sizeof(DeltaObject) + extension(o);
        case Kind::Date: return sizeof(DateObject) + extension(o);
        case Kind::DateTime: return sizeof(DateTimeObject) + extension(o);
        case Kind::Time: return sizeof(TimeObject) + extension(o);
        case Kind::TZInfo: return sizeof(TZInfoObject) + extension(o);
        case Kind::TimeZone: return sizeof(TimeZoneObject) + extension(o);
        case Kind::KindCount: break;
    }
    throw NotImplemented("the size of an object of the runtime's kind " + std::to_string(static_cast<int>(o->kind)));
}
}  // namespace bella
