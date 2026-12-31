// bella/object.hpp -- the object model: values, counting, classes, instance storage and inline
// caches, written from the reference model (refmodel/objects.py), rule for rule (TODO task 3).
//
// Single-threaded first, as task 3 says: plain counters, no atomics. The cycle collector, by trial
// deletion (D-12; the author, 2026-11-14), is written from the model too (runtime/src/gc.cpp), and a
// class is counted and freed when its last reference goes (C-3-12). The design's biased counting
// (design section 3) comes with threads.
//
// What the model states, and this header implements:
//  * Attribute lookup in Python's order: data descriptor on the class (slots are data
//    descriptors), instance storage (promoted inline field or instance dict, or the dict alone
//    once exposed), non-data descriptor or class attribute, __getattr__, AttributeError.
//  * Lookup as a plan chosen before any user code runs, executed once (C-3-09, C-3-10).
//  * Class versions from one process-wide counter, never reissued (review log D-1, C-3-12).
//  * Inline caches: up to N immutable entries per site keyed by version and name; each kind has
//    its validity check; an entry's `found` is BORROWED (RL-20).
//  * Lifetimes (C-9-08): counted objects and dicts; an object dies at zero with CPython 3.15.2's
//    order: finaliser, __slots__ (most-derived class first, each class's sorted), then the instance attributes in the
//    class's shared-keys order (__static_attributes__ in its tuple's order, then first store or attempted
//    delete by any instance); a split dict releases in key order, an ordinary one in insertion
//    order. A store keeps the new value before it releases the old one; a class mutation takes a
//    new version before it releases the old attribute, which is what makes a borrowed `found` safe.
//
// The checking mode (heap().checking) does what the model does on every operation: a cached read
// also runs the generic lookup and the two plans must agree (ModelError otherwise), and a death
// that an entry a live class still validates names is a ModelError. heap().quarantine keeps dead
// objects' memory so that a read through a stale pointer is caught instead of undefined.
// runtime/tests/object_differential.py runs this header against CPython and the model.
#pragma once
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstring>
#include <functional>
#include <memory>
#include <optional>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#if defined(BELLA_CHECK_RELEASE_PLAN) || defined(BELLA_CHECK_GC_WALK)
#include <cstdio>
#include <cstdlib>
#endif
#include <new>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

namespace bella {

struct AttributeError : std::runtime_error {
    using std::runtime_error::runtime_error;
};
struct TypeError : std::runtime_error {
    using std::runtime_error::runtime_error;
};
struct ModelError : std::logic_error {         // an invariant of the model failed (the checking mode)
    using std::logic_error::logic_error;
};

struct Object;
struct ClassObject;
struct Str;
struct DictObject;
struct Instance;
struct Site;

// ---- Obj: a tagged word: a 63-bit integer immediate (value << 1 | 1), an exact float of ordinary size (below), an Object*, or
// Unset (0) ----
// A float in the word (phase 2.5; the author, 2026-12-20, and the default since Question 97 of 2026-12-21; a build given
// -DBELLA_FLOAT_WORDS=0 is without, every float an object): 0.0, and every float
// whose exponent's three high bits are 011 or 100, so of about 1e-77 to 1e77 in size. Its bits rotated by three, the two that say
// which of the two it is are left out (the bit above them tells) and make room for the tag, 10, which no pointer has (an object is
// aligned to eight) and no int (its low bit is 1). Nothing is lost. Every other float is an object, as before: -0.0, the
// infinities and the NaNs among them, so a NaN keeps the identity a dict finds it by. An exact float that fits is never an object
// (float_ref makes each), so two of one value are one object to `is` (D-03)
#ifndef BELLA_FLOAT_WORDS
#define BELLA_FLOAT_WORDS 1
#endif
[[noreturn]] void float_word_misread(bool as_int = false);   // the checking mode's (BELLA_CHECK_WORDS): such a word taken for a
                                                              // pointer, or anything but an immediate taken for an int
class Obj {
    std::uintptr_t w_ = 0;
    constexpr explicit Obj(std::uintptr_t w) : w_(w) {}
public:
    constexpr Obj() = default;                                         // Unset: an empty slot or field
    static constexpr Obj unset() { return Obj{}; }
    static constexpr Obj small(std::int64_t v) { return Obj{(static_cast<std::uintptr_t>(v) << 1) | 1u}; }
    static Obj of(const Object* p) { return Obj{reinterpret_cast<std::uintptr_t>(p)}; }
    constexpr bool is_unset() const { return w_ == 0; }
    constexpr bool is_small() const { return (w_ & 1u) != 0; }
    constexpr bool is_object() const { return w_ != 0 && (w_ & (BELLA_FLOAT_WORDS ? 3u : 1u)) == 0; }
    constexpr std::int64_t small_value() const {
#ifdef BELLA_CHECK_WORDS
        if (!is_small()) float_word_misread(true);
#endif
        return static_cast<std::int64_t>(w_) >> 1;
    }
    Object* object() const {
#ifdef BELLA_CHECK_WORDS
        if (is_float_word()) float_word_misread();
#endif
        return reinterpret_cast<Object*>(w_);
    }
    static constexpr std::uintptr_t FLOAT_ZERO = 0x8000000000000002u;   // 0.0's word, which is also what 0x3000000000000000's would be
    constexpr bool is_float_word() const { return BELLA_FLOAT_WORDS && (w_ & 3u) == 2; }
    static constexpr bool float_fits(double v) {
        const auto bits = std::bit_cast<std::uint64_t>(v);
        const unsigned high = static_cast<unsigned>(bits >> 60) & 7u;
        return BELLA_FLOAT_WORDS && (((high == 3 || high == 4) && bits != 0x3000000000000000u) || bits == 0);
    }
    static constexpr Obj float_word(double v) {  // of one that fits
        const auto bits = std::bit_cast<std::uint64_t>(v);
        return Obj{bits == 0 ? FLOAT_ZERO : (std::rotl(bits, 3) & ~std::uintptr_t{3}) | 2u};
    }
    constexpr double word_float() const {
        if (w_ == FLOAT_ZERO) [[unlikely]] return 0.0;
        return std::bit_cast<double>(std::rotr((2 - (w_ >> 63)) | (w_ & ~std::uintptr_t{3}), 3));
    }
    constexpr std::uintptr_t word() const { return w_; }
    friend constexpr bool operator==(Obj, Obj) = default;
};

// ---- the header: no virtual functions; a dying object is dispatched on its kind ----
enum class Kind : std::uint8_t {
    Str, Dict, Class, Instance, Function, SlotDescriptor, Marker,
    // the runtime's own objects (bella/runtime.hpp): their deaths go through destroyer(kind)
    Singleton, Bool, BigInt, Float, Tuple, List, Cell, PyFunction, Builtin, Method, Module,
    Range, Iterator, Traceback, Native, GetSet, Slice, Proxy, Set, DictView, Super, IntInstance, FloatInstance, Complex, ComplexInstance, Generator, LazyImport, AbcData, Bytes, ByteArray, CodeKind, Frame,
    CallableIterator,
    Socket,                                      // _socket.socket and subclasses
    Poll, Epoll,                                  // selectmodule.c: final types with only native descriptors
    // the runtime's own objects whose types a program's class may derive from (extensible_kind): their structs derive from Extensible
    Reversed, Enumerate, Zip, Map, Filter,
    Product, Permutations, Combinations, Chain, Pairwise, FilterFalse,
    IOBase,                                      // _io's base classes and every class that derives from them (D15)
    StringIO,                                    // _io.StringIO and its subclasses (D15)
    FileIO,                                      // _io.FileIO and its subclasses (D15)
    Buffered,                                    // _io.BufferedReader, BufferedWriter, BufferedRandom and their subclasses (D15)
    BufferedRWPair,                              // _io.BufferedRWPair and its subclasses (D15)
    TextIO,                                      // _io.TextIOWrapper and its subclasses (D15)
    NLDecoder,                                   // _io.IncrementalNewlineDecoder and its subclasses (D15)
    Delta, Date, DateTime, Time, TZInfo, TimeZone,   // _datetime's types and their subclasses (B3; runtime/src/datetime.cpp)
    Coroutine, AsyncGenerator, CoroutineWrapper, AsyncNext, AsyncThrow, ANextAwaitable,
    KindCount
};
// A kind whose type a program's class may derive from, as a C type with Py_TPFLAGS_BASETYPE (D14, the author's A of 2026-12-06):
// its struct derives from Extensible, and one path of the header's serves its subclasses' objects (their attribute storage
// beside the kind's data: subtype_dealloc, subtype_traverse, subtype_clear, the finaliser), whatever the kind
constexpr bool extensible_kind(Kind kind) {
    switch (kind) {
        case Kind::Reversed: case Kind::Enumerate: case Kind::Zip: case Kind::Map: case Kind::Filter: case Kind::IOBase: case Kind::StringIO:
        case Kind::Product: case Kind::Permutations: case Kind::Combinations: case Kind::Chain: case Kind::Pairwise: case Kind::FilterFalse:
        case Kind::Socket: case Kind::FileIO: case Kind::Buffered: case Kind::BufferedRWPair: case Kind::TextIO: case Kind::NLDecoder:
        case Kind::Delta: case Kind::Date: case Kind::DateTime: case Kind::Time: case Kind::TZInfo: case Kind::TimeZone:
            return true;
        default:
            return false;
    }
}
// HAS_ATTRIBUTES: an object of a built-in kind whose class is a subclass of the program's, with that
// class's attribute storage beside the built-in's data (DictInstance)
enum Flag : std::uint16_t { IMMORTAL = 1u << 0, DEAD = 1u << 1, DICT_EXPOSED = 1u << 2, HAS_ATTRIBUTES = 1u << 3, FINALIZED = 1u << 4, FROZEN_DICT = 1u << 5, HAS_WEAKREFS = 1u << 6, WEAK_REFERENCE = 1u << 7, DICT_DROPPED = 1u << 8,
                            PUT_OFF = 1u << 9,     // its count is 0 and its dealloc waits for room on the native stack (detail::dealloc_or_later)
                            BUFFERED = 1u << 10,   // a candidate root of the cycle collector: in its buffer, once (detail::possible_root)
                            TOMBSTONE = 1u << 11,  // what is left of an object that died while buffered: its header, freed when the buffer is walked
                            LISTED = 1u << 12,     // in one of a running collection's lists, which it leaves when it dies
                            GC_GRAY = 1u << 13,    // trial deletion: marked, and reached from outside (a marked object left without black is white)
                            GC_BLACK = 1u << 14,
                            GC_EXTERNAL = 1u << 15 }; // a counted dict held by the interpreter for its lifetime (still buffered)

// The kinds the cycle collector tracks: an object that can hold others (Py_TPFLAGS_HAVE_GC). A plain number, text or code object
// holds nothing that dies with it; an object of a built-in kind with a class's attribute storage beside its data (HAS_ATTRIBUTES)
// is tracked too (detail::holds_others).
constexpr bool container_kind(Kind kind) {
    switch (kind) {
        case Kind::Str: case Kind::Singleton: case Kind::Bool: case Kind::BigInt: case Kind::Float: case Kind::Range:
        case Kind::Complex: case Kind::Bytes: case Kind::ByteArray: case Kind::CodeKind: case Kind::Marker:
        case Kind::Poll: case Kind::Epoll:
            return false;
        default:
            return true;
    }
}
// How many objects of the tracked kinds live: the quarter rule of the collector's schedule reads it after a collection.
inline constinit std::size_t containers_alive = 0;

struct Object {
    ClassObject* cls = nullptr;
    std::uint32_t refs = 0;          // single-threaded count; biased counting comes with threads
    std::uint16_t flags = 0;
    Kind kind;
    explicit Object(Kind k) : kind(k) {
        if (container_kind(k)) ++containers_alive;
    }
    ~Object() {
        if (container_kind(kind)) --containers_alive;
    }
    Object(const Object&) = delete;
    Object& operator=(const Object&) = delete;
    bool alive() const { return (flags & DEAD) == 0; }
};

// ---- the heap: what the checks see (live classes validate entries; sites hold them) ----
// A weak reference (RefWeak, Objects/weakrefobject.c): the record of an object flagged WEAK_REFERENCE.
// Any object can be one, so that a class of the runtime's can present it, with a subclass's storage
// or without. The lists are off to the side: the header has no room for one, and few objects have any.
enum class WeakKind : std::uint8_t { BasicRef, BasicProxy, Other };
struct WeakRecord {
    Object* holder;                             // the reference object; it has its own count
    Object* target;                             // not counted; null once the target has died
    std::uintptr_t callback;                    // an Obj's word, owned; 0: none or already taken
    WeakKind kind;
};
struct Heap {
    std::vector<ClassObject*> classes;          // live classes
    std::vector<Site*> sites;
    bool checking = false;
    bool quarantine = false;
    std::vector<Object*> graveyard;             // quarantined dead objects
    std::function<void(Object*)> on_death;      // called as an object dies, after its finaliser
    std::unordered_map<const Object*, std::vector<WeakRecord*>> weak_lists;   // a target's, in CPython's order
    std::unordered_map<const Object*, WeakRecord*> weak_records;              // a holder's
};
inline Heap& heap() {
    static Heap h;
    return h;
}

void dealloc(Object* o);

// The runtime registers how each of its kinds dies (releases what it holds, in CPython's order,
// then frees itself); the object model's own kinds die in dealloc below.
using Destroyer = void (*)(Object*);
inline Destroyer& destroyer(Kind k) {
    static Destroyer table[static_cast<std::size_t>(Kind::KindCount)] = {};
    return table[static_cast<std::size_t>(k)];
}
// What a kind's dealloc does before the finaliser runs at the death, where CPython's does something there (fileio_dealloc,
// buffered_dealloc and textiowrapper_dealloc set `finalizing` before _PyIOBase_finalize, RL-1180); none for most kinds
using DeallocStart = void (*)(Object*);
inline DeallocStart& dealloc_start(Kind k) {
    static DeallocStart table[static_cast<std::size_t>(Kind::KindCount)] = {};
    return table[static_cast<std::size_t>(k)];
}

inline void incref(Object* o) {
    if (o->flags & IMMORTAL) return;
    if (o->flags & DEAD) throw ModelError("a reference to a dead object was taken");
    ++o->refs;
}

// ---- the native stack (RL-624; Heap.margin, _dealloc in the model; _Py_Dealloc, _Py_RecursionLimit_GetMargin in CPython) ----
// An object dies inside the dealloc of what held it, so a chain of objects is a chain of deallocs on the native stack, as
// long as the chain: a linked list of some tens of thousands of nodes would not fit. CPython (3.14 and later) looks at the
// stack pointer in _Py_Dealloc: where the margin above the stack's soft limit is nearly used (less than 2 of its units of
// 16 KiB) an object that can hold others is put off, nothing of it run, and a dealloc that ends with room again (4 units
// or more) lets everything put off go, the last first, from there. Below that depth nothing changes: the order is the
// nesting's. The bounds are the thread's, measured when the program starts (measure_native_stack, runtime/src/core.cpp); a
// program of the object model's own tests has none and is never short, unless it says how many deallocs fit (`room`), which
// is the model's `stack_room` and what the lockstep test sets on both sides.
namespace detail {
struct StackWatch {
    const char* soft_limit = nullptr;            // below it a recursion of the runtime's own raises RecursionError (check_native_stack)
    const char* deposit_below = nullptr;         // the soft limit and 2 units: a margin of less than 2
    const char* destroy_from = nullptr;          // the soft limit and 4 units: a margin of 4 or more
    const char* segment_below = nullptr;         // a Python call whose frame starts below it runs on a new segment (run_on_segment)
    int room = -1;                               // the tests': how many deallocs fit inside one another; -1: the stack says
    int depth = 0;                               // deallocs in flight, counted under `room` only
    std::uint32_t later = 0;                     // how many are put off
};
inline constinit StackWatch stack_watch = {};
inline std::vector<Object*>& put_off() {         // the last put there is the first to go (tstate->delete_later)
    static std::vector<Object*> list;
    return list;
}
inline bool holds_others(Kind kind, std::uint16_t flags) {   // Py_TPFLAGS_HAVE_GC: a plain number, text or code object holds nothing that dies with it
    return (flags & HAS_ATTRIBUTES) != 0 || container_kind(kind);
}
inline void deposit(Object* o) {                 // _PyTrash_thread_deposit_object
    o->flags |= PUT_OFF;
    put_off().push_back(o);
    ++stack_watch.later;
}
inline void destroy_later() {                    // _PyTrash_thread_destroy_chain: each from here, which may put more off
    StackWatch& w = stack_watch;
    while (w.later != 0) {
        Object* o = put_off().back();
        put_off().pop_back();
        --w.later;
        o->flags &= static_cast<std::uint16_t>(~PUT_OFF);
        if (w.room >= 0) ++w.depth;
        dealloc(o);
        if (w.room >= 0) --w.depth;
    }
}
[[gnu::noinline]] inline void dealloc_counted(Object* o) {   // the same two tests on the tests' count of deallocs in flight
    StackWatch& w = stack_watch;
    int margin = w.room - w.depth;
    bool holds = holds_others(o->kind, o->flags);
    if (margin < 2 && holds) return deposit(o);
    ++w.depth;
    dealloc(o);
    --w.depth;
    if (w.later != 0 && margin >= 4 && holds) destroy_later();
}
// Not inlined (D5, 2026-12-04): decref inlines everywhere, and with this inside it every release paid for a body built
// around the rarest case (the stack's mark, the deposit): the sort row ran 9 per cent slower when the runtime's own copies
// of decref won the link. Out of line, as possible_root is, a release that keeps its object is a test and a decrement.
[[gnu::noinline]] inline void dealloc_or_later(Object* o) {        // _Py_Dealloc
    StackWatch& w = stack_watch;
    if (w.room >= 0) [[unlikely]] return dealloc_counted(o);
    const char* here = static_cast<const char*>(__builtin_frame_address(0));
    Kind kind = o->kind;
    std::uint16_t flags = o->flags;
    if (here < w.deposit_below && holds_others(kind, flags)) [[unlikely]] return deposit(o);
    dealloc(o);
    if (w.later != 0 && here >= w.destroy_from && holds_others(kind, flags)) [[unlikely]] destroy_later();
}
}  // namespace detail

// ---- the cycle collector's buffer (refmodel/objects.py GcState; trial deletion over candidate roots, the author's decision of
// 2026-11-14). A release that leaves a tracked object's count above nought makes it a candidate root, once, at the end of the
// buffer: only such an object can have become the way into a group that nothing outside holds. A collection takes them all
// (detail::collect, below). The header has no room for an object's place in the buffer, so one that dies while buffered is
// destroyed then and there, as any other is, and what is left of it, its header as a TOMBSTONE, is freed when the buffer is
// walked next, or compacted once half of it is tombstones. A collection's own lists name objects too (LISTED), which leave
// them as they die. ----
namespace detail {
struct GcList {                                  // one of a collection's lists (a ring of PyGC_Head in gc.c): its objects in order
    std::vector<Object*> items;                  // nullptr: one that left
    std::size_t first_at = 0, size = 0;
};
struct Collector {
    std::vector<Object*> candidates;             // in the order buffered
    std::size_t tombstones = 0;                  // among the candidates
    std::int64_t thresholds[3] = {2000, 10, 10}; // gc.get_threshold(): the first is the buffer's size; the others are kept
    bool enabled = true, collecting = false, scheduled = false;   // scheduled: a collection at the next look
    std::size_t alive_after = 0;                 // tracked objects after the last collection: the quarter rule
    std::int64_t collections = 0, collected = 0; // gc.get_stats()'s numbers, the runtime's own
    std::int64_t candidates_total = 0;           // and its candidates and the time taken, summed (gc.cpp's run_collection)
    double duration_total = 0.0;
    std::unordered_map<const Object*, std::pair<GcList*, std::size_t>> where;   // a LISTED object's list and place
    volatile int* breaker = nullptr;             // the runtime's eval breaker word: set with `scheduled` (_Py_ScheduleGC)
    int finalizing = 0;                          // a finaliser of the collection's pass is running (a prelude's iobase_finalize asks)
    // gc's debugging flags, read where gc.c reads them (RL-910): the module's word, and what saves an object to gc.garbage
    const int* debug = nullptr;
    void (*save_garbage)(Object*) = nullptr;
    void (*debug_refuse)(const char*) = nullptr;
    std::size_t roots = 0;                       // the last collection's roots: gc.callbacks' "candidates"
};
inline Collector& collector() {
    static Collector c;
    return c;
}
inline void free_tombstone(Object* o) {
    o->~Object();
    ::operator delete(static_cast<void*>(o));
}
inline void compact_buffer() {                   // the tombstones go, the candidates keep their order
    Collector& c = collector();
    std::size_t kept = 0;
    for (Object* o : c.candidates) {
        if (o->flags & TOMBSTONE) free_tombstone(o);
        else c.candidates[kept++] = o;
    }
    c.candidates.resize(kept);
    c.tombstones = 0;
}
[[gnu::noinline]] inline void possible_root(Object* o) {
    if (o->flags & (DEAD | PUT_OFF)) return;     // dying: not a root
    o->flags |= BUFFERED;
    Collector& c = collector();
    c.candidates.push_back(o);
    std::size_t live = c.candidates.size() - c.tombstones;
    if (c.enabled && c.thresholds[0] > 0 && !c.collecting && live > static_cast<std::size_t>(c.thresholds[0]) && 4 * live > c.alive_after) {
        c.scheduled = true;
        if (c.breaker != nullptr) *c.breaker = 1;
    }
}
inline void released_above_nought(Object* o) {   // a count lowered by hand (a finaliser's own, after it revived the object)
    if (!(o->flags & BUFFERED) && holds_others(o->kind, o->flags)) possible_root(o);
}
inline void unlist(Object* o) {                  // out of the collection's list that holds it
    Collector& c = collector();
    auto it = c.where.find(o);
    if (it == c.where.end()) return;
    auto [list, at] = it->second;
    c.where.erase(it);
    list->items[at] = nullptr;
    --list->size;
    o->flags &= static_cast<std::uint16_t>(~LISTED);
}
inline void release_type(ClassObject* c);     // below ClassObject: a counted class let go of
// The end of an object's memory: what the buffer names past its last eight is left as a tombstone, its destructor run now as
// any other's. Then its class is let go of, which a class a program made counts (subtype_dealloc: the type last, after the
// memory; RefObject.dealloc).
// The class's release is a plain call on the common path, so that the function stays small where it is inlined; only the
// buffered path, whose compaction can throw, holds it in a guard
// A dying candidate leaves the buffer at once when it is among the last eight (the model's buffer forgets a dying object; the
// header has no room for its place): an object buffered by the release just before its death is found there, as a class's
// call's instance is, buffered when its __init__ lets go of it (the methods row's exact steps, Question 90's 2 C). The others
// keep their order; what the buffer counts (its size less its tombstones) is the same as with a tombstone
inline bool unbuffer_recent(Object* o) {
    Collector& c = collector();
    std::size_t n = c.candidates.size();
    std::size_t stop = n > 8 ? n - 8 : 0;
    for (std::size_t i = n; i > stop; --i)
        if (c.candidates[i - 1] == o) {
            c.candidates.erase(c.candidates.begin() + static_cast<std::ptrdiff_t>(i - 1));
            o->flags &= static_cast<std::uint16_t>(~BUFFERED);
            return true;
        }
    return false;
}
template <class T>
inline void free_object(T* o) {
    ClassObject* type = o->cls;
    if (o->flags & LISTED) [[unlikely]] unlist(o);
    if (o->flags & BUFFERED) [[unlikely]] {
        if (unbuffer_recent(o)) {
            delete o;
            release_type(type);
            return;
        }
        struct Last {
            ClassObject* type;
            ~Last() { release_type(type); }
        } last{type};
        o->~T();
        Object* tomb = new (static_cast<void*>(o)) Object(Kind::Marker);
        tomb->flags = DEAD | BUFFERED | TOMBSTONE;
        Collector& c = collector();
        ++c.tombstones;
        if (c.tombstones > 4096 && 2 * c.tombstones > c.candidates.size()) compact_buffer();
        return;
    }
    delete o;
    release_type(type);
}
}  // namespace detail

inline void decref(Object* o) {
    if (o->flags & IMMORTAL) return;
    if (o->refs == 0) throw ModelError("an object released more often than it was held");
    if (--o->refs == 0) detail::dealloc_or_later(o);
    else if (!(o->flags & BUFFERED) && detail::holds_others(o->kind, o->flags)) [[unlikely]] detail::possible_root(o);
}
inline void incref(Obj v) {
    if (v.is_object()) incref(v.object());
}
inline void decref(Obj v) {
    if (v.is_object()) decref(v.object());
}
// A reference let go of where a container just took one to the same object and is itself held by something else (a display's
// temporaries, an append's value): nothing is cut off, so it makes no candidate for the collector; whatever lets go of the
// object next is a whole decref (refmodel release_held, refmodel/collector.py; Question 95's H)
inline void release_held(Object* o) {
    if (o->flags & IMMORTAL) return;
    if (o->refs > 1) [[likely]] --o->refs;
    else decref(o);
}

// The two counts with their common paths inline, for the handles of typed bodies (rt::Owned, rt::Param): an immortal object costs
// a test, one that stays alive and is no new candidate for the collector an add besides, and the last reference goes straight to
// the death. What is left (a new candidate, a count already nought, a dead object) is the whole function's, out of line
[[gnu::noinline, gnu::flatten]] inline void incref_rare(Object* o) { incref(o); }
[[gnu::noinline, gnu::flatten]] inline void decref_rare(Object* o) { decref(o); }
[[gnu::always_inline]] inline void incref_here(Obj v) {
    if (!v.is_object()) return;
    Object* o = v.object();
    if (o->flags & (IMMORTAL | DEAD)) {
        if (!(o->flags & IMMORTAL)) [[unlikely]] incref_rare(o);
        return;
    }
    ++o->refs;
}
[[gnu::always_inline]] inline void decref_here(Obj v) {
    if (!v.is_object()) return;
    Object* o = v.object();
    if (o->flags & IMMORTAL) return;
    if (o->refs == 1) {
        o->refs = 0;
        return detail::dealloc_or_later(o);
    }
    if (o->refs != 0 && ((o->flags & BUFFERED) || !detail::holds_others(o->kind, o->flags))) [[likely]] {
        --o->refs;
        return;
    }
    decref_rare(o);
}

// An owning handle for a value: the caller's reference to what an operation returns.
// In a program's own units (BELLA_COUNTS_HERE, which pipeline/build.py's PROGRAM_FLAGS define; phase 2.5) its two counts are
// the in-place ones, incref_here and decref_here: the same counts in the same order, as a typed body's handles have had since
// Question 94. GCC inlines a handle's end at no level (decref is too large for it), so a general body's every load and every
// temporary's end was a call into a call, most of them for what has no count: an int, a float in the word, a bool, an empty
// handle at its scope's end. In place, the float and int loops of phase 2.5 took half the time (collatz 18.1 to 7.6 ms, mandel
// 40.8 to 23.4, sieve 16.9 to 10.2). In every unit they made the text 92 per cent larger (a test and a call alone, 42), for
// no more speed: the runtime, the preludes and the library hold a million handles, a program few. The three members have
// names of their own there (abi_tag), so no unit takes one form for the other
#ifdef BELLA_COUNTS_HERE
#define BELLA_HERE [[gnu::always_inline, gnu::abi_tag("here")]]
#endif
class Ref {
    Obj v_;
public:
    Ref() = default;
    static Ref steal(Obj v) { Ref r; r.v_ = v; return r; }       // takes a reference already counted
#ifdef BELLA_COUNTS_HERE
    BELLA_HERE static Ref share(Obj v) { incref_here(v); return steal(v); }
    BELLA_HERE Ref(const Ref& o) : v_(o.v_) { incref_here(v_); }
#else
    static Ref share(Obj v) { incref(v); return steal(v); }
    Ref(const Ref& o) : v_(o.v_) { incref(v_); }
#endif
    Ref(Ref&& o) noexcept : v_(std::exchange(o.v_, Obj{})) {}
    Ref& operator=(Ref o) noexcept { std::swap(v_, o.v_); return *this; }
#ifdef BELLA_COUNTS_HERE
    BELLA_HERE ~Ref() { decref_here(v_); }
#else
    ~Ref() { if (v_.is_object()) decref(v_); }
#endif
    Obj get() const { return v_; }
    Obj release() { return std::exchange(v_, Obj{}); }
};

ClassObject* builtin_class(const char* name);
// A built-in class asked for where objects are made (each str, each dict): found once at each place, its pointer being the
// class's for the program's whole run (RL-1087's cost: a lookup by a std::string made at every object)
#define BELLA_CLASS(lit) ([]() -> ::bella::ClassObject* { static ::bella::ClassObject* const bella_class = ::bella::builtin_class(lit); return bella_class; }())

// ---- strings: interned, immortal (attribute names) ----
// ---- str: PEP 393 storage (spec decision 3, D-13): Latin-1, UCS-2 or UCS-4 code units per string,
// O(1) indexing; `text` is the UTF-8 copy (lone surrogates in the generalised form, as CPython's
// "surrogatepass"), which names, messages and output use. Interned strings are immortal. ----
struct Str : Object {
    std::string text;                 // UTF-8
    std::string units;                // `width` bytes per code point, little-endian; empty for an ASCII text, its own units (D3)
    std::size_t length = 0;           // code points
    std::uint8_t width = 1;           // PEP 393 kind: 1, 2 or 4
    bool ascii = true;
    mutable std::int64_t hash = -1;   // -1: not computed yet (as CPython's)
    explicit Str(std::string utf8, bool immortal = true) : Object(Kind::Str), text(std::move(utf8)) {
        cls = BELLA_CLASS("str");
        if (immortal) flags |= IMMORTAL;
        index();
    }
    Str(std::u32string_view cps, bool immortal) : Object(Kind::Str) {
        cls = BELLA_CLASS("str");
        if (immortal) flags |= IMMORTAL;
        for (char32_t c : cps) append_utf8(text, c);
        index();
    }
    // a text known to be ASCII, made for a new counted str (the concatenation of two ASCII strs): its index without a scan
    struct AsciiText {};
    Str(std::string utf8, AsciiText) : Object(Kind::Str), text(std::move(utf8)) {
        cls = BELLA_CLASS("str");
        length = text.size();
    }
    // the same, its text written in place from one or two ASCII pieces (a concatenation, an int's digits): no text made
    // elsewhere and moved in
    Str(AsciiText, std::string_view a, std::string_view b = {}) : Object(Kind::Str) {
        cls = BELLA_CLASS("str");
        text.resize_and_overwrite(a.size() + b.size(), [&](char* p, std::size_t n) {
            std::memcpy(p, a.data(), a.size());
            std::memcpy(p + a.size(), b.data(), b.size());
            return n;
        });
        length = text.size();
    }
    std::string_view code_units() const { return ascii ? std::string_view(text) : std::string_view(units); }   // PyUnicode_DATA
    char32_t at(std::size_t i) const {
        switch (width) {
            case 1: return static_cast<unsigned char>(ascii ? text[i] : units[i]);
            case 2: return static_cast<char32_t>(static_cast<unsigned char>(units[2 * i]) |
                                                 static_cast<unsigned char>(units[2 * i + 1]) << 8);
            default: {
                char32_t c = 0;
                for (int k = 3; k >= 0; --k) c = (c << 8) | static_cast<unsigned char>(units[4 * i + k]);
                return c;
            }
        }
    }
    static void append_utf8(std::string& out, char32_t c) {
        if (c < 0x80) out += static_cast<char>(c);
        else if (c < 0x800) { out += static_cast<char>(0xC0 | (c >> 6)); out += static_cast<char>(0x80 | (c & 0x3F)); }
        else if (c < 0x10000) {
            out += static_cast<char>(0xE0 | (c >> 12)); out += static_cast<char>(0x80 | ((c >> 6) & 0x3F));
            out += static_cast<char>(0x80 | (c & 0x3F));
        } else {
            out += static_cast<char>(0xF0 | (c >> 18)); out += static_cast<char>(0x80 | ((c >> 12) & 0x3F));
            out += static_cast<char>(0x80 | ((c >> 6) & 0x3F)); out += static_cast<char>(0x80 | (c & 0x3F));
        }
    }
private:
    // each code point of the UTF-8, to `each`
    template <class F>
    void decode(F&& each) const {
        for (std::size_t i = 0; i < text.size();) {
            auto b = static_cast<unsigned char>(text[i]);
            int n = b < 0x80 ? 1 : b < 0xE0 ? 2 : b < 0xF0 ? 3 : 4;
            char32_t c = n == 1 ? b : n == 2 ? (b & 0x1F) : n == 3 ? (b & 0x0F) : (b & 0x07);
            for (int k = 1; k < n && i + k < text.size(); ++k) c = (c << 6) | (static_cast<unsigned char>(text[i + k]) & 0x3F);
            each(c);
            i += n;
        }
    }
    // The count and the width, then the units, read from the UTF-8 twice and kept nowhere else: an ASCII text, most of a
    // program's and all of the start's names, is its own units, found by one look at its bytes and not copied (review F48,
    // RL-1087: a u32string of every string made was 15% of a start's instructions; D3 of docs/phase2-work-list.md: the copy
    // doubled the bytes a str is made of, which a repr of deep nesting makes again at each level)
    // every byte below 0x80, tested 32 at a time: a byte at a time it was most of a long text's making, and a loop whose speed
    // depended on where the linker put it (D3)
    static bool all_ascii(std::string_view t) {
        constexpr std::uint64_t HIGH = 0x8080808080808080ull;
        const char* p = t.data();
        std::size_t n = t.size(), i = 0;
        for (; i + 32 <= n; i += 32) {
            std::uint64_t w[4];
            std::memcpy(w, p + i, sizeof w);
            if ((w[0] | w[1] | w[2] | w[3]) & HIGH) return false;
        }
        for (; i + 8 <= n; i += 8) {
            std::uint64_t w;
            std::memcpy(&w, p + i, sizeof w);
            if (w & HIGH) return false;
        }
        for (; i < n; ++i)
            if (static_cast<unsigned char>(p[i]) >= 0x80) return false;
        return true;
    }
    void index() {
        if (all_ascii(text)) {
            length = text.size();
            ascii = true;
            width = 1;
            return;
        }
        std::size_t count = 0;
        char32_t top = 0;
        decode([&](char32_t c) {
            ++count;
            top = std::max(top, c);
        });
        length = count;
        ascii = top < 0x80;
        width = top < 0x100 ? 1 : top < 0x10000 ? 2 : 4;
        if (ascii) return;
        units.reserve(length * width);
        decode([&](char32_t c) {
            for (int k = 0; k < width; ++k) units += static_cast<char>((c >> (8 * k)) & 0xFF);
        });
    }
};
// Interned names never leave the table. An empty bucket ends the probe, and a
// miss already tells us where to insert. Only the owning pointers move on growth:
// class dictionaries and type cache entries keep the same Str addresses.
inline const Str* intern(std::string_view s) {
    struct Table {
        std::vector<std::unique_ptr<Str>> slots;
        std::size_t used = 0;
        Table() : slots(32768) {}                // power of two, room for the startup names including qualified names

        void grow() {
            std::vector<std::unique_ptr<Str>> larger(slots.size() * 2);
            const auto mask = larger.size() - 1;
            for (auto& name : slots) {
                if (!name) continue;
                auto i = std::hash<std::string_view>{}(name->text) & mask;
                while (larger[i]) i = (i + 1) & mask;
                larger[i] = std::move(name);
            }
            slots.swap(larger);
        }
    };
    static Table table;
    const auto mask = table.slots.size() - 1;
    auto i = std::hash<std::string_view>{}(s) & mask;
    while (const Str* name = table.slots[i].get()) {
        if (name->text == s) return name;
        i = (i + 1) & mask;
    }
    auto name = std::make_unique<Str>(std::string(s));
    const Str* result = name.get();
    table.slots[i] = std::move(name);
    if (++table.used * 3 >= table.slots.size() * 2) table.grow();
    return result;
}
// The interned str of a string literal, looked up once at each place the literal is written: a name the runtime asks for on a
// hot path (`__getattr__` at every attribute lookup, `__new__` and `__init__` at every instance made) is no hash of its text
// each time. Only a literal compiles here ("" lit); a name in a variable goes through intern
#define BELLA_NAME(lit) ([]() -> const ::bella::Str* { static const ::bella::Str* const bella_name = ::bella::intern("" lit); return bella_name; }())

// ---- an insertion-ordered map from interned names to values (counts are the owner's business) ----
class NameMap {
    std::vector<std::pair<const Str*, Obj>> entries_;          // nullptr key: a deleted entry
    std::unordered_map<const Str*, std::size_t> index_;
public:
    void reserve(std::size_t n) {
        entries_.reserve(n);
        index_.reserve(n);
    }
    const Obj* find(const Str* k) const {
        auto it = index_.find(k);
        return it == index_.end() ? nullptr : &entries_[it->second].second;
    }
    bool contains(const Str* k) const { return index_.contains(k); }
    // Stores v; returns the value it replaced (Unset if the name is new, which goes to the end).
    Obj set(const Str* k, Obj v) {
        auto [it, added] = index_.try_emplace(k, entries_.size());   // one probe: the name's place, or the entry it has
        if (!added) return std::exchange(entries_[it->second].second, v);
        try {
            entries_.emplace_back(k, v);
        } catch (...) {
            index_.erase(k);
            throw;
        }
        return Obj{};
    }
    // Removes k; returns its value, Unset if absent.
    Obj pop(const Str* k) {
        auto it = index_.find(k);
        if (it == index_.end()) return Obj{};
        auto& e = entries_[it->second];
        Obj v = e.second;
        e = {nullptr, Obj{}};
        index_.erase(it);
        return v;
    }
    std::vector<std::pair<const Str*, Obj>> items() const {
        // Still a snapshot: an earlier __set_name__ can change the class.
        if (entries_.size() == index_.size()) return entries_;
        std::vector<std::pair<const Str*, Obj>> out;
        out.reserve(index_.size());
        for (const auto& e : entries_) if (e.first != nullptr) out.push_back(e);
        return out;
    }
    // During a collection's walk no mutation can invalidate the entries. A null name marks a hole.
    std::span<const std::pair<const Str*, Obj>> entries() const { return entries_; }
    std::size_t size() const { return index_.size(); }
    std::vector<std::pair<const Str*, Obj>> take_all() {      // empties the map, in insertion order
        auto out = items();
        entries_.clear();
        index_.clear();
        return out;
    }
};

// ---- shared keys: the per-class key order of split dicts (refmodel RefClass.keys) ----
inline constexpr std::size_t SHARED_KEYS_MAX = 30;      // SHARED_KEYS_MAX_SIZE, Objects/dictobject.c
struct SharedKeys {
    std::vector<const Str*> names;
    // A class has thirty places (dk_usable, _PyDict_NewKeysForClass): each key takes one, and so does each instance made while
    // more than one is left (_PyObject_InitInlineValues: "it will shrink by one before each new object"). A class that has made
    // some thirty instances therefore takes one more name and then none (refmodel RefClass.keys_left; C-3-60).
    std::size_t left = SHARED_KEYS_MAX;
    bool contains(const Str* n) const { return std::find(names.begin(), names.end(), n) != names.end(); }
    // The names are interned ones. The one that a str of the program's equals, or null: nothing of the program's runs
    const Str* equal(const Str* n) const {
        if (contains(n)) return n;
        for (const Str* k : names) if (k->text == n->text) return k;
        return nullptr;
    }
    // Records n; false when no place is left and n is not there.
    bool note(const Str* n) {
        if (contains(n)) return true;
        if (left == 0) return false;
        names.push_back(n);
        --left;
        return true;
    }
    void instance_made() {
        if (left > 1) --left;
    }
};

// ---- a module's globals in cells (refmodel RefLayout, RefNamespace; docs/l2.md decision 6, phase 2's B2) ----
// A compiled module's names, in its unit's order: the cells of every namespace its body runs into. The builtins' layout
// grows: a name gets its cell when code first asks for it. A layout is looked up by a name's hash and text when the dict
// makes or removes an entry, never when a global is read or stored.
struct Layout {
    std::vector<const Str*> names;
    std::vector<std::int64_t> hashes;
    std::vector<std::int32_t> table;             // a name's index + 1 at its hash's place, open addressing; 0: none
    bool grows = false;
    // the runtime's: the builtins' cell for each name, in the builtins namespace whose layout is builtins_of (-1: not asked)
    const Layout* builtins_of = nullptr;
    std::vector<std::int32_t> builtins_at;
    Layout() = default;
    explicit Layout(std::vector<const Str*> n, bool grows_ = false);
    std::int32_t find(Obj key, std::int64_t hash) const;   // the index of the name an exact str key equals, or -1
    std::int32_t add(const Str* name);           // the name's index, made if new (a layout that grows)
private:
    void place(std::size_t i);
};
// A namespace's cells: at[i] is the entry the cell for layout->names[i] refers to, or -1. A namespace that a key which is
// not an exact str has entered is general (CPython's table a general one, whose lookups may run a key's __eq__): its cells
// refer to nothing from then on, and every read of a global takes the dict's own lookup.
struct Cells {
    Layout* layout;
    std::vector<std::int64_t> at;
    bool general = false;
};

// ---- the dict: one type for every dict, an instance's __dict__ included (refmodel RefDict) ----
// CPython's compact dict (Objects/dictobject.c): an index table probed with the perturbation
// scheme over entries in insertion order, resized to the smallest power of two above three times
// the entries in use. Keys compare by identity, then by hash and ==, through the runtime's hooks
// (without the runtime: a str by its text, anything else by identity). A dict made by exposing an
// instance's __dict__ is split: `split` is its class's shared keys, and its values die in their
// order; `embedded` is the live object whose values it holds. The rules for when a split dict
// becomes ordinary are measured on 3.15.2 (refmodel RefDict.store, popitem_, clear_, copy_).
struct DictObject : Object {
    struct Entry { std::int64_t hash; Obj key; Obj value; };   // key Unset: deleted
    std::vector<Entry> entries;
    std::vector<std::int64_t> indices;           // -1 empty, -2 dummy, else an entry index
    std::size_t used = 0;
    std::size_t taken = 0;                       // entries popitem gave back since the table was built: their index slots stay
                                                 // dummies, so their room is not usable again (dk_usable, RL-1139)
    std::uint64_t version = 0;                   // changes on every mutation
    std::uint64_t layout = 0;                    // changes when the table is rebuilt: a lookup restarts
    bool general = false;                        // an ordinary dict's table (refmodel/table.py): a str table until its first key that is
                                                 // no exact str, for which it is rebuilt, and a general one from then on, until clear()
    std::shared_ptr<SharedKeys> split;           // the class keys it shares, or null: an ordinary dict
    const Object* embedded = nullptr;            // the live object whose values these are (exposure)
    std::int64_t frozen_hash = -1;               // a frozendict's hash once asked (ma_hash); -1: not yet
    std::unique_ptr<Cells> cells;                // a module's namespace: the cells of its module's globals (B2); else null
    DictObject();
    // insert_split_key: a new exact str joins the shared keys, and the entry's key is theirs (for a str made at run time, the
    // interned one: D-03; RL-1247). The key the entry takes, or Unset: the keys are full, and the dict is to be an ordinary one
    Obj note_key(Obj key) {
        const Str* n = static_cast<const Str*>(key.object());
        if (const Str* k = split->equal(n)) return Obj::of(k);
        if (split->left == 0) return Obj{};
        n = intern(n->text);
        split->note(n);
        return Obj::of(n);
    }
};

// A key's hash and ==, which may run Python code (the runtime's hash_of and keys_equal).
using KeyHashHook = std::int64_t (*)(Obj key);
using KeyEqHook = bool (*)(Obj a, Obj b);
inline KeyHashHook& key_hash_hook() {
    static KeyHashHook hook = nullptr;
    return hook;
}
inline KeyEqHook& key_eq_hook() {
    static KeyEqHook hook = nullptr;
    return hook;
}

namespace detail {
constexpr std::int64_t DKIX_EMPTY = -1, DKIX_DUMMY = -2;
constexpr int PERTURB_SHIFT = 5;
inline bool is_str(Obj v) { return v.is_object() && v.object()->kind == Kind::Str; }
inline bool is_exact_str_key(Obj v) { return is_str(v) && !(v.object()->flags & HAS_ATTRIBUTES); }   // PyUnicode_CheckExact: a split table holds no other
inline std::int64_t key_hash(Obj k) {
    if (key_hash_hook() != nullptr) return key_hash_hook()(k);
    if (k.is_small()) return k.small_value() == -1 ? -2 : k.small_value();
    if (is_str(k)) return static_cast<std::int64_t>(std::hash<std::string>{}(static_cast<const Str*>(k.object())->text) >> 1);
    return static_cast<std::int64_t>(reinterpret_cast<std::uintptr_t>(k.object()) >> 4);
}
inline bool key_eq(Obj a, Obj b) {
    if (key_eq_hook() != nullptr) return key_eq_hook()(a, b);
    return is_str(a) && is_str(b) && static_cast<const Str*>(a.object())->text == static_cast<const Str*>(b.object())->text;
}
inline std::size_t usable(const DictObject* d) { return d->indices.size() * 2 / 3; }
inline constexpr std::size_t SHARED_KEYS_SIZE = 64;   // a class's shared keys' slots (NEXT_LOG2_SHARED_KEYS_MAX_SIZE)

// The cells follow the dict's keys (refmodel RefNamespace._entered, _left): an entry made for a name of the layout is its
// cell's; a key that is not an exact str makes the namespace general; an entry gone leaves its cell referring to none
inline void cells_general(Cells& c) {
    c.general = true;
    std::fill(c.at.begin(), c.at.end(), -1);
}
inline void cells_entered(DictObject* d, Obj key, std::int64_t hash, std::size_t ix) {
    Cells& c = *d->cells;
    if (c.general) return;
    if (!is_exact_str_key(key)) {
        cells_general(c);
        return;
    }
    if (std::int32_t i = c.layout->find(key, hash); i >= 0) c.at[static_cast<std::size_t>(i)] = static_cast<std::int64_t>(ix);
}
// An existing table has become the contents of a namespace with empty cells (RefNamespace.update_).
// Use its own layout and the entries' stored hashes. No key's __hash__ or __eq__ runs.
inline void fill_cells(DictObject* d) {
    for (std::size_t ix = 0; ix < d->entries.size(); ++ix) {
        const auto& e = d->entries[ix];
        if (!e.key.is_unset()) cells_entered(d, e.key, e.hash, ix);
    }
}
inline void cells_left(DictObject* d, Obj key, std::int64_t hash) {
    Cells& c = *d->cells;
    if (c.general) return;
    if (std::int32_t i = c.layout->find(key, hash); i >= 0) c.at[static_cast<std::size_t>(i)] = -1;
}
// The index slot that holds entry ix (lookdict_index): nothing compared
inline std::size_t slot_of_entry(const DictObject* d, std::size_t ix) {
    std::size_t mask = d->indices.size() - 1;
    auto perturb = static_cast<std::uint64_t>(d->entries[ix].hash);
    std::size_t i = static_cast<std::size_t>(d->entries[ix].hash) & mask;
    while (d->indices[i] != static_cast<std::int64_t>(ix)) {
        perturb >>= 5;
        i = (i * 5 + perturb + 1) & mask;
    }
    return i;
}

// The place of a key's entry, the very object, or -1: nothing compared, no user code
inline std::int64_t entry_of(const DictObject* d, Obj key) {
    for (std::size_t ix = 0; ix < d->entries.size(); ++ix)
        if (d->entries[ix].key == key) return static_cast<std::int64_t>(ix);
    return DKIX_EMPTY;
}

// find_empty_slot: the first index slot on hash's probe sequence that holds no entry (empty or a
// dummy); no key is compared
inline std::size_t find_empty_slot(const DictObject* d, std::int64_t hash) {
    std::size_t mask = d->indices.size() - 1;
    auto perturb = static_cast<std::uint64_t>(hash);
    std::size_t i = static_cast<std::size_t>(hash) & mask;
    while (d->indices[i] >= 0) {
        perturb >>= PERTURB_SHIFT;
        i = (i * 5 + static_cast<std::size_t>(perturb) + 1) & mask;
    }
    return i;
}

// A split table asked for a key that is no exact str, whose __eq__ is the program's (unicodekeys_lookup_generic; refmodel
// RefShared.find; RL-1248, RL-1255). The table is the class's, of 64 slots: its names are compared at the slots on the key's way,
// whether the object has a value under them or not, one perhaps twice, and the first that is equal decides, value or none. Nothing
// if a comparison had the dict take another table: the lookup starts again. Off the ways a str's lookup goes
[[gnu::noinline, gnu::cold]] inline std::optional<std::pair<std::size_t, std::int64_t>> probe_shared(DictObject* d, Obj key, std::int64_t hash) {
    const std::shared_ptr<SharedKeys> keys = d->split;
    constexpr std::size_t mask = SHARED_KEYS_SIZE - 1;
    std::array<std::int8_t, SHARED_KEYS_SIZE> slots;
    slots.fill(DKIX_EMPTY);
    std::size_t placed = 0;
    auto way = [](std::int64_t of) { return std::pair{static_cast<std::size_t>(of) & mask, static_cast<std::uint64_t>(of)}; };
    auto on = [](std::pair<std::size_t, std::uint64_t>& at) {
        at.second >>= PERTURB_SHIFT;
        at.first = (at.first * 5 + static_cast<std::size_t>(at.second) + 1) & mask;
    };
    Obj equal;
    for (auto at = way(hash);; on(at)) {
        for (; placed < keys->names.size(); ++placed) {   // a comparison may have given the class another name
            auto to = way(key_hash(Obj::of(keys->names[placed])));
            while (slots[to.first] >= 0) on(to);
            slots[to.first] = static_cast<std::int8_t>(placed);
        }
        if (slots[at.first] < 0) break;
        Obj name = Obj::of(keys->names[static_cast<std::size_t>(slots[at.first])]);
        if (key_hash(name) != hash) continue;
        bool eq = key_eq(name, key);
        if (d->split != keys) return std::nullopt;
        if (eq) {
            equal = name;
            break;
        }
    }
    if (d->indices.empty()) return std::pair{std::size_t{0}, DKIX_EMPTY};
    std::int64_t ix = equal.is_unset() ? DKIX_EMPTY : entry_of(d, equal);
    return std::pair{ix == DKIX_EMPTY ? find_empty_slot(d, hash) : slot_of_entry(d, static_cast<std::size_t>(ix)), ix};
}

// The index slot where `key` is, or where it would go, and its entry index (or DKIX_EMPTY). A
// comparison that changed the table or the entry starts the lookup again, as CPython does
// (DKIX_KEY_CHANGED). After one that did not, the place to go is looked for anew: it may have filled a slot the lookup passed,
// or freed one (insert_combined_dict's find_empty_slot; refmodel RefTable._insert; RL-1257).
inline std::pair<std::size_t, std::int64_t> probe(DictObject* d, Obj key, std::int64_t hash) {
restart:
    std::size_t mask = d->indices.size() - 1;
    auto perturb = static_cast<std::uint64_t>(hash);
    std::size_t i = static_cast<std::size_t>(hash) & mask;
    constexpr std::size_t anew = SIZE_MAX;       // free_slot's, once a comparison that may run the program's code was made
    std::optional<std::size_t> free_slot;
    for (;;) {
        std::int64_t ix = d->indices[i];
        if (ix == DKIX_EMPTY) {
            if (d->split && !is_exact_str_key(key)) [[unlikely]] goto shared;
            if (free_slot) return {*free_slot == anew ? find_empty_slot(d, hash) : *free_slot, DKIX_EMPTY};
            return {i, DKIX_EMPTY};
        }
        if (ix == DKIX_DUMMY) {
            if (!free_slot) free_slot = i;
        } else {
            auto& e = d->entries[static_cast<std::size_t>(ix)];
            if (e.key == key) return {i, ix};
            if (e.hash == hash && is_exact_str_key(key) && is_exact_str_key(e.key)) {   // nothing of the program's runs
                if (key_eq(e.key, key)) return {i, ix};
            } else if (e.hash == hash) {
                if (d->split) [[unlikely]] goto shared;
                std::uint64_t layout = d->layout;
                Obj start = e.key;
                incref_here(start);
                bool eq;
                try {
                    eq = key_eq(start, key);
                } catch (...) {
                    decref(start);
                    throw;
                }
                bool same = d->layout == layout && static_cast<std::size_t>(ix) < d->entries.size() &&
                            d->entries[static_cast<std::size_t>(ix)].key == start;
                decref(start);
                if (!same) {
                    if (d->indices.empty()) return {0, DKIX_EMPTY};
                    goto restart;
                }
                if (eq) return {i, ix};
                free_slot = anew;
            }
        }
        perturb >>= PERTURB_SHIFT;
        i = (i * 5 + static_cast<std::size_t>(perturb) + 1) & mask;
    }
shared:                                          // nothing is compared yet
    if (auto found = probe_shared(d, key, hash)) return *found;
    if (d->indices.empty()) return {0, DKIX_EMPTY};
    goto restart;
}

// The same for a dict that has no table yet, or no more: an object with no value, whose class's keys are asked
[[gnu::noinline, gnu::cold]] inline std::pair<std::size_t, std::int64_t> lookup_empty(DictObject* d, Obj key, std::int64_t hash) {
    if (d->split && !is_exact_str_key(key))
        if (auto found = probe_shared(d, key, hash)) return *found;
    return d->indices.empty() ? std::pair{std::size_t{0}, DKIX_EMPTY} : probe(d, key, hash);
}

// dictresize to calculate_log2_keysize(minsize): the smallest power of two at least minsize, and 8. `general`: the new table is
// to be one of any keys (a general table stays one)
inline void rebuild(DictObject* d, std::size_t minsize, bool general = false) {
    if (general) d->general = true;
    std::size_t size = 8;
    while (size < minsize) size <<= 1;
    std::vector<DictObject::Entry> live;
    std::vector<std::int64_t> moved;             // a namespace's: each entry's index in the new table, for its cell
    const bool cells = d->cells && !d->cells->general;
    if (cells) [[unlikely]] moved.assign(d->entries.size(), -1);
    for (std::size_t ix = 0; ix < d->entries.size(); ++ix) {
        if (d->entries[ix].key.is_unset()) continue;
        if (cells) [[unlikely]] moved[ix] = static_cast<std::int64_t>(live.size());
        live.push_back(d->entries[ix]);
    }
    // Allocate the indices before committing the compacted entries and their new cell positions.
    d->indices.assign(size, DKIX_EMPTY);
    d->entries = std::move(live);
    if (cells) [[unlikely]]
        for (std::int64_t& at : d->cells->at)
            if (at >= 0) at = moved[static_cast<std::size_t>(at)];
    d->taken = 0;
    ++d->layout;
    std::size_t mask = size - 1;
    for (std::size_t ix = 0; ix < d->entries.size(); ++ix) {
        auto perturb = static_cast<std::uint64_t>(d->entries[ix].hash);
        std::size_t i = static_cast<std::size_t>(d->entries[ix].hash) & mask;
        while (d->indices[i] != DKIX_EMPTY) {
            perturb >>= PERTURB_SHIFT;
            i = (i * 5 + static_cast<std::size_t>(perturb) + 1) & mask;
        }
        d->indices[i] = static_cast<std::int64_t>(ix);
    }
}

// delete_index_from_values: a split table's order closes up as a value goes, so a walk by position, whatever it is for, sees
// what CPython's sees (refmodel RefDict.next_; RL-1245). The room the entry took stays taken. An ordinary table keeps the place.
inline void close_up(DictObject* d, std::size_t ix) {
    d->entries.erase(d->entries.begin() + static_cast<std::ptrdiff_t>(ix));
    for (std::int64_t& at : d->indices)
        if (at > static_cast<std::int64_t>(ix)) --at;
    ++d->taken;
}

// dictresize of a split table: an ordinary dict from now on, its entries in a combined table of its own; a lookup under way starts
// again (refmodel RefTable.from_split; RL-1250)
inline void unsplit(DictObject* d, std::size_t minsize, bool general = false) {
    d->split.reset();
    rebuild(d, minsize, general);
}

// insert_combined_dict: a key the lookup did not find goes at the end, at the slot the lookup
// found, or after a resize (to three times the entries in use) at the first free one; the key's
// count is taken here, value's is the caller's. The table is full when dk_usable is spent: every
// entry made since it was built counts, those popitem gave back too (RL-1139). A str table's first key that is no exact
// str has it rebuilt as a general one first (refmodel RefTable.store; RL-1203, RL-1249)
inline void insert_new(DictObject* d, Obj key, std::int64_t hash, Obj value, std::size_t slot) {
    if (d->split) {
        const bool exact = is_exact_str_key(key);
        if (Obj shared = exact ? d->note_key(key) : Obj{}; !shared.is_unset()) {
            key = shared;
        } else {
            unsplit(d, d->used * 3, !exact);
            slot = find_empty_slot(d, hash);
        }
    } else if (!d->general && !is_exact_str_key(key)) [[unlikely]] {
        rebuild(d, d->used * 3, true);
        slot = find_empty_slot(d, hash);
    }
    if (d->entries.size() + d->taken >= usable(d)) {
        rebuild(d, d->used * 3);
        slot = find_empty_slot(d, hash);
    }
    // The logical table has room, but the entries vector can still grow (RL-1356).
    d->entries.push_back({hash, key, value});
    incref(key);
    d->indices[slot] = static_cast<std::int64_t>(d->entries.size() - 1);
    ++d->used;
    if (d->cells) [[unlikely]] cells_entered(d, key, hash, d->entries.size() - 1);
}
}  // namespace detail

// The value stored under key (borrowed), or Unset.
inline Obj dict_find(DictObject* d, Obj key, std::int64_t hash) {
    auto [slot, ix] = d->indices.empty() ? detail::lookup_empty(d, key, hash) : detail::probe(d, key, hash);
    return ix >= 0 ? d->entries[static_cast<std::size_t>(ix)].value : Obj{};
}
inline Obj dict_find(DictObject* d, Obj key) { return dict_find(d, key, detail::key_hash(key)); }

// Stores value under key (insertdict), moving in one count of value the caller holds once the
// lookup has succeeded; a lookup that raises takes nothing. Returns the value it replaced with
// its count (Unset if the key is new, which goes to the end). A new key that is not an exact str makes a split dict
// ordinary, after the lookup (insert_combined_dict; one the dict has is replaced and it stays split, RL-1232); a new str key
// joins its shared keys while there is room.
inline Obj dict_put(DictObject* d, Obj key, std::int64_t hash, Obj value) {
    if (d->indices.empty()) detail::rebuild(d, 0, !d->split && !detail::is_exact_str_key(key));   // insert_to_emptydict
    auto [slot, ix] = detail::probe(d, key, hash);
    ++d->version;
    if (ix >= 0) return std::exchange(d->entries[static_cast<std::size_t>(ix)].value, value);
    detail::insert_new(d, key, hash, value, slot);
    return Obj{};
}
// d[key] = value: the new value is stored before the old one is released; when the lookup raises,
// the count taken for the store is given back before the error goes on (refmodel RefDict.store)
inline void dict_store(DictObject* d, Obj key, std::int64_t hash, Obj value) {
    incref(value);
    Obj old;
    try {
        old = dict_put(d, key, hash, value);
    } catch (...) {
        decref(value);
        throw;
    }
    decref(old);
}
// dict.setdefault(key, dflt): one lookup; a missing key is inserted where it was looked for
// (dict_setdefault_ref_lock_held). Returns the value now under key, borrowed.
inline Obj dict_setdefault(DictObject* d, Obj key, std::int64_t hash, Obj dflt) {
    if (d->indices.empty()) detail::rebuild(d, 0, !d->split && !detail::is_exact_str_key(key));
    auto [slot, ix] = detail::probe(d, key, hash);
    if (ix >= 0) return d->entries[static_cast<std::size_t>(ix)].value;
    ++d->version;
    detail::insert_new(d, key, hash, dflt, slot);
    incref(dflt);
    return dflt;
}
// dictresize(estimate_log2_keysize(n)), before a bulk insert of n entries (the caller's condition), the table general when
// what the entries come from is
inline void dict_resize_estimate(DictObject* d, std::size_t n, bool general = false) {
    d->split.reset();
    detail::rebuild(d, (n * 3 + 1) / 2, general);
}
// USABLE_FRACTION(DK_SIZE(keys)): a split table's are its class's, of 64 slots
inline std::size_t dict_usable(const DictObject* d) { return d->split ? detail::SHARED_KEYS_SIZE * 2 / 3 : detail::usable(d); }
inline void dict_store(DictObject* d, Obj key, Obj value) { dict_store(d, key, detail::key_hash(key), value); }

// Removes key and releases the key; returns its value with its count, or Unset when absent.
inline Obj dict_pop(DictObject* d, Obj key, std::int64_t hash) {
    auto [slot, ix] = d->indices.empty() ? detail::lookup_empty(d, key, hash) : detail::probe(d, key, hash);
    if (ix < 0) return Obj{};
    auto& e = d->entries[static_cast<std::size_t>(ix)];
    d->indices[slot] = detail::DKIX_DUMMY;
    if (d->cells) [[unlikely]] detail::cells_left(d, e.key, e.hash);
    Obj k = std::exchange(e.key, Obj{});
    Obj v = std::exchange(e.value, Obj{});
    if (d->split) detail::close_up(d, static_cast<std::size_t>(ix));
    --d->used;
    ++d->version;
    decref(k);
    return v;
}
inline Obj dict_pop(DictObject* d, Obj key) { return dict_pop(d, key, detail::key_hash(key)); }

// dict_popitem: the last entry, found by its index and removed with nothing compared (lookdict_index);
// its key and value, with their counts. The table must hold an entry and not be split.
inline std::pair<Obj, Obj> dict_take_last(DictObject* d) {
    std::size_t ix = d->entries.size();
    while (d->entries[ix - 1].key.is_unset()) --ix;
    --ix;
    auto& e = d->entries[ix];
    d->indices[detail::slot_of_entry(d, ix)] = detail::DKIX_DUMMY;
    if (d->cells) [[unlikely]] detail::cells_left(d, e.key, e.hash);
    std::pair<Obj, Obj> out{std::exchange(e.key, Obj{}), std::exchange(e.value, Obj{})};
    d->taken += d->entries.size() - ix;          // "We can't dk_usable++ since there is DKIX_DUMMY in indices"
    d->entries.resize(ix);                       // STORE_KEYS_NENTRIES(keys, i)
    --d->used;
    ++d->version;
    return out;
}

// Empties d; returns its keys and values, with their counts, in insertion order.
inline std::vector<std::pair<Obj, Obj>> dict_take_all(DictObject* d) {
    std::vector<std::pair<Obj, Obj>> out;
    for (auto& e : d->entries)
        if (!e.key.is_unset()) out.emplace_back(e.key, e.value);
    d->entries.clear();
    d->indices.clear();
    d->general = false;                          // Py_EMPTY_KEYS
    d->used = 0;
    d->taken = 0;
    ++d->version;
    ++d->layout;
    if (d->cells) [[unlikely]] std::fill(d->cells->at.begin(), d->cells->at.end(), -1);
    return out;
}

// An entry removed by its index, nothing compared (lookdict_index): its key and value, with their counts. For what removes
// entries by their place (a WeakValueDictionary's _del_at, the exit's release of a C module's other keys, RL-1072)
inline std::pair<Obj, Obj> dict_remove_at(DictObject* d, std::size_t ix) {
    auto& e = d->entries[ix];
    d->indices[detail::slot_of_entry(d, ix)] = detail::DKIX_DUMMY;
    if (d->cells) [[unlikely]] detail::cells_left(d, e.key, e.hash);
    std::pair<Obj, Obj> out{std::exchange(e.key, Obj{}), std::exchange(e.value, Obj{})};
    if (d->split) detail::close_up(d, ix);
    --d->used;
    ++d->version;
    return out;
}

namespace detail {
// Releases what a dict held: a split dict's values in its shared keys' order (then any value
// under a name the keys could not take), then the keys; an ordinary dict's entries in order, each
// key before its value.
inline void release_entries(std::vector<std::pair<Obj, Obj>> items, const SharedKeys* split) {
    if (split == nullptr) {
        for (auto& [k, v] : items) {
            decref(k);
            decref(v);
        }
        return;
    }
    std::vector<Obj> order;
    for (const Str* name : split->names)
        for (auto& [k, v] : items)
            if (k.object() == name && !v.is_unset()) { order.push_back(v); v = Obj{}; }
    for (auto& [k, v] : items) if (!v.is_unset()) order.push_back(std::exchange(v, Obj{}));
    for (Obj v : order) decref(v);
    for (auto& [k, v] : items) decref(k);
}
}  // namespace detail

// dict.clear(): a split dict stays split only while its values are embedded in the live object
// it was exposed from.
inline void dict_clear(DictObject* d) {
    auto split = d->split;
    if (d->embedded == nullptr) d->split.reset();
    detail::release_entries(dict_take_all(d), split.get());
}
// dict.popitem()'s first step: a split dict becomes ordinary, its table as large as its class's keys'.
inline void dict_unsplit(DictObject* d) {
    if (d->split) detail::unsplit(d, detail::SHARED_KEYS_SIZE);
}
// clone_combined_dict_keys (and copy_values for a split dict): `to`, empty, takes from's table as
// it stands, deleted entries and all; no key is compared. A split dict's copy shares its keys.
inline void dict_clone_into(DictObject* to, const DictObject* from) {
    to->entries = from->entries;
    for (auto& e : to->entries)
        if (!e.key.is_unset()) {
            incref(e.key);
            incref(e.value);
        }
    to->indices = from->indices;
    to->used = from->used;
    to->taken = from->taken;                     // the keys object is copied whole, dk_usable and its kind with it
    to->general = from->general;
    to->split = from->split;
    if (to->cells) [[unlikely]] detail::fill_cells(to);   // update into an empty namespace, unlike a fresh copy
    ++to->version;
    ++to->layout;
}

// ---- a module's globals in cells: the layout, the namespace, the compiled code's ways through a cell ----
inline Layout::Layout(std::vector<const Str*> n, bool grows_) : names(std::move(n)), grows(grows_) {
    hashes.reserve(names.size());
    for (const Str* name : names) hashes.push_back(detail::key_hash(Obj::of(name)));
    std::size_t size = 8;
    while (size < names.size() * 2) size <<= 1;
    table.assign(size, 0);
    for (std::size_t i = 0; i < names.size(); ++i) place(i);
}
inline void Layout::place(std::size_t i) {
    std::size_t mask = table.size() - 1;
    auto perturb = static_cast<std::uint64_t>(hashes[i]);
    std::size_t at = static_cast<std::size_t>(hashes[i]) & mask;
    while (table[at] != 0) {
        perturb >>= detail::PERTURB_SHIFT;
        at = (at * 5 + static_cast<std::size_t>(perturb) + 1) & mask;
    }
    table[at] = static_cast<std::int32_t>(i + 1);
}
inline std::int32_t Layout::find(Obj key, std::int64_t hash) const {
    if (table.empty()) return -1;
    std::size_t mask = table.size() - 1;
    auto perturb = static_cast<std::uint64_t>(hash);
    std::size_t at = static_cast<std::size_t>(hash) & mask;
    const auto* text = static_cast<const Str*>(key.object());
    for (;;) {
        std::int32_t i = table[at];
        if (i == 0) return -1;
        const std::size_t k = static_cast<std::size_t>(i - 1);
        if (hashes[k] == hash && (names[k] == text || names[k]->text == text->text)) return i - 1;
        perturb >>= detail::PERTURB_SHIFT;
        at = (at * 5 + static_cast<std::size_t>(perturb) + 1) & mask;
    }
}
inline std::int32_t Layout::add(const Str* name) {
    std::int64_t hash = detail::key_hash(Obj::of(name));
    if (std::int32_t i = find(Obj::of(name), hash); i >= 0) return i;
    names.push_back(name);
    hashes.push_back(hash);
    if (table.empty() || names.size() * 2 > table.size()) {
        std::size_t size = table.empty() ? 8 : table.size() * 2;
        while (size < names.size() * 2) size <<= 1;
        table.assign(size, 0);
        for (std::size_t i = 0; i < names.size(); ++i) place(i);
    } else {
        place(names.size() - 1);
    }
    return static_cast<std::int32_t>(names.size() - 1);
}

// A dict becomes a module's namespace: a cell for each name of the layout, each referring to its entry if the dict has one
inline void namespace_cells(DictObject* d, Layout* layout) {
    d->cells = std::make_unique<Cells>(Cells{layout, std::vector<std::int64_t>(layout->names.size(), -1)});
    detail::fill_cells(d);
}
// The cell for a name in a namespace whose layout grows (the builtins'), made the first time code asks for it, referring to
// the name's entry if the dict has one (a lookup of an exact str in a table of exact strs: nothing but text is compared)
inline std::size_t namespace_cell_of(DictObject* d, const Str* name) {
    Cells& c = *d->cells;
    std::int64_t hash = detail::key_hash(Obj::of(name));
    if (std::int32_t i = c.layout->find(Obj::of(name), hash); i >= 0) return static_cast<std::size_t>(i);
    std::int32_t i = c.layout->add(name);
    std::int64_t at = -1;
    if (!c.general && !d->indices.empty()) {
        auto [slot, ix] = detail::probe(d, Obj::of(name), hash);
        at = ix;
    }
    c.at.push_back(at < 0 ? -1 : at);
    return static_cast<std::size_t>(i);
}
// LOAD_GLOBAL's way through a cell: the value of the entry it refers to, borrowed, or Unset (it refers to none)
inline Obj cell_get(const DictObject* ns, std::size_t i) {
    std::int64_t ix = ns->cells->at[i];
    return ix >= 0 ? ns->entries[static_cast<std::size_t>(ix)].value : Obj{};
}
// STORE_GLOBAL's way through a cell that refers to an entry: the new value in, then the old one let go of (insertdict); false
// when it refers to none, and the dict's insert is the way (which makes the cell's entry, at the end of the order)
inline bool cell_store(DictObject* ns, std::size_t i, Obj value) {
    std::int64_t ix = ns->cells->at[i];
    if (ix < 0) return false;
    incref(value);
    Obj old = std::exchange(ns->entries[static_cast<std::size_t>(ix)].value, value);
    ++ns->version;
    decref(old);
    return true;
}
// DELETE_GLOBAL's way through a cell that refers to an entry: the entry removed, its key and value with their counts
// (PyDict_Pop: the key let go of first, then the value by the caller); Unset ones when it refers to none
inline std::pair<Obj, Obj> cell_remove(DictObject* ns, std::size_t i) {
    std::int64_t ix = ns->cells->at[i];
    if (ix < 0) return {};
    return dict_remove_at(ns, static_cast<std::size_t>(ix));
}
// The checking mode's look at a namespace (refmodel RefNamespace.check_cells): what is wrong with its cells, or nothing
inline std::string namespace_check(const DictObject* d) {
    const Cells& c = *d->cells;
    if (c.at.size() != c.layout->names.size()) return "cells and layout differ in size";
    for (std::size_t i = 0; i < c.at.size(); ++i) {
        const std::string& name = c.layout->names[i]->text;
        std::int64_t found = -1;
        for (std::size_t ix = 0; ix < d->entries.size(); ++ix) {
            const auto& e = d->entries[ix];
            if (!e.key.is_unset() && detail::is_exact_str_key(e.key) && static_cast<const Str*>(e.key.object())->text == name)
                found = static_cast<std::int64_t>(ix);
        }
        if (c.general ? c.at[i] != -1 : c.at[i] != found)
            return "the cell of '" + name + "' refers to " + std::to_string(c.at[i]) + ", its entry is " + std::to_string(found);
    }
    return {};
}

// ---- native functions: what a class attribute holds where the model holds a Python callable ----
struct Function : Object {
    std::function<Obj(std::span<const Obj>)> fn;     // returns a new reference
    explicit Function(std::function<Obj(std::span<const Obj>)> f);
};

struct SlotDescriptor : Object {                     // a real __slots__ member: a data descriptor
    const Str* name;
    ClassObject* owner = nullptr;                    // the class it was made for: what it says it applies to
    bool readonly = false;                           // PyMemberDef's Py_READONLY: no store and no delete through the member
    bool boolean = false;                            // a Py_T_BOOL member: True and False alone, and never deleted (the runtime's check)
    explicit SlotDescriptor(const Str* n);
};

struct Marker : Object {                             // an opaque value tests produce and compare by text
    std::string text;
    explicit Marker(std::string t);
};

// ---- class versions: one process-wide counter, never reissued (review log D-1) ----
inline constexpr std::uint64_t NO_VERSION = 0;
struct VersionCounter {
    std::uint64_t next = 1;
    std::uint64_t limit = ~std::uint64_t{0};
    std::uint64_t issue() {
        if (next > limit || next == 0) return NO_VERSION;
        return next++;
    }
};
inline VersionCounter& versions() {
    static VersionCounter v;
    return v;
}

// ---- a class's own attributes: every write modifies the class first ----
// tp_dict as the runtime keeps it. A write gives the class and its subclasses new versions (PyType_Modified, RefClass.bump)
// before it changes the map, so no entry of the type cache or of a site's cache that names what it replaces is valid when
// the caller lets go of that: no write can forget to. Reads are NameMap's.
class ClassAttrs {
    NameMap map_;
    ClassObject* owner_;
public:
    explicit ClassAttrs(ClassObject* owner) : owner_(owner) {}
    void reserve(std::size_t n) { map_.reserve(n); }
    ClassAttrs(const ClassAttrs&) = delete;
    ClassAttrs& operator=(const ClassAttrs&) = delete;
    const Obj* find(const Str* k) const { return map_.find(k); }
    bool contains(const Str* k) const { return map_.contains(k); }
    std::vector<std::pair<const Str*, Obj>> items() const { return map_.items(); }
    auto entries() const { return map_.entries(); }
    std::size_t size() const { return map_.size(); }
    Obj set(const Str* k, Obj v);                // the value it replaced, Unset if the name is new
    Obj pop(const Str* k);                       // k's value, Unset if absent (and then nothing is modified)
    std::vector<std::pair<const Str*, Obj>> take_all();   // empties the map, in insertion order
};

// ---- the type lookup cache (refmodel TypeCache; _PyType_Lookup's method cache, MCACHE_SIZE_EXP 12; phase 2's C4) ----
// 4096 entries, each (version, name, what the walk along the MRO found: the value and its owner, or nothing), at the place
// the version and the name's address pick (its bits above the allocation's 16-byte alignment). A version names one class in one state of every dict its MRO walks, so an entry
// whose version and name match is the walk's answer. Entries borrow: a value let go of has a version behind it that is never
// issued again. A class with no version (NO_VERSION: unversioned, or the counter spent) is walked at every lookup.
struct TypeCacheEntry {
    std::uint64_t version = NO_VERSION;
    const Str* name = nullptr;
    Obj value;                                   // borrowed; Unset when the walk found nothing
    ClassObject* owner = nullptr;                // null when the walk found nothing
};
inline constexpr std::size_t TYPE_CACHE_SIZE = 4096;
inline std::array<TypeCacheEntry, TYPE_CACHE_SIZE> type_cache{};
// the checking mode's table: the lookup's own stays empty, so every lookup walks and compares an entry that matches here
inline std::array<TypeCacheEntry, TYPE_CACHE_SIZE> type_cache_checked{};
inline std::size_t type_cache_place(std::uint64_t version, const Str* name) {
    return (version ^ (reinterpret_cast<std::uintptr_t>(name) >> 4)) & (TYPE_CACHE_SIZE - 1);
}
std::optional<std::pair<Obj, ClassObject*>> type_lookup_slow(const ClassObject* c, const Str* n);

// ---- classes (refmodel RefClass) ----
// Which dict an instance has (CPython 3.15.2: type_new_descriptors, type_ready_managed_dict, ensure_nonmanaged_dict; refmodel
// RefClass.dict_kind). Inline: its values in the object until the dict is asked for (a managed dict with inline values: a
// program's class, a subclass of a built-in type of fixed size). Shared: a dict of its own that shares the class's keys, made
// at the first write, the first delete or when asked for (a managed dict with no inline values: an int's or a tuple's
// subclass). Plain: an ordinary dict made the same way (a type written in C with its own dict slot, and what derives from it).
enum class DictKind : std::uint8_t { Inline, Shared, Plain };
// CPython's _spec_cache.init (refmodel InitEntry; phase 2's C4, C-3-106): the __init__ a call of the class enters with
// nothing else asked of the class, valid while the class's version is `version`. `init` is borrowed: the class's MRO holds
// it, and a write that replaces it moves the version before it lets the old value go (ClassAttrs)
struct InitEntry {
    std::uint64_t version = NO_VERSION;
    Obj init;
};

// PyErr_Format: the complete UTF-8 characters in the precision of %s.
inline std::string name_cut(const std::string& name, std::size_t limit) {
    if (name.size() <= limit) return name;
    std::size_t end = limit;                     // a character the cut would split is left out
    while (end > 0 && (static_cast<unsigned char>(name[end]) & 0xC0) == 0x80) --end;
    return name.substr(0, end);
}

struct ClassObject : Object {
    std::string name;
    std::string qualname;                        // __qualname__ (the name unless the class body set one)
    bool heap_type = false;                      // a class a program made (Py_TPFLAGS_HEAPTYPE)
    bool prelude_class = false;                  // note_prelude_class: a class standing for a C type
    bool writable_native = false;                // RefClass.writable_native: a C type whose own dict a program can change
    // The collector's view of a C type written in Python: not tracked (no Py_TPFLAGS_HAVE_GC: the collection never walks its
    // objects, and their counts of others are held from outside; RL-909, RL-911).
    bool gc_untracked = false;
    std::vector<ClassObject*> bases;
    std::vector<ClassObject*> mro;               // C3, self first
    ClassObject* layout_base = nullptr;          // tp_base, kept once worked out as type_new keeps it: a class's bases do not
                                                 // change (set_type_bases), and its bases hold the class it names (RL-1039)
    // tp_bases and tp_mro as objects (RefClass.bases, .mro): one each until replaced. bases_tuple is the tuple the class was
    // made with or the one assigned to __bases__; either is made at the first read when the class has none yet (a C++ type,
    // a class with no bases: a new (object,)), and the MRO's is dropped when the hierarchy's bases are assigned (mro_hierarchy)
    Obj bases_tuple;                             // owned, or unset
    Obj mro_tuple;                               // owned, or unset
    std::vector<ClassObject*> subclasses;
    ClassAttrs attrs{this};                      // owns one count of each value
    std::uint64_t version = NO_VERSION;
    // A class whose MRO its metaclass's mro() gave has no version, now or after any change (type_mro_modified: its MRO may hold
    // classes that are none of its bases, whose changes reach no version of its; C-3-103), and so has a class that derives from
    // one: nothing a lookup found is kept for it (RefClass.unversioned)
    bool unversioned = false;
    InitEntry init_entry;                        // init_entry_for, init_entry_hit (C-3-106)
    // A class a program made is a counted object (C-3-12, spec section 9; refmodel RefClass): its creator, its objects and its member
    // descriptors hold it, and it holds its bases, its MRO (itself first: so it dies in a collection only) and its metaclass.
    // A built-in type and a class the runtime's own code makes are immortal, as CPython's C types are. `cleared`: type_clear
    // ran, so the dict and the MRO's count of the class itself are gone, and a lookup finds nothing; the rest of the MRO
    // stays held until the class's dealloc, after its last object's end, which walks it (RefClass.mro_held)
    bool cleared = false;
    std::optional<std::vector<const Str*>> slots;    // as declared; nullopt: no __slots__
    std::vector<const Str*> promoted;            // this class's own promoted fields
    std::vector<const Str*> slot_fields;         // inherited, in MRO-reversed declaration order
    std::vector<const Str*> promoted_fields;
    // a built-in type's C fields (BaseException's args, __traceback__, __cause__, ...), in the order
    // its clear function releases them, "__dict__" marking the dict's place; a class that declares
    // none has that of the nearest class in its MRO that does; empty, as object's: the dict alone
    // (refmodel RefClass.native)
    std::vector<const Str*> native;
    std::size_t name_prefix = 0;                 // a type whose tp_name is dotted: __name__ is what follows the prefix
    bool native_declared = false;
    std::vector<const Str*> native_fields;
    std::unordered_map<const Str*, std::uint32_t> field_index;   // slot fields, native fields, then promoted fields
    // A built-in type's fields that have no name (RefClass.hidden; RL-507): slots it declares that have no descriptor in
    // the class. `hidden` is this class's own, `hidden_fields` the MRO's, and `state_index` their places in an instance's
    // fields, apart from field_index: a class that derives from the type may have a slot or a kept attribute of the name.
    std::unordered_set<const Str*> hidden;
    std::vector<const Str*> hidden_fields;
    std::unordered_map<const Str*, std::uint32_t> state_index;
    // The slots a nearer class of the MRO declares again (RefClass.shadowed_fields; RL-541): CPython makes a member for
    // each declaration, each with a cell. The name's cell (field_index) is the nearest declaring class's; a declaration
    // behind it keeps a cell at a place of its own, which that class's member alone reads.
    struct ShadowedSlot {                        // owner null: a field of the built-in base under a slot's name (RL-564)
        ClassObject* owner;
        const Str* name;
        std::uint32_t place;
        bool operator==(const ShadowedSlot&) const = default;
    };
    std::vector<ShadowedSlot> shadowed;
    // A built-in type's dealloc (RefClass.release; RL-565): the order in which it lets go of what its struct holds, by the
    // names of its fields, its own and its built-in bases', with __weakref__ where it clears its weak references and
    // __dict__ where it lets go of its dict, if it has them. An object of a class that derives from the type lets go of
    // that class's slots and any added or inherited managed dict first, and then this runs. `dealloc_base` is the nearest class
    // of the MRO that has one: the class itself, a base, or null (a class over object, or over a type of the header's own).
    std::optional<std::vector<const Str*>> release;
    bool release_has_weak = false, release_has_dict = false;
    bool release_managed_dict = false;           // RefClass.release_managed_dict: Py_TPFLAGS_MANAGED_DICT on the built-in type
    bool release_dict_first = false;             // subtype_dealloc's decision for this class, cached with dealloc_base
    ClassObject* dealloc_base = nullptr;
    void find_dealloc_base() {
        dealloc_base = nullptr;
        release_dict_first = false;
        for (ClassObject* m : mro)
            if (m->release) {
                dealloc_base = m;
                // subtype_clear leaves an inherited managed dict to the base, so it still uses release_has_dict alone.
                release_dict_first = !m->release_has_dict || (this != m && m->release_managed_dict);
                break;
            }
    }
    // RefClass.dealloc_finalizes: a built-in type whose dealloc calls no finaliser though it has one (bytesio_dealloc,
    // stringio_dealloc, bufferedrwpair_dealloc). The class's own word: its subclasses die by subtype_dealloc, which calls it,
    // and the collection's pass and an explicit __del__ call it for both (RL-1150, RL-1151)
    bool dealloc_finalizes = true;
    std::size_t field_count() const { return field_index.size() + state_index.size() + shadowed.size(); }
    // the place of the name's cell among an object's fields (the hidden fields and the others share lay_out_fields' numbering),
    // -1 for a name the layout keeps no cell of (refmodel RefClass.field_place): a cache entry's place
    std::int32_t place_of(const Str* n) const {
        if (auto at = field_index.find(n); at != field_index.end()) return static_cast<std::int32_t>(at->second);
        if (auto at = state_index.find(n); at != state_index.end()) return static_cast<std::int32_t>(at->second);
        return -1;
    }
    bool has_dict = false;
    DictKind dict_kind = DictKind::Inline;       // which dict an instance has; a class that says nothing has its solid base's
    bool has_weakref = false;                    // room for weak references (RefClass.has_weakref)
    bool dict_without_getset = false;            // _thread._local: a subclass still gets a __dict__ of its own to show
    bool sequence_slots = false;                 // a C type written in Python, with sq_concat and sq_item and no number slots
    bool weak_proxy = false;                     // weakref.ProxyType and its kin: attribute access goes to the target
    // Py_TPFLAGS_METHOD_DESCRIPTOR (refmodel RefClass.method_descriptor): the class's objects are functions (function,
    // method_descriptor, wrapper_descriptor), which LOAD_ATTR's method form gives with the object as the first argument instead
    // of binding them (load_method); not inherited
    bool method_descriptor = false;
    std::uint8_t collection_flags = 0;           // a program's class: Py_TPFLAGS_SEQUENCE, Py_TPFLAGS_MAPPING (what match and __flags__ read)
    bool abstract = false;                       // Py_TPFLAGS_IS_ABSTRACT: set by __abstractmethods__, not inherited
    bool mapping_getitem = false;                // a C type written in Python whose __getitem__ is mp_subscript alone: no sq_item
    bool disallow_instantiation = false;         // Py_TPFLAGS_DISALLOW_INSTANTIATION, of a C type written in Python
    bool slot_tp_new = false;                    // tp_new is slot_tp_new: a class of the program's for which a __new__ that is no
                                                 // built-in's wrapper was ever found (update_one_slot keeps it; runtime/src/types.cpp)
    bool stored_new_wrapper = false;             // the name __new__ finds a built-in's wrapper stored in a class of the program's,
                                                 // which CPython's slot ignores: the allocator is the built-in base's (RL-841)
    bool forwards_attributes = false;            // types.GenericAlias's tp_getattro (getattr_impl), inherited
    // a C type's tp_getattro that answers these names from its struct before the generic lookup (getattr_impl): the name shown,
    // and the prelude's state field that holds the answer (decimal.Context's context_getattr: traps, flags); inherited
    const std::vector<std::pair<const Str*, const Str*>>* state_attributes = nullptr;
    bool struct_sequence = false;                // Objects/structseq.c's type: structseq_dealloc's order of release (RL-593)
    bool slots_ordered = false;                  // its own slots stand in the order type_new's sort of the name objects left them (RL-588)
    std::uint32_t repeated_slots = 0;            // names its own __slots__ has more than once: CPython makes a cell for each, which
                                                 // nothing can reach and only the size test of the default pickling state sees (RL-591)
    bool final_type = false;                     // a built-in type a class cannot derive from (no Py_TPFLAGS_BASETYPE)
    std::vector<const Str*> untraversed;        // fields tp_traverse does not visit (RL-909, RL-911)
    // attrs as a dict, made when a program first asks for a view of __dict__ (class_dict) and kept
    // equal to attrs from then on; its counts are dropped first, so attrs decides when a value dies
    DictObject* dict_view = nullptr;
    std::shared_ptr<SharedKeys> keys;
    // The release plan (detail::release_instance_dict): the promoted fields' places in the class's key order, made at the first
    // death that needs it after the keys grew or the fields were laid out again (the methods row's exact steps, Question 90's
    // 2 C); `covers`: every promoted field is in it, so the walk in an object's own insertion order has nothing left to take.
    // The order is the class's keys' and the object's, as before; the plan only spares the lookups at each death
    struct ReleasePlan {
        const SharedKeys* keys = nullptr;
        std::size_t size = SIZE_MAX;             // the keys' size when made; SIZE_MAX: no plan
        std::vector<std::uint32_t> places;
        bool covers = false;
    } release_plan;
    // Whether an object of the class dies plainly (detail::dies_plainly): asked once for the class's version
    struct PlainDeath {
        std::uint64_t version = NO_VERSION;
        bool plain = false;
    } plain_death;
    // allocate_instance's kind (the nearest of _io's types in the MRO, or none): asked of the MRO once, cleared where the MRO
    // is replaced after the class is made (hold_mro); the methods row's exact steps
    const ClassObject* alloc_kind = nullptr;
    bool alloc_kind_known = false;
    // Made for its metaclass's mro(), which has given no MRO yet (RefClass mro_hook, RL-940): `mro` is empty, so a lookup
    // finds nothing and __mro__ is None, it holds no count of an MRO and is not among its bases' subclasses
    bool mro_hook = false;
    // The hash its basic weak reference keeps (weakref_hash, the first time _abc's look-ups ask for it; -1 until then): what
    // the class's metaclass's __hash__ becomes afterwards is not asked (RL-938). The class's own field, as the reference lives
    // as long as the class (its bases' lists of subclasses hold it)
    std::int64_t reference_hash = -1;
    // ht_slots: the names of its __slots__ as the program gave them, where one is an object of a str subclass's, sorted as
    // type_new sorts them and held to the class's dealloc, after its names (RL-939); plain strs need no holding
    Obj slot_names;
    // RefClass.table_key. A C type's original tp_name, including any module prefix.
    // Borrows name until the first rename (set_type_name); a class of the program's
    // has no key. The prelude gives a type its final C name at registration.
    std::string_view table_key;
    ClassObject() : Object(Kind::Class) { flags |= IMMORTAL; }
    ClassObject(const std::string& initial, const std::vector<ClassObject*>& parents)
        : Object(Kind::Class), name(initial), bases(parents) { flags |= IMMORTAL; }

    std::vector<const Str*> own_slot_names() const {
        std::vector<const Str*> out;
        static const Str* const dict = intern("__dict__");
        static const Str* const weak = intern("__weakref__");
        if (slots) for (const Str* s : *slots) if (s != dict && s != weak) out.push_back(s);
        return out;
    }
    // own_slot_names in the order a release lets them go (each class's sorted by name, as type_new stores them; a built-in
    // type's fields in the order it declares them), made once: the collector's walk reads it at every object
    mutable std::optional<std::vector<const Str*>> slot_release_order;
    const std::vector<const Str*>& release_order_of_slots() const {
        if (!slot_release_order) {
            auto names = own_slot_names();
            if (hidden.empty() && !slots_ordered) std::sort(names.begin(), names.end(), [](const Str* a, const Str* b) { return a->text < b->text; });
            slot_release_order = std::move(names);
        }
        return *slot_release_order;
    }
    // _PyType_Lookup: (found, owner) or nullopt; the type cache's entry for the class's version and the name, else the walk
    // (type_lookup_slow), which fills the entry. Checking, the walk runs every time and is compared with the checking mode's
    // own table (type_cache_checked), so the probe here asks no flag. The entry's probe is inlined always:
    // it is every attribute access's lookup, and GCC's budget for a unit's growth by inlining, which ops.cpp reaches, otherwise
    // decides by the rest of the header whether it is (3% of a method call when the walk was not, measured 2026-11-24)
    [[gnu::always_inline]] std::optional<std::pair<Obj, ClassObject*>> lookup(const Str* n) const {
        if (cleared) [[unlikely]] return std::nullopt;   // find_name_in_mro with no tp_mro
        if (version != NO_VERSION) [[likely]] {
            const TypeCacheEntry& e = type_cache[type_cache_place(version, n)];
            if (e.version == version && e.name == n) [[likely]] {
                if (e.owner == nullptr) return std::nullopt;
                return std::pair{e.value, e.owner};
            }
        }
        return type_lookup_slow(this, n);
    }
    // the walk along the MRO itself, which no entry answers
    std::optional<std::pair<Obj, ClassObject*>> walk(const Str* n) const {
        for (ClassObject* c : mro)
            if (const Obj* v = c->attrs.find(n)) return std::pair{*v, c};
        return std::nullopt;
    }
    bool has(const char* n) const { return lookup(intern(n)).has_value(); }
    bool has(const Str* n) const { return lookup(n).has_value(); }
    // PyType_Modified: new versions for the class and every class that derives from it (none for an unversioned one)
    void bump() {
        version = unversioned ? NO_VERSION : versions().issue();
        for (ClassObject* s : subclasses) s->bump();
    }
    // type_setattro: the new value stored and the class modified before the old one is released
    // RefClass.set_mro: a metaclass's mro(): what every lookup walks from now on; the class has no version from now on
    // (type_mro_modified, as the metaclass's mro is not type's: a class of the MRO that is none of its bases reaches no
    // version of its when it changes; C-3-103)
    void set_mro(std::vector<ClassObject*> m) {
        hold_mro(std::move(m));
        unversioned = true;
        version = NO_VERSION;
        if (mro_hook) {                          // type_ready_add_subclasses, once mro_internal gave an MRO
            mro_hook = false;
            for (ClassObject* b : bases) b->subclasses.push_back(this);
        }
    }
    // tp_mro replaced (Py_XSETREF): the new one's classes held, then the old one's let go of, last to first
    void hold_mro(std::vector<ClassObject*> m) {
        alloc_kind_known = false;                // allocate_instance asks the new MRO
        plain_death = {};
        std::vector<ClassObject*> old = std::exchange(mro, std::move(m));
        if ((flags & IMMORTAL) || cleared) return;
        for (ClassObject* c : mro) incref(c);
        for (auto it = old.rbegin(); it != old.rend(); ++it) decref(*it);
    }
    // Hold the old value until the caller has committed any change to the native omissions.
    [[nodiscard]] Obj exchange_attr(const Str* n, Obj v) {
        Obj old = attrs.set(n, v);              // modified first (ClassAttrs)
        incref(v);
        if (dict_view != nullptr) {
            try {
                dict_store(dict_view, Obj::of(n), v);
            } catch (...) {
                // RefClass.set_attr: the two stores represent a single class dictionary.
                if (old.is_unset()) attrs.pop(n);
                else attrs.set(n, old);
                decref(v);
                throw;
            }
        }
        return old;
    }
    void set_attr(const Str* n, Obj v) { decref(exchange_attr(n, v)); }
    void del_attr(const Str* n) {
        if (!attrs.contains(n)) throw AttributeError(n->text);
        Obj old = attrs.pop(n);
        if (dict_view != nullptr) decref(dict_pop(dict_view, Obj::of(n)));
        decref(old);
    }
    void unregister() {
        leave_bases();
        std::erase(heap().classes, this);
    }
    void leave_bases() {                         // RefClass.leave_bases: tp_subclasses' weak references to it are gone
        for (ClassObject* b : bases) std::erase(b->subclasses, this);
    }
    // RefClass.dispose: the program lets go of a class it made; what the collector does to one nothing else holds is done in
    // place (type_clear, then the count's end). Defined with the collector below
    void dispose();
};

inline Obj ClassAttrs::set(const Str* k, Obj v) {
    owner_->bump();
    return map_.set(k, v);
}
inline Obj ClassAttrs::pop(const Str* k) {
    if (!map_.contains(k)) return Obj{};
    owner_->bump();
    return map_.pop(k);
}
inline std::vector<std::pair<const Str*, Obj>> ClassAttrs::take_all() {
    owner_->bump();
    return map_.take_all();
}
// the walk, and the type cache's entry made from it; checking, an entry that matches must be the walk's answer (TypeCache.check)
[[gnu::noinline]] inline std::optional<std::pair<Obj, ClassObject*>> type_lookup_slow(const ClassObject* c, const Str* n) {
    auto walked = c->walk(n);
    if (c->version == NO_VERSION) return walked;
    TypeCacheEntry& e = (heap().checking ? type_cache_checked : type_cache)[type_cache_place(c->version, n)];
    if (e.version == c->version && e.name == n) {          // a hit, checking
        bool same = walked ? e.owner == walked->second && e.value == walked->first : e.owner == nullptr;
        if (!same) throw ModelError("unsound type cache: " + c->name + "." + n->text + " cached another answer than the MRO's");
        return walked;
    }
    e = walked ? TypeCacheEntry{c->version, n, walked->first, walked->second} : TypeCacheEntry{c->version, n, Obj{}, nullptr};
    return walked;
}

namespace detail {
inline void release_type(ClassObject* c) {      // an object's class, let go of: a counted class only (C-3-12)
    if (c != nullptr && !(c->flags & IMMORTAL)) decref(c);
}
}  // namespace detail

// the builtin classes of the objects this header makes: immortal, no attributes
inline ClassObject* builtin_class(const char* name) {
    struct ByView {                              // looked up by the name's view: no std::string made for a look-up
        using is_transparent = void;
        std::size_t operator()(std::string_view s) const { return std::hash<std::string_view>{}(s); }
    };
    static std::unordered_map<std::string, std::unique_ptr<ClassObject>, ByView, std::equal_to<>> made;
    std::string_view key(name);
    auto it = made.find(key);
    if (it == made.end()) {
        auto c = std::make_unique<ClassObject>();
        c->name = key;
        c->qualname = key;
        c->table_key = c->name;
        c->mro = {c.get()};
        it = made.emplace(std::string(key), std::move(c)).first;
    }
    return it->second.get();
}
inline DictObject::DictObject() : Object(Kind::Dict) { cls = BELLA_CLASS("dict"); }
inline Function::Function(std::function<Obj(std::span<const Obj>)> f) : Object(Kind::Function), fn(std::move(f)) {
    cls = BELLA_CLASS("function");
}
inline SlotDescriptor::SlotDescriptor(const Str* n) : Object(Kind::SlotDescriptor), name(n) {
    cls = BELLA_CLASS("member_descriptor");
}
inline Marker::Marker(std::string t) : Object(Kind::Marker), text(std::move(t)) { cls = BELLA_CLASS("marker"); }

// C3 linearisation (the algorithm CPython uses)
inline std::vector<ClassObject*> c3(ClassObject* cls) {
    // RefClass's _c3: a sole ordinary base heads its own linearisation,
    // consuming the direct-bases list with it. Keep the general merge for
    // a metaclass's order or a base still waiting for its MRO.
    if (cls->bases.size() == 1) {
        ClassObject* base = cls->bases.front();
        if (!base->unversioned && !base->mro.empty() && base->mro.front() == base) {
            std::vector<ClassObject*> out;
            out.reserve(1 + base->mro.size());
            out.push_back(cls);
            out.insert(out.end(), base->mro.begin(), base->mro.end());
            return out;
        }
    }
    std::vector<std::vector<ClassObject*>> seqs{{cls}};
    for (ClassObject* b : cls->bases) seqs.push_back(b->mro);
    seqs.push_back(cls->bases);
    std::vector<ClassObject*> out;
    for (;;) {
        std::erase_if(seqs, [](const auto& s) { return s.empty(); });
        if (seqs.empty()) return out;
        ClassObject* head = nullptr;
        for (const auto& s : seqs) {
            bool in_tail = std::any_of(seqs.begin(), seqs.end(), [&](const auto& t) {
                return std::find(t.begin() + 1, t.end(), s.front()) != t.end();
            });
            if (!in_tail) { head = s.front(); break; }
        }
        if (head == nullptr) throw TypeError("inconsistent MRO");
        out.push_back(head);
        for (auto& s : seqs) if (!s.empty() && s.front() == head) s.erase(s.begin());
    }
}

struct ClassSpec {
    std::string name;
    std::vector<ClassObject*> bases = {};
    std::optional<std::vector<std::string>> slots = std::nullopt;
    std::vector<std::string> promoted = {};
    std::vector<std::pair<std::string, Obj>> attrs = {};
    std::vector<std::string> static_attributes = {};
    std::optional<std::vector<std::string>> native = std::nullopt;   // a built-in type's C fields (RefClass native)
    std::optional<DictKind> dict_kind = std::nullopt;                // which dict an instance has; nullopt: the solid base's
    std::vector<std::string> hidden = {};                            // of its slots, the fields with no name (RefClass hidden)
    std::vector<std::string> members = {};                           // of the hidden, those the type shows (RefClass members)
    std::vector<std::string> readonly = {};                          // of its slots, the read-only members (RefClass readonly)
    std::optional<std::vector<std::string>> release = std::nullopt;  // a built-in type's dealloc order (RefClass release)
    bool release_managed_dict = false;
    bool slots_ordered = false;                                      // the slots are in the order type_new's sort left them (RefClass slots_ordered)
    std::uint32_t repeated_slots = 0;                                // how many times its __slots__ names a slot again (RL-591)
    bool static_type = false;                                        // a built-in type: immortal (RefClass static)
    bool mro_hook = false;                                           // its metaclass's mro() gives its MRO (RefClass mro_hook)
};

// RefClass(release=...), also for a class that exists (the prelude's, presented as CPython's after its class statement):
// the class and every class that derives from it so far find their nearest dealloc again.
inline void set_release(ClassObject* c, std::vector<const Str*> order) {
    static const Str* const weak = intern("__weakref__");
    static const Str* const dict = intern("__dict__");
    std::vector<const Str*> named, fields = c->hidden_fields;
    for (const Str* n : order)
        if (n != weak && n != dict) named.push_back(n);
    std::sort(named.begin(), named.end());
    std::sort(fields.begin(), fields.end());
    if (named != fields) throw ModelError("a built-in type's dealloc names each of its fields once: '" + c->name + "'");
    // over a built-in base with fields the type's dealloc would end with the base's: refused, not half done (the model)
    if (!c->native_fields.empty()) throw ModelError("a dealloc of its own over a built-in base with fields is not written: '" + c->name + "'");
    c->release_has_weak = std::find(order.begin(), order.end(), weak) != order.end();
    c->release_has_dict = std::find(order.begin(), order.end(), dict) != order.end();
    if (c->release_managed_dict && !c->release_has_dict) throw ModelError("a managed dict must be named in the type's dealloc");
    c->release = std::move(order);
    std::vector<ClassObject*> todo{c};
    while (!todo.empty()) {
        ClassObject* k = todo.back();
        todo.pop_back();
        k->find_dealloc_base();
        k->plain_death = {};                     // asked of the dealloc it had
        for (ClassObject* sub : k->subclasses) todo.push_back(sub);
    }
}

// RefClass(hidden=...), for a class that exists: the built-in types the prelude writes are made by its class statements
// and presented as CPython's afterwards, and this is part of that. The fields keep their places, in the class and in every
// class that derives from it so far, so objects made before are as they were; the descriptors go, under new versions.
// Before any class of a program derives from it.
inline void hide_slots(ClassObject* c, const std::vector<const Str*>& names, const std::vector<const Str*>& members = {},
                       const std::vector<const Str*>& readonly = {}, const std::vector<const Str*>& boolean = {}) {
    std::vector<ClassObject*> todo{c}, family;
    while (!todo.empty()) {
        ClassObject* k = todo.back();
        todo.pop_back();
        if (std::find(family.begin(), family.end(), k) != family.end()) continue;
        family.push_back(k);
        for (ClassObject* sub : k->subclasses) todo.push_back(sub);
    }
    for (const Str* n : names) {
        if (c->hidden.contains(n)) continue;
        auto own = c->own_slot_names();
        if (std::find(own.begin(), own.end(), n) == own.end()) throw ModelError("a hidden field is one of the class's own __slots__");
        c->hidden.insert(n);
        // a member CPython's type shows keeps its descriptor (RefClass members), which reads the field's cell from now on
        bool shown = std::find(members.begin(), members.end(), n) != members.end();
        if (const Obj* d = c->attrs.find(n); d != nullptr && d->is_object() && d->object()->kind == Kind::SlotDescriptor) {
            if (!shown) c->del_attr(n);
            else {
                static_cast<SlotDescriptor*>(d->object())->readonly = std::find(readonly.begin(), readonly.end(), n) != readonly.end();
                static_cast<SlotDescriptor*>(d->object())->boolean = std::find(boolean.begin(), boolean.end(), n) != boolean.end();
            }
        }
        for (ClassObject* k : family) {
            // another class of the family that declares the name shares the cell, as a field of one name does: hidden
            // there too. The runtime's own types declare a field once; one declared again before this, with a cell of
            // its own behind the name's, is not a state this can make of it
            for (const auto& behind : k->shadowed)
                if (behind.name == n) throw ModelError("a field of a built-in type that a class of its family declared again: '" + n->text + "'");
            auto at = k->field_index.find(n);
            if (at == k->field_index.end()) continue;
            k->state_index[n] = at->second;
            k->field_index.erase(at);
            k->release_plan = {};                // the fields changed: the plan is made again, and the answer asked again
            k->plain_death = {};
            std::erase(k->slot_fields, n);
            k->hidden_fields.push_back(n);
            auto theirs = k->own_slot_names();
            if (k != c && std::find(theirs.begin(), theirs.end(), n) != theirs.end()) {
                k->hidden.insert(n);
                if (const Obj* d = k->attrs.find(n); d != nullptr && d->is_object() && d->object()->kind == Kind::SlotDescriptor) k->del_attr(n);
            }
        }
    }
}

// _layout_order: the order the layout is read in, C3's; where a metaclass's mro() will give an order C3 has none of, the
// bases' orders, each class once (CPython reads the layout along tp_base's chain, the same fields wherever C3 has an order)
inline std::vector<ClassObject*> layout_order(ClassObject* c, bool mro_hook) {
    if (!mro_hook)                               // type.mro(): a base waiting for its MRO is refused (refmodel: _layout_order)
        for (ClassObject* b : c->bases)
            if (b->mro.empty()) throw TypeError("Cannot extend an incomplete type '" + name_cut(b->name, 100) + "'");
    try {
        return c3(c);
    } catch (const TypeError&) {
        if (!mro_hook) throw;
    }
    std::vector<ClassObject*> out{c};
    for (ClassObject* b : c->bases)
        for (ClassObject* m : b->mro)
            if (std::find(out.begin(), out.end(), m) == out.end()) out.push_back(m);
    return out;
}

// The places of a class's fields in `fields`, its layout read in `order` (the MRO's; RefClass): the hidden fields, the slots, a
// built-in base's fields, the promoted fields, then the cells of declarations a nearer class repeats. The promoted fields are the
// MRO's where the class's dict is inline values, less a name the class keeps in a slot, a hidden field or a built-in base's field:
// a base's promoted attribute stays the dict's where the class cannot keep it (CPython's subclass whose dict has no inline values
// keeps it there as well)
inline void lay_out_fields(ClassObject* c, const std::vector<ClassObject*>& order) {
    auto in = [](const std::vector<const Str*>& v, const Str* n) { return std::find(v.begin(), v.end(), n) != v.end(); };
    c->promoted_fields.clear();
    if (c->dict_kind == DictKind::Inline)
        for (auto it = order.rbegin(); it != order.rend(); ++it)
            for (const Str* p : (*it)->promoted)
                if (!in(c->slot_fields, p) && !in(c->hidden_fields, p) && !in(c->native_fields, p) && !in(c->promoted_fields, p))
                    c->promoted_fields.push_back(p);
    c->state_index.clear();
    c->field_index.clear();
    c->shadowed.clear();
    c->release_plan = {};                        // the fields laid out again: the plan is made again, and the answer asked again
    c->plain_death = {};
    std::uint32_t i = 0;
    for (const Str* h : c->hidden_fields) c->state_index[h] = i++;      // first: a field keeps its place in every class that derives
    for (const Str* s : c->slot_fields) c->field_index[s] = i++;
    for (const Str* n : c->native_fields)                // one under a slot's name has its cell behind the slot's, below
        if (!c->field_index.contains(n)) c->field_index[n] = i++;
    for (const Str* p : c->promoted_fields) c->field_index[p] = i++;
    // a declaration that a nearer class repeats: a cell of its own, the base-most first (RefClass.shadowed_fields)
    std::unordered_map<const Str*, const ClassObject*> nearest;
    std::vector<std::pair<ClassObject*, const Str*>> behind;
    for (ClassObject* k : order)
        for (const Str* s : k->own_slot_names()) {
            if (k->hidden.contains(s)) continue;
            if (nearest.try_emplace(s, k).first->second != k && std::find(behind.begin(), behind.end(), std::pair{k, s}) == behind.end())
                behind.emplace_back(k, s);
        }
    for (auto it = behind.rbegin(); it != behind.rend(); ++it) c->shadowed.push_back({it->first, it->second, i++});
    // a slot under the name of a field of the built-in base (class E(Exception): __slots__ = ("args",)): the base's field
    // is a declaration behind the name's, with no class to name
    for (const Str* n : c->native_fields)
        if (in(c->slot_fields, n)) c->shadowed.push_back({nullptr, n, i++});
}

// RefClass.__init__
inline ClassObject* make_class(const ClassSpec& spec) {
    auto* c = new ClassObject(spec.name, spec.bases);
    if (!spec.static_type) {                     // counted: the creator's count (type_new returns a new reference)
        c->flags &= ~IMMORTAL;
        c->refs = 1;
    } else {
        c->qualname = spec.name;                 // a counted class gets its actual __qualname__ in type_new_builtin
        c->table_key = c->name;
    }
    c->cls = BELLA_CLASS("type");
    c->mro = layout_order(c, spec.mro_hook);     // the layout's order; a class made for its metaclass's mro() has no MRO
    c->mro_hook = spec.mro_hook;                 // until the hook gives one (set_mro)
    if (!spec.mro_hook)
        for (ClassObject* m : c->mro) incref(m);     // tp_mro's counts, the class's own first, then tp_bases'
    for (ClassObject* b : c->bases) incref(b);
    c->unversioned = std::any_of(c->bases.begin(), c->bases.end(), [](ClassObject* b) { return b->unversioned; });
    // The namespace, plus room for the member descriptors, __dict__, __weakref__ and __doc__.
    // These are capacity hints only. Each write still takes its version at ClassAttrs::set.
    c->attrs.reserve(spec.attrs.size() + (spec.slots ? spec.slots->size() : 0) + 3);
    for (auto& [k, v] : spec.attrs) {
        c->attrs.set(intern(k), v);
        incref(v);
    }
    c->version = c->unversioned ? NO_VERSION : versions().issue();
    if (!spec.mro_hook)
        for (ClassObject* b : c->bases) b->subclasses.push_back(c);
    if (spec.slots) {
        c->slots.emplace();
        for (const auto& s : *spec.slots) c->slots->push_back(intern(s));
    }
    for (const auto& p : spec.promoted) c->promoted.push_back(intern(p));
    bool own_dict = !spec.slots || std::find(spec.slots->begin(), spec.slots->end(), "__dict__") != spec.slots->end();
    c->has_dict = own_dict || std::any_of(c->bases.begin(), c->bases.end(), [](ClassObject* b) { return b->has_dict; });
    bool own_weak = !spec.slots || std::find(spec.slots->begin(), spec.slots->end(), "__weakref__") != spec.slots->end();
    c->has_weakref = own_weak || std::any_of(c->bases.begin(), c->bases.end(), [](ClassObject* b) { return b->has_weakref; });
    c->forwards_attributes = std::any_of(c->bases.begin(), c->bases.end(), [](ClassObject* b) { return b->forwards_attributes; });
    for (ClassObject* b : c->bases)
        if (b->state_attributes != nullptr) c->state_attributes = b->state_attributes;
    {
        auto own = c->own_slot_names();
        for (const auto& h : spec.hidden) {
            if (std::find(own.begin(), own.end(), intern(h)) == own.end()) throw ModelError("a hidden field is one of the class's own __slots__");
            c->hidden.insert(intern(h));
        }
        auto listed = [](const std::vector<std::string>& names, const Str* s) { return std::find(names.begin(), names.end(), s->text) != names.end(); };
        for (const auto& m : spec.members)
            if (!c->hidden.contains(intern(m))) throw ModelError("a member is one of the class's hidden fields");
        for (const auto& r : spec.readonly)
            if (std::find(own.begin(), own.end(), intern(r)) == own.end()) throw ModelError("a read-only member is one of the class's own __slots__");
        for (const Str* s : own)
            if (c->attrs.contains(s) && (!c->hidden.contains(s) || listed(spec.members, s)))
                throw ModelError("'" + s->text + "' in __slots__ conflicts with class variable");
        // type_new_slots sorts them, and tp_members' order is the class dict's (code points: UTF-8's order); names that were
        // sorted as objects, by a str subclass's own __lt__, come in that order (RL-588)
        c->slots_ordered = spec.slots_ordered;
        c->repeated_slots = spec.repeated_slots;
        if (!spec.slots_ordered) std::sort(own.begin(), own.end(), [](const Str* x, const Str* y) { return x->text < y->text; });
        for (const Str* s : own) {
            if (c->hidden.contains(s) && !listed(spec.members, s)) continue;   // a field of the C struct: no member of the type
            auto* d = new SlotDescriptor(s);
            d->owner = c;                        // descr_new: the member holds its type
            incref(c);
            d->readonly = listed(spec.readonly, s);
            incref(d);
            c->attrs.set(s, Obj::of(d));
        }
    }
    auto add_unique = [](std::vector<const Str*>& out, const Str* n) {
        if (std::find(out.begin(), out.end(), n) == out.end()) out.push_back(n);
    };
    for (auto it = c->mro.rbegin(); it != c->mro.rend(); ++it)
        for (const Str* s : (*it)->own_slot_names()) add_unique((*it)->hidden.contains(s) ? c->hidden_fields : c->slot_fields, s);
    for (const Str* p : c->promoted)
        if (std::find(c->slot_fields.begin(), c->slot_fields.end(), p) != c->slot_fields.end())
            throw ModelError("promoted field '" + p->text + "' collides with a slot");
    if (spec.dict_kind) {
        c->dict_kind = *spec.dict_kind;
    } else {
        for (std::size_t k = 1; k < c->mro.size(); ++k)
            if (c->mro[k]->dict_kind != DictKind::Inline) {
                c->dict_kind = c->mro[k]->dict_kind;
                break;
            }
    }
    if (c->dict_kind != DictKind::Inline && !c->promoted.empty())
        throw ModelError("promoted fields are values kept in the object: an inline class's only");
    if (spec.native) {
        c->native.clear();
        for (const auto& n : *spec.native) c->native.push_back(intern(n));
        c->native_declared = true;
    } else {
        for (std::size_t k = 1; k < c->mro.size(); ++k)
            if (c->mro[k]->native_declared) {
                c->native = c->mro[k]->native;
                break;
            }
    }
    for (const Str* n : c->native)
        if (n != BELLA_NAME("__dict__")) {
            if (std::find(c->promoted.begin(), c->promoted.end(), n) != c->promoted.end())
                throw ModelError("'" + n->text + "' is a field of a built-in base");
            c->native_fields.push_back(n);
        }
    lay_out_fields(c, c->mro);
    c->release_managed_dict = spec.release_managed_dict;
    if (spec.release) {
        std::vector<const Str*> order;
        for (const auto& n : *spec.release) order.push_back(intern(n));
        set_release(c, std::move(order));
    } else {
        if (spec.release_managed_dict) throw ModelError("a managed dict must be named in the type's dealloc");
        c->find_dealloc_base();
    }
    c->keys = std::make_shared<SharedKeys>();
    for (const auto& n : spec.static_attributes) c->keys->note(intern(n));   // the tuple's order (RL-1227)
    heap().classes.push_back(c);
    if (spec.mro_hook) {                         // the layout is read: no MRO until the metaclass's mro() gives one
        c->mro.clear();
        c->bump();                               // what a lookup found along the layout's order is behind it
    }
    return c;
}

// RefClass.promote: type_new's layout of a class statement's instance attributes (phase 2's C4). Of `names` (its
// __static_attributes__), those its shared keys took become promoted fields, held in the object until its dict is exposed,
// where the class's dict is CPython's inline values; a program sees the same either way. The layout is the class's own, so
// type_new asks before anything can see the class (no instance, no subclass), once it knows the dict's kind.
inline std::vector<const Str*> promote(ClassObject* c, const std::vector<const Str*>& names) {
    if (!c->subclasses.empty()) throw ModelError("a class's layout is fixed once it has a subclass");
    std::vector<const Str*> made;
    auto in = [](const std::vector<const Str*>& v, const Str* n) { return std::find(v.begin(), v.end(), n) != v.end(); };
    if (c->has_dict && c->dict_kind == DictKind::Inline && c->keys)
        for (const Str* n : names)
            if (c->keys->contains(n) && !in(c->slot_fields, n) && !in(c->native_fields, n) && !in(c->hidden_fields, n) &&
                !in(c->promoted_fields, n) && !in(made, n))
                made.push_back(n);
    c->promoted.insert(c->promoted.end(), made.begin(), made.end());
    // laid out again under the dict's kind type_new found, which a base's promoted fields follow (lay_out_fields); a class made
    // for its metaclass's mro() has no MRO yet, and its layout is read in the order make_class read it
    lay_out_fields(c, c->mro.empty() ? layout_order(c, true) : c->mro);
    return made;
}

// ---- instances (refmodel RefObject) ----
// An instance that keeps its values in it takes one of the places its class's shared keys have (SharedKeys::instance_made).
// Only after the last allocation, so a failed constructor takes neither a count nor a place (RL-1418).
inline void instance_made(ClassObject* c) {
    incref(c);                                   // PyType_GenericAlloc: an object of a heap type holds its type (RefObject)
    if (c->has_dict && c->dict_kind == DictKind::Inline && c->keys) c->keys->instance_made();
}
// One block: this header, then the cells of its fields (the class's field_index and the others' numbering; Unset: absent),
// then the order its __dict__-backed values were first stored in, as places among the cells (RefObject.places): a place is
// there once, while its cell holds a value, so the room for one of each promoted field is enough and a store never allocates.
// From the first name the class does not keep in the object on, the whole order is by name, in `mixed` (RefObject.mixed); an
// object of more cells than a place can number has it from the start
struct Instance : Object {
    DictObject* dict = nullptr;                 // before exposure: the names not promoted; after: the __dict__
    std::vector<const Str*>* mixed = nullptr;
    std::uint32_t cells;
    std::uint16_t ordered = 0;                  // how many places the order holds (while there is no `mixed`)
    static constexpr std::size_t MOST_PLACES = 0xFFFF;
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& cell(std::size_t place) {
#ifdef BELLA_CHECK_CELLS
        if (place >= cells) throw ModelError("a place past an object's cells");   // in its block all the same: no sanitizer sees it
#endif
        return reinterpret_cast<Obj*>(this + 1)[place];
    }
    std::uint16_t* places() { return reinterpret_cast<std::uint16_t*>(reinterpret_cast<Obj*>(this + 1) + cells); }
    const std::uint16_t* places() const { return const_cast<Instance*>(this)->places(); }
    Obj& field(const Str* n) { return cell(cls->field_index.at(n)); }
    Obj& state(const Str* n) { return cell(cls->state_index.at(n)); }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
    ~Instance() { delete mixed; }
    // the block's size is the class's: freed without one (a sized delete would say this header's)
    static void operator delete(void* p) { ::operator delete(p); }
private:
    struct Room { std::size_t bytes; };
    static void* operator new(std::size_t, Room r) { return ::operator new(r.bytes); }
    static void operator delete(void* p, Room) { ::operator delete(p); }
    Instance(ClassObject* c, std::size_t n) : Object(Kind::Instance), cells(static_cast<std::uint32_t>(n)) {
        cls = c;
        std::uninitialized_fill_n(reinterpret_cast<Obj*>(this + 1), n, Obj{});
        if (n > MOST_PLACES) [[unlikely]] mixed = new std::vector<const Str*>;
        instance_made(c);
    }
    friend Instance* new_instance(ClassObject* c);
};
static_assert(sizeof(Instance) % alignof(Obj) == 0);
inline Instance* new_instance(ClassObject* c) {
    std::size_t n = c->field_count();
    std::size_t places = n > Instance::MOST_PLACES ? 0 : c->promoted_fields.size();
    return new (Instance::Room{sizeof(Instance) + n * sizeof(Obj) + places * sizeof(std::uint16_t)}) Instance(c, n);
}

// An object's cells and its order, whichever way it keeps them: an Instance in its block, an object of a built-in kind beside
// its data in two vectors
template <class T>
inline Obj& cell(T* o, std::size_t place) { return o->fields[place]; }
inline Obj& cell(Instance* o, std::size_t place) { return o->cell(place); }
template <class T>
inline bool order_empty(const T* o) { return o->order.empty(); }
inline bool order_empty(const Instance* o) { return o->mixed != nullptr ? o->mixed->empty() : o->ordered == 0; }
// f(name) for each, in the order they were first stored; f may empty the cells and not change the order
template <class T, class F>
inline void each_ordered(const T* o, F&& f) {
    for (const Str* n : o->order) f(n);
}
template <class F>
inline void each_ordered(const Instance* o, F&& f) {
    if (o->mixed != nullptr) {
        for (const Str* n : *o->mixed) f(n);
    } else if (o->ordered != 0) {
        const auto& kept = o->cls->promoted_fields;
        std::size_t first = o->cls->field_index.at(kept[0]);    // theirs are one after the other (lay_out_fields)
        for (std::size_t i = 0; i < o->ordered; ++i) f(kept[o->places()[i] - first]);
    }
}
// A promoted field stored, whose cell held nothing (RefObject.order_note)
template <class T>
inline void order_note_kept(T* o, const Str* name, const Obj&) {
    if (o->order.capacity() == 0)                // one allocation for the names the class keeps in the object
        o->order.reserve(std::max<std::size_t>(4, o->cls->promoted_fields.size()));
    o->order.push_back(name);
}
inline void order_note_kept(Instance* o, const Str* name, const Obj& stored) {
    if (o->mixed != nullptr) [[unlikely]] return o->mixed->push_back(name);
#ifdef BELLA_CHECK_CELLS
    if (o->ordered >= o->cls->promoted_fields.size()) throw ModelError("an object's order holds a place twice: no room for '" + name->text + "'");
#endif
    o->places()[o->ordered++] = static_cast<std::uint16_t>(&stored - reinterpret_cast<const Obj*>(o + 1));
}
// A name the class does not keep in the object stored, which it did not have
template <class T>
inline void order_note_other(T* o, const Str* name) { o->order.push_back(name); }
inline void order_note_other(Instance* o, const Str* name) {
    if (o->mixed == nullptr) {
        auto all = std::make_unique<std::vector<const Str*>>();
        all->reserve(o->ordered + std::size_t{4});
        each_ordered(o, [&](const Str* n) { all->push_back(n); });
        o->mixed = all.release();
        o->ordered = 0;
    }
    o->mixed->push_back(name);
}
template <class T>
inline void order_forget(T* o, const Str* name) { std::erase(o->order, name); }
inline void order_forget(Instance* o, const Str* name) {
    if (o->mixed != nullptr) {
        std::erase(*o->mixed, name);
        return;
    }
    std::uint16_t* end = o->places() + o->ordered;
    std::uint16_t* at = std::find(o->places(), end, static_cast<std::uint16_t>(o->cls->field_index.at(name)));
    if (at == end) return;
    std::copy(at + 1, end, at);
    --o->ordered;
}
// What empties the promoted fields of an object that may be used again empties the order with them: one the collector cleared may
// be stored to again. A plain death (dies_plainly) leaves the order, its object freed next
template <class T>
inline void order_clear(T* o) { o->order.clear(); }
inline void order_clear(Instance* o) {
    o->ordered = 0;
    if (o->mixed == nullptr) return;
    if (o->cells > Instance::MOST_PLACES) return o->mixed->clear();
    delete std::exchange(o->mixed, nullptr);
}

// An instance of a program's subclass of dict (decision 2026-11-03: a subclass of a built-in type is
// that type's object): a dict, its entries its own, with the subclass's attribute storage beside them,
// as Instance has it (refmodel RefObject with a payload). The attribute machinery below takes either.
struct DictInstance : DictObject {
    std::vector<Obj> fields;
    DictObject* dict = nullptr;
    std::vector<const Str*> order;
    explicit DictInstance(ClassObject* c) {
        fields.assign(c->field_count(), Obj{});
        cls = c;
        instance_made(c);
        flags |= HAS_ATTRIBUTES;
    }
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& field(const Str* n) { return fields[cls->field_index.at(n)]; }
    Obj& state(const Str* n) { return fields[cls->state_index.at(n)]; }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
};
// An instance of a program's subclass of int: its value and the subclass's attribute storage. The
// value is an immediate's, or, beyond them, limbs and a sign (value is then 0; bigint.cpp reads them).
// It is no object, so it dies as an instance does (decision 2026-11-03).
struct IntInstance : Object {
    std::int64_t value;
    std::vector<std::uint64_t> limbs;
    bool negative = false;
    std::vector<Obj> fields;
    DictObject* dict = nullptr;
    std::vector<const Str*> order;
    IntInstance(ClassObject* c, std::int64_t v) : Object(Kind::IntInstance), value(v) {
        fields.assign(c->field_count(), Obj{});
        cls = c;
        instance_made(c);
        flags |= HAS_ATTRIBUTES;
    }
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& field(const Str* n) { return fields[cls->field_index.at(n)]; }
    Obj& state(const Str* n) { return fields[cls->state_index.at(n)]; }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
};
// A float, and an instance of a program's subclass of float: as IntInstance, with a value that is the same
// field in both.
struct Float : Object {
    double value;
    explicit Float(double v) : Object(Kind::Float), value(v) {}
};
struct FloatInstance : Float {
    std::vector<Obj> fields;
    DictObject* dict = nullptr;
    std::vector<const Str*> order;
    FloatInstance(ClassObject* c, double v) : Float(v) {
        fields.assign(c->field_count(), Obj{});
        kind = Kind::FloatInstance;
        ++containers_alive;                      // the base was counted as no container, and the count is given back by the final kind (RL-1435)
        cls = c;
        instance_made(c);
        flags |= HAS_ATTRIBUTES;
    }
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& field(const Str* n) { return fields[cls->field_index.at(n)]; }
    Obj& state(const Str* n) { return fields[cls->state_index.at(n)]; }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
};
// A tuple, and an instance of a program's subclass of tuple. Its kind stays Tuple, as PyTuple_Check says
// yes of it; what only an exact tuple does asks is_exact_tuple, and what a subclass may override asks first.
struct Tuple : Object {                          // owns one count of each item
    std::vector<Obj> items;
    // ob_hash (CPython 3.14 and later): tuple_hash's answer once it has one, -1 until then, so the items are asked for their
    // hashes once however often the tuple is hashed or looked up (RL-574, C-6-24). What uses a tuple again with other items
    // forgets it (_PyTuple_Recycle: the prelude's _tuple_set)
    mutable std::int64_t hash = -1;
    Tuple();
};
struct TupleInstance : Tuple {
    std::vector<Obj> fields;
    DictObject* dict = nullptr;
    std::vector<const Str*> order;
    explicit TupleInstance(ClassObject* c) {
        fields.assign(c->field_count(), Obj{});
        cls = c;
        instance_made(c);
        flags |= HAS_ATTRIBUTES;
    }
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& field(const Str* n) { return fields[cls->field_index.at(n)]; }
    Obj& state(const Str* n) { return fields[cls->state_index.at(n)]; }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
};
// A list, and an instance of a program's subclass of list (C-3-51): as Tuple and TupleInstance, its kind stays List, as
// PyList_Check says yes of it; what only an exact list does asks is_exact_list, and what a subclass may override asks first.
struct List : Object {                           // owns one count of each item
    std::vector<Obj> items;
    List();
};
struct ListInstance : List {
    std::vector<Obj> fields;
    DictObject* dict = nullptr;
    std::vector<const Str*> order;
    explicit ListInstance(ClassObject* c) {
        fields.assign(c->field_count(), Obj{});
        cls = c;
        instance_made(c);
        flags |= HAS_ATTRIBUTES;
    }
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& field(const Str* n) { return fields[cls->field_index.at(n)]; }
    Obj& state(const Str* n) { return fields[cls->state_index.at(n)]; }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
};
struct SetObject : Object {
    struct Entry {
        Obj key;                                 // Unset: empty (hash 0) or a dummy (hash -1)
        std::int64_t hash = 0;
    };
    std::vector<Entry> table;
    std::size_t fill = 0, used = 0;
    std::size_t finger = 0;                      // where set.pop looks next; zero in a new set only (a clear keeps it)
    // Which table this is, counted up each time the set takes another one (a resize, a clear, a swapped body). The C knows
    // a table by its address, and a look-up starts again when a comparison left another; an address can come back from the
    // allocator, a number cannot, so a look-up here starts again wherever the set took another table (RL-1327; D-58's class)
    std::uint64_t tables = 0;
    std::int64_t hash = -1;                      // a frozenset's hash once it was asked for (frozenset_hash); -1: not yet
    bool frozen;
    explicit SetObject(bool frozen_set);
};
// An instance of a program's subclass of set or frozenset (decision 2026-11-03: a subclass of a built-in type is that type's
// object): kind Set, flag HAS_ATTRIBUTES, the attribute storage beside the table. set itself keeps a weak reference list, so the
// instance's weak references are cleared by set_dealloc, after its slots and its dict (subtype_dealloc leaves them to the base).
struct SetInstance : SetObject {
    std::vector<Obj> fields;
    DictObject* dict = nullptr;
    std::vector<const Str*> order;
    SetInstance(ClassObject* c, bool frozen_set) : SetObject(frozen_set) {
        fields.assign(c->field_count(), Obj{});
        cls = c;
        instance_made(c);
        flags |= HAS_ATTRIBUTES;
    }
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& field(const Str* n) { return fields[cls->field_index.at(n)]; }
    Obj& state(const Str* n) { return fields[cls->state_index.at(n)]; }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
};
struct BytesObject : Object {                    // bytes and bytearray: their octets; a bytearray's change
    std::string data;
    std::int64_t hash = -1;                      // a bytes's, once computed
    std::int64_t exports = 0;                    // a bytearray's ob_exports: while it is not 0 it cannot change size (re's scanner holds one)
    BytesObject(Kind k, std::string d);
};
// An instance of a program's subclass of bytes or bytearray: its kind stays the base's, flag HAS_ATTRIBUTES, the attribute storage
// beside the octets. bytes has an item size, so its subclass gets no weak reference unless asked and no slots but __dict__.
struct BytesInstance : BytesObject {
    std::vector<Obj> fields;
    DictObject* dict = nullptr;
    std::vector<const Str*> order;
    BytesInstance(ClassObject* c, Kind k, std::string d) : BytesObject(k, std::move(d)) {
        fields.assign(c->field_count(), Obj{});
        cls = c;
        instance_made(c);
        flags |= HAS_ATTRIBUTES;
    }
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& field(const Str* n) { return fields[cls->field_index.at(n)]; }
    Obj& state(const Str* n) { return fields[cls->state_index.at(n)]; }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
};
// An instance of a program's subclass of str: kind stays Str, as PyUnicode_Check says yes of it, and the attribute storage is beside the
// text. What reads the text needs no change; what only an exact str does asks is_exact_str; what a subclass may override asks first.
struct StrInstance : Str {
    std::vector<Obj> fields;
    DictObject* dict = nullptr;
    std::vector<const Str*> order;
    StrInstance(ClassObject* c, std::string text) : Str(std::move(text), false) {
        fields.assign(c->field_count(), Obj{});
        cls = c;
        instance_made(c);
        flags |= HAS_ATTRIBUTES;
    }
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& field(const Str* n) { return fields[cls->field_index.at(n)]; }
    Obj& state(const Str* n) { return fields[cls->state_index.at(n)]; }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
};
// A complex, and an instance of a program's subclass of complex: as Float and FloatInstance.
struct Complex : Object {
    double real, imag;
    Complex(double r, double i) : Object(Kind::Complex), real(r), imag(i) {}
};
struct ComplexInstance : Complex {
    std::vector<Obj> fields;
    DictObject* dict = nullptr;
    std::vector<const Str*> order;
    ComplexInstance(ClassObject* c, double r, double i) : Complex(r, i) {
        fields.assign(c->field_count(), Obj{});
        kind = Kind::ComplexInstance;
        ++containers_alive;                      // the base was counted as no container, and the count is given back by the final kind (RL-1435)
        cls = c;
        instance_made(c);
        flags |= HAS_ATTRIBUTES;
    }
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& field(const Str* n) { return fields[cls->field_index.at(n)]; }
    Obj& state(const Str* n) { return fields[cls->state_index.at(n)]; }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
};
inline bool has_attributes(const Object* o) { return (o->flags & HAS_ATTRIBUTES) != 0; }
// An object of an extensible kind (bella/runtime.hpp's EnumerateObject, ZipObject, ...): the kind's struct derives from this one.
// Its type's own object leaves the storage empty; an object of a program's subclass of the type (HAS_ATTRIBUTES) keeps that
// class's attribute storage here, as the instance kinds above keep it beside a built-in's data, and dies by the same path:
// subtype_dealloc's part (release_attributes), then the kind's own dealloc, its destroyer, which frees the object
struct Extensible : Object {
    std::vector<Obj> fields;
    DictObject* dict = nullptr;
    std::vector<const Str*> order;
    // tp_alloc: an object of `c`, the kind's type `type` or a program's class that derives from it. `own_storage`: the type's own
    // objects have the storage too (a C type with tp_dictoffset and tp_weaklistoffset of its own: _io's base classes)
    Extensible(Kind k, ClassObject* type, ClassObject* c, bool own_storage = false) : Object(k) {
        cls = type;
        if (c != type || own_storage) {
            fields.assign(c->field_count(), Obj{});
            cls = c;
            instance_made(c);
            flags |= HAS_ATTRIBUTES;
        }
    }
    bool exposed() const { return (flags & DICT_EXPOSED) != 0; }
    Obj& field(const Str* n) { return fields[cls->field_index.at(n)]; }
    Obj& state(const Str* n) { return fields[cls->state_index.at(n)]; }
    bool has_field(const Str* n) const { return cls->field_index.contains(n); }
};
// the attribute storage of an object of an extensible kind whose class is a program's subclass; nullptr for any other object
inline Extensible* extended(Object* o) {
    return (o->flags & HAS_ATTRIBUTES) != 0 && extensible_kind(o->kind) ? static_cast<Extensible*>(o) : nullptr;
}

inline bool is_instance(Obj v) { return v.is_object() && v.object()->kind == Kind::Instance; }
// Python's rule: an object whose type has __get__ is a descriptor (a function, a property, an
// instance of a class with __get__); with __set__ or __delete__ too, a data descriptor.
inline bool is_descriptor(Obj found) {
    return found.is_object() && found.object()->cls != nullptr && found.object()->cls->has(BELLA_NAME("__get__"));
}
inline bool is_data_descriptor(Obj found) {
    if (found.is_object() && found.object()->kind == Kind::SlotDescriptor) return true;
    return found.is_object() && found.object()->cls != nullptr &&
           (found.object()->cls->has(BELLA_NAME("__set__")) || found.object()->cls->has(BELLA_NAME("__delete__")));
}
// A finaliser written in Python is called by the runtime, which reports what it raises as
// unraisable: a death never propagates an exception (review 2026-11-03, A9-4).
using FinalizerHook = void (*)(Obj fn, Obj self);
inline FinalizerHook& finalizer_hook() {
    static FinalizerHook hook = nullptr;
    return hook;
}

// Whether the exception being handled is an AttributeError the runtime raised for Python code
// (a property or a __get__ written in Python), so that __getattr__ is tried as for this header's
// own AttributeError. Called inside a catch block.
using AttributeErrorHook = bool (*)();
inline AttributeErrorHook& attribute_error_hook() {
    static AttributeErrorHook hook = nullptr;
    return hook;
}

// A name nothing in the class or the instance provides. The runtime refuses it (bella::NotImplemented)
// when a built-in class in the MRO has it in CPython and the runtime lacks it yet: CPython would
// have found it, and neither __getattr__ nor AttributeError is the answer. Without the runtime,
// this header's classes have no built-in names.
using MissingNameHook = void (*)(Obj obj, const Str* name);
inline MissingNameHook& missing_name_hook() {
    static MissingNameHook hook = nullptr;
    return hook;
}

// How slot_tp_getattr_hook calls the __getattr__ it found (CPython's call_attribute), for the
// runtime's kinds of callable: a function or method descriptor with the object and the name,
// another descriptor bound first and called with the name, anything else with the name alone.
// Returns a new reference. Without it, this header's functions and instances are all there is.
using CallAttributeHook = Obj (*)(Obj hook, Obj obj, Obj name);
inline CallAttributeHook& call_attribute_hook() {
    static CallAttributeHook hook = nullptr;
    return hook;
}

// The runtime (bella/runtime.hpp) calls every other kind of callable; returns a new reference.
using CallHook = Obj (*)(Obj fn, std::span<const Obj> args);
inline CallHook& call_hook() {
    static CallHook hook = nullptr;
    return hook;
}
inline Obj call(Obj fn, std::initializer_list<Obj> args) {
    if (fn.is_object() && fn.object()->kind == Kind::Function) {
        std::vector<Obj> a(args);
        return static_cast<Function*>(fn.object())->fn(a);
    }
    if (call_hook() != nullptr) return call_hook()(fn, std::span<const Obj>(args.begin(), args.size()));
    throw TypeError("object is not callable");
}

// What a class has under a special name, called as a method of `self` (CPython's lookup_method and its unbound call, which
// slot_tp_descr_set uses for __set__ and __delete__): a function, or a method of a built-in type, is given `self` first;
// anything else is bound by its own __get__, if it has one, and called with the rest alone (`__set__ = staticmethod(f)`
// calls f(obj, value): review A39, RL-878). __get__ itself is not called this way: slot_tp_descr_get calls what the type
// has under the name as it is. The kinds are the runtime's to tell, which installs the hook; in this header's own tests
// every callable is a function. Returns a new reference.
using CallMethodHook = Obj (*)(Obj fn, Obj self, std::span<const Obj> rest);
inline CallMethodHook& call_method_hook() {
    static CallMethodHook hook = nullptr;
    return hook;
}
inline Obj call_method(Obj fn, Obj self, std::initializer_list<Obj> rest) {
    if (call_method_hook() != nullptr && !(fn.is_object() && fn.object()->kind == Kind::Function))
        return call_method_hook()(fn, self, std::span<const Obj>(rest.begin(), rest.size()));   // which holds fn as CPython does
    Ref hold = Ref::share(fn);
    std::vector<Obj> a{self};
    a.insert(a.end(), rest.begin(), rest.end());
    if (fn.is_object() && fn.object()->kind == Kind::Function) return static_cast<Function*>(fn.object())->fn(a);
    if (call_hook() != nullptr) return call_hook()(fn, std::span<const Obj>(a.data(), a.size()));
    throw TypeError("object is not callable");
}

// ---- inline caches (refmodel CacheEntry, Site) ----
enum class Plan : std::uint8_t {
    DataDescriptor, Slot, Field, InstanceDict, ClassAttr, NonDataDescriptor, GetAttrHook, UncachedValue, Raise,
    State,                         // a member whose cell is a field of the built-in type's own (RefClass members)
    StoreField                     // a store's entry (STORE_ATTR_INSTANCE_VALUE; refmodel STORE_FIELD): a promoted field
};
// The cell of the slot `name` that `owner` declares (refmodel _cell_of): in the object's state when the class keeps it as a
// field of the built-in type's own; at a place of the declaration's own when a nearer class of the object's MRO declares the
// name again; among the object's fields, by the name, in every other case (no owner: a built-in's native field).
inline const ClassObject::ShadowedSlot* slot_behind(const ClassObject* cls, const ClassObject* owner, const Str* name) {
    for (const auto& s : cls->shadowed)              // empty for all but a class with a slot declared again
        if (s.owner == owner && s.name == name) return &s;
    return nullptr;
}
template <class T>
inline Obj& slot_cell(T* obj, const ClassObject* owner, const Str* name) {
    if (owner != nullptr && owner->hidden.contains(name)) return obj->state(name);
    if (!obj->cls->shadowed.empty())
        if (const auto* behind = slot_behind(obj->cls, owner, name)) return cell(obj, behind->place);
    return obj->field(name);
}
// The cell a member reads and stores: its own declaration's, whatever name a class has the member under (_member_cells)
inline bool member_in_state(const SlotDescriptor* d) { return d->owner != nullptr && d->owner->hidden.contains(d->name); }
template <class T>
inline Obj& member_cell(T* obj, const SlotDescriptor* d) { return slot_cell(obj, d->owner, d->name); }
// descr_check: a member applies to the objects of its class and of the classes that derive from it. One that a class which
// is neither has under a name is a TypeError for a read, a store and a delete alike (RL-563)
inline void member_applies(const ClassObject* cls, const SlotDescriptor* d) {
    if (d->owner == nullptr || d->owner == cls || std::find(cls->mro.begin(), cls->mro.end(), d->owner) != cls->mro.end()) return;
    throw TypeError("descriptor '" + d->name->text + "' for '" + name_cut(d->owner->name, 100) + "' objects doesn't apply to a '" + name_cut(cls->name, 100) + "' object");
}
struct CacheEntry {                // immutable once installed
    std::uint64_t version;         // names the class and its state: no class pointer is kept
    const Str* name;
    Plan kind;
    Obj found;                     // BORROWED: the class owns it while version matches (RL-20)
    std::uint64_t found_version;   // the version of found's class at plan time; 0: found cannot change status
    std::uintptr_t cls_hint;       // the class's address as a number: install replaces its older entries; never read
    // the place of the name's cell among an object's fields, whatever the entry's kind (-1: the layout has none; a hidden
    // field's place is state_index's, the same numbering): a slot's, a field's or a store's hit reads or stores the cell there,
    // and a method's sees there whether the object holds the name, without the layout's maps. The version names the class,
    // whose layout is fixed before anything can see it (refmodel CacheEntry.place; the checking mode compares at every hit)
    std::int32_t place = -1;
};
struct Site {
    static constexpr std::size_t N = 4;
    std::vector<CacheEntry> entries;
    bool megamorphic = false;
    std::uint64_t hits = 0, misses = 0;
    // a module attribute's place (phase 2's B2, point 4; refmodel RefModuleSite): the layout of the namespace the site last
    // read the name in and the name's place there, which every namespace of that layout shares
    const Layout* module_layout = nullptr;
    std::int32_t module_slot = -1;
    Site() { heap().sites.push_back(this); }
    ~Site() { std::erase(heap().sites, this); }
    Site(const Site&) = delete;
    Site& operator=(const Site&) = delete;
    const CacheEntry* find(std::uint64_t version, const Str* name) const {
        if (version == NO_VERSION) return nullptr;
        for (const auto& e : entries) if (e.version == version && e.name == name) return &e;
        return nullptr;
    }
    void install(const CacheEntry& e) {
        if (megamorphic) return;
        std::erase_if(entries, [&](const CacheEntry& x) { return x.cls_hint == e.cls_hint && x.name == e.name; });
        if (entries.size() >= N) {
            megamorphic = true;
            entries.clear();
            return;
        }
        entries.push_back(e);
    }
};

// ---- a module attribute through its site (refmodel module_attr_load) ----
// `module.name` where the site keeps the namespace's layout: the entry's value, borrowed; Unset for a namespace of another
// layout or none, a general one, or an empty cell (the attribute lookup's way then)
inline Obj namespace_site_get(const DictObject* ns, const Site& site) {
    const Cells* c = ns->cells.get();
    if (c == nullptr || c->layout != site.module_layout) [[unlikely]] return Obj{};
    return cell_get(ns, static_cast<std::size_t>(site.module_slot));
}
// After the lookup's way: the site learns the name's place in the namespace's layout, which a layout that grows (the
// builtins') makes; nothing for a namespace with no cells, a general one, or a name its unit does not lay out
inline void namespace_site_learn(DictObject* ns, Site& site, const Str* name) {
    Cells* c = ns->cells.get();
    if (c == nullptr || c->general) return;
    std::int32_t i = c->layout->find(Obj::of(name), detail::key_hash(Obj::of(name)));
    if (i < 0 && c->layout->grows) i = static_cast<std::int32_t>(namespace_cell_of(ns, name));
    if (i < 0) return;
    site.module_layout = c->layout;
    site.module_slot = i;
}

// The operation a lookup selects, decided without running user code (refmodel _Plan).
struct LookupPlan {
    Plan kind;
    Obj found;                     // what it calls or returns
    Obj value;                     // the value it reads without running user code
    Obj hook;                      // the __getattr__ fallback, looked up beforehand
    bool operator==(const LookupPlan&) const = default;
};

// ---- the attribute machinery (refmodel Runtime) ----
namespace detail {
// The object gets a dict of its own, its values not the object's: one that shares the class's keys, or an ordinary one.
// An object whose dict was deleted (del_dict) gets it at the first thing asked of its instance storage: ordinary when that
// is a plain read (_PyObject_MaterializeManagedDict with the inline values invalid: PyDict_New), sharing when it is a write,
// a delete or its __dict__ (ensure_managed_dict: new_dict_with_shared_keys). An object of a class that keeps no values in the
// object gets it at the first write, delete or __dict__, of its class's kind (ensure_nonmanaged_dict), and a read asks for
// none. No user code runs and nothing is released (refmodel Runtime._settle).
template <class T>
inline void settle(T* obj, bool split) {
    auto* d = new DictObject();
    if (split) d->split = obj->cls->keys;
    incref(d);
    obj->dict = d;
    obj->flags = static_cast<decltype(obj->flags)>((obj->flags | DICT_EXPOSED) & ~DICT_DROPPED);
}
// (present, value) for the __dict__-backed storage of a name (never slots). This is the plain read that reaches the
// instance, so a dropped object gets its ordinary dict here; the method form's read (`plain` false: _PyObject_GetMethod,
// which finds the managed dict missing and asks no more) leaves it without. The two flags are one test for every other object.
// The instance dict's probe for the name, which runs the __eq__ of a key of the program's that hashes like it. With `suppress`
// (the class has __getattr__, whose slot_tp_getattr_hook reads the generic way with suppress, or the read is an optional one:
// _PyObject_GenericGetAttrWithDict) an AttributeError it raises is cleared, as PyErr_Clear there, and the name is not there:
// the lookup goes on to the class's object (review A55, RL-1199)
inline Obj probe_dict(DictObject* d, const Str* name, bool suppress) {
    if (!suppress) return dict_find(d, Obj::of(name));
    try {
        return dict_find(d, Obj::of(name));
    } catch (const AttributeError&) {
        return Obj{};
    } catch (...) {
        if (attribute_error_hook() == nullptr || !attribute_error_hook()()) throw;
        return Obj{};
    }
}
template <class T>
inline std::pair<bool, Obj> instance_storage(T* obj, const Str* name, bool plain = true, bool suppress = false) {
    if (obj->flags & (DICT_EXPOSED | DICT_DROPPED)) {
        if (obj->flags & DICT_DROPPED) {
            if (!plain) return {false, Obj{}};
            settle(obj, false);
        }
        Obj v = probe_dict(obj->dict, name, suppress);
        return v.is_unset() ? std::pair{false, Obj{}} : std::pair{true, v};
    }
    if (std::find(obj->cls->promoted_fields.begin(), obj->cls->promoted_fields.end(), name) != obj->cls->promoted_fields.end()) {
        Obj v = obj->field(name);
        if (!v.is_unset()) return {true, v};
    }
    if (obj->dict != nullptr)
        if (Obj v = probe_dict(obj->dict, name, suppress); !v.is_unset()) return {true, v};
    return {false, Obj{}};
}
template <class T>
inline bool is_promoted(T* obj, const Str* name) {
    const auto& p = obj->cls->promoted_fields;
    return std::find(p.begin(), p.end(), name) != p.end();
}
inline Obj hook_of(ClassObject* c) {
    auto h = c->lookup(BELLA_NAME("__getattr__"));
    return h ? h->first : Obj{};
}
// Whether what a class's lookup found can change its descriptor status through its own class alone (a non-data descriptor
// becoming a data descriptor), so that an entry depends on that class's version too. The model's RefObject is any object of
// a program's class: an instance of a built-in kind's subclass too (HAS_ATTRIBUTES), and a class whose metaclass is the
// program's (review A50, RL-1117)
inline bool found_changeable(Obj found) {
    return is_instance(found) || (found.is_object() && found.object()->cls != nullptr &&
                                  (has_attributes(found.object()) || found.object()->cls->heap_type));
}
}  // namespace detail

// Python's lookup order; the plan, and the entry to cache (if any). With `method`, the method form's: a dropped object's
// storage is not asked (load_method). With `optional`, PyObject_GetOptionalAttr's, whose generic read suppresses an
// AttributeError of the dict's probe, as a class's __getattr__ makes every read do (RL-1199)
template <class T>
inline std::pair<LookupPlan, std::optional<CacheEntry>> plan_generic(T* obj, const Str* name, bool method = false, bool optional = false) {
    ClassObject* cls = obj->cls;
    std::uint64_t version = cls->version;
    auto hit = cls->lookup(name);
    Obj found = hit ? hit->first : Obj{};
    // an entry that resolves to instance storage still depends on the version of found's class:
    // a non-data descriptor can become a data descriptor through its own class alone
    bool changeable = detail::found_changeable(found);
    std::uint64_t found_version = changeable ? found.object()->cls->version : NO_VERSION;
    bool cacheable = version != NO_VERSION && (found_version != NO_VERSION || !changeable);
    auto entry = [&](Plan k, Obj f = Obj{}) -> std::optional<CacheEntry> {
        if (!cacheable) return std::nullopt;
        return CacheEntry{version, name, k, f, found_version, reinterpret_cast<std::uintptr_t>(cls), cls->place_of(name)};
    };
    Obj hook = detail::hook_of(cls);       // slot_tp_getattr_hook looks __getattr__ up first (C-3-09)
    bool plain = !method || !hook.is_unset();     // with the hook, the method form is getattr's (PyObject_GetAttr)
    bool suppress = optional || !hook.is_unset();
    if (hit && is_data_descriptor(found)) {
        if (found.object()->kind == Kind::SlotDescriptor) {
            // which cell is the class's matter, so the version covers it and the entry holds the kind alone. A member the
            // class has under another name reads its own cell and is not cached: an entry reads the cell of the name looked
            // up. Nor is the member of a declaration that a nearer class repeats, found by the name once the nearer one's
            // is gone from its class
            auto* d = static_cast<SlotDescriptor*>(found.object());
            member_applies(cls, d);
            Plan k = member_in_state(d) ? Plan::State : Plan::Slot;
            bool by_name = d->name == name && (cls->shadowed.empty() || slot_behind(cls, d->owner, d->name) == nullptr);
            return {{k, Obj{}, member_cell(obj, d), hook}, by_name ? entry(k) : std::nullopt};
        }
        if (!found.object()->cls->has(BELLA_NAME("__get__"))) {
            auto [present, v] = detail::instance_storage(obj, name, plain, suppress);
            return {{Plan::UncachedValue, Obj{}, present ? v : found, hook}, std::nullopt};
        }
        return {{Plan::DataDescriptor, found, Obj{}, hook}, entry(Plan::DataDescriptor, found)};
    }
    if (auto [present, v] = detail::instance_storage(obj, name, plain, suppress); present) {
        Plan k = (!obj->exposed() && detail::is_promoted(obj, name)) ? Plan::Field : Plan::InstanceDict;
        return {{k, Obj{}, v, hook}, entry(k, found)};
    }
    if (hit) {
        if (is_descriptor(found)) return {{Plan::NonDataDescriptor, found, Obj{}, hook}, entry(Plan::NonDataDescriptor, found)};
        return {{Plan::ClassAttr, found, found, hook}, entry(Plan::ClassAttr, found)};
    }
    if (!hook.is_unset()) return {{Plan::GetAttrHook, hook, Obj{}, Obj{}}, entry(Plan::GetAttrHook, hook)};
    return {{Plan::Raise, Obj{}, Obj{}, Obj{}}, std::nullopt};
}

// The plan the cache alone selects; nullopt when no valid entry applies. Runs no user code but what the instance dict's
// probe for the name runs, once, as the generic path's would (the method form's, with `method`).
template <class T>
inline std::optional<LookupPlan> plan_cached(T* obj, const Str* name, const Site& site, bool method = false) {
    ClassObject* cls = obj->cls;
    const CacheEntry* e = site.find(cls->version, name);
    if (e == nullptr) return std::nullopt;
    if (e->found.is_object() && !e->found.object()->alive())
        throw ModelError("a valid entry for '" + name->text + "' reads a dead borrowed found");
    // found's class is read only now, after the version matched: the class still owns found
    if (e->found_version != NO_VERSION && e->found.object()->cls->version != e->found_version) return std::nullopt;
    Obj hook = detail::hook_of(cls);       // covered by the class version
    if (heap().checking) {
        if (((e->kind == Plan::Slot || e->kind == Plan::Field) && !obj->has_field(name)) || (e->kind == Plan::State && !obj->cls->state_index.contains(name)))
            throw ModelError("unsound cache: '" + name->text + "' cached as a field for a layout without it");
        if (e->place != obj->cls->place_of(name))
            throw ModelError("unsound cache: '" + name->text + "' cached at another place than the layout's");
    }
    switch (e->kind) {
        case Plan::Slot:
            return LookupPlan{Plan::Slot, Obj{}, cell(obj, static_cast<std::size_t>(e->place)), hook};
        case Plan::State:
            return LookupPlan{Plan::State, Obj{}, obj->state(name), hook};
        case Plan::Field: {
            if (obj->exposed()) return std::nullopt;
            Obj v = cell(obj, static_cast<std::size_t>(e->place));
            if (v.is_unset()) return std::nullopt;
            return LookupPlan{Plan::Field, Obj{}, v, hook};
        }
        case Plan::DataDescriptor:
            return LookupPlan{Plan::DataDescriptor, e->found, Obj{}, hook};
        default:
            break;
    }
    // InstanceDict / ClassAttr / NonDataDescriptor / GetAttrHook: instance storage that holds the name shadows the class's object,
    // and what it holds is the generic path's answer (the entry being valid, the class's object is no data descriptor): given
    // here, so that the storage is asked once, as CPython's lookup asks it (the model's _plan_cached; review A50, RL-1118). An
    // InstanceDict entry whose object no longer holds the name answers without it what the class's object does, which the entry
    // keeps as found: the generic path would probe the dict again (review A55, RL-1200)
    if (auto [present, v] = detail::instance_storage(obj, name, !method || !hook.is_unset(), !hook.is_unset()); present) {
        Plan k = (!obj->exposed() && detail::is_promoted(obj, name)) ? Plan::Field : Plan::InstanceDict;
        return LookupPlan{k, Obj{}, v, hook};
    }
    if (e->kind == Plan::InstanceDict) {
        if (e->found.is_unset()) return hook.is_unset() ? LookupPlan{Plan::Raise, Obj{}, Obj{}, Obj{}} : LookupPlan{Plan::GetAttrHook, hook, Obj{}, Obj{}};
        if (is_descriptor(e->found)) return LookupPlan{Plan::NonDataDescriptor, e->found, Obj{}, hook};
        return LookupPlan{Plan::ClassAttr, e->found, e->found, hook};
    }
    switch (e->kind) {
        case Plan::ClassAttr: return LookupPlan{Plan::ClassAttr, e->found, e->found, hook};
        case Plan::NonDataDescriptor: return LookupPlan{Plan::NonDataDescriptor, e->found, Obj{}, hook};
        case Plan::GetAttrHook: return LookupPlan{Plan::GetAttrHook, e->found, Obj{}, Obj{}};
        default: throw ModelError("unknown cache kind");
    }
}

// Execution: the only place user code runs. Returns a new reference. The plan's objects are owned
// while user code runs, as CPython's lookups take strong references (_PyType_LookupRef): the
// __getattr__ hook from the lookup until the operation ends; a descriptor, and its __get__, while
// __get__ runs (released as it returns or raises, before the hook is tried). Cache entries stay
// borrowed: these are the operation's own references (review 2026-11-02, A8-1).
template <class T>
inline Ref call_attribute(Obj hook, T* obj, const Str* name) {
    if (call_attribute_hook() != nullptr) return Ref::steal(call_attribute_hook()(hook, Obj::of(obj), Obj::of(name)));
    if (hook.is_object() && hook.object()->kind == Kind::Instance) {
        ClassObject* hc = hook.object()->cls;
        if (auto get = hc->lookup(BELLA_NAME("__get__"))) {
            Ref bound = Ref::steal(call(get->first, {hook, Obj::of(obj), Obj::of(obj->cls)}));
            return Ref::steal(call(bound.get(), {Obj::of(name)}));
        }
        if (auto c = hc->lookup(BELLA_NAME("__call__"))) return Ref::steal(call(c->first, {hook, Obj::of(name)}));
        throw TypeError("'" + name_cut(hc->name, 200) + "' object is not callable");
    }
    return Ref::steal(call(hook, {Obj::of(obj), Obj::of(name)}));
}

template <class T>
inline Ref execute(const LookupPlan& plan, T* obj, const Str* name) {
    Ref hook = Ref::share(plan.hook);
    try {
        switch (plan.kind) {
            case Plan::Raise:
                if (missing_name_hook() != nullptr) missing_name_hook()(Obj::of(obj), name);
                throw AttributeError(name->text);
            case Plan::GetAttrHook: {
                if (missing_name_hook() != nullptr) missing_name_hook()(Obj::of(obj), name);
                Ref fn = Ref::share(plan.found);
                return call_attribute(fn.get(), obj, name);
            }
            case Plan::DataDescriptor:
            case Plan::NonDataDescriptor: {
                Ref desc = Ref::share(plan.found);
                Ref get = Ref::share(plan.found.object()->cls->lookup(BELLA_NAME("__get__"))->first);
                // slot_tp_descr_get calls what the type has under __get__ as it is, the descriptor first: no method lookup
                // (`__get__ = print` prints the three; unlike __set__ and __delete__ below)
                return Ref::steal(call(get.get(), {desc.get(), Obj::of(obj), Obj::of(obj->cls)}));
            }
            case Plan::Slot:
            case Plan::State:
                if (plan.value.is_unset()) throw AttributeError(name->text);
                return Ref::share(plan.value);
            default:
                return Ref::share(plan.value);
        }
    } catch (const AttributeError&) {
        if (hook.get().is_unset()) throw;
    } catch (...) {
        if (hook.get().is_unset() || attribute_error_hook() == nullptr || !attribute_error_hook()()) throw;
    }
    // the AttributeError is dropped before the hook runs, as slot_tp_getattr_hook's PyErr_Clear
    // does: its traceback, and what that holds, die first
    return call_attribute(hook.get(), obj, name);
}

// The read a site's first entry answers with nothing asked of the class (refmodel Runtime._field_at_site; CPython's
// LOAD_ATTR_INSTANCE_VALUE; phase 2.5, review A74): the entry is the class's version's and the name's, of kind Field, with no
// object of the class's behind it whose own class could change, the object's storage is not exposed as a dict, and the cell at
// the entry's place holds a value: that cell, else null. It is plan_cached's Field case for the first entry alone; the runtime's
// getattr at a site reads through it (bella/runtime.hpp), and plan_at holds it to the generic plan when checking
template <class T>
inline const Obj* field_at_site(T* obj, const Str* name, const Site& site) {
    if (site.entries.empty()) return nullptr;
    const CacheEntry& e = site.entries.front();
    if (e.version == NO_VERSION || e.version != obj->cls->version || e.name != name || e.kind != Plan::Field ||
        e.found_version != NO_VERSION || e.place < 0 || obj->exposed())
        return nullptr;
    const Obj* c = &cell(obj, static_cast<std::size_t>(e.place));
    return c->is_unset() ? nullptr : c;
}
// The method a site's first entry answers with nothing asked of the object's storage (refmodel Runtime._method_at_site;
// CPython's LOAD_ATTR_METHOD_WITH_VALUES and LOAD_ATTR_METHOD_NO_DICT; phase 2.5): the object has no dict of its own, exposed or
// dropped; the entry is the class's version's and the name's, of kind NonDataDescriptor, and the layout has no cell for the name,
// so nothing of the object's can hold it; found, read only after the version matched, is still of the class the entry saw, a
// function the class has (called with the object first); and the class has no __getattr__: found, else Unset. It is
// plan_cached's answer for the first entry alone where the storage cannot hold the name, and load_method's Method; the runtime's
// load_method reads through it (ops.cpp), and plan_at holds it to the generic plan when checking
template <class T>
inline Obj method_at_site(T* obj, const Str* name, const Site& site) {
    if (site.entries.empty() || obj->dict != nullptr || (obj->flags & (DICT_EXPOSED | DICT_DROPPED)) != 0) return Obj{};
    const CacheEntry& e = site.entries.front();
    if (e.version == NO_VERSION || e.version != obj->cls->version || e.name != name || e.kind != Plan::NonDataDescriptor || e.place >= 0)
        return Obj{};
    if (e.found_version != NO_VERSION && e.found_version != e.found.object()->cls->version) return Obj{};
    if (!e.found.object()->cls->method_descriptor || !detail::hook_of(obj->cls).is_unset()) return Obj{};
    return e.found;
}
// The cell a site's first entry lets a store overwrite with nothing asked of the class (refmodel Runtime._store_field_at_site;
// STORE_ATTR_INSTANCE_VALUE): the entry the class's version's and the name's, of kind StoreField, with no changeable object
// behind it, the object's dict neither exposed nor dropped, the cell holding a value already; else null. A first store joins the
// class's keys and the object's order, and is store_promoted_at's. store_cached holds it to its own answer when checking
template <class T>
inline Obj* store_field_at_site(T* obj, const Str* name, const Site& site) {
    if (site.entries.empty()) return nullptr;
    const CacheEntry& e = site.entries.front();
    if (e.version == NO_VERSION || e.version != obj->cls->version || e.name != name || e.kind != Plan::StoreField ||
        e.found_version != NO_VERSION || e.place < 0 || (obj->flags & (DICT_EXPOSED | DICT_DROPPED)) != 0)
        return nullptr;
    Obj* c = &cell(obj, static_cast<std::size_t>(e.place));
    return c->is_unset() ? nullptr : c;
}

// The plan of a read at a site (refmodel Runtime._plan_at): the cache's when it has one, which must be the generic one's when
// checking; the site learns the generic plan on a miss
template <class T>
inline LookupPlan plan_at(T* obj, const Str* name, Site* site, bool method = false) {
    if (site != nullptr) {
        // what the site's first entry would answer alone, read before anything is learned: it must be the generic plan's value
        const Obj* fast = heap().checking && !method ? field_at_site(obj, name, *site) : nullptr;
        const Obj fast_method = heap().checking && method ? method_at_site(obj, name, *site) : Obj{};
        auto held = [&](const LookupPlan& plan) {
            if (fast != nullptr && (plan.kind != Plan::Field || !(plan.value == *fast)))
                throw ModelError("unsound site read: '" + name->text + "' answered at its site differs from the generic plan");
            if (!fast_method.is_unset() && (plan.kind != Plan::NonDataDescriptor || !plan.hook.is_unset() || !(plan.found == fast_method)))
                throw ModelError("unsound site method: '" + name->text + "' answered at its site differs from the generic plan");
        };
        if (auto cached = plan_cached(obj, name, *site, method)) {
            ++site->hits;
            if (heap().checking) {
                auto [plan, _] = plan_generic(obj, name, method);
                if (!(plan == *cached)) throw ModelError("unsound cache: '" + name->text + "' cached plan differs from the generic plan");
                held(plan);
            }
            return *cached;
        }
        auto [plan, entry] = plan_generic(obj, name, method);
        held(plan);
        if (plan.kind != Plan::Raise) {       // a lookup that finds nothing is not a cache event
            ++site->misses;
            if (entry) site->install(*entry);
        }
        return plan;
    }
    return plan_generic(obj, name, method).first;
}

template <class T>
inline Ref getattr(T* obj, const Str* name, Site* site = nullptr) {
    return execute(plan_at(obj, name, site), obj, name);
}

// What LOAD_ATTR's method form found (load_method): a function the class has, to be called with the object first; the
// attribute, read the generic way (the type's tp_getattro is PyObject_GenericGetAttr: an AttributeError a descriptor raises
// is its own, and only "no attribute" gets the name and the object); the attribute, read through the class's __getattr__
// (slot_tp_getattr_hook: PyObject_GetAttr, which gives any AttributeError without them the name and the object)
enum class MethodLoad : std::uint8_t { Method, Generic, Hooked };

// LOAD_ATTR's method form (refmodel Runtime.load_method; _PyObject_GetMethod): the callable, `how` saying which it is. A
// function the class has, with nothing in the instance's storage before it, is given as it is, to be called with the object
// first: no bound method is made. Anything else is what getattr gives: the instance's own value, a descriptor's __get__, a
// class attribute, the class's __getattr__. The plan, the site and its check are getattr's, but that an object whose dict was
// deleted is left without one, whatever the lookup finds, where getattr's read gives it an ordinary one (with the hook the
// read is getattr's; this ended D-23). Returns a new reference; `how` is set before anything runs that may raise
template <class T>
inline Ref load_method(T* obj, const Str* name, Site* site, MethodLoad& how) {
    LookupPlan plan = plan_at(obj, name, site, true);
    // the class's __getattr__ decides, as its tp_getattro does: a plan the hook alone answers holds it as found (RL-1197)
    how = plan.hook.is_unset() && plan.kind != Plan::GetAttrHook ? MethodLoad::Generic : MethodLoad::Hooked;
    if (plan.kind == Plan::NonDataDescriptor && how == MethodLoad::Generic && plan.found.object()->cls->method_descriptor) {
        how = MethodLoad::Method;
        return Ref::share(plan.found);
    }
    return execute(plan, obj, name);
}

// PyObject_GetOptionalAttr (getattr with a default, hasattr; refmodel Runtime.optional_getattr): Unset for a name nothing
// provides. Where the lookup is the generic one no AttributeError is made (_PyObject_GenericGetAttrWithDict with suppress:
// no hook, and no descriptor to ask, or a member's empty cell); one a descriptor or the hook raises means absent as well.
// The values, the calls of user code and the deaths are getattr's; no site is read or filled (review F48, RL-1082).
template <class T>
inline Ref optional_getattr(T* obj, const Str* name) {
    auto [plan, _] = plan_generic(obj, name, false, true);
    if (plan.kind == Plan::Raise) {
        if (missing_name_hook() != nullptr) missing_name_hook()(Obj::of(obj), name);
        return Ref{};
    }
    if ((plan.kind == Plan::Slot || plan.kind == Plan::State) && plan.value.is_unset() && plan.hook.is_unset()) return Ref{};
    try {
        return execute(plan, obj, name);
    } catch (const AttributeError&) {
        return Ref{};
    }
}

template <class T>
inline Ref expose_dict(T* obj);
namespace detail {
// A name the class's keys cannot take is stored on an object whose values are in it: they move into an ordinary dict of the
// object's own, in the order they were stored (store_instance_attr_lock_held: make_dict_from_instance_attributes, then
// insertdict's resize into a combined table, which marks the inline values invalid; refmodel Runtime._unshare).
template <class T>
inline void unshare(T* obj) {
    expose_dict(obj);
    unsplit(obj->dict, obj->dict->used * 3);
    obj->dict->embedded = nullptr;
}
}  // namespace detail

// Every store keeps the new value before it releases the old one.
// Runtime.state_get, state_set and state_del: a built-in type's own field (RL-507), with no lookup and no hook of any
// class. The value read is borrowed; one never stored, or deleted, is an AttributeError of the name alone.
template <class T>
inline Obj state_get(T* obj, const Str* name) {
    Obj v = obj->state(name);
    if (v.is_unset()) throw AttributeError(name->text);
    return v;
}
template <class T>
inline void state_set(T* obj, const Str* name, Obj value) {
    incref(value);
    decref(std::exchange(obj->state(name), value));      // the new value is kept before the old one is let go
}
template <class T>
inline void state_del(T* obj, const Str* name) {
    Obj old = obj->state(name);
    if (old.is_unset()) throw AttributeError(name->text);
    obj->state(name) = Obj{};
    decref(old);
}

namespace detail {
// The checking mode's: each name that holds a value is in the order once, and no other is (RefObject.check_order)
template <class T>
[[gnu::noinline]] inline void check_order(T* obj) {
    std::vector<const Str*> held, ordered;
    for (const Str* p : obj->cls->promoted_fields)
        if (!obj->field(p).is_unset()) held.push_back(p);
    if (!obj->exposed() && obj->dict != nullptr)
        for (const auto& e : obj->dict->entries)
            if (!e.key.is_unset()) held.push_back(static_cast<const Str*>(e.key.object()));
    each_ordered(obj, [&](const Str* n) { ordered.push_back(n); });
    std::sort(held.begin(), held.end());
    std::sort(ordered.begin(), ordered.end());
    if (held != ordered)
        throw ModelError("an object of '" + obj->cls->name + "' holds " + std::to_string(held.size()) + " names and its order has " +
                         std::to_string(ordered.size()) + ", or others");
}
// The store into a promoted field of an object whose dict is neither exposed nor deleted, the generic store's and the site's
// alike (refmodel Runtime._store_promoted). A name stored the first time joins the class's keys and the object's order;
// where the keys are full and do not hold it (a name a subclass inherits as a field is not among its own keys, which fill as
// its instances are made, with no new version), the object gets an ordinary dict, and the value goes there
template <class T>
inline void store_promoted_at(T* obj, const Str* name, Obj& slot, Obj value) {   // the same, the field's cell given
    if (slot.is_unset()) {
        if (!obj->cls->keys->note(name)) {       // no place left for the name: an ordinary dict from here on
            unshare(obj);
            dict_store(obj->dict, Obj::of(name), value);
            return;
        }
        order_note_kept(obj, name, slot);
    }
    incref(value);
    Obj old = std::exchange(slot, value);
    decref(old);
}
template <class T>
inline void store_promoted(T* obj, const Str* name, Obj value) { store_promoted_at(obj, name, obj->field(name), value); }

template <class T>
inline void setattr_generic(T* obj, const Str* name, Obj value) {
    ClassObject* cls = obj->cls;
    if (auto hit = cls->lookup(name)) {
        Obj found = hit->first;
        if (found.is_object() && found.object()->kind == Kind::SlotDescriptor) {
            auto* d = static_cast<SlotDescriptor*>(found.object());
            member_applies(cls, d);
            if (d->readonly) throw AttributeError("readonly attribute");
            incref(value);
            Obj old = std::exchange(member_cell(obj, d), value);
            decref(old);
            return;
        }
        if (is_data_descriptor(found)) {
            auto setter = found.object()->cls->lookup(BELLA_NAME("__set__"));
            if (!setter) throw AttributeError("__set__");            // a data descriptor with only __delete__
            Ref desc = Ref::share(found);                            // owned while __set__ runs
            decref(call_method(setter->first, desc.get(), {Obj::of(obj), value}));
            return;
        }
    }
    if (obj->flags & (DICT_EXPOSED | DICT_DROPPED)) {   // a new name joins a split dict's keys (dict_put)
        if (obj->flags & DICT_DROPPED) settle(obj, true);
        dict_store(obj->dict, Obj::of(name), value);
        return;
    }
    if (is_promoted(obj, name)) {
        store_promoted(obj, name, value);
        return;
    }
    if (!cls->has_dict)
        throw AttributeError("'" + name_cut(cls->name, 100) + "' object has no attribute '" + name->text + "' and no __dict__ for setting new attributes");
    if (obj->dict == nullptr) {
        if (cls->dict_kind != DictKind::Inline) {    // no values in the object: a dict of its own from the first write on
            settle(obj, cls->dict_kind == DictKind::Shared);
            dict_store(obj->dict, Obj::of(name), value);
            return;
        }
        obj->dict = new DictObject();
        obj->dict->split = cls->keys;
        incref(obj->dict);
    }
    if (dict_find(obj->dict, Obj::of(name)).is_unset()) {
        if (!cls->keys->note(name)) {                // no place left for the name: an ordinary dict from here on
            unshare(obj);
            dict_store(obj->dict, Obj::of(name), value);
            return;
        }
        order_note_other(obj, name);
    }
    dict_store(obj->dict, Obj::of(name), value);
}

}  // namespace detail

// What a store's site may keep for the object's class (refmodel Runtime._store_entry; CPython's STORE_ATTR_INSTANCE_VALUE):
// the class keeps the name as a promoted field, and its lookup finds nothing of the name or an object that is no data
// descriptor. What else a store asks of the class (a __setattr__ of its own, a member, a descriptor's __set__, a name the
// runtime lacks) is the class's state, which its version names; what the object holds is asked at each store. A found object
// is borrowed and its own class's version kept, as a read's entry keeps it (C-3-105)
template <class T>
inline std::optional<CacheEntry> store_entry(T* obj, const Str* name) {
    ClassObject* cls = obj->cls;
    if (cls->version == NO_VERSION || !detail::is_promoted(obj, name)) return std::nullopt;
    auto hit = cls->lookup(name);
    Obj found = hit ? hit->first : Obj{};
    if (hit && ((found.is_object() && found.object()->kind == Kind::SlotDescriptor) || is_data_descriptor(found))) return std::nullopt;
    bool changeable = detail::found_changeable(found);
    std::uint64_t found_version = changeable ? found.object()->cls->version : NO_VERSION;
    if (changeable && found_version == NO_VERSION) return std::nullopt;
    return CacheEntry{cls->version, name, Plan::StoreField, found, found_version, reinterpret_cast<std::uintptr_t>(cls),
                      cls->place_of(name)};
}

// The store a site's entry selects (refmodel Runtime._store_cached): true when it stored the value into the promoted field
// with nothing asked of the class; false when no valid entry applies, or the object's dict is exposed or deleted. In the
// checking mode the entry is compared with what the class allows now
template <class T>
inline bool store_cached(T* obj, const Str* name, Obj value, Site& site) {
    // what the site's first entry would overwrite alone (store_field_at_site): where it answers, this store must apply, to that cell
    Obj* fast = heap().checking ? store_field_at_site(obj, name, site) : nullptr;
    auto none = [&] {
        if (fast != nullptr) throw ModelError("unsound site store: '" + name->text + "' stored at its site where no entry's store applies");
        return false;
    };
    const CacheEntry* e = site.find(obj->cls->version, name);
    if (e == nullptr || e->kind != Plan::StoreField) return none();
    if (e->found.is_object() && !e->found.object()->alive())
        throw ModelError("a valid store entry for '" + name->text + "' holds a dead borrowed found");
    // found's class is read only now, after the version matched: the class still owns found
    if (e->found_version != NO_VERSION && e->found.object()->cls->version != e->found_version) return none();
    if (obj->flags & (DICT_EXPOSED | DICT_DROPPED)) return none();
    if (fast != nullptr && fast != &cell(obj, static_cast<std::size_t>(e->place)))
        throw ModelError("unsound site store: '" + name->text + "' stored at its site into another cell than the entry's");
    if (heap().checking) {
        auto now = store_entry(obj, name);
        if (!now || !(now->found == e->found) || now->found_version != e->found_version || !obj->has_field(name))
            throw ModelError("unsound store cache: '" + name->text + "' cached for a class that no longer allows it");
        if (e->place != obj->cls->place_of(name))
            throw ModelError("unsound store cache: '" + name->text + "' cached at another place than the layout's");
    }
    ++site.hits;
    detail::store_promoted_at(obj, name, cell(obj, static_cast<std::size_t>(e->place)), value);
    return true;
}

// The generic store at a site, after which the site learns what the class allows: the entry is made before the store, which
// may run a finaliser that changes the class (its version is then never seen again)
template <class T>
inline void store_learning(T* obj, const Str* name, Obj value, Site& site) {
    auto entry = store_entry(obj, name);
    detail::setattr_generic(obj, name, value);
    ++site.misses;
    if (entry) site.install(*entry);
}

// ---- a class's call (refmodel Runtime._init_entry and call_class; phase 2's C4, C-3-106) ----
// What a class's calls may keep (specialize_class_call, get_init_for_simple_managed_python_class): for a class with a version
// whose lookup of __new__ finds only `object_type`'s (object in the runtime; nothing in object-test's world, which has no
// object), whose lookup of __init__ finds a function (an object whose type is a method descriptor's and which is no C type's
// method: a function written in Python) and for which `ready()` holds, that function; for another class with a version, an
// entry that names none, so that its calls take the generic path without asking again until the version moves. It depends
// on the class alone, never on a call's arguments. `ready` is what the caller adds that the model has no notion of (the
// runtime's type_call: object's allocator, no __getattribute__ of the class's own, ...), each the class's state that its
// version names; it is asked last, when an entry is made and in the checking mode, never at a hit
template <class Ready>
inline InitEntry init_entry_for(ClassObject* cls, const ClassObject* object_type, Ready&& ready) {
    static const Str* const new_name = intern("__new__");
    static const Str* const init_name = intern("__init__");
    if (cls->version == NO_VERSION) return {};
    InitEntry none{cls->version, Obj{}};
    if (auto made = cls->lookup(new_name); made && made->second != object_type) return none;
    auto hit = cls->lookup(init_name);
    if (!hit || !hit->first.is_object()) return none;
    const Object* f = hit->first.object();
    if (f->kind == Kind::Builtin || f->cls == nullptr || !f->cls->method_descriptor || !ready()) return none;
    return {cls->version, hit->first};
}
// A class's call's use of its entry (refmodel call_class): the function a valid entry names, which the caller enters with
// the object it allocates first; Unset for the generic path. An entry no longer valid is made again from the class first,
// before __init__ runs, so an __init__ that changes its class during the call leaves it already invalid. In the checking
// mode a valid entry is made again and must be the same, its function alive
template <class Ready>
inline Obj init_entry_use(ClassObject* cls, const ClassObject* object_type, Ready&& ready) {
    InitEntry& e = cls->init_entry;
    if (e.version != cls->version || e.version == NO_VERSION) {
        e = init_entry_for(cls, object_type, ready);
        return Obj{};
    }
    if (heap().checking) {
        if (!e.init.is_unset() && !(e.init.is_object() && e.init.object()->alive()))
            throw ModelError("the valid __init__ entry of '" + cls->name + "' reads a dead function");
        InitEntry fresh = init_entry_for(cls, object_type, ready);
        if (fresh.version != e.version || fresh.init != e.init) throw ModelError("unsound __init__ entry of '" + cls->name + "'");
    }
    return e.init;
}

// object.__setattr__'s store (refmodel Runtime.setattr): at a site, the entry's store when one applies, else the generic one
template <class T>
inline void setattr(T* obj, const Str* name, Obj value, Site* site = nullptr) {
    if (site == nullptr) detail::setattr_generic(obj, name, value);
    else if (!store_cached(obj, name, value, *site)) store_learning(obj, name, value, *site);
}

template <class T>
inline void delattr(T* obj, const Str* name) {
    ClassObject* cls = obj->cls;
    if (auto hit = cls->lookup(name)) {
        Obj found = hit->first;
        if (found.is_object() && found.object()->kind == Kind::SlotDescriptor) {
            auto* d = static_cast<SlotDescriptor*>(found.object());
            member_applies(cls, d);
            if (d->readonly) throw AttributeError("readonly attribute");
            Obj& slot = member_cell(obj, d);
            if (slot.is_unset()) throw AttributeError(name->text);
            decref(std::exchange(slot, Obj{}));
            return;
        }
        if (is_data_descriptor(found)) {
            auto deleter = found.object()->cls->lookup(BELLA_NAME("__delete__"));
            if (!deleter) throw AttributeError("__delete__");
            Ref desc = Ref::share(found);                            // owned while __delete__ runs
            decref(call_method(deleter->first, desc.get(), {Obj::of(obj)}));
            return;
        }
    }
    // a delete through the object's inline values inserts the name into the shared keys before it finds the attribute missing
    // (_PyObject_StoreInstanceAttribute); once the dict is detached from the object (obj.__dict__ = d, _PyObject_SetManagedDict), a
    // delete goes through the dict and a missing name is just missing (refmodel Runtime.delattr); so is the dict a dropped object
    // gets here, whose values are its own
    if (obj->flags & DICT_DROPPED) detail::settle(obj, true);
    else if (obj->dict == nullptr && cls->has_dict && cls->dict_kind != DictKind::Inline)   // _PyObjectDict_SetItem makes the dict before it finds the name missing
        detail::settle(obj, cls->dict_kind == DictKind::Shared);
    if (obj->exposed()) {
        // a missing name joins the class's keys where they have room; where they have none the dict stays split (RL-1244)
        if (obj->dict->embedded == obj && obj->dict->split) obj->dict->split->note(name);
        Obj old = dict_pop(obj->dict, Obj::of(name));
        if (old.is_unset()) throw AttributeError(name->text);
        decref(old);
        return;
    }
    if (cls->has_dict) cls->keys->note(name);
    if (detail::is_promoted(obj, name) && !obj->field(name).is_unset()) {
        Obj old = std::exchange(obj->field(name), Obj{});
        order_forget(obj, name);
        decref(old);
        return;
    }
    if (obj->dict != nullptr && !dict_find(obj->dict, Obj::of(name)).is_unset()) {
        Obj old = dict_pop(obj->dict, Obj::of(name));
        order_forget(obj, name);
        decref(old);
        return;
    }
    if (!cls->has_dict)
        throw AttributeError("'" + name_cut(cls->name, 100) + "' object has no attribute '" + name->text + "' and no __dict__ for setting new attributes");
    throw AttributeError(name->text);
}

// vars(obj) / obj.__dict__: the promoted fields migrate once; stable identity afterwards. The dict
// is an object of its own from here on (one count held by the object), split: it shares the
// class's keys. Returns a new reference.
template <class T>
inline Ref expose_dict(T* obj) {
    ClassObject* cls = obj->cls;
    if (!cls->has_dict) throw AttributeError("'" + name_cut(cls->name, 100) + "' object has no attribute '__dict__'");
    if (obj->flags & DICT_DROPPED) detail::settle(obj, true);
    else if (obj->dict == nullptr && cls->dict_kind != DictKind::Inline) detail::settle(obj, cls->dict_kind == DictKind::Shared);
    if (obj->exposed()) return Ref::share(Obj::of(obj->dict));
    if (heap().checking) [[unlikely]] detail::check_order(obj);
    auto* d = new DictObject();
    if (obj->dict != nullptr) obj->dict->split.reset();   // emptied below, name by name, and let go of
    each_ordered(obj, [&](const Str* name) {     // the references move: no count changes
        Obj v = detail::is_promoted(obj, name) ? std::exchange(obj->field(name), Obj{}) : dict_pop(obj->dict, Obj::of(name));
        dict_put(d, Obj::of(name), detail::key_hash(Obj::of(name)), v);
    });
    d->split = cls->keys;                        // split from here on, as the class's keys
    d->embedded = obj;                           // its values are the object's while it lives
    if (obj->dict != nullptr) decref(obj->dict); // the overflow dict, emptied
    incref(d);
    obj->dict = d;
    order_clear(obj);
    obj->flags |= DICT_EXPOSED;
    return Ref::share(Obj::of(d));
}

// obj.__dict__ = d: exposes first, then installs d (which may be shared); the old dict is released
// after the new one is held.
template <class T>
inline void set_dict(T* obj, DictObject* d) {
    if (!obj->cls->has_dict) throw AttributeError("'" + name_cut(obj->cls->name, 100) + "' object has no attribute '__dict__'");
    expose_dict(obj);
    DictObject* old = obj->dict;
    if (old->embedded == obj) old->embedded = nullptr;   // its values are detached from obj
    incref(d);
    obj->dict = d;
    decref(old);
}

// A C type's own `Py_CLEAR(self->dict)` (partial.__setstate__ given no dict): the object has no dict again, as when it
// was made, until an attribute is set or its __dict__ is asked for. What it held goes as the dict it was (exposed
// first), released after the object let go of it (refmodel Runtime.drop_dict). Also `del obj.__dict__` of an instance whose
// class keeps a shared dict and no values in the object (del_dict sends it here). Not that of an inline class's instance,
// which is del_dict's own.
template <class T>
inline void drop_dict(T* obj) {
    if (!obj->cls->has_dict) throw AttributeError("'" + name_cut(obj->cls->name, 100) + "' object has no attribute '__dict__'");
    expose_dict(obj);
    DictObject* old = std::exchange(obj->dict, nullptr);
    if (old->embedded == obj) old->embedded = nullptr;   // its values are detached from obj
    obj->flags = static_cast<decltype(obj->flags)>(obj->flags & ~DICT_EXPOSED);
    decref(old);
}

// del obj.__dict__ of an instance whose class keeps its values in the object (subtype_setdict, _PyObject_SetManagedDict(obj,
// NULL)): the object is without its dict and its inline values before anything is released, so a finaliser that runs meanwhile
// already meets the dropped object; what it held goes as the dict it was. What it gets next is settle's: nothing until
// something is asked of its instance storage. Again, with none, changes nothing. A C type's own dict slot is never deleted
// (PyObject_GenericSetDict), and an object with no values in it has no dict again, as when it was made (refmodel
// Runtime.del_dict; C-3-58, C-3-59).
template <class T>
inline void del_dict(T* obj) {
    if (!obj->cls->has_dict) throw AttributeError("'" + name_cut(obj->cls->name, 100) + "' object has no attribute '__dict__'");
    if (obj->cls->dict_kind == DictKind::Plain) throw TypeError("cannot delete __dict__");
    if (obj->cls->dict_kind == DictKind::Shared) {
        drop_dict(obj);
        return;
    }
    if (obj->flags & DICT_DROPPED) return;
    expose_dict(obj);
    DictObject* old = std::exchange(obj->dict, nullptr);
    if (old->embedded == obj) old->embedded = nullptr;   // its values are detached from obj
    obj->flags = static_cast<decltype(obj->flags)>((obj->flags & ~DICT_EXPOSED) | DICT_DROPPED);
    decref(old);
}

// ---- deaths ----
namespace detail {
// RL-20: an entry a live class still validates never names an object that dies
inline void check_not_named(Object* o) {
    for (Site* s : heap().sites)
        for (const CacheEntry& e : s->entries) {
            if (!(e.found.is_object() && e.found.object() == o)) continue;
            for (ClassObject* c : heap().classes)
                if (c->version == e.version)
                    throw ModelError("a valid cache entry for '" + e.name->text + "' names an object that dies");
        }
    for (ClassObject* c : heap().classes)        // a class's __init__ entry too (C-3-106)
        if (c->init_entry.version == c->version && c->init_entry.version != NO_VERSION && c->init_entry.init.is_object() &&
            c->init_entry.init.object() == o)
            throw ModelError("the valid __init__ entry of '" + c->name + "' names an object that dies");
    for (const TypeCacheEntry& e : type_cache_checked) {   // the type cache's too (TypeCache.check's dead borrowed value)
        if (e.version == NO_VERSION || !((e.value.is_object() && e.value.object() == o) || e.owner == o)) continue;
        for (ClassObject* c : heap().classes)
            if (c->version == e.version)
                throw ModelError("the type cache's entry for '" + e.name->text + "' is valid but names an object that dies");
    }
}
inline void bury(Object* o) {
    if (o->flags & LISTED) unlist(o);            // a dead object leaves a collection's list, kept in the quarantine or not
    if (heap().quarantine) {
        heap().graveyard.push_back(o);           // kept, never freed: its class is let go of all the same
        release_type(o->cls);
    } else {
        switch (o->kind) {
            case Kind::Instance: free_object(static_cast<Instance*>(o)); break;
            case Kind::Dict:
                if (has_attributes(o)) free_object(static_cast<DictInstance*>(o));
                else free_object(static_cast<DictObject*>(o));
                break;
            case Kind::IntInstance: free_object(static_cast<IntInstance*>(o)); break;
            case Kind::FloatInstance: free_object(static_cast<FloatInstance*>(o)); break;
            case Kind::ComplexInstance: free_object(static_cast<ComplexInstance*>(o)); break;
            case Kind::Str: free_object(static_cast<StrInstance*>(o)); break;   // an exact str's death is its destroyer's
            case Kind::Tuple: free_object(static_cast<TupleInstance*>(o)); break;   // an exact tuple's death is its destroyer's
            case Kind::List: free_object(static_cast<ListInstance*>(o)); break;     // an exact list's death is its destroyer's
            case Kind::Set: free_object(static_cast<SetInstance*>(o)); break;       // an exact set's death is its destroyer's
            case Kind::Bytes:
            case Kind::ByteArray: free_object(static_cast<BytesInstance*>(o)); break;   // an exact one's death is its destroyer's
            case Kind::Function: free_object(static_cast<Function*>(o)); break;
            case Kind::SlotDescriptor: free_object(static_cast<SlotDescriptor*>(o)); break;
            case Kind::Marker: free_object(static_cast<Marker*>(o)); break;
            case Kind::Class: free_object(static_cast<ClassObject*>(o)); break;   // a counted class's; its metaclass after it
            default: break;          // strings are not freed here
        }
    }
}
}  // namespace detail

// Frees what the quarantine kept (between test worlds, when no stale entry can be read any more).
inline void empty_graveyard() {
    auto dead = std::move(heap().graveyard);
    heap().graveyard.clear();
    bool saved = std::exchange(heap().quarantine, false);
    for (Object* o : dead) {
        o->cls = nullptr;                        // let go of when it died (bury)
        detail::bury(o);
    }
    heap().quarantine = saved;
}

// subtype_dealloc's order: the finaliser, the __slots__ of the most-derived class first (each
// class's sorted by name, as type_new stores them), then the __dict__-backed values in the class's shared-keys
// order, or the dict's release once it is an object of its own.
namespace detail {
// The class's release plan: the places of the promoted fields that its keys hold, in the keys' order (RefObject._release_dict's
// first walk, its lookups done once); `covers` when that is every promoted field
inline void make_release_plan(ClassObject* c) {
    ClassObject::ReleasePlan plan;
    plan.keys = c->keys.get();
    plan.size = plan.keys != nullptr ? plan.keys->names.size() : 0;
    std::size_t taken = 0;
    if (plan.keys != nullptr)
        for (const Str* k : plan.keys->names)
            if (std::find(c->promoted_fields.begin(), c->promoted_fields.end(), k) != c->promoted_fields.end()) {
                plan.places.push_back(c->field_index.at(k));
                ++taken;
            }
    plan.covers = taken == c->promoted_fields.size();
    c->release_plan = std::move(plan);
}
// The promoted values in the plan's order, each out of the object before the first is let go of: what one runs may make the
// plan again. The plan covers every promoted field (at most 32: release_instance_dict, class_dies_plainly)
template <class T>
[[gnu::always_inline]] inline void release_by_plan(T* obj, const ClassObject::ReleasePlan& plan) {
    union Taken { Taken() {} Obj at[32]; } taken;
    std::size_t n = 0;
    for (std::uint32_t at : plan.places)
        if (Obj& f = cell(obj, at); !f.is_unset()) std::construct_at(&taken.at[n++], std::exchange(f, Obj{}));
    for (std::size_t i = 0; i < n; ++i) decref(taken.at[i]);
}
// A dying instance's __dict__-backed values in the class's key order, or the dict's own release
// once it is an object of its own (RefObject._release_dict).
template <class T>
inline void release_instance_dict(T* obj) {
    if (heap().checking) [[unlikely]] check_order(obj);
    if (obj->exposed()) {
        DictObject* d = std::exchange(obj->dict, nullptr);
        obj->flags &= static_cast<std::uint16_t>(~DICT_EXPOSED);   // no dict and no values: what a dealloc after the collector's clear finds
        if (d->embedded == obj) d->embedded = nullptr;   // its values are detached from the dead object
        decref(d);
    } else if (obj->dict == nullptr && obj->cls->promoted_fields.size() <= 32) {
#ifndef BELLA_CHECK_RELEASE_PLAN
        if (obj->cls->release_plan.covers && obj->cls->release_plan.keys == obj->cls->keys.get() &&
            obj->cls->release_plan.size == (obj->cls->keys != nullptr ? obj->cls->keys->names.size() : 0)) {
            order_clear(obj);
            return release_by_plan(obj, obj->cls->release_plan);
        }
#endif
        // the values are the promoted fields' alone: the same order, taken out into the stack before the first goes. The
        // class's keys first, by the class's plan (their places among the fields, made once while the keys and the fields
        // stay as they are), then any promoted name the keys do not hold, in the object's insertion order
        std::array<Obj, 32> ranked;
        std::size_t n = 0;
        ClassObject* cls = obj->cls;
        const auto& promoted = cls->promoted_fields;
        auto take = [&](const Str* k) {
            if (std::find(promoted.begin(), promoted.end(), k) == promoted.end()) return;
            Obj& f = obj->field(k);
            if (!f.is_unset()) ranked[n++] = std::exchange(f, Obj{});
        };
        const SharedKeys* keys = cls->keys.get();
        std::size_t size = keys != nullptr ? keys->names.size() : 0;
        if (cls->release_plan.keys != keys || cls->release_plan.size != size) make_release_plan(cls);
        const ClassObject::ReleasePlan& plan = cls->release_plan;
#ifdef BELLA_CHECK_RELEASE_PLAN
        std::vector<const Obj*> walked;          // the walk without the plan: the cells it would take, in its order
        {
            std::vector<const Str*> seen;
            auto look = [&](const Str* k) {
                if (std::find(promoted.begin(), promoted.end(), k) == promoted.end()) return;
                if (std::find(seen.begin(), seen.end(), k) != seen.end()) return;
                seen.push_back(k);
                if (!obj->field(k).is_unset()) walked.push_back(&obj->field(k));
            };
            if (keys != nullptr) for (const Str* k : keys->names) look(k);
            each_ordered(obj, look);
        }
        std::vector<const Obj*> planned;
#endif
        for (std::uint32_t at : plan.places) {
            Obj& f = cell(obj, at);
#ifdef BELLA_CHECK_RELEASE_PLAN
            if (!f.is_unset()) planned.push_back(&f);
#endif
            if (!f.is_unset()) ranked[n++] = std::exchange(f, Obj{});
        }
        if (!plan.covers) {
#ifdef BELLA_CHECK_RELEASE_PLAN
            each_ordered(obj, [&](const Str* k) {
                if (std::find(promoted.begin(), promoted.end(), k) != promoted.end() && !obj->field(k).is_unset()) planned.push_back(&obj->field(k));
            });
#endif
            each_ordered(obj, take);
        }
        order_clear(obj);
#ifdef BELLA_CHECK_RELEASE_PLAN
        if (planned != walked) {
            std::fprintf(stderr, "bella: BELLA_CHECK_RELEASE_PLAN: the plan of class %s releases another order\n", cls->name.c_str());
            std::abort();
        }
#endif
        for (std::size_t i = 0; i < n; ++i) decref(ranked[i]);
    } else {
        std::vector<std::pair<const Str*, Obj>> held;
        std::vector<Obj> keys;
        for (const Str* p : obj->cls->promoted_fields)
            if (!obj->field(p).is_unset()) held.emplace_back(p, std::exchange(obj->field(p), Obj{}));
        if (obj->dict != nullptr) {
            for (auto& [k, v] : dict_take_all(obj->dict)) {
                held.emplace_back(static_cast<const Str*>(k.object()), v);
                keys.push_back(k);
            }
            DictObject* d = std::exchange(obj->dict, nullptr);
            decref(d);
        }
        // the class's key order, then any name the keys could not take, in insertion order
        std::vector<std::pair<const Str*, Obj>> ranked;
        if (obj->cls->keys)               // a C++ type's instance (object()) shares no keys
            for (const Str* k : obj->cls->keys->names)
                for (auto& [n, v] : held) if (n == k && !v.is_unset()) { ranked.emplace_back(n, v); v = Obj{}; }
        each_ordered(obj, [&](const Str* n) {
            for (auto& [m, v] : held) if (m == n && !v.is_unset()) { ranked.emplace_back(m, v); v = Obj{}; }
        });
        order_clear(obj);
        for (auto& [n, v] : ranked) decref(v);
        for (Obj k : keys) decref(k);
    }
}
}  // namespace detail

// ---- weak references ----
inline FinalizerHook& weakref_callback_hook() {  // handle_callback: runs it, and reports what it raises
    static FinalizerHook hook = nullptr;
    return hook;
}
inline std::vector<WeakRecord*>* weak_list(const Object* target) {
    if (!(target->flags & HAS_WEAKREFS)) return nullptr;
    auto it = heap().weak_lists.find(target);
    return it == heap().weak_lists.end() ? nullptr : &it->second;
}
// RefWeak.__call__: _Py_TryIncref fails at zero, even while the base's weak list still awaits its turn.
// The finalizer's temporary count and any resurrection precede DEAD. Leave the link for the later callback.
inline Object* weak_target(const WeakRecord* r) {
    return r == nullptr || r->target == nullptr || (r->target->flags & (DEAD | PUT_OFF)) ? nullptr : r->target;
}
inline WeakRecord* weak_record(const Object* holder) {
    if (!(holder->flags & WEAK_REFERENCE)) return nullptr;
    auto it = heap().weak_records.find(holder);
    return it == heap().weak_records.end() ? nullptr : it->second;
}
// the shared reference of that kind, if the object has one (get_basic_refs)
inline Object* weak_basic(const Object* target, WeakKind kind) {
    auto* list = weak_list(target);
    if (list == nullptr) return nullptr;
    for (WeakRecord* r : *list) {
        if (r->kind == kind) return r->holder;
        if (r->kind == WeakKind::Other) break;
    }
    return nullptr;
}
// insert_weakref: the basic reference at the head, the basic proxy after it, any other after those
inline void weak_link(Object* holder, Object* target, Obj callback, WeakKind kind) {
    auto* record = new WeakRecord{holder, target, reinterpret_cast<std::uintptr_t>(callback.is_unset() ? nullptr : callback.object()), kind};
    try {
        heap().weak_records[holder] = record;
        auto& list = heap().weak_lists[target];
        auto at = list.begin();
        if (kind != WeakKind::BasicRef) {
            while (at != list.end() && (*at)->kind == WeakKind::BasicRef) ++at;
            if (kind == WeakKind::Other)
                while (at != list.end() && (*at)->kind == WeakKind::BasicProxy) ++at;
        }
        list.insert(at, record);
    } catch (...) {
        heap().weak_records.erase(holder);
        auto it = heap().weak_lists.find(target);
        if (it != heap().weak_lists.end() && it->second.empty()) heap().weak_lists.erase(it);
        delete record;
        throw;
    }
    if (!callback.is_unset()) incref(callback);
    holder->flags |= WEAK_REFERENCE;
    target->flags |= HAS_WEAKREFS;
}
inline void weak_unlink(WeakRecord* r) {          // clear_weakref_lock_held: out of its target's list
    if (r->target == nullptr) return;
    auto it = heap().weak_lists.find(r->target);
    if (it != heap().weak_lists.end()) {
        std::erase(it->second, r);
        if (it->second.empty()) {
            r->target->flags &= static_cast<std::uint16_t>(~HAS_WEAKREFS);
            heap().weak_lists.erase(it);
        }
    }
    r->target = nullptr;
}
// weakref_dealloc: a reference that dies leaves the list, and its callback is released, never called
inline void weak_holder_dies(Object* holder) {
    auto it = heap().weak_records.find(holder);
    if (it == heap().weak_records.end()) return;
    WeakRecord* r = it->second;
    heap().weak_records.erase(it);
    weak_unlink(r);
    std::uintptr_t callback = std::exchange(r->callback, 0);
    delete r;
    if (callback != 0) decref(Obj::of(reinterpret_cast<const Object*>(callback)));
}
// PyObject_ClearWeakRefs (RefObject.clear_weakrefs): the basic references with no callback; each of
// the rest cleared and held, unless it is dying; the callbacks in list order; the holds last to first
inline void clear_weakrefs(Object* target) {
    std::vector<WeakRecord*> list = std::move(heap().weak_lists[target]);
    heap().weak_lists.erase(target);
    target->flags &= static_cast<std::uint16_t>(~HAS_WEAKREFS);
    std::vector<std::pair<Object*, std::uintptr_t>> pending;
    for (WeakRecord* r : list) {
        r->target = nullptr;
        if (r->kind != WeakKind::Other) continue;
        std::uintptr_t callback = std::exchange(r->callback, 0);
        if (r->holder->refs > 0) {
            incref(r->holder);
            pending.emplace_back(r->holder, callback);
        } else if (callback != 0) {
            decref(Obj::of(reinterpret_cast<const Object*>(callback)));
        }
    }
    for (auto& [holder, callback] : pending) {
        if (callback == 0) continue;
        Obj fn = Obj::of(reinterpret_cast<const Object*>(callback));
        if (weakref_callback_hook() != nullptr) weakref_callback_hook()(fn, Obj::of(holder));
        else decref(call(fn, {Obj::of(holder)}));
    }
    for (auto it = pending.rbegin(); it != pending.rend(); ++it) {   // the C's tuple dies: its items last to first
        if (it->second != 0) decref(Obj::of(reinterpret_cast<const Object*>(it->second)));
        decref(it->first);
    }
}

namespace detail {
// subtype_dealloc's part for an object with a class's attribute storage: the finaliser, the slots
// of the most-derived class first, then the built-in base's clear function (its fields, the dict
// at its place); a built-in kind's own data is the caller's to release after (RefObject.dealloc)
// A finaliser called: the hook holds what the class has under __del__ as long as CPython does (slot_tp_finalize: to the call's
// end when it is called as it is, until it is bound when it is bound; C-3-113)
inline void finalizer_called(Obj fn, Obj self) {
    if (finalizer_hook() != nullptr) return finalizer_hook()(fn, self);
    Ref hold = Ref::share(fn);
    decref(call(fn, {self}));
}
// The collector's finalize_garbage for one object (RefObject.finalize): alive and named, it runs the
// finaliser now, and its death will not run it again (PEP 442).
template <class T>
inline void finalize_once(T* obj) {
    if (obj->flags & FINALIZED) return;
    obj->flags |= FINALIZED;
    static const Str* const del = intern("__del__");
    if (auto fin = obj->cls->lookup(del)) finalizer_called(fin->first, Obj::of(obj));
}

// Returns false when the finaliser left a count: the object lives on, its finaliser spent (PEP 442). `base_weak`: the built-in base
// keeps its own weak reference list (set's), which its dealloc clears after the slots and the dict, so they are left to the caller.
template <class T>
inline bool release_attributes(T* obj, bool base_weak = false) {
    static const Str* const del = intern("__del__");   // at every object's death: interned once (RL-1086)
    static const Str* const dict = intern("__dict__");
    auto fin = (obj->flags & FINALIZED) ? std::nullopt : obj->cls->lookup(del);
    if (fin && obj->cls->dealloc_finalizes) {
        obj->refs = 1;                          // held by the finaliser's call, so it cannot die again
        finalizer_called(fin->first, Obj::of(obj));
        obj->flags |= FINALIZED;                 // PyObject_CallFinalizer: after tp_finalize returns (the collection's pass: before, RL-906)
        if (--obj->refs != 0) {                  // revived: it lives on, and the release left it above nought (a candidate)
            released_above_nought(obj);
            return false;
        }
    }
    obj->flags |= DEAD;
    if (heap().on_death) heap().on_death(obj);
    if (heap().checking) detail::check_not_named(obj);
    // the weak references go before everything unless the list is the built-in base's own, which its dealloc clears
    ClassObject* cls = obj->cls;
    ClassObject* base = cls->dealloc_base;
    if (!base_weak && (base == nullptr || !base->release_has_weak) && (obj->flags & HAS_WEAKREFS)) clear_weakrefs(obj);
    for (ClassObject* c : obj->cls->mro) {
        if (c == base) break;
        // each class's slots sorted by name, as CPython sorts them when it makes the class; a built-in type's fields in the
        // order it declares them, which is its clear function's (RefClass._release_order)
        for (const Str* s : c->release_order_of_slots()) decref(std::exchange(slot_cell(obj, c, s), Obj{}));   // made once (RL-1086)
    }
    if (base != nullptr) {                       // the built-in type's own dealloc, in its order (RefObject._clear_contents)
        static const Str* const weak = intern("__weakref__");
        // Choose once, outside the loop. A managed dict already dropped by subtype_dealloc
        // can occur anywhere in the base's list (Task has more fields after it).
        auto release_base = [&] [[gnu::always_inline]] (bool dict_first) {
            for (const Str* n : *base->release) {
                if (n == weak) {
                    if (obj->flags & HAS_WEAKREFS) clear_weakrefs(obj);
                } else if (n == dict) {
                    if (!dict_first) detail::release_instance_dict(obj);
                } else decref(std::exchange(obj->state(n), Obj{}));
            }
        };
        if (cls->release_dict_first) {
            detail::release_instance_dict(obj);
            release_base(true);
        } else release_base(false);
        return true;
    }
    // the built-in base's clear function: its fields, the dict at its place (RefObject.dealloc)
    if (obj->cls->native.empty()) detail::release_instance_dict(obj);
    for (const Str* n : obj->cls->native) {
        if (n == dict) detail::release_instance_dict(obj);
        else decref(std::exchange(slot_cell(obj, nullptr, n), Obj{}));
    }
    return true;
}

// ---- a class as a counted object (C-3-12, spec section 9; refmodel RefClass: traverse, gc_clear, dealloc, dispose) ----
// What the runtime keeps by a class's address beyond the object model (a __name__ assigned as given, _abc's kept hash):
// forgotten when the class dies, before its memory goes
inline void (*class_forgotten)(const ClassObject*) = nullptr;
// RefClass._release_dict: the dict's values let go of in its order (PyDict_Clear, dict_dealloc); the view's second counts first,
// the view emptied in place as CPython's one dict is, so that attrs alone decides when a value dies (class_dict)
[[gnu::noinline]] inline void release_class_dict(ClassObject* c) {
    if (c->dict_view != nullptr) {
        DictObject* view = std::exchange(c->dict_view, nullptr);
        release_entries(dict_take_all(view), nullptr);
        decref(view);
    }
    for (auto& [k, v] : c->attrs.take_all()) decref(v);
}
// type_clear (RefClass.gc_clear): the class modified first (PyType_Modified: no entry is valid for it or a subclass from here),
// its dict cleared, then tp_mro let go of: the tuple, and of the MRO's counts the class's own, which is the cycle. The rest of
// the MRO stays held until the dealloc, after the last object's end, which walks it
[[gnu::noinline]] inline void class_clear(ClassObject* c) {
    c->bump();
    release_class_dict(c);
    if (c->cleared) return;
    c->cleared = true;
    if (!c->mro_tuple.is_unset()) decref(std::exchange(c->mro_tuple, Obj{}));
    for (ClassObject* m : c->mro)
        if (m == c) decref(c);                   // the collector, or dispose, holds a count meanwhile
}
// type_dealloc (RefClass.dealloc): out of its bases' subclasses and of the live classes, its weak references cleared, then the
// dict, tp_bases and the rest of tp_mro let go of, each last to first; its memory, then its metaclass (subtype_dealloc's last)
[[gnu::noinline]] inline void class_dealloc(ClassObject* c) {
    c->flags |= DEAD;
    if (heap().checking) check_not_named(c);
    c->unregister();
    if (c->flags & HAS_WEAKREFS) clear_weakrefs(c);
    release_class_dict(c);
    for (auto it = c->bases.rbegin(); it != c->bases.rend(); ++it) decref(*it);
    if (!c->bases_tuple.is_unset()) decref(std::exchange(c->bases_tuple, Obj{}));
    if (!c->mro_tuple.is_unset()) decref(std::exchange(c->mro_tuple, Obj{}));
    c->cleared = true;
    for (auto it = c->mro.rbegin(); it != c->mro.rend(); ++it)
        if (*it != c) decref(*it);               // the class's own count went with its clear: it has none left
    if (class_forgotten != nullptr) class_forgotten(c);   // ht_name, ht_qualname
    if (!c->slot_names.is_unset()) decref(std::exchange(c->slot_names, Obj{}));   // ht_slots
    bury(c);
}
}  // namespace detail

// RefClass.dispose: the program lets go of the class (its creator's count). One that nothing but itself holds (its MRO, its MRO's
// tuple, member descriptors only its dict holds) is cleared here, as a collection would, and dies; one an object of its own
// still holds lives on, whole
[[gnu::noinline]] inline void ClassObject::dispose() {
    if (refs <= 1 || cleared) {                  // the last count (an MRO without the class, or one cleared): it dies, or lives on
        decref(this);
        return;
    }
    decref(this);
    std::uint32_t own = 0;
    for (ClassObject* m : mro) own += m == this;
    if (!mro_tuple.is_unset() && mro_tuple.object()->refs == 1) ++own;
    for (auto& [k, v] : attrs.items())
        if (v.is_object() && v.object()->kind == Kind::SlotDescriptor && v.object()->refs == 1 &&
            static_cast<const SlotDescriptor*>(v.object())->owner == this)
            ++own;
    if (refs != own) return;
    incref(this);
    detail::class_clear(this);
    decref(this);
}

namespace detail {
// An instance whose death is its values' alone: no finaliser, no slots, no built-in base's state, few enough promoted fields
inline bool class_dies_plainly(ClassObject* c) {
    static const Str* const del = intern("__del__");
    if (c->dealloc_base != nullptr || !c->native.empty() || c->promoted_fields.size() > 32 || c->lookup(del)) return false;
    for (ClassObject* m : c->mro) if (!m->release_order_of_slots().empty()) return false;
    return true;
}
[[gnu::noinline]] inline bool ask_plain_death(ClassObject* c) {
    bool plain = class_dies_plainly(c);
    if (c->version != NO_VERSION) c->plain_death = {c->version, plain};
    return plain;
}
// release_attributes, bury and free_object for such an instance, in one place: the same steps in the same order, those with
// nothing to do left out. False: not one, nothing done
inline bool dies_plainly(Instance* obj) {
    ClassObject* cls = obj->cls;
    if ((obj->flags & (HAS_WEAKREFS | WEAK_REFERENCE | DICT_EXPOSED)) || obj->dict != nullptr) return false;
    if (cls->plain_death.version == cls->version && cls->version != NO_VERSION ? !cls->plain_death.plain : !ask_plain_death(cls)) return false;
    Heap& h = heap();
    obj->flags |= DEAD;
    if (h.on_death) [[unlikely]] h.on_death(obj);
    if (h.checking) [[unlikely]] {
        if (!class_dies_plainly(cls)) throw ModelError("'" + cls->name + "' is kept as a class whose objects die plainly, and is not one");
        check_not_named(obj);
        check_order(obj);
    }
    const SharedKeys* keys = cls->keys.get();
    if (cls->release_plan.keys != keys || cls->release_plan.size != (keys != nullptr ? keys->names.size() : 0)) [[unlikely]] make_release_plan(cls);
#ifdef BELLA_CHECK_RELEASE_PLAN
    release_instance_dict(obj);
#else
    if (cls->release_plan.covers) [[likely]] release_by_plan(obj, cls->release_plan);
    else release_instance_dict(obj);
#endif
    if (h.quarantine) [[unlikely]] bury(obj);
    else free_object(obj);
    return true;
}
}  // namespace detail

inline void dealloc(Object* o) {
    switch (o->kind) {
        case Kind::Class:                        // (the cases below fall through to `default`: these two come first)
            detail::class_dealloc(static_cast<ClassObject*>(o));
            return;
        case Kind::SlotDescriptor: {             // descr_dealloc: its type let go of, then its memory
            o->flags |= DEAD;
            if (heap().checking) detail::check_not_named(o);
            ClassObject* owner = std::exchange(static_cast<SlotDescriptor*>(o)->owner, nullptr);
            detail::release_type(owner);
            detail::bury(o);
            return;
        }
        case Kind::Instance:
            if (detail::dies_plainly(static_cast<Instance*>(o))) [[likely]] return;
            if (!detail::release_attributes(static_cast<Instance*>(o))) return;
            if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
            detail::bury(o);
            return;
        case Kind::IntInstance:
            if (!detail::release_attributes(static_cast<IntInstance*>(o))) return;
            if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
            detail::bury(o);
            return;
        case Kind::FloatInstance:
            if (!detail::release_attributes(static_cast<FloatInstance*>(o))) return;
            if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
            detail::bury(o);
            return;
        case Kind::ComplexInstance:
            if (!detail::release_attributes(static_cast<ComplexInstance*>(o))) return;
            if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
            detail::bury(o);
            return;
        case Kind::Dict: {
            auto* d = static_cast<DictObject*>(o);
            if (has_attributes(o) && !detail::release_attributes(static_cast<DictInstance*>(o))) return;   // then dict_dealloc
            d->flags |= DEAD;
            auto split = std::move(d->split);
            // An ordinary dict: free_keys_object's order, each entry's key then its value, released in place: nothing reaches a
            // dead dict (a collection walks no DEAD object; gc.get_objects stops, E-05), so the copy dict_take_all made first is
            // spared (json's death 46.7M -> 36.8M instructions, 2026-12-15). A split dict's values in its keys' order, as before
            if (!split && !d->cells) {
                for (auto& e : d->entries)
                    if (!e.key.is_unset()) {
                        Obj k = std::exchange(e.key, Obj{});
                        Obj v = std::exchange(e.value, Obj{});
                        decref(k);
                        decref(v);
                    }
            } else {
                detail::release_entries(dict_take_all(d), split.get());
            }
            detail::bury(o);
            return;
        }
        case Kind::Str:
            if (has_attributes(o)) {                 // subtype_dealloc; a str has nothing of its own to let go
                auto* s = static_cast<StrInstance*>(o);
                if (!detail::release_attributes(s)) return;
                if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
                detail::bury(o);
                return;
            }
            if (!(o->flags & (HAS_WEAKREFS | WEAK_REFERENCE))) [[likely]] {   // an exact str (unicode_dealloc): its memory, as
                o->flags |= DEAD;                                                // its destroyer frees it, without the walk below
                delete static_cast<Str*>(o);
                return;
            }
            [[fallthrough]];
        case Kind::Tuple:
            if (o->kind == Kind::Tuple && has_attributes(o)) {   // subtype_dealloc, then tuple_dealloc's items, last to first
                auto* t = static_cast<TupleInstance*>(o);
                if (t->cls->struct_sequence) {   // structseq_dealloc: every field, the first one first, those past the visible ones after them (RL-593)
                    Obj past = std::exchange(t->fields[0], Obj{});
                    if (!detail::release_attributes(t)) return;
                    for (Obj& item : t->items) decref(std::exchange(item, Obj{}));
                    if (past.is_object()) {
                        if (past.object()->refs == 1 && past.object()->kind == Kind::Tuple)
                            for (Obj& item : static_cast<Tuple*>(past.object())->items) decref(std::exchange(item, Obj{}));
                        decref(past);
                    }
                    detail::bury(o);
                    return;
                }
                if (!detail::release_attributes(t)) return;
                if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
                for (auto it = t->items.rbegin(); it != t->items.rend(); ++it) decref(std::exchange(*it, Obj{}));
                detail::bury(o);
                return;
            }
            [[fallthrough]];
        case Kind::List:
            if (o->kind == Kind::List && has_attributes(o)) {    // subtype_dealloc, then list_dealloc's items, last to first
                auto* l = static_cast<ListInstance*>(o);
                if (!detail::release_attributes(l)) return;
                if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
                std::vector<Obj> items = std::move(l->items);   // list_dealloc reads ob_item as it was
                for (auto it = items.rbegin(); it != items.rend(); ++it) decref(*it);
                detail::bury(o);
                return;
            }
            [[fallthrough]];
        case Kind::Bytes:
        case Kind::ByteArray:
            if ((o->kind == Kind::Bytes || o->kind == Kind::ByteArray) && has_attributes(o)) {   // subtype_dealloc, then the octets
                auto* b = static_cast<BytesInstance*>(o);
                if (!detail::release_attributes(b)) return;
                if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
                detail::bury(o);
                return;
            }
            [[fallthrough]];
        case Kind::Set:
            if (o->kind == Kind::Set && has_attributes(o)) {     // subtype_dealloc, then set_dealloc: the weak references, the table in order
                auto* s = static_cast<SetInstance*>(o);
                if (!detail::release_attributes(s, true)) return;
                if (o->flags & HAS_WEAKREFS) clear_weakrefs(o);
                if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
                auto table = std::move(s->table);
                for (auto& e : table)
                    if (!e.key.is_unset()) decref(e.key);
                detail::bury(o);
                return;
            }
            [[fallthrough]];
        default:
            if (Extensible* x = extended(o)) {       // subtype_dealloc's part, then the kind's dealloc (its destroyer frees it)
                if (DeallocStart start = dealloc_start(o->kind)) start(o);
                if (!detail::release_attributes(x)) return;
                if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
                destroyer(o->kind)(o);
                return;
            }
            if (o->flags & HAS_WEAKREFS) clear_weakrefs(o);
            if (o->flags & WEAK_REFERENCE) weak_holder_dies(o);
            if (Destroyer d = destroyer(o->kind)) {
                o->flags |= DEAD;
                d(o);
                return;
            }
            o->flags |= DEAD;
            if (heap().checking) detail::check_not_named(o);
            detail::bury(o);
            return;
    }
}

// ---- the cycle collector (refmodel/collector.py, rule for rule): trial deletion over the buffer's candidates, then gc.c's
// sequence for what it found. What a kind holds is its traverse (`traverser`, for the runtime's kinds; the object model's own
// below); a traverse names exactly the counted references the kind's release lets go of, the tracked ones among them: one
// too many would free what lives, one too few only keeps a group. What breaks a kind's cycles is its clear (`clearer`). ----
namespace detail {
using Traverser = void (*)(Object*, std::vector<Object*>&);
inline Traverser& traverser(Kind k) {
    static Traverser table[static_cast<std::size_t>(Kind::KindCount)] = {};
    return table[static_cast<std::size_t>(k)];
}
using Clearer = void (*)(Object*);
inline Clearer& clearer(Kind k) {
    static Clearer table[static_cast<std::size_t>(Kind::KindCount)] = {};
    return table[static_cast<std::size_t>(k)];
}
using Finalizer = void (*)(Object*);             // a kind's tp_finalize, which the collection's pass calls (it sets FINALIZED first)
inline Finalizer& finalizer(Kind k) {
    static Finalizer table[static_cast<std::size_t>(Kind::KindCount)] = {};
    return table[static_cast<std::size_t>(k)];
}
// Tracked and alive: what a collection walks. Its count is not asked: trial deletion lowers the counts in place, and an object
// that is not dead has one above nought (one whose count reached nought is DEAD before any code runs, or put off)
inline bool walked(const Object* o) {
    return holds_others(o->kind, o->flags) && !(o->flags & (IMMORTAL | DEAD | PUT_OFF | TOMBSTONE)) && !(o->cls != nullptr && o->cls->gc_untracked);
}
inline void visit(Obj v, std::vector<Object*>& out) {
    if (v.is_object() && walked(v.object())) out.push_back(const_cast<Object*>(v.object()));
}
inline void visit_dict_entries(const DictObject* d, std::vector<Object*>& out) {   // dict_traverse: each value, then its key
    for (const auto& e : d->entries)
        if (!e.key.is_unset()) {
            visit(e.value, out);
            visit(e.key, out);
        }
}
// subtype_traverse (RefObject.traverse): each class's slots in the MRO, in the order its release lets them go; then the
// built-in base's fields: the dict (the dict object once exposed, else the values the object keeps, in its class's keys'
// order and then in insertion order) and its own named fields
template <class T>
inline void visit_attributes(T* obj, std::vector<Object*>& out) {
    static const Str* const dict = intern("__dict__");
    for (ClassObject* c : obj->cls->mro)
        for (const Str* s : c->release_order_of_slots())
            if (c->untraversed.empty() || std::find(c->untraversed.begin(), c->untraversed.end(), s) == c->untraversed.end())
                visit(slot_cell(obj, c, s), out);
    auto dict_values = [&] {
        if (heap().checking) [[unlikely]] check_order(obj);
        if (obj->exposed()) {
            if (obj->dict != nullptr) visit(Obj::of(obj->dict), out);
            return;
        }
        std::vector<std::pair<const Str*, Obj>> held;
        for (const Str* p : obj->cls->promoted_fields)
            if (!obj->field(p).is_unset()) held.emplace_back(p, obj->field(p));
        if (obj->dict != nullptr)
            for (const auto& e : obj->dict->entries)
                if (!e.key.is_unset()) held.emplace_back(static_cast<const Str*>(e.key.object()), e.value);
        if (obj->cls->keys)
            for (const Str* k : obj->cls->keys->names)
                for (auto& [n, v] : held) if (n == k && !v.is_unset()) { visit(v, out); v = Obj{}; }
        each_ordered(obj, [&](const Str* n) {
            for (auto& [m, v] : held) if (m == n && !v.is_unset()) { visit(v, out); v = Obj{}; }
        });
    };
    // the type, a counted class only: before a built-in base's own fields (which have the dict among them), else after the dict
    // and before a built-in kind's own data, which the caller visits next (RefObject.traverse)
    bool fields = !obj->cls->native_fields.empty();
    auto type = [&] {
        if (!(obj->cls->flags & IMMORTAL)) visit(Obj::of(obj->cls), out);
    };
    if (fields) type();
    if (obj->cls->native.empty()) dict_values();
    for (const Str* n : obj->cls->native) {
        if (n == dict) dict_values();
        else visit(slot_cell(obj, nullptr, n), out);
    }
    if (!fields) type();
}
// type_traverse (RefClass.traverse): tp_dict (the values, and the view's object), tp_mro's classes and tuple, tp_bases' and
// their tuple, and a metaclass the program made (a heap type's object holds its type)
[[gnu::noinline]] inline void visit_class(ClassObject* c, std::vector<Object*>& out) {
#ifdef BELLA_GC_PLAIN
    for (auto& [k, v] : c->attrs.items()) visit(v, out);
#else
    for (auto& [k, v] : c->attrs.entries()) if (k != nullptr) visit(v, out);
#ifdef BELLA_CHECK_GC_WALK
    std::vector<Object*> copy;
    for (auto& [k, v] : c->attrs.items()) visit(v, copy);
    if (out != copy) throw ModelError("a class walk differs from the copied attributes");
#endif
#endif
    if (c->dict_view != nullptr) visit(Obj::of(c->dict_view), out);
    for (ClassObject* m : c->mro)
        if (!c->cleared || m != c) visit(Obj::of(m), out);
    visit(c->mro_tuple, out);
    for (ClassObject* b : c->bases) visit(Obj::of(b), out);
    visit(c->bases_tuple, out);
    if (c->cls != nullptr && !(c->cls->flags & IMMORTAL)) visit(Obj::of(c->cls), out);
}
inline void visit_callback(Object* holder, std::vector<Object*>& out) {   // a weak reference's gc_traverse: its callback
    auto it = heap().weak_records.find(holder);
    if (it != heap().weak_records.end() && it->second->callback != 0) visit(Obj::of(reinterpret_cast<const Object*>(it->second->callback)), out);
}
inline void children_of(Object* o, std::vector<Object*>& out) {
    out.clear();
    switch (o->kind) {
        case Kind::Instance: visit_attributes(static_cast<Instance*>(o), out); break;
        case Kind::IntInstance: visit_attributes(static_cast<IntInstance*>(o), out); break;
        case Kind::FloatInstance: visit_attributes(static_cast<FloatInstance*>(o), out); break;
        case Kind::ComplexInstance: visit_attributes(static_cast<ComplexInstance*>(o), out); break;
        case Kind::Dict:
            if (has_attributes(o)) visit_attributes(static_cast<DictInstance*>(o), out);
            visit_dict_entries(static_cast<DictObject*>(o), out);
            break;
        case Kind::Str:
            if (has_attributes(o)) visit_attributes(static_cast<StrInstance*>(o), out);
            break;
        case Kind::Tuple:
            if (has_attributes(o)) visit_attributes(static_cast<TupleInstance*>(o), out);
            for (Obj v : static_cast<Tuple*>(o)->items) visit(v, out);
            break;
        case Kind::List:
            if (has_attributes(o)) visit_attributes(static_cast<ListInstance*>(o), out);
            for (Obj v : static_cast<List*>(o)->items) visit(v, out);
            break;
        case Kind::Set:
            if (has_attributes(o)) visit_attributes(static_cast<SetInstance*>(o), out);
            for (const auto& e : static_cast<SetObject*>(o)->table) visit(e.key, out);
            break;
        case Kind::Bytes:
        case Kind::ByteArray:
            if (has_attributes(o)) visit_attributes(static_cast<BytesInstance*>(o), out);
            break;
        case Kind::Class: visit_class(static_cast<ClassObject*>(o), out); break;
        case Kind::SlotDescriptor:               // descr_traverse: its type
            if (ClassObject* owner = static_cast<SlotDescriptor*>(o)->owner) visit(Obj::of(owner), out);
            break;
        default:
            if (Extensible* x = extended(o)) visit_attributes(x, out);   // subtype_traverse, then the kind's own
            if (Traverser tr = traverser(o->kind)) tr(o, out);
            break;
    }
    if (o->flags & WEAK_REFERENCE) visit_callback(o, out);
}
// A collection's walk of what an exact list, tuple, dict or set holds (list_traverse, tuple_traverse, dict_traverse,
// set_traverse): each tracked object given to `f` as children_of finds it, in its order, with no vector filled and no call per
// child; false for any other object, which the walk asks children_of. Its loops are children_of's own for an object of
// these kinds with neither a class's attribute storage nor a weak reference's callback. The objects walked and their order
// are unchanged: only what a walk costs (json's construction, Question 92's 1 B). A build with BELLA_CHECK_GC_WALK asks
// children_of beside it at every object and stops on a difference
template <class F>
[[gnu::always_inline]] inline bool each_plain_child(Object* o, F&& f) {
    if (o->flags & (HAS_ATTRIBUTES | WEAK_REFERENCE)) return false;
    auto see = [&](Obj v) {
        if (v.is_object() && walked(v.object())) f(const_cast<Object*>(v.object()));
    };
    switch (o->kind) {
        case Kind::List:
            for (Obj v : static_cast<List*>(o)->items) see(v);
            return true;
        case Kind::Tuple:
            for (Obj v : static_cast<Tuple*>(o)->items) see(v);
            return true;
        case Kind::Dict:
            for (const auto& e : static_cast<DictObject*>(o)->entries)
                if (!e.key.is_unset()) {
                    see(e.value);
                    see(e.key);
                }
            return true;
        case Kind::Set:
            for (const auto& e : static_cast<SetObject*>(o)->table) see(e.key);
            return true;
        default:
            return false;
    }
}
// What `o` holds, each given to `f`: the plain kinds' loops inline, any other through children_of into `kids`
template <class F>
[[gnu::always_inline]] inline void each_child(Object* o, std::vector<Object*>& kids, F&& f) {
#ifdef BELLA_CHECK_GC_WALK
    {
        std::vector<Object*> seen;
        if (each_plain_child(o, [&](Object* k) { seen.push_back(k); })) {
            children_of(o, kids);
            if (kids != seen) {
                std::fprintf(stderr, "bella: BELLA_CHECK_GC_WALK: a collection's walk of a %s differs from children_of\n",
                             o->cls != nullptr ? o->cls->name.c_str() : "?");
                std::abort();
            }
        }
    }
#endif
    if (each_plain_child(o, f)) return;
    children_of(o, kids);
    for (Object* k : kids) f(k);
}

// subtype_clear (RefObject.gc_clear): the slots up to the built-in base, then the base's own fields and the dict at their
// places; no finaliser and no weak reference, which the collector has seen to
template <class T>
inline void clear_attributes(T* obj) {
    static const Str* const weak = intern("__weakref__");
    static const Str* const dict = intern("__dict__");
    ClassObject* base = obj->cls->dealloc_base;
    for (ClassObject* c : obj->cls->mro) {
        if (c == base) break;
        for (const Str* s : c->release_order_of_slots()) decref(std::exchange(slot_cell(obj, c, s), Obj{}));   // made once (RL-1086)
    }
    if (base != nullptr) {
        if (!base->release_has_dict) release_instance_dict(obj);
        for (const Str* n : *base->release) {
            if (n == weak) continue;
            if (n == dict) release_instance_dict(obj);
            else decref(std::exchange(obj->state(n), Obj{}));
        }
        return;
    }
    if (obj->cls->native.empty()) release_instance_dict(obj);
    for (const Str* n : obj->cls->native) {
        if (n == dict) release_instance_dict(obj);
        else decref(std::exchange(slot_cell(obj, nullptr, n), Obj{}));
    }
}
inline void clear_object(Object* o) {            // tp_clear
    switch (o->kind) {
        case Kind::Instance: clear_attributes(static_cast<Instance*>(o)); break;
        case Kind::IntInstance: clear_attributes(static_cast<IntInstance*>(o)); break;
        case Kind::FloatInstance: clear_attributes(static_cast<FloatInstance*>(o)); break;
        case Kind::ComplexInstance: clear_attributes(static_cast<ComplexInstance*>(o)); break;
        case Kind::Dict:                         // subtype_clear, then dict_tp_clear: PyDict_Clear
            if (has_attributes(o)) clear_attributes(static_cast<DictInstance*>(o));
            dict_clear(static_cast<DictObject*>(o));
            break;
        case Kind::Str:
            if (has_attributes(o)) clear_attributes(static_cast<StrInstance*>(o));
            break;
        case Kind::Tuple:                        // a tuple has no clear of its own
            if (has_attributes(o)) clear_attributes(static_cast<TupleInstance*>(o));
            break;
        case Kind::List: {                       // subtype_clear, then list_clear: the items, last to first
            if (has_attributes(o)) clear_attributes(static_cast<ListInstance*>(o));
            std::vector<Obj> items = std::move(static_cast<List*>(o)->items);
            static_cast<List*>(o)->items.clear();
            for (auto it = items.rbegin(); it != items.rend(); ++it) decref(*it);
            break;
        }
        case Kind::Set: {                        // subtype_clear, then set_clear_internal: the table in order
            if (has_attributes(o)) clear_attributes(static_cast<SetInstance*>(o));
            auto* s = static_cast<SetObject*>(o);
            std::vector<SetObject::Entry> table(8);
            table.swap(s->table);
            ++s->tables;
            s->fill = s->used = 0;               // set_clear_internal: the cursor of pop stays (RL-1339)
            s->hash = -1;
            for (auto& e : table)
                if (!e.key.is_unset()) decref(e.key);
            break;
        }
        case Kind::Bytes:
        case Kind::ByteArray:
            if (has_attributes(o)) clear_attributes(static_cast<BytesInstance*>(o));
            break;
        case Kind::Class: class_clear(static_cast<ClassObject*>(o)); break;
        default:
            if (Extensible* x = extended(o)) clear_attributes(x);   // subtype_clear, then the kind's own, if it has one
            if (Clearer cl = clearer(o->kind)) cl(o);
            break;
    }
    if (o->flags & WEAK_REFERENCE) {             // a weak reference's gc_clear: out of its target's list, the callback released
        auto it = heap().weak_records.find(o);
        if (it != heap().weak_records.end()) {
            weak_unlink(it->second);
            std::uintptr_t callback = std::exchange(it->second->callback, 0);
            if (callback != 0) decref(Obj::of(reinterpret_cast<const Object*>(callback)));
        }
    }
}

// A collection's lists (GcList, refmodel/objects.py GcState.move/merge): an object is in one at most, LISTED while it is.
inline void list_append(Object* o, GcList& to) {
    Collector& c = collector();
    o->flags |= LISTED;
    c.where[o] = {&to, to.items.size()};
    to.items.push_back(o);
    ++to.size;
}
inline void list_move(Object* o, GcList& to) {
    unlist(o);
    list_append(o, to);
}
inline Object* list_first(GcList& l) {
    while (l.first_at < l.items.size() && l.items[l.first_at] == nullptr) ++l.first_at;
    return l.first_at < l.items.size() ? l.items[l.first_at] : nullptr;
}
inline std::vector<Object*> list_items(const GcList& l) {
    std::vector<Object*> out;
    for (Object* o : l.items) if (o != nullptr) out.push_back(o);
    return out;
}
inline bool in_list(const Object* o, const GcList& l) {
    auto it = collector().where.find(o);
    return it != collector().where.end() && it->second.first == &l;
}
inline void list_merge(GcList& from, GcList& to) {
    for (Object* o : list_items(from)) list_move(o, to);
}
inline void list_release(GcList& l) {
    for (Object* o : list_items(l)) unlist(o);
}

// A walk's stack: a push inline and the growth out of line. Nothing runs while it is used.
class WalkStack {
public:
    WalkStack() = default;
    WalkStack(const WalkStack&) = delete;
    WalkStack& operator=(const WalkStack&) = delete;
    ~WalkStack() { ::operator delete(items_); }
    [[gnu::always_inline]] void push(Object* o) {
        if (size_ == capacity_) [[unlikely]] grow();
        items_[size_++] = o;
    }
    Object* pop() { return items_[--size_]; }
    bool empty() const { return size_ == 0; }
    void restart(Object* o) {                    // empty, then `o`
        size_ = 0;
        push(o);
    }
    void push_reversed(const std::vector<Object*>& v) {   // the last first: popped in v's order
        for (auto it = v.rbegin(); it != v.rend(); ++it) push(*it);
    }
private:
    [[gnu::noinline]] void grow() {
        std::size_t capacity = capacity_ == 0 ? 256 : 2 * capacity_;
        auto* items = static_cast<Object**>(::operator new(capacity * sizeof(Object*)));
        if (size_ != 0) std::memcpy(items, items_, size_ * sizeof(Object*));
        ::operator delete(items_);
        items_ = items;
        capacity_ = capacity;
    }
    Object** items_ = nullptr;
    std::size_t size_ = 0, capacity_ = 0;
};

// mark_gray, scan and collect_white from the roots (collector.trial_deletion). Nothing runs during the trial, so each
// object's children, in order and with duplicates, are the same in all three walks. A single flat buffer keeps the first
// complete ranges that fit. Beyond it we walk the object again, so e.g. a list with a million references to one child
// needs no second copy for the black scan. Nothing is reused across a callback or finaliser.
template <bool prune>
inline void trial_deletion(const std::vector<Object*>& roots, GcList& unreachable) {
    struct Mark {
        Object* object;
        std::uint32_t refs;                      // the true count, saved before the first subtraction
        std::uint32_t end;                       // the range starts at the preceding mark's end
    };
    constexpr std::size_t limit = 32768;         // at most 256 KiB of edges, independent of the heap's fan-out
    std::vector<Mark> marked;
    marked.reserve(roots.size() + 1);
    marked.push_back({nullptr, 0, 0});           // index zero means no saved range
    std::vector<Object*> edges, kids;
#ifndef BELLA_GC_PLAIN
    edges.reserve(std::min(roots.size(), limit));
#endif
    auto mark = [&](Object* o) {
        if (o->flags & GC_GRAY) return;
        marked.push_back({o, o->refs, 0});
        o->flags |= GC_GRAY;
    };
    for (Object* root : roots) mark(root);
    for (std::size_t i = 1; i < marked.size(); ++i) {   // mark_gray: marked itself is the queue, growing at the back
        Object* o = marked[i].object;
        // An external owner keeps its count throughout the trial. Its children keep the counts from it,
        // so those reached another way are black too. The dict may lose entries at exit, never its owner.
        if (prune && (o->flags & GC_EXTERNAL)) {
            marked[i].end = static_cast<std::uint32_t>(edges.size());
            continue;
        }
        each_child(o, kids, [&](Object* k) {
            mark(k);
            --k->refs;
            if (edges.size() < limit) edges.push_back(k);
        });
        marked[i].end = static_cast<std::uint32_t>(edges.size());
    }

    // Every remaining count is from outside the marked graph. Start the scan at all such objects. The trial count
    // has served its purpose: until restoration, its word can name the object's child range in constant time (walked never
    // consults the count). Bound the index too, even if all the ranges are empty.
    WalkStack stack;
    auto blacken = [&](Object* o) {
        if (o->flags & GC_BLACK) return;
        o->flags |= GC_BLACK;
        stack.push(o);
    };
    for (std::size_t i = 1; i < marked.size(); ++i) {
        Object* o = marked[i].object;
        if (o->refs > 0) blacken(o);
        o->refs = i <= limit && marked[i].end < limit ? static_cast<std::uint32_t>(i) : 0;
    }
    auto saved = [&](std::uint32_t i) {
        auto first = marked[i - 1].end;
        return std::span<Object* const>(edges).subspan(first, marked[i].end - first);
    };
#ifdef BELLA_CHECK_GC_WALK
    for (std::size_t i = 1; i < marked.size(); ++i) {
        Object* o = marked[i].object;
        if (prune && (o->flags & GC_EXTERNAL)) {
            if (!(o->flags & GC_BLACK)) throw ModelError("external dictionary without an outside count");
        } else if (o->refs != 0) {
            children_of(o, kids);
            if (!std::ranges::equal(saved(o->refs), kids)) throw ModelError("saved edges differ from children_of");
        }
    }
#endif
    while (!stack.empty()) {
        Object* o = stack.pop();
        if (prune && (o->flags & GC_EXTERNAL)) continue;   // even past the saved edge limit
        if (o->refs == 0) each_child(o, kids, blacken);
        else for (Object* k : saved(o->refs)) blacken(k);
    }

    // What is not black is white. Only this walk decides the order of the unreachable list: the original roots and
    // the original children, depth first, even where an object was first marked through another parent.
    for (Object* root : roots) {
#ifndef BELLA_GC_PLAIN
        if (root->flags & GC_BLACK) continue;
#endif
        stack.restart(root);
        while (!stack.empty()) {
            Object* o = stack.pop();
            if (o->flags & (GC_BLACK | LISTED)) continue;
            list_move(o, unreachable);
            if (o->refs == 0) {
                children_of(o, kids);
                stack.push_reversed(kids);
            } else {
                auto range = saved(o->refs);
                for (auto it = range.rbegin(); it != range.rend(); ++it) stack.push(*it);
            }
        }
    }
    for (std::size_t i = 1; i < marked.size(); ++i) {
        Object* o = marked[i].object;
        o->refs = marked[i].refs;
        o->flags &= static_cast<std::uint16_t>(~(GC_GRAY | GC_BLACK));
    }
}

// gc.c's update_refs, subtract_refs and move_unreachable over a collection's own list (collector.deduce_unreachable): `base`
// keeps what is reachable from outside it, in the order the scan keeps it; the rest moves to `unreachable`, in order
// If every count comes from within base, its order is already the final order. Return base itself.
inline GcList& deduce_unreachable(GcList& base, GcList& unreachable) {
    std::unordered_map<Object*, std::int64_t> refs;
    if (base.size == 0) return base;
    std::vector<Object*> order = list_items(base), kids;
#ifdef BELLA_GC_RELIST
    for (Object* o : order) {
        if (o->refs == 0) throw ModelError("an object is in a collection's list with no count");
        refs[o] = o->refs;
    }
    for (Object* o : order) {
        children_of(o, kids);
        for (Object* k : kids)
            if (auto it = refs.find(k); it != refs.end()) --it->second;
    }
#else
    // Fresh subtraction after the callbacks. GC_GRAY now means 'in base'. No Python can run here.
    // Keep the true counts until the entire subtraction is done, including on an allocation failure.
    std::vector<std::uint32_t> original;
    original.reserve(order.size());
    for (Object* o : order) {
        if (o->refs == 0) throw ModelError("an object is in a collection's list with no count");
        original.push_back(o->refs);
    }
    {
        struct Restore {
            const std::vector<Object*>& order;
            const std::vector<std::uint32_t>& counts;
            ~Restore() {
                for (std::size_t i = 0; i < order.size(); ++i) {
                    order[i]->refs = counts[i];
                    order[i]->flags &= static_cast<std::uint16_t>(~GC_GRAY);
                }
            }
        } restore{order, original};
        for (Object* o : order) o->flags |= GC_GRAY;
        for (Object* o : order)
            each_child(o, kids, [](Object* k) { if (k->flags & GC_GRAY) --k->refs; });
        if (std::ranges::all_of(order, [](Object* o) { return o->refs == 0; })) return base;
        // A revival needs gc.c's full ordered rescan. Save the outstanding counts before restoration.
        for (Object* o : order) refs[o] = o->refs;
    }
#endif
    std::vector<Object*> kept;
    for (std::size_t i = 0; i < order.size(); ++i) {
        Object* o = order[i];
        if (in_list(o, unreachable)) continue;
        if (refs[o] > 0) {
            children_of(o, kids);
            for (Object* k : kids) {
                auto it = refs.find(k);
                if (it == refs.end()) continue;
                if (in_list(k, unreachable)) {   // visit_reachable: back to the end, scanned again
                    unlist(k);
                    order.push_back(k);
                    it->second = 1;
                } else if (it->second == 0) {
                    it->second = 1;
                }
            }
            refs.erase(o);
            kept.push_back(o);
        } else {
            list_move(o, unreachable);
        }
    }
    for (Object* o : kept) list_move(o, base);
    return unreachable;
}

inline void call_weak_callback(Obj fn, Object* holder) {
    if (weakref_callback_hook() != nullptr) weakref_callback_hook()(fn, Obj::of(holder));
    else decref(call(fn, {Obj::of(holder)}));
}
// Every weak reference with a callback to an unreachable object is cleared, the callback kept; each that is not itself
// unreachable is held and has its callback called, in order, then is released; one that lives on joins `old`. The number
// of those that died meanwhile.
inline std::int64_t handle_weakref_callbacks(GcList& unreachable, GcList& old) {
    GcList to_call;
    for (Object* op : list_items(unreachable)) {
        if (!(op->flags & HAS_WEAKREFS)) continue;
        auto lit = heap().weak_lists.find(op);
        if (lit == heap().weak_lists.end()) continue;
        std::vector<WeakRecord*> records = lit->second;
        for (WeakRecord* r : records) {
            if (r->callback == 0) continue;
            weak_unlink(r);                      // _PyWeakref_ClearRef: the target forgotten, the callback kept
            if (in_list(r->holder, unreachable)) continue;
            incref(r->holder);
            list_move(r->holder, to_call);
        }
    }
    std::int64_t freed = 0;
    while (Object* holder = list_first(to_call)) {
        auto it = heap().weak_records.find(holder);
        std::uintptr_t callback = it != heap().weak_records.end() ? it->second->callback : 0;
        if (callback != 0) {
            Ref fn = Ref::share(Obj::of(reinterpret_cast<const Object*>(callback)));
            call_weak_callback(fn.get(), holder);
        }
        decref(holder);                          // `holder` is only a key from here: it may have died
        if (in_list(holder, to_call)) list_move(holder, old);
        else ++freed;
    }
    list_release(to_call);
    return freed;
}
// A prelude helper whose `__del__` is C dealloc code (`__bella_dealloc__`: a Py_buffer or a handle a C object lets go of in its
// dealloc alone): it has no tp_clear, so the collection neither finalises it nor clears it, and it dies when what holds it is
// cleared, its dealloc then finding what it holds (RL-908, RL-916)
inline bool stands_for_dealloc_code(const Object* op) {
    static const Str* const del = intern("__del__");
    static const Str* const at_dealloc = intern("__bella_dealloc__");
    if (!holds_others(op->kind, op->flags) || op->cls == nullptr) return false;
    auto found = op->cls->lookup(del);
    return found && found->second->attrs.contains(at_dealloc);
}
// Each object's finaliser, in order, once in its life, the object held (collector.finalize_garbage)
inline void finalize_garbage(GcList& collectable) {
    static const Str* const del = intern("__del__");
    Collector& c = collector();
#ifdef BELLA_GC_RELIST
    GcList seen;
    while (Object* op = list_first(collectable)) {
        list_move(op, seen);
#else
    // A nested collection cannot start. A death unlists the object by nulling its slot, even in a
    // finaliser. Nothing appends here: the surviving entries already have the merged list's order.
    for (Object* op : collectable.items) {
        if (op == nullptr) continue;
#endif
        if (op->flags & FINALIZED) continue;
        if (Finalizer own = finalizer(op->kind); own != nullptr && !has_attributes(op)) {   // a kind's tp_finalize (a generator's)
            incref(op);
            ++c.finalizing;
            own(op);
            --c.finalizing;
            decref(op);
            continue;
        }
        if (!holds_others(op->kind, op->flags) || op->cls == nullptr) continue;
        if (!op->cls->lookup(del) || stands_for_dealloc_code(op)) continue;   // no tp_finalize, or C dealloc code in a prelude
        incref(op);
        ++c.finalizing;
        switch (op->kind) {
            case Kind::Instance: finalize_once(static_cast<Instance*>(op)); break;
            case Kind::IntInstance: finalize_once(static_cast<IntInstance*>(op)); break;
            case Kind::FloatInstance: finalize_once(static_cast<FloatInstance*>(op)); break;
            case Kind::ComplexInstance: finalize_once(static_cast<ComplexInstance*>(op)); break;
            default:
                if (has_attributes(op)) {
                    switch (op->kind) {
                        case Kind::Dict: finalize_once(static_cast<DictInstance*>(op)); break;
                        case Kind::Str: finalize_once(static_cast<StrInstance*>(op)); break;
                        case Kind::Tuple: finalize_once(static_cast<TupleInstance*>(op)); break;
                        case Kind::List: finalize_once(static_cast<ListInstance*>(op)); break;
                        case Kind::Set: finalize_once(static_cast<SetInstance*>(op)); break;
                        case Kind::Bytes: case Kind::ByteArray: finalize_once(static_cast<BytesInstance*>(op)); break;
                        default:
                            if (Extensible* x = extended(op)) finalize_once(x);
                            break;
                    }
                }
                break;
        }
        --c.finalizing;
        decref(op);
    }
#ifdef BELLA_GC_RELIST
    list_merge(seen, collectable);
#endif
}
// No unreachable object is weakly referenced any more, and no callback runs; an unreachable weak reference is cleared too
inline void clear_unreachable_weakrefs(GcList& unreachable) {
    for (Object* op : list_items(unreachable)) {
        if (op->flags & WEAK_REFERENCE)
            if (auto it = heap().weak_records.find(op); it != heap().weak_records.end()) weak_unlink(it->second);
        if (op->flags & HAS_WEAKREFS) {
            auto lit = heap().weak_lists.find(op);
            if (lit == heap().weak_lists.end()) continue;
            std::vector<WeakRecord*> records = lit->second;
            for (WeakRecord* r : records) weak_unlink(r);
        }
        // a class's bases' lists of subclasses hold weak references without callbacks: they forget it here (RefClass.leave_bases),
        // and it has no version from now on, since a base's clear no longer reaches it: an entry made for it meanwhile (delete_garbage
        // asks its objects' classes for __del__) would stay valid as the base's dict goes (RL-20, RL-1243)
        if (op->kind == Kind::Class) {
            static_cast<ClassObject*>(op)->leave_bases();
            static_cast<ClassObject*>(op)->unversioned = true;
            static_cast<ClassObject*>(op)->bump();
        }
    }
}
// Each object's clear, the object held; one that is still first afterwards lives on and joins `old` (one with no tp_clear
// among them, as delete_garbage moves it). With DEBUG_SAVEALL the object joins gc.garbage instead and is not cleared
// (delete_garbage reads the flag at each object)
inline void delete_garbage(GcList& collectable, GcList& old) {
    constexpr int DEBUG_SAVEALL = 1 << 5;
    Collector& c = collector();
    while (Object* op = list_first(collectable)) {
        if (op->refs == 0) throw ModelError("an object of a collection's garbage with no count");
        if (c.debug != nullptr && (*c.debug & DEBUG_SAVEALL) && c.save_garbage != nullptr) {
            c.save_garbage(op);
            list_move(op, old);
            continue;
        }
        incref(op);
        if (!stands_for_dealloc_code(op)) clear_object(op);
        bool kept = list_first(collectable) == op;
        if (kept) list_move(op, old);
        decref(op);
    }
}
}  // namespace detail

// A collection's work (collector._collect), the guard already held: trial deletion over the buffer's roots, then gc.c's
// sequence. DEBUG_COLLECTABLE, read after the reckoning, prints each unreachable object as CPython names it: a stop by name.
inline std::int64_t collect_cycles_held() {
    constexpr int DEBUG_COLLECTABLE = 1 << 1;
    detail::Collector& c = detail::collector();
    c.scheduled = false;                          // the buffer the schedule counted is taken now
    std::vector<Object*> roots;
#ifndef BELLA_GC_PLAIN
    roots.reserve(c.candidates.size() - c.tombstones);
#endif
    for (Object* o : c.candidates) {
        o->flags &= static_cast<std::uint16_t>(~BUFFERED);
        if (o->flags & TOMBSTONE) detail::free_tombstone(o);
        else if (detail::walked(o) && o->refs > 0) roots.push_back(o);
    }
    c.candidates.clear();
    c.tombstones = 0;
    c.roots = roots.size();
    detail::GcList survivors, unreachable, pending;
#ifdef BELLA_CHECK_GC_WALK
    // Compare the ordered result with the full graph before running a single callback.
    detail::trial_deletion<false>(roots, unreachable);
    auto expected = detail::list_items(unreachable);
    detail::list_release(unreachable);
    unreachable = {};
#endif
#ifdef BELLA_GC_FULL
    detail::trial_deletion<false>(roots, unreachable);
#else
    detail::trial_deletion<true>(roots, unreachable);
#endif
#ifdef BELLA_CHECK_GC_WALK
    if (detail::list_items(unreachable) != expected) throw ModelError("trial differs from the unpruned walk");
#endif
    roots.clear();
    if (c.debug != nullptr && (*c.debug & DEBUG_COLLECTABLE) && unreachable.size != 0 && c.debug_refuse != nullptr)
        c.debug_refuse("gc.DEBUG_COLLECTABLE (it prints each unreachable object by its address)");
    std::int64_t collected = detail::handle_weakref_callbacks(unreachable, survivors);
    detail::finalize_garbage(unreachable);
    detail::GcList& final = detail::deduce_unreachable(unreachable, pending);
    if (&final != &unreachable) detail::list_merge(unreachable, survivors);
    detail::clear_unreachable_weakrefs(final);
    collected += static_cast<std::int64_t>(final.size);
    detail::delete_garbage(final, survivors);
    for (detail::GcList* l : {&survivors, &unreachable, &pending}) detail::list_release(*l);
    c.alive_after = containers_alive;
    ++c.collections;
    c.collected += collected;
    return collected;
}
// A collection (collector.collect): full whatever generation is asked; the number found. One asked for while one runs finds 0.
inline std::int64_t collect_cycles() {
    detail::Collector& c = detail::collector();
    if (c.collecting) return 0;
    c.collecting = true;
    struct Done {
        ~Done() { detail::collector().collecting = false; }
    } done;
    return collect_cycles_held();
}
// The runtime's look: the collection the buffer scheduled, if the collector is enabled (collector.look)
inline std::int64_t collector_look() {
    detail::Collector& c = detail::collector();
    if (!c.scheduled) return 0;
    c.scheduled = false;
    if (!c.enabled) return 0;
    return collect_cycles();
}

}  // namespace bella
