// bella/runtime.hpp -- what generated code calls: the C++ core of the runtime (docs/emitter.md).
//
// Decided 2026-11-02 (docs/DECISIONS.md, step 3 of the C++ leg): C++ holds storage and the hot
// primitives (values, int, str, tuple, list, dict, hashing, iteration, the call protocol, the
// exception carrier, the type objects); whatever is defined by other Python operations is Python in
// runtime/prelude/, compiled by Bella like any program. Single-threaded, as object.hpp.
//
// Exceptions are C++ exceptions (docs/l2.md section 8, decision 4): `PyError` carries the Python
// exception object. Frames are a record and a guard (decision 5): the guard, declared after a
// function's locals, appends (code, line) to the exception's traceback when the exception leaves
// the function, and moves the locals into that entry, so they die with the traceback.
//
// What this does not do yet raises bella::NotImplemented naming it, never an approximation.
#pragma once
#include <bit>
#include <array>

#include "bella/int.hpp"
#include "bella/object.hpp"

#include <array>
#include <cmath>
#include <cstdint>
#include <exception>
#include <initializer_list>
#include <memory>
#include <span>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <vector>

namespace bella {

struct Code;
struct PyFunction;
struct SeqEnd;
struct Generator;
struct Module;

// ---- the call protocol: positional values, then keyword values named by kwnames ----
struct Tuple;
// What a call is handed beside its arguments (Questions 30 and 29), which the caller keeps on its stack:
// * mask: the arguments handed over, bit i for data[i] (positional, then the keywords' values), the count the caller held for
//   it. A Python function's binding takes them as its parameters and clears their bits; what is still marked when the call
//   ends the caller lets go of (rt::Handed), as CPython's CALL drops what a C function was given.
// * after: a starred call's tuple and keywords' dict, handed over (CALL_FUNCTION_EX's): a Python function's binding lets go
//   of them once it has its arguments (_PyEvalFramePushAndInit_Ex), else the call does when it returns.
// * star: the exact tuple a starred call's positional arguments are the items of, which CPython hands a callable written in C
//   as itself: an exception keeps it as its args, and a prelude's keeper asks for it (_star_tuple).
// Only a Python function's binding takes the mask and the after; past a callable written in C only the star goes on (to its
// __new__ and __init__, or a C type's __call__), and a bound method's function is handed the mask past its self alone.
struct Handover {
    std::uint64_t mask = 0;
    Obj after[2] = {};
    const Tuple* star = nullptr;
    bool callable = false;                       // the caller's count of the callable, handed over: a bound method's self may go on
};
namespace detail {
inline const Tuple*& star_of_prelude_call() {   // the star the last binding of a prelude's function was handed (_star_tuple)
    static const Tuple* t = nullptr;
    return t;
}
}  // namespace detail
struct Args {
    const Obj* data = nullptr;
    std::size_t npos = 0;
    const Str* const* kwnames = nullptr;
    std::size_t nkw = 0;
    Handover* handed = nullptr;                  // null: a call that hands nothing over
    Obj pos(std::size_t i) const { return data[i]; }
    Obj kw(std::size_t i) const { return data[npos + i]; }
};
using NativeFn = Ref (*)(Obj self, Args args);       // self: the bound object, or Unset

// A new object's first count belongs to whoever made it (CPython's convention; object.hpp's
// objects start at zero and are counted by their holders).
template <class T>
Ref own(T* o) {
    o->refs = 1;
    return Ref::steal(Obj::of(o));
}

// ---- the runtime's objects ----
struct Singleton : Object {                      // None, NotImplemented, Ellipsis
    const char* repr;
    Singleton(ClassObject* c, const char* r) : Object(Kind::Singleton), repr(r) { cls = c; flags |= IMMORTAL; }
};
struct BoolObject : Object {
    bool value;
    BoolObject(ClassObject* c, bool v) : Object(Kind::Bool), value(v) { cls = c; flags |= IMMORTAL; }
};
struct Cell : Object {
    Obj value;                                   // Unset: empty
    Cell();
};
// A function written in C++. As a class attribute it is a method descriptor (bound to the instance
// on access), a class-method descriptor (bound to the class), or a plain function (not bound:
// object.__new__, the module-level builtins).
enum class Binding : std::uint8_t { Function, Method, ClassMethod };
struct Builtin : Object {
    std::string name;
    NativeFn fn;
    Obj self;                                    // a bound method's object (owned), or Unset
    Binding binding;
    ClassObject* owner = nullptr;                // a method's type: its receiver must be an instance of it
    Module* home = nullptr;                      // a module's function: its __self__ (m_self)
    Ref module_name;                             // its __module__ (m_module), a member a program can set
    Ref written;                                 // a C type's method the prelude writes in Python: what runs (fn is not called)
    enum class Bound : unsigned char { Ordinary, CMethod, FutureQuery };
    Bound bound = Bound::Ordinary;               // presentation or entry point changes when bound
    Builtin(std::string n, NativeFn f, Obj s = Obj{}, Binding b = Binding::Function);
};
struct GetSet : Object {                         // a getset descriptor: a data descriptor in C++
    const char* name;
    ClassObject* owner;
    Ref (*get)(Obj self);
    void (*set)(Obj self, Obj value);            // nullptr: read-only
    bool deletable = false;                      // del calls set with Unset
    const char* doc = nullptr;                   // its __doc__ (PyMemberDef's or PyGetSetDef's doc), "" for None; nullptr: not known
    GetSet(const char* n, ClassObject* o, Ref (*g)(Obj), void (*s)(Obj, Obj));
};
struct SliceObject : Object {                    // slice(start, stop, step), each owned
    Obj start, stop, step;
    SliceObject(Obj a, Obj b, Obj c);
};
// types.MappingProxyType(mapping) holds the mapping and asks it; a class's __dict__ has no dict to hold
struct Proxy : Object {                          // a mappingproxy: over what MappingProxyType was given, or a class's dict
    ClassObject* of = nullptr;                   // a class that never dies (a built-in type, one the runtime's code made): its
                                                 // attributes read live, as the runtime adds to them as it goes; not counted
    Ref mapping;                                 // else the mapping: a counted class's dict (ClassObject::dict_view), which it
    explicit Proxy(Obj given);                   // holds and not the class, as CPython's holds tp_dict: the class can die
    explicit Proxy(ClassObject* immortal);       // first, its dict emptied (C-3-82)
};
// CPython's set table (Objects/setobject.c): linear probes, then perturbation; deleted entries
// are dummies; iteration in table order, which D-05 matches for value-hashed elements
struct Method : Object {                         // a bound method: func and self, owned
    Obj func;
    Obj self;
    Method(Obj f, Obj s);
};
struct Range : Object {
    std::int64_t start, stop, step, length;      // all four fit 64 bits: rangeobject.c's fast case
    bool big = false;                            // one does not: these hold the four, and length is clipped
    Ref bstart, bstop, bstep, blength;           // (bigint.cpp; range_field and range_length_big read either)
    Range(std::int64_t a, std::int64_t b, std::int64_t c);
};
struct BigInt : Object {                         // an int outside the immediates: never one that fits them
    bool negative;
    std::vector<std::uint64_t> limbs;            // the magnitude, low limb first, no zero limb on top
    BigInt(bool neg, std::vector<std::uint64_t> mag);
};
struct Iterator : Object {                       // the C++ types' iterators
    enum Of : std::uint8_t { DictRevKeysIt, DictRevValuesIt, DictRevItemsIt, RangeIt, LongRangeIt, TupleIt, ListIt, ListRevIt, StrIt, BytesIt, DictKeysIt, DictValuesIt, DictItemsIt, SeqIt, SetIt } of;
    Obj seq;                                     // owned (Unset once exhausted, as CPython's)
    std::int64_t pos = 0;
    std::int64_t size = -1;                      // a set's or dict's size when iteration began; -2: failed (sticky)
    std::int64_t len = 0;                        // a dict's or a set's iterator's entries still to come (dictiterobject.len, setiterobject.len)
    Obj result;                                  // owned: a dict's item iterator's own pair (di_result), given again while nothing else holds it (RL-584); Unset for the others
    Iterator(Of o, Obj s);
};
struct CallableIteratorObject : Object {         // Objects/iterobject.c: calliterobject, a final type
    Obj callable, sentinel;                      // owned, both Unset once exhausted
    CallableIteratorObject(Obj func, Obj stop);
};
// The iterating builtins' types, as CPython's structs (Objects/enumobject.c, Python/bltinmodule.c; D14, the author's A of
// 2026-12-06): a program's class may derive from each (Extensible), and their functions are runtime/src/iterating.cpp's
// Modules/itertoolsmodule.c: the pool and most recent result are both owned, including after exhaustion.
struct PoolIterator : Extensible {
    Obj pool, result;                           // product's pool is a tuple of pools
    std::vector<std::int64_t> indices;
    bool stopped = false;
    PoolIterator(Kind k, ClassObject* base, ClassObject* cls) : Extensible(k, base, cls) {}
};
struct ProductObject : PoolIterator {
    explicit ProductObject(ClassObject* c);
};
struct PermutationsObject : PoolIterator {
    std::vector<std::int64_t> cycles;           // its length is r
    explicit PermutationsObject(ClassObject* c);
};
struct CombinationsObject : PoolIterator {
    explicit CombinationsObject(ClassObject* c);
};
struct ChainObject : Extensible {
    Obj source, active;                         // owned: iterator of iterables and current iterator
    explicit ChainObject(ClassObject* c);
};
struct PairwiseObject : Extensible {
    Obj it, old, result;                        // owned: input iterator, previous value and reusable pair
    bool result_tracked = false;                // _PyTuple_FromPairSteal(None, None) until the first _PyTuple_Recycle
    explicit PairwiseObject(ClassObject* c);
};
struct ReversedObject : Extensible {            // reversedobject
    std::int64_t index = -1;
    Obj seq;                                    // owned until the first unsuccessful next
    explicit ReversedObject(ClassObject* c);
};
struct EnumerateObject : Extensible {           // enumobject
    std::int64_t index = 0;                      // en_index: the next count while it is below PY_SSIZE_T_MAX
    Obj it;                                      // en_sit, owned
    Obj result;                                  // en_result, owned: its pair, given again while nothing else holds it
    Obj longindex;                               // en_longindex, owned; Unset for NULL: the count from PY_SSIZE_T_MAX on
    explicit EnumerateObject(ClassObject* c);
};
struct ZipObject : Extensible {                 // zipobject
    std::int64_t size = 0;                       // tuplesize
    Obj iters;                                   // ittuple, owned: a tuple of the iterators
    Obj result;                                  // owned: its tuple, given again while nothing else holds it
    bool strict = false;
    explicit ZipObject(ClassObject* c);
};
struct MapObject : Extensible {                 // mapobject
    Obj iters;                                   // owned: a tuple of the iterators
    Obj func;                                    // owned
    bool strict = false;
    explicit MapObject(ClassObject* c);
};
struct FilterObject : Extensible {              // filterobject
    Obj func;                                    // owned
    Obj it;                                      // owned
    explicit FilterObject(ClassObject* c, Kind k = Kind::Filter);   // filterfalse has the same layout
};
// iobase: an object of one of _io's base classes, or of a class that derives from them (the io classes the prelude still writes
// in Python, the standard library's, the program's). Its dict and weak references are the attribute storage, its own as well
// as a subclass's (D15)
struct IOBaseObject : Extensible {
    explicit IOBaseObject(ClassObject* c);
};
// stringio (Modules/_io/stringio.c): the buffer as code points, string_size being its length; the position may be past it
struct StringIOObject : Extensible {
    std::u32string buf;
    std::int64_t pos = 0;
    bool ok = false, closed = false, readuniversal = false, readtranslate = false;
    Obj decoder, readnl, writenl;                // owned
    explicit StringIOObject(ClassObject* c);
};
// fileio (Modules/_io/fileio.c): the descriptor and the mode's bits, and what the open's fstat said while it holds (stat_atopen:
// until a truncate or a close)
struct FileIOObject : Extensible {
    int fd = -1;
    bool created = false, readable = false, writable = false, appending = false, truncate = false, closefd = true;
    signed char seekable = -1;                   // -1: not known yet
    bool finalizing = false;                     // the member _finalizing (Py_T_BOOL)
    bool has_stat = false;                       // stat_atopen is not NULL
    std::uint32_t st_mode = 0;
    std::int64_t st_size = 0, st_blksize = 0;
    explicit FileIOObject(ClassObject* c);
};
// buffered (Modules/_io/bufferedio.c): BufferedReader's, BufferedWriter's and BufferedRandom's state. The raw stream is the
// hidden field `raw` of the types (RefClass hidden), let go of between the weak references and the dict as buffered_dealloc
// does; the buffer is a bytearray, so that the view a raw stream is handed aliases it (RL-991)
struct BufferedObject : Extensible {
    int ok = 0;                                  // initialised
    bool detached = false, readable = false, writable = false, finalizing = false, fast_closed_checks = false;
    bool busy = false;                           // the lock is held (one thread: a second call is a reentrant one)
    std::int64_t abs_pos = 0, pos = 0, raw_pos = 0, read_end = 0, write_pos = 0, write_end = 0, buffer_size = 0, buffer_mask = 0;
    Obj buffer;                                  // owned; Unset when freed (closed)
    explicit BufferedObject(ClassObject* c);
};
struct BufferedRWPairObject : Extensible {       // rwpair: its reader and writer are the type's hidden fields
    explicit BufferedRWPairObject(ClassObject* c);
};
// textio (Modules/_io/textio.c): TextIOWrapper's state. The C's object fields are hidden fields of the type, in
// textiowrapper_clear's order, at the same places in every class that derives from it (TwField); let go of between the weak
// references and the dict, as textiowrapper_dealloc does
enum TwField : std::uint32_t {
    TW_BUFFER, TW_ENCODING, TW_ENCODER, TW_DECODER, TW_READNL, TW_DECODED, TW_PENDING, TW_SNAPSHOT, TW_ERRORS, TW_RAW, TW_COUNT
};
enum EncodeFunc : int {                          // textio.c's encodefuncs, by place; ENCODE_NONE for NULL
    ENCODE_NONE = -1, ENCODE_ASCII, ENCODE_LATIN1, ENCODE_UTF8, ENCODE_UTF16BE, ENCODE_UTF16LE, ENCODE_UTF16, ENCODE_UTF32BE,
    ENCODE_UTF32LE, ENCODE_UTF32
};
struct TextIOObject : Extensible {
    int ok = 0;                                  // initialised
    bool detached = false, line_buffering = false, write_through = false, readuniversal = false, readtranslate = false,
         writetranslate = false, seekable = false, has_read1 = false, telling = false, finalizing = false, encoding_start_of_stream = false;
    int encodefunc = ENCODE_NONE;
    std::string writenl;                         // empty: NULL (\n)
    std::string errors_c;                        // the C string of errors the codec functions are given (its UTF-8 to a NUL)
    std::int64_t chunk_size = 0, decoded_chars_used = 0, pending_bytes_count = 0;
    double b2cratio = 0.0;
    explicit TextIOObject(ClassObject* c);
};
struct NLDecoderObject : Extensible {            // nldecoder_object: IncrementalNewlineDecoder's
    Obj decoder, errors;                         // owned; errors is Unset until __init__ (CHECK_INITIALIZED_DECODER)
    bool pendingcr = false, translate = false;
    int seennl = 0;
    explicit NLDecoderObject(ClassObject* c);
};
// _datetime's objects (Modules/_datetimemodule.c's structs; runtime/src/datetime.cpp): the fields the C packs in data[]
struct DeltaObject : Extensible {                // PyDateTime_Delta
    std::int64_t hashcode = -1;
    int days = 0, seconds = 0, microseconds = 0;
    explicit DeltaObject(ClassObject* c);
};
struct DateObject : Extensible {                 // PyDateTime_Date; a datetime's struct extends it, as the C's does
    std::int64_t hashcode = -1;
    int year = 0, month = 0, day = 0;
    explicit DateObject(ClassObject* c);
  protected:
    DateObject(Kind k, ClassObject* type, ClassObject* c);
};
struct DateTimeObject : DateObject {             // PyDateTime_DateTime
    int hour = 0, minute = 0, second = 0, microsecond = 0, fold = 0;
    Obj tzinfo;                                  // owned; Unset: hastzinfo is false
    explicit DateTimeObject(ClassObject* c);
};
struct TimeObject : Extensible {                 // PyDateTime_Time
    std::int64_t hashcode = -1;
    int hour = 0, minute = 0, second = 0, microsecond = 0, fold = 0;
    Obj tzinfo;                                  // owned; Unset: hastzinfo is false
    explicit TimeObject(ClassObject* c);
};
struct TZInfoObject : Extensible {               // PyDateTime_TZInfo: nothing of its own
    explicit TZInfoObject(ClassObject* c);
};
struct TimeZoneObject : Extensible {             // PyDateTime_TimeZone
    Obj offset, name;                            // owned; name Unset: NULL
    explicit TimeZoneObject(ClassObject* c);
};
struct DictView : Object {                       // dict.keys(), values(), items(): live views of the dict
    enum Which : std::uint8_t { Keys, Values, Items } which;
    Obj dict;                                    // owned
    DictView(Obj d, Which w);
};
struct LazyImport : Object {                      // types.LazyImportType (PEP 810; Objects/lazyimportobject.c)
    Ref builtins;                                // a root's builtins mapping; Unset in a projection
    Ref from;                                    // a root's absolute name, or a projection's source placeholder
    Ref attr;                                    // a root's fromlist (Unset, a str or a tuple), or a projection's attribute
    const Code* code = nullptr;                  // where it was declared
    int line = -1;
    bool active = false;                         // the root was accessed: its declared path requires import semantics
    LazyImport();
};
struct SuperObject : Object {                    // super(type, obj): each owned, Unset for NULL (superobject)
    Obj type;                                    // the class after which the lookup starts (__thisclass__)
    Obj obj;                                     // the instance or class it is bound to (__self__)
    Obj obj_type;                                // obj's type, or obj when it is a class (__self_class__)
    SuperObject();
};
struct Native : Object {                         // an object of a C++ type with methods (sys.stdout)
    int tag = 0;
    explicit Native(ClassObject* c) : Object(Kind::Native) { cls = c; }
};

// a code object's description: what the frame record, argument binding and tracebacks read
struct Code {
    const char* name;
    const char* qualname;
    const char* filename;
    int first_line;
    int argcount;                                // positional parameters, positional-only included
    int posonlyargcount;
    int kwonlyargcount;
    bool varargs;
    bool varkw;
    std::vector<const char*> varnames;           // co_varnames: the parameters first, then the other locals
    const char* doc = nullptr;                   // the docstring, or none
    // false for code CPython runs without a frame of its own: the prelude (C functions there)
    // and an inlined comprehension (PEP 709); such a frame never enters a traceback (RL-223/224)
    bool shown = true;
    std::vector<const char*> cellvars;           // co_cellvars and co_freevars (the closure's cells are in freevars' order)
    std::vector<const char*> freevars;
    int flags = 0;                               // co_flags, from the kind of code (specification E-02 as narrowed in v0.14)
    bool inlined = false;                        // a program's list, set or dict comprehension: CPython runs it in the frame around it (PEP 709)
    // Where a frame of this code keeps each variable CPython's has a name for, in CPython's order (co_varnames, then the
    // co_cellvars not among them, then co_freevars): twice its place among the locals the frame's guard is given, plus one
    // when the variable is a cell there (which co_cellvars does not say: a variable only an inlined comprehension uses is
    // a cell of the compiled frame and a fast local of CPython's); -1 for a name the compiled function has no variable
    // for (it is never bound). What locals() is made from.
    std::vector<int> frame_slots;
    // a function of a module compiled from CPython's Python version where CPython runs a C module (_pydecimal, _pydatetime):
    // not shown, and the levels its own text counts for its frames when it warns are none here (Question 50)
    bool quiet = false;
    Ref (*sequence_entry)(PyFunction*, Args, SeqEnd*) = nullptr;   // only SeqIt gives this entry an error output
    std::size_t doc_length = 0;                  // byte length when doc contains a NUL, otherwise use its terminator
    mutable bool module_rebound = false;         // a function of this code had its __module__ rebound: a frame's name is no longer its globals'
    mutable Ref object;                          // its code object, made at the first f.__code__ (one per record, including each replacement)
    // A record is a unit's static: it is destroyed when the process ends, and the heap's tables of weak references (a static of
    // another unit) may be gone by then. Its code object lives to the end of the process (D-19), so the record lets go of it
    // without a death: a weak reference to it is never cleared and its callback never called (RL-1446)
    ~Code() { (void)object.release(); }
    // the parameters' names interned, made at the first binding with keywords: a keyword is found by its pointer first, as
    // initialize_locals' "speed hack" does, and by its text after (a name a mapping gave need not be interned)
    mutable std::vector<const Str*> interned_params;
    // init_code interns both names. The initial function fields and the code getters
    // use these same objects, even after a function has rebound its own fields.
    mutable const Str* interned_name = nullptr;
    mutable const Str* interned_qualname = nullptr;
    mutable Ref initial_doc;
    const Str* name_object() const {
        if (!interned_name) interned_name = intern(name);
        return interned_name;
    }
    const Str* qualname_object() const {
        if (!interned_qualname) interned_qualname = qualname == name ? name_object() : intern(qualname);
        return interned_qualname;
    }
};

struct StagedCompile;
struct CodeObject : Object {                     // `code`: the names and counts of a Code; its bytecode side stops by name
    const Code* code;
    const Code* body = code;                    // the original static record, shared by generator code copies
    Ref filename;                               // co_filename, shared by copies through the original object
    const StagedCompile* staged = nullptr;       // what a staged compile() returned: exec and eval run its body
    explicit CodeObject(const Code* c);
};

struct PyFunction : Object {
    const Code* code;
    Ref (*entry)(PyFunction* self, Args args);
    Module* module;                              // its globals (hold_globals): null once the collector has cleared it (func_clear)
    Ref defaults;                                // a tuple, or Unset
    Ref kwdefaults;                              // a dict, or Unset
    std::vector<Ref> closure;                    // cells, in the order of co_freevars
    Ref closure_tuple;                           // func_closure: the same tuple of those cells at every read, made at the first
    Ref name, qualname, doc, annotate, dict, type_params;
    Ref annotations;                             // func_annotations: the dict once made or set, or Unset
    Ref module_name;                             // func.__module__ once rebound; Unset: its globals' __name__
    PyFunction(const Code* c, Ref (*e)(PyFunction*, Args), Module* m);
};

using Dict = DictObject;                         // object.hpp's: every dict, an instance's __dict__ included

// A module object. The runtime's own (sys, builtins, CPython's C modules, the preludes' and hidden namespaces) are immortal. A
// module of the program's (an import's, a ModuleType's, __main__) is counted as CPython's is (the author's decision of
// 2026-11-24, Question 36; C-9-14): what holds the module object is its count, and what runs in it (a function, a frame object,
// a traceback entry) holds its namespace as its globals, as CPython's holds func_globals, and finds the namespace through the
// module object (compiled code's `fn->module`) without being one of its references: `holders` counts those, each of which holds
// the namespace itself (hold_globals). So the module dies when CPython's does (module_dealloc: its weak references cleared, its
// namespace let go of) and the namespace when CPython's does, while what is left of the module object stays as its holders'
// way to their globals, gone with the last of them, dead to every reference (refmodel/objects.py: RefModule). A staged text's
// frame is one too, held by the text's run and not a module the program sees
struct Module : Object {
    Ref name;
    Dict* dict;                                  // its namespace: held while holds_namespace, and by each holder (null: neither)
    Dict* builtins = nullptr;                    // a staged text's, when not the builtins module's own (held as dict is)
    Ref start_name;                              // its __name__ when its body began (module_started): a rebound one differs (RL-1165)
    // a staged text's namespace when exec gives one of its own (PyEval_EvalCode's locals), held by the text's record alone and
    // let go of with its namespace: its top-level frame's f_locals, which no function holds (RL-945); else null
    Dict* locals = nullptr;
    // A module CPython writes in C that the exit has cleared (finalize_modules_clear_weaklist): what the program sees of it, its
    // names None, while the runtime's own code goes on with `dict` (C-9-13). Null otherwise (owned)
    Dict* program_view = nullptr;
    std::int64_t holders = 0;                    // what holds its namespace as its globals (hold_globals); never an immortal's
    bool holds_namespace = true;                 // md_dict: until the module dies, or a collection clears it (module_clear)
    std::uint64_t serial = 0;                    // a counted module's, unique (live_module); 0 for the others
    explicit Module(const char* n);              // one of the runtime's own: immortal
    Module(const char* n, bool counted);         // counted: a module of the program's
    Module(Dict* globals, Dict* given_builtins); // a text's frame, held by its run: not a module of the program's
};
// What runs in a module takes its namespace as its globals, and a staged text's builtins of its own, and lets go of them
// (func_clear's Py_CLEAR(func_globals), then func_builtins); never a text's locals, which a function does not hold (RL-945). With
// the last holder of a module that no longer holds its namespace, the way to it goes. Nothing for an immortal module
void hold_counted_globals(Module* m);
void release_counted_globals(Module* m);
Module* live_module(std::uint64_t serial);       // the counted module of that serial number while it lives, else null
inline void hold_globals(Module* m) {
    if (m->flags & IMMORTAL) return;
    if (m->builtins == nullptr && m->dict != nullptr) [[likely]] {   // a module's: its namespace alone
        ++m->holders;
        incref(m->dict);
        return;
    }
    hold_counted_globals(m);
}
inline void release_globals(Module* m) {
    if (m->flags & IMMORTAL) return;
    if (m->builtins == nullptr && (m->holders > 1 || (m->holders == 1 && m->holds_namespace))) [[likely]] {
        --m->holders;                            // the way to the namespace stays: the module, or another holder, holds it
        decref(m->dict);
        return;
    }
    release_counted_globals(m);
}
// A frame object's or a traceback entry's hold on its module's namespace (hold_globals), or none
class GlobalsRef {
public:
    GlobalsRef() = default;
    explicit GlobalsRef(Module* m) : m_(m) {
        if (m_ != nullptr) hold_globals(m_);
    }
    GlobalsRef(const GlobalsRef& o) : m_(o.m_) {
        if (m_ != nullptr) hold_globals(m_);
    }
    GlobalsRef(GlobalsRef&& o) noexcept : m_(std::exchange(o.m_, nullptr)) {}
    GlobalsRef& operator=(GlobalsRef o) {        // the new one taken, then the old let go of
        std::swap(m_, o.m_);
        return *this;
    }
    ~GlobalsRef() { reset(); }
    void reset() {
        if (Module* m = std::exchange(m_, nullptr)) release_globals(m);
    }
    Module* module() const { return m_; }
private:
    Module* m_ = nullptr;
};
inline Dict* program_dict(const Module* m) { return m->program_view != nullptr ? m->program_view : m->dict; }   // its namespace, as the program sees it
void forget_module(const Module* m);             // the runtime's own: cleared by nothing at exit
void note_runtime_namespace(const Module* m);    // a prelude's module, which the runtime's own code runs in
bool runtime_namespace(const Module* m);         // the runtime's own code runs in it: a prelude's, a hidden one (a class made there is a C type's)
void settle_start_builtins();                    // the builtins as the program starts with them, for each runtime namespace (RL-1106)
Dict* start_builtins();                          // those builtins, or null before the program starts
Obj class_dict_object(ClassObject* c);          // a class's dict as the object CPython's class holds (dict_view), made if not yet
Ref class_mro_tuple(ClassObject* c);            // its __mro__'s tuple, made if not yet; None while it has no MRO (RL-940)
ClassObject* best_base_of(ClassObject* c);      // tp_base: best_base of its bases, object for none
std::vector<Module*>& all_modules();             // every module of the runtime's own made, oldest first (immortal)
std::vector<Module*>& hidden_modules();          // the runtime's own namespaces no program sees (a built-in module's prelude's, match's)
std::vector<Module*> made_native_modules();      // the built-in modules made so far, CPython's C ones (imports.cpp's registry)
struct Traceback;
Module* entry_module(const Traceback* tb);       // the module whose dict a traceback entry's frame has as its globals, or null
Dict* builtins_copy();                           // interp->builtins_copy: the builtins as they were before the program, or null before then

struct Traceback : Object {                      // one frame's entry; `next` goes deeper
    const Code* code;
    int line;
    GlobalsRef module;                           // none: an entry with a frame object reaches its globals through it (tb_frame, RL-1012), and
                                                 // _PyTraceback_Add's entry has a frame with an empty dict
    std::uint64_t frame = 0;                     // the frame (a FrameGuard's id) it records
    Ref frame_obj;                               // tb_frame: the frame object the frame's entries share; unset for an entry no frame made
    Ref next;
    Traceback(const Code* c, int l, Ref nx);
};

// A frame as the standard library's adaptations hold one (docs/dialect-spec.md E-02; runtime/replaced/traceback.py): an object
// of the type types.FrameType is, made by the runtime for a traceback's entry or a frame of the running stack, with nothing a
// program can read (what CPython's has is the names table's `frame:` rows, so reading f_code stops by name). The adaptations
// read its code through the runtime.
// A frame of the program's has one frame object at most, made at the first asking (_PyFrame_GetFrameObject: its first traceback
// entry); the frame's entries share it as tb_frame. When the frame is over while something else holds it, it takes the frame's
// values, and the frame object of the frame's caller as f_back (_PyFrame_ClearExceptCode, take_ownership), so the caller's
// values outlive its end the same way; they go when it dies (frame_dealloc) or is cleared (frame.clear(), the collector's
// frame_tp_clear). RL-222, D-12 part 2
namespace detail { struct FrameRecord; }
struct FrameObject : Object {
    const Code* code;
    GlobalsRef module;                           // as a traceback entry's
    bool owned = false;                          // the frame is over, and the values it had then are here
    std::vector<Ref> values;                     // its variables in the frame's order (Code::frame_slots), and a generator's stack values after them
    Ref ns;                                      // a class body's namespace (its f_locals)
    Ref back;                                    // f_back, from when it took the values over
    // The frame a signal handler is given stands for the frame the signal interrupted, for as long as the handlers of that
    // arrival run (`*live`): traceback lists the stack from it and repr() says where it is. Afterwards its frames have gone
    // on, and the record is not to be read. Any other frame object has none.
    detail::FrameRecord* record = nullptr;
    std::shared_ptr<bool> live;
    FrameObject(const Code* c, Module* m);
};

// ---- the builtin types and singletons (made at start-up) ----
struct Types {
    ClassObject *object, *type, *int_, *bool_, *str, *none, *notimplemented, *ellipsis, *tuple, *list,
        *dict, *cell, *function, *builtin, *method, *frozendict, *dict_reversekeyiterator, *dict_reversevalueiterator, *dict_reverseitemiterator, *range, *range_iterator, *longrange_iterator, *tuple_iterator,
        *list_iterator, *str_iterator, *dict_keyiterator, *module, *traceback, *float_, *complex_, *union_, *generator,
        *method_descriptor, *classmethod_descriptor, *wrapper_descriptor, *method_wrapper, *builtin_method, *getset_descriptor, *member_descriptor, *super_, *lazy_import, *mappingproxy, *slice, *iterator, *set,
        *frozenset, *set_iterator, *dict_keys, *dict_values, *dict_items, *dict_valueiterator, *dict_itemiterator,
        *bytes, *bytearray, *bytes_iterator, *bytearray_iterator, *memoryview, *list_reverseiterator, *code, *str_ascii_iterator,
        *callable_iterator, *reversed_, *enumerate_, *zip_, *map_, *filter_,
        *product_, *permutations_, *combinations_, *chain_, *pairwise_, *filterfalse_,
        *io_base_, *raw_io_base_, *buffered_io_base_, *text_io_base_,   // _io's base classes (D15)
        *string_io_, *file_io_, *buffered_reader_, *buffered_writer_, *buffered_random_, *buffered_rwpair_, *text_io_wrapper_, *nl_decoder_;
    // _datetime's, made when it is first imported (runtime/src/datetime.cpp)
    ClassObject *coroutine, *async_generator, *coroutine_wrapper, *async_next, *async_throw, *anext_awaitable;
    ClassObject *date_ = nullptr, *datetime_ = nullptr, *time_ = nullptr, *timedelta_ = nullptr, *tzinfo_ = nullptr, *timezone_ = nullptr,
                *isocalendar_date_ = nullptr;
};
Types& types();
extern Singleton* const NONE;
extern Singleton* const NOTIMPLEMENTED;
extern Singleton* const ELLIPSIS;
extern BoolObject* const TRUE;
extern BoolObject* const FALSE;
inline Obj None() { return Obj::of(NONE); }
inline Obj boolean(bool b) { return Obj::of(b ? TRUE : FALSE); }
inline Ref none_ref() { return Ref::steal(None()); }     // immortal: no count to take

ClassObject* type_of(Obj v);
inline bool is_kind(Obj v, Kind k) { return (v.is_object() && v.object()->kind == k) || (k == Kind::Float && v.is_float_word()); }

// ---- exceptions ----
// The exception being propagated, which frame guards record frames into. A thrown or rethrown
// PyError marks itself as the owner; when that PyError dies (caught, and its handler done) the
// mark is cleared, so a later C++ exception that is not a Python one (a refusal) unwinds without
// touching an exception that is dead or no longer propagating (found while fixing the order of
// __getattr__, review 2026-11-03). A copy never owns the mark.
namespace detail {
inline Obj& raising() {
    static Obj in_flight;
    return in_flight;
}
inline const void*& raising_owner() {
    static const void* owner = nullptr;
    return owner;
}
}
// A frame records an exception where it arrives (CPython's PyTraceBack_Here at the `error:`
// label): at the frame's first catch that sees it, or at its guard when nothing catches it
// there, before any handler code moves the line on. `recorded` says which frame has recorded
// this throw, so the frame's own re-raises (a finally's end, an unmatched except) add nothing;
// leaving a frame clears it, so the caller records the call. A bare `raise` is BARE_RAISE: the
// frame that re-raises records nothing (RL-221).
namespace detail {
inline constexpr std::uint64_t BARE_RAISE = ~std::uint64_t{0};
}
struct PyError {
    Ref exc;                                     // the exception instance
    std::uint64_t recorded = 0;                  // the frame that recorded this throw, 0, or BARE_RAISE
    explicit PyError(Ref e, std::uint64_t rec = 0) : exc(std::move(e)), recorded(rec) {
        detail::raising() = exc.get();
        detail::raising_owner() = this;
    }
    PyError(const PyError& o) : exc(o.exc), recorded(o.recorded) {}
    PyError& operator=(const PyError&) = delete;
    ~PyError() {
        if (detail::raising_owner() == this) {
            detail::raising() = Obj{};
            detail::raising_owner() = nullptr;
        }
    }
};
// A single execution of a native try. Its lexical scope includes the handler chain
// but ends before the else. Keep a real throw at its original address on the slow path.
struct LocalRaise {
    std::optional<PyError> error;
    std::exception_ptr saved;
    PyError* slow = nullptr;

    void caught(PyError& e) noexcept { saved = std::current_exception(); slow = &e; }
    explicit operator bool() const noexcept { return slow || error.has_value(); }
    PyError& value() noexcept { return slow ? *slow : *error; }
    [[noreturn]] void propagate();

    void raise_type(Obj value, Obj cause, bool has_cause);
    Ref subscript(Obj obj, Obj key);
    Ref getattr(Obj obj, const Str* name, Site* site);
private:
    void prepare(Obj exc);
    void index_error(const char* type);
    void attribute_error(Obj obj, const Str* name, const std::string& message);
};

// One old-sequence step owns the carrier in place, through the method's exit and the iterator's
// finish. Only a certified tail can fill it, and only with the list subscript's own IndexError.
struct SeqEnd {
    std::optional<PyError> error;
    void list_miss();
};
[[noreturn]] void raise(Obj exc);                // raise exc (an instance); the caller keeps its count
[[noreturn]] void raise_new(const char* type, const std::string& message);
[[noreturn]] void raise_no_memory();             // PyErr_NoMemory: a MemoryError with no arguments
// An object larger than this runtime makes, for which CPython would ask its allocator for `bytes`: MemoryError where
// the host cannot give them, as CPython says there, and the stop by name where it can (core.cpp)
[[noreturn]] void no_memory_or_stop(std::size_t bytes, const char* what);
// An allocation the host cannot give (std::bad_alloc, std::length_error past a container's max_size) is PyErr_NoMemory's
// MemoryError, where the runtime calls a built-in, a type's own constructor or an operator (RL-1136; the author, 2026-12-03,
// A): no cost until it is thrown. Where CPython's own size checks say OverflowError first, this says MemoryError (D-37)
template <class F> Ref no_memory_as_error(F&& f) {
    try {
        return f();
    } catch (const std::bad_alloc&) {
        raise_no_memory();
    } catch (const std::length_error&) {
        raise_no_memory();
    }
}
[[noreturn]] void raise_type(Obj type_or_instance, Obj cause = Obj{}, bool has_cause = false);
ClassObject* exception_class(const char* name);
bool exception_matches(Obj exc, Obj spec);       // except clause matching (a class or a tuple of them)
void check_except_type_valid(Obj spec);           // _PyEval_CheckExceptTypeValid
// try/except* (the frontend's desugar-try-star; runtime/src/types.cpp): CHECK_EG_MATCH's (rest, match), and what the
// statement re-raises (_PyExc_PrepReraiseStar), None for nothing
std::pair<Ref, Ref> eg_match(Obj exc, Obj match_type);
Ref prep_reraise_star(Obj orig, Obj excs);
Ref prep_reraise_star_from(PyError& caught, Obj orig, Obj raised);   // the handler's catch or row lets go of orig (RL-1225)
Obj traceback_of(Obj exc);
Ref exception_traceback_get(Obj exc);            // WITH_EXCEPT_START and BaseException.__traceback__
bool is_exception_instance(Obj v);               // PyExceptionInstance_Check
bool is_sequence(Obj v);                         // PySequence_Check
bool callable_object(Obj v);                     // PyCallable_Check (call.cpp)
bool instance_of(Obj inst, Obj cls);             // PyObject_IsInstance, with __instancecheck__ (call.cpp)
namespace detail {
inline int recursion_limit_v = 1000;             // D-17: sys.setrecursionlimit's; 1000 is CPython's default
inline int recursion_depth_v = 0;                // the Python frames running, which the limit counts
}
inline int& recursion_limit() { return detail::recursion_limit_v; }   // sys.getrecursionlimit's
bool is_exception_group(Obj v);                  // _PyBaseExceptionGroup_Check
ClassObject* exception_group_class();            // ExceptionGroup, a heap type made at start-up
// a class whose metaclass is a class of the program's (a heap subclass of type): its special
// methods come from that metaclass, as an instance's come from its class
inline bool has_python_type(Obj v) { return v.is_object() && v.object()->kind == Kind::Class && v.object()->cls->heap_type; }
// an object of a built-in kind whose class is a subclass of the program's (decision 2026-11-03: it
// is the built-in's object, with the class's attribute storage: DictInstance)
inline bool is_subclass_instance(Obj v) { return v.is_object() && has_attributes(v.object()); }
std::int64_t str_hash(const Str* s);              // unicode_hash
std::string str_repr_of(const Str* s);            // unicode_repr
Ref str_subscript(Obj self, Obj key);             // unicode_subscript
bool str_contains(Obj self, Obj item);            // PyUnicode_Contains
inline bool is_exact_str(Obj v) { return is_kind(v, Kind::Str) && !has_attributes(v.object()); }   // PyUnicode_CheckExact
inline bool is_exact_tuple(Obj v) { return is_kind(v, Kind::Tuple) && !has_attributes(v.object()); }   // PyTuple_CheckExact
inline bool is_exact_list(Obj v) { return is_kind(v, Kind::List) && !has_attributes(v.object()); }     // PyList_CheckExact
Ref list_subscript(Obj obj, Obj key);             // list's own __getitem__, whatever a subclass says
void list_ass_subscript(Obj obj, Obj key, Obj value);   // list's own __setitem__, and __delitem__ with Unset
bool list_contains(Obj container, Obj item);      // list's own __contains__
// such an object's class overrides `name`: what its MRO finds is not the built-in's own (CPython
// then gives the subclass a slot that calls the override: slot_mp_subscript and the others)
bool overrides_builtin(Obj v, const char* name);
bool reflected_is_overloaded(ClassObject* left, ClassObject* right, const Str* name);   // method_is_overloaded (ops.cpp)
std::vector<ClassObject*> exception_classes();
ClassObject* new_wrapper_class(Args a, const ClassObject* type);   // tp_new_wrapper's checks
void refuse_shadowed(const std::vector<ClassObject*>& mro, std::size_t from, const Str* name);
std::vector<ClassObject*>& builtin_types();      // every C++ type made at start-up
void init_slots();                               // runtime/src/slots.cpp
Ref list_sort_m(Obj self, Args a);               // runtime/src/sort.cpp
Ref b_sorted(Obj, Args a);
void put_iterating_builtins(Dict* d);           // min, max, sum, any, all (iterating.cpp)
// enumerate, zip, map, filter: their types' methods, calls and deaths, and their names in the builtins (iterating.cpp)
void register_constructor(ClassObject* c, NativeFn ctor);    // a type created by a native module
void put_iterator_types(Dict* d, std::unordered_map<ClassObject*, NativeFn>& constructors);
void put_itertools_types(Dict* ns);             // at the module's first import, before its prelude runs
void put_io_bases();                             // _io's base classes: their methods, getsets and deaths (io.cpp)
Ref iobase_iternext(Obj self);                   // iobase_iternext: readline, the end at an empty line with nothing raised
Ref stringio_iternext(Obj self);                 // stringio_iternext: its own readline, or a subclass's
bool io_object_new(const ClassObject* c);       // the class's tp_new is object_new: its nearest _io type is one of the four bases
Ref i_io_stringio(Args a);                       // _io_call("stringio"): the type
Ref i_io_bases(Args a);                          // _io_call("bases", UnsupportedOperation): the four types, for the prelude
Ref i_io_fileio(Args a);                         // _io_call("fileio"): _io.FileIO (D15)
Ref i_io_buffered(Args a);                       // _io_call("buffered"): the four buffered types (D15)
Ref i_io_textio(Args a);                         // _io_call("textio"): _io.TextIOWrapper, _io.IncrementalNewlineDecoder (D15)
Ref i_io_no_finalizer_at_death(Args a);          // _io_call("no_finalizer_at_death", *classes): their dealloc calls no finaliser
Ref i_lookup_special(Obj, Args a);               // builtins.py's primitives
Ref i_has_slot(Obj, Args a);                     // a type's slot, by its own MRO and dicts (every prelude)
Ref i_type_lookup(Obj, Args a);
Ref i_raise_as_is(Obj, Args a);                  // a pending error goes on as it is (every prelude)
Ref i_own_data(Obj, Args a);                     // an argument's own data, as the C reads it (every prelude)
Ref i_repr_text(Obj, Args a);                    // %R: the characters of an object's repr (every prelude)
Ref i_set_context(Obj, Args a);                  // PyException_SetContext: the field, not an attribute assignment
Ref i_is_c_type(Obj, Args a);                    // an object's type is CPython's, not a class of the program's
Ref i_own_dict(Obj, Args a);                     // the C's self->dict, read or replaced
Ref i_type_name(Obj, Args a);                    // _PyType_Name(Py_TYPE(x)); _class_name of a class itself; %N and %T below
Ref i_class_name(Obj, Args a);
Ref i_class_fullname(Obj, Args a);
Ref i_type_fullname(Obj, Args a);
Ref i_str_text(Obj, Args a);                     // %S: the characters of an object's str
Ref i_buffer_bytes(Obj, Args a);
Ref i_dict_next_hashed(Obj, Args a);            // _PyDict_Next and _PyDict_SetItem_KnownHash (every prelude)
Ref i_dict_set_hashed(Obj, Args a);
Ref i_number_index(Obj, Args a);
Ref i_warnings_frame(Obj, Args a);
Ref i_warnings_quiet_callers(Obj, Args a);
Ref frame_locals(const char* asked);              // runtime/src/call.cpp: the calling frame's locals, for locals(), vars() and dir()
Ref i_find_source_encoding(Obj, Args a);          // runtime/src/tokenizer.cpp: (fd, filename, io) -> (the encoding or None, an error left behind)
std::uint64_t keyed_hash(std::uint64_t key, const unsigned char* src, std::size_t len);   // _Py_KeyedHash: siphash13 with the key and 0 (core.cpp)
Ref i_cpython_table(Obj, Args a);                 // _cpython_table(key): a row of the names table, or None
Ref i_source_hash(Obj, Args a);                   // _source_hash(key, bytes): _imp.source_hash's bytes                // _frame(n) for runtime/prelude/_warnings.py: (globals, filename, lineno) of a caller's frame
Ref sequence_concat(Obj self, Obj other);        // sq_concat of str, list, tuple
Ref sequence_repeat(Obj self, Obj count);        // sq_repeat of str, list, tuple
Ref sequence_inplace_concat(Obj self, Obj other);   // sq_inplace_concat of list
Ref sequence_inplace_repeat(Obj self, Obj count);   // sq_inplace_repeat of list
void fill_itertools(Module* m);                   // runtime/src/imports.cpp, running runtime/prelude/itertools.py
void fill_operator(Module* m);                    // and runtime/prelude/_operator.py
void fill_thread(Module* m);                      // and runtime/prelude/_thread.py
void fill_collections(Module* m);                 // and runtime/prelude/_collections.py
void fill_string(Module* m);                      // and runtime/prelude/_string.py
void fill_stat(Module* m);                        // and runtime/prelude/_stat.py
void fill_functools(Module* m);                   // and runtime/prelude/_functools.py
void fill_errno(Module* m);                       // and runtime/prelude/errno.py
void fill_socket(Module* m);                      // runtime/src/socket.cpp
std::size_t socket_object_size();
std::int64_t pytime_nanoseconds(Obj value, std::int64_t unit);   // pytime_from_object, ROUND_TIMEOUT
void fill_select(Module* m);                      // runtime/src/select.cpp
std::size_t select_object_size(const Object* o);
bool unicode_is_decimal(std::uint32_t ch);        // runtime/src/unicode.cpp: Py_UNICODE_ISDECIMAL and its kin
bool unicode_is_space(std::uint32_t ch);
bool unicode_is_linebreak(std::uint32_t ch);
bool unicode_is_alnum(std::uint32_t ch);
bool unicode_is_printable(std::uint32_t ch);
bool unicode_is_xid_start(std::uint32_t ch);
bool unicode_is_xid_continue(std::uint32_t ch);
std::uint32_t unicode_to_lower(std::uint32_t ch);
std::uint32_t unicode_to_upper(std::uint32_t ch);
bool unicode_is_alpha(std::uint32_t ch);          // Py_UNICODE_ISALPHA, ISDIGIT, ISNUMERIC, ISLOWER, ISUPPER, ISTITLE
bool unicode_is_digit(std::uint32_t ch);
bool unicode_is_numeric(std::uint32_t ch);
bool unicode_is_lowercase(std::uint32_t ch);
bool unicode_is_uppercase(std::uint32_t ch);
bool unicode_is_titlecase(std::uint32_t ch);
bool unicode_is_cased(std::uint32_t ch);           // _PyUnicode_IsCased, _PyUnicode_IsCaseIgnorable
bool unicode_is_case_ignorable(std::uint32_t ch);
int unicode_lower_full(std::uint32_t ch, std::uint32_t* out);   // _PyUnicode_ToLowerFull and the others: 1 to 3 code points into out
int unicode_upper_full(std::uint32_t ch, std::uint32_t* out);
int unicode_title_full(std::uint32_t ch, std::uint32_t* out);
int unicode_fold_full(std::uint32_t ch, std::uint32_t* out);
void fill_sre(Module* m);                         // and runtime/prelude/_sre.py, runtime/src/sre.cpp
Ref i_sre_call(Obj, Args a);                      // _sre.py's: the engine, by name
Ref i_present_c_class(Obj, Args a);               // a prelude's: (cls, module) a type with no instances from Python, named for the module
void fill_posix(Module* m);                       // and runtime/prelude/posix.py, runtime/src/posix.cpp
Ref i_posix_sys(Obj, Args a);                     // posix.py's: its system calls, by name
Ref i_structseq(Obj, Args a);                     // a prelude module's: bootstrap.py's _bella_structseq
Ref i_bella_structseq_finish(Obj, Args a);        // bootstrap.py's: makes a type of named tuples look as C makes it
Ref i_bella_type_itemsize(Obj, Args a);           // bootstrap.py's, for object.__reduce_ex__ and __getstate__: tp_itemsize
Ref i_bella_pickle_short(Obj, Args a);            // and whether tp_basicsize is more than the dict, weak list and names account for
Ref i_bella_no_tp_new(Obj, Args a);
Ref i_bella_tp_name_of(Obj, Args a);
Ref i_bella_instance_dict(Obj, Args a);
Ref i_bella_structseq_make(Obj, Args a);          // bootstrap.py's: (cls, items, past), one of them
Ref i_bella_structseq_hidden(Obj, Args a);
Ref call_builtin(Builtin* b, Obj self, Args a);   // a built-in's call: fn, or what the prelude wrote
void check_classmethod_type(const Builtin* b, Obj type);   // classmethod_get's checks of what it binds to
void present_methods(ClassObject* c);             // a prelude's class: its methods are what the names table says
void present_type_method(ClassObject* c, const Str* name);   // one prelude function put on a C++ type, the same way
Ref i_keyword_suggestion(Obj, Args a);            // _Py_CalculateSuggestions, for a prelude's messages
Ref i_unpack_keywords(Obj, Args a);               // _PyArg_UnpackKeywords, for a prelude's function that takes keywords
// _PyArg_UnpackKeywords for a C function: the values by place, absent() for one not given; its errors in its order. `names` are
// the parameters' ("" for a positional-only one) (iterating.cpp)
Obj absent();
Ref clinic_unpack(const char* fname, std::initializer_list<const char*> names, int posonly, int minpos, int maxpos, Args a);
std::int64_t object_size(Obj v);                 // PyObject_Size (call.cpp)
void fill_weakref(Module* m);                     // and runtime/prelude/_weakref.py
Ref i_sequence_concat(Obj, Args a);               // runtime/src/ops.cpp
Ref i_sequence_check(Obj, Args a);
Ref i_sequence_size(Obj, Args a);                 // PySequence_Size: a sequence's length, not a mapping's
Ref i_sequence_repeat(Obj, Args a);               // PySequence_Repeat
Ref i_method_new(Obj, Args a);                    // PyMethod_New: a callable bound to an object, with no check of either
bool tp_init_is(ClassObject* cls, ClassObject* base);   // type->tp_init == base->tp_init (runtime/src/types.cpp)
bool tp_new_is(ClassObject* cls, ClassObject* base);    // type->tp_new == base->tp_new: the slot, with its history
Ref i_tp_init_is(Obj, Args a);
Ref i_tp_new_is(Obj, Args a);
Ref i_tp_name(Obj, Args a);
Ref i_arg_type(Obj, Args a);
Ref i_parsed_argument_message(Obj, Args a);
void forget_python_origin(ClassObject* c);
void present_builtin_class(ClassObject* c);       // a class of builtins.py as CPython's static type: its __module__, __doc__, __dict__, __class_getitem__
void present_descriptor_kinds(ClassObject* c);   // a getset as a member or a getset, and a C type's own __dict__ (types.cpp)
void present_native_class(ClassObject* c, const std::string& module);   // a class of the prelude as the module's C type
std::string keyword_suggestion(const std::string& name, const std::vector<std::string>& known);   // _Py_CalculateSuggestions; "" for none
void fill_abc(Module* m);                        // runtime/src/abc.cpp: the module _abc
// runtime/src/bytes.cpp: bytes, bytearray and the codecs
void init_bytes();
bool is_bytes_like(Obj v);
std::string& bytes_data(Obj v);
Ref fs_encode(Obj text);                         // PyUnicode_EncodeFSDefault: UTF-8 with surrogateescape (D-15)
Ref textio_encode(Obj text, int encodefunc, const std::string& errors);   // textio.c's encodefuncs (EncodeFunc): the codec's C function
// A memoryview (runtime/prelude/memoryview.py's class): its octets where they are, as PyObject_GetBuffer(PyBUF_SIMPLE) gives them
// (ValueError when it is released, BufferError when its items are not next to each other), or copied as PyBuffer_ToContiguous
// copies them (any step); view_simple_ok says whether the first would succeed, for the callers that word the failure themselves
bool is_memoryview(Obj v);
std::string_view simple_view(Obj v);
std::string view_copy(Obj v);
bool view_simple_ok(Obj v);
Ref i_bella_export(Obj, Args a);                 // (obj, delta): a bytearray's count of exports, as a view's hold takes and gives it
Ref i_is_view(Obj, Args a);                      // whether the object is a memoryview, whatever builtins.memoryview is now
Ref i_view_ok(Obj, Args a);
Ref i_view_target(Obj, Args a);                  // a writable view's (bytearray, first octet, length), or None
Ref i_view_of_memory(Obj, Args a);               // PyMemoryView_FromMemory: a view of a bytearray's octets that no object exports
Ref& view_of_memory_function();                  // memoryview.py's _view_of_memory, which call.cpp keeps
Ref i_buffer_export(Obj, Args a);                // (obj, delta): a Py_buffer taken or let go (a bytearray's exports, a view's own)                      // a memoryview whose simple buffer can be had: not released, its items next to each other
Ref bytes_new(std::string_view s);
Ref bytes_from_iterator(Obj it, Obj source);     // _PyBytes_FromIterator: the source's hint, each item checked as it comes
Ref bytes_format(Obj format, Obj args, bool bytearray);   // bytes % args, bytearray % args (_PyBytes_FormatEx)
Obj bytes_constant(const char* data, std::size_t size);   // a module's constant: it keeps the count
Ref bytes_repr(Obj v);
Ref bytes_getitem(Obj self, Obj key);
bool bytes_contains(Obj self, Obj item);
Ref bytes_concat(Obj a, Obj b);
void bytes_iadd(Obj a, Obj b);
Ref bytes_repeat(Obj self, std::int64_t count, bool in_place);
Ref str_from_bytes(Obj source, Obj encoding, Obj errors);
struct CodecHooks { Ref text_encode, text_decode, unknown_handler, start, lookup_text, lookup; };   // what _codecs.py gives the runtime (Python/codecs.c's entry points)
struct IoHooks { Ref open, std_stream; };        // what _io.py gives the runtime: builtins.open, and create_stdio
// do_warn and warn_explicit (Python/_warnings.c), which CPython's C calls itself: the runtime's own warnings call the _warnings
// prelude's two functions as they were when the module was made, whatever a program has put under the module's names since
// (RL-615). `explicitly`: warn_explicit, else warn. The module is made first if it was not
Obj warning_function(bool explicitly);
IoHooks& io_hooks();
Ref i_io_call(Obj, Args a);                       // _io.py's: the runtime's part, by name
void fill_io(Module* m);                          // and runtime/prelude/_io.py
void fill_pwd(Module* m);                         // runtime/prelude/pwd.py over posix.cpp
void fill_grp(Module* m);                         // runtime/prelude/grp.py over posix.cpp
void fill_locale(Module* m);                      // runtime/prelude/_locale.py over posix.cpp
void fill_zlib(Module* m);                        // runtime/prelude/zlib.py: its shape; the functions stop by name (L-02)
void fill_ast(Module* m);                         // runtime/prelude/_ast.py: the node classes, presented as ast's
void fill_typing(Module* m);                      // runtime/prelude/_typing.py: typing's C types and PEP 695's intrinsics
void fill_json(Module* m);                        // runtime/prelude/_json.py: the json package's scanner and encoder
void fill_decimal(Module* m);                     // runtime/prelude/_decimal.py over decimal.cpp and libmpdec 4.0.0: _decimal, the C module
// runtime/src/json.cpp: _json's walks, which the prelude's types call (Modules/_json.c; Question 70's cost item)
Ref i_json_escape(Obj, Args a);                  // (s, ascii): encode_basestring_ascii's or encode_basestring's text
Ref i_json_scanstring(Obj, Args a);              // (s, end, strict, raise_errmsg): scanstring's (str, end)
Ref i_json_scan(Obj, Args a);                    // (s, idx, the scanner's seven fields, raise_errmsg): scan_once's (value, end)
Ref i_json_encode(Obj, Args a);                  // (obj, the encoder's nine fields, fast, indent cache): _iterencode's text
void fill_binascii(Module* m);                    // runtime/prelude/binascii.py: base64, hex, crc32; the rest by name
void fill_struct(Module* m);                      // runtime/prelude/_struct.py: the struct module's engine
void fill_time(Module* m);                        // runtime/prelude/time.py: clocks, broken-down time, strftime, the zone
void fill_math_integer(Module* m);                // runtime/prelude/_math_integer.py: math.integer
void fill_cmath(Module* m);                       // runtime/prelude/cmath.py
void fill_unicodedata(Module* m);                 // runtime/prelude/unicodedata.py
std::span<const std::pair<const char*, NativeFn>> unicodedata_primitives();   // one per operation (runtime/src/unicodedata.cpp)
int unicode_to_decimal(std::uint32_t ch);         // Py_UNICODE_TODECIMAL: -1 for none (runtime/src/unicodedata.cpp, the type records)
bool unicode_name(std::uint32_t ch, std::string& out);   // the name C API's getname, aliases and named sequences included
bool unicode_code(std::string_view name, std::uint32_t& code);   // the name C API's getcode: an alias too, a named sequence not
// _PyUnicode_TransformDecimalAndSpaceToASCII (runtime/src/unicode.cpp): an ASCII str's own text, else the transformed text in `buffer`
const std::string& decimal_and_space_to_ascii(const Str* s, std::string& buffer);
bool is_identifier(const Str* s);                 // PyUnicode_IsIdentifier
void fill_math(Module* m);                        // runtime/prelude/math.py, with math.integer's six and the submodule
void fill_md5(Module* m);                         // runtime/prelude/_md5.py, over hashes.cpp
void fill_sha1(Module* m);                        // runtime/prelude/_sha1.py
void fill_sha2(Module* m);                        // runtime/prelude/_sha2.py
void fill_sha3(Module* m);                        // runtime/prelude/_sha3.py
void fill_blake2(Module* m);                      // runtime/prelude/_blake2.py
void fill_hmac(Module* m);                        // runtime/prelude/_hmac.py
void fill_csv(Module* m);                         // runtime/prelude/_csv.py
void fill_contextvars(Module* m);                 // runtime/prelude/_contextvars.py
void fill_bisect(Module* m);                      // runtime/prelude/_bisect.py
void fill_random(Module* m);                      // runtime/prelude/_random.py
void fill_statistics(Module* m);                  // runtime/prelude/_statistics.py
void fill_heapq(Module* m);                       // runtime/prelude/_heapq.py
void fill_opcode(Module* m);                      // runtime/prelude/_opcode.py
void fill_warnings(Module* m);                    // runtime/prelude/_warnings.py
void fill_tokenize(Module* m);                    // runtime/prelude/_tokenize.py
void fill_suggestions(Module* m);                  // runtime/prelude/_suggestions.py
void fill_imp(Module* m);                         // runtime/prelude/_imp.py
void fill_atexit(Module* m);                      // runtime/prelude/atexit.py
void fill_signal(Module* m);                      // runtime/prelude/_signal.py, over runtime/src/signals.cpp
void fill_gc(Module* m);                          // runtime/prelude/gc.py, over runtime/src/gc.cpp
Dict* intrinsics();                               // what the prelude gives the runtime, not the program (a start-up prelude's or a module's __intrinsics__)
void set_locale_from_environment();               // the start: _Py_SetLocaleFromEnv(LC_CTYPE) and PEP 538's coercion
CodecHooks& codec_hooks();
void ensure_codecs();                             // _codecs has run, and the hooks are set
Ref i_codecs_call(Obj, Args a);                   // _codecs.py's: the codecs here, by name
void fill_codecs(Module* m);                      // and runtime/prelude/_codecs.py
// ---- format (runtime/src/format.cpp) ----
Ref object_format(Obj obj, const Str* spec);      // PyObject_Format
Ref str_mod(Obj format, Obj args);                // PyUnicode_Format
bool is_mapping(Obj v);                           // PyMapping_Check
Ref int_from_number(Obj x);                       // PyNumber_Long
Ref ascii_of(Obj v);                              // PyObject_ASCII
Ref str_format_m(Obj self, Args a);
Ref str_format_map_m(Obj self, Args a);
Ref str_format_dunder(Obj self, Args a);
Ref int_format_dunder(Obj self, Args a);
Ref float_format_dunder(Obj self, Args a);
Ref i_markup_next(Obj, Args a);
Ref i_field_split(Obj, Args a);
Ref i_field_next(Obj, Args a);
Ref number_float(Obj o);                          // PyNumber_Float
std::string int_in_base(Obj v, int base);         // bases 2, 8, 16, with the prefix
Ref build_folded_set(std::initializer_list<Obj> items);   // a set display CPython folds to a frozenset constant
Ref sequence_fast(Obj v, const char* message);   // PySequence_Fast: a list or tuple itself, else a list of its items
std::string utf8_with_errors(Obj text, const char* errors);   // what a text stream writes (UTF-8 mode, D-15)
Ref unicode_decode(std::string_view s, const std::string* encoding, const std::string* errors);   // PyUnicode_Decode: null is UTF-8, strict
Ref decode_locale(const char* text, bool surrogateescape = false);   // PyUnicode_DecodeLocale: the C library's text by LC_CTYPE as it stands
Ref strerror_text(int code);                     // _Py_strerror: an errno's message, decoded so with surrogateescape
std::array<std::int64_t, 4> slice_indices(Obj sl, std::int64_t length,    // PySlice_Unpack and AdjustIndices: start, stop, step, count
                                          const char* message = "slice indices must be integers or have an __index__ method");
// The two halves, for a sequence whose length a bound's __index__ may change (list, bytearray: RL-1169): the bounds read first,
// then fitted to the length as that left it
struct SliceBounds { std::int64_t start, stop, step; };
SliceBounds slice_unpack(Obj sl, const char* message = "slice indices must be integers or have an __index__ method");   // PySlice_Unpack
std::array<std::int64_t, 4> slice_adjust(SliceBounds b, std::int64_t length);   // PySlice_AdjustIndices: start, stop, step, count
std::vector<std::string_view> cpython_names_of(std::string_view scope);   // the names table's rows under a scope
std::vector<std::string_view> cpython_order_of(std::string_view module);  // a built-in module's names in CPython's order
void order_as_cpython(Module* m, std::string_view module);   // a native module's namespace laid out in that order (RL-951)
void adopt_functions(Module* m);                 // the module's functions say it is theirs (__self__, __module__)
bool object_issubclass(Obj derived, Obj cls);    // PyObject_IsSubclass
// CPython's argument checks by calling convention, each with its message
void noargs(Args a, const std::string& qualname);                     // METH_NOARGS
void onearg(Args a, const std::string& qualname);                     // METH_O
void clinic(Args a, const std::string& name, const std::string& qualname, std::size_t lo, std::size_t hi);
void present_as_c_types(Module* bootstrap);
Ref generic_alias(Obj origin, Obj args);          // Py_GenericAlias (the class is bootstrap.py's)
Ref tuple_subscript(Obj obj, Obj key);            // tuple's own, whatever a subclass says
bool tuple_contains(Obj container, Obj item);
Ref type_or(Obj a, Obj b);                        // _Py_union_type_or (bootstrap.py's)
inline bool is_union(Obj v) { return v.is_object() && v.object()->cls == types().union_; }   // _PyUnion_Check
Ref i_bella_new_instance(Obj, Args a);            // bootstrap.py's: an instance of a C type that has no __new__
Module* native_module_named(const std::string& name);   // a built-in module the program has, or nullptr
std::optional<std::int64_t> cpython_type_number(std::string_view scope, const ClassObject* c);   // flags:, heapflags: of a type written in C
std::optional<std::string_view> cpython_type_text(std::string_view scope, const ClassObject* c);   // a scope's row for a type, as text (offsets:)
std::uint8_t collection_flags_of(const ClassObject* c);   // tp_flags & (Py_TPFLAGS_SEQUENCE | Py_TPFLAGS_MAPPING)
void set_collection_flag_recursive(ClassObject* child, std::uint8_t flag);   // Modules/_abc.c
std::optional<std::string_view> cpython_doc_text(std::string_view name);   // a row of the docstrings' table, if any
Obj cpython_doc(std::string_view name);          // a built-in module's or type's docstring (cpython_names.inc)
bool interpreter_finalizing();                   // from the end of pre-finalization calls (before finalize_modules)
bool& shutting_down();                           // finalize_modules has begun: imports fail as CPython's do
Ref i_bella_shutting_down(Obj, Args a);
Module* native_module_made(const char* name);    // a built-in module if it was ever created, without creating it
Module* native_module_create(const char* name);  // a built-in module the runtime has written, made once, not handed out
Ref i_resource_warning(Obj, Args a);             // PyErr_ResourceWarning(source, 1, message), with no import on the way out
void add_note(Obj exc, const std::string& text); // _PyErr_FormatNote
// _PyArg_ParseTupleAndKeywords' error for a keyword it does not know, with its suggestion
[[noreturn]] void unexpected_keyword(const std::string& who, const Str* name, std::initializer_list<const char*> known);
// A keyword's name against a parameter's (find_keyword, getargs.c): the same str, or an equal one, which a name that came
// through a ** mapping may be without being the interned one (review A92, RL-1320)
inline bool kw_is(const Str* given, const Str* name) { return given == name || given->text == name->text; }
Ref type_repr_of(Obj v);                         // type.__repr__ itself
void list_extend_star(Obj list, Obj value);      // LIST_EXTEND
std::int64_t length_hint(Obj v);                 // PyObject_LengthHint, where a program's class can tell it was asked or the answer
                                                 // has no bound in memory (a range): the hint, or -1 for none
Ref iterator_length_hint(Obj self, Args a);      // a built-in iterator's __length_hint__, __reduce__ and __setstate__ (ops.cpp)
Ref iterator_reduce(Obj self, Args a);
Ref iterator_setstate(Obj self, Args a);
Ref long_range_left(std::vector<Obj>& state);    // a long range's iterator: the range of what is left, and the state moved on (bigint.cpp)
void long_range_move(std::vector<Obj>& state, Obj by);
Ref repr_unchecked(Obj v);                       // tp_repr, whatever it gives
// calls f with the attribute storage of an Instance or a DictInstance; false for other objects
template <class F>
bool with_attribute_storage(Obj v, F&& f) {
    if (is_kind(v, Kind::Instance)) {
        f(static_cast<Instance*>(v.object()));
        return true;
    }
    if (v.is_object())                           // an extensible kind's: every io object's (D15), a subclass's of enumerate and the others
        if (Extensible* x = extended(v.object())) {
            f(x);
            return true;
        }
    if (is_kind(v, Kind::Dict) && has_attributes(v.object())) {
        f(static_cast<DictInstance*>(v.object()));
        return true;
    }
    if (is_kind(v, Kind::IntInstance)) {
        f(static_cast<IntInstance*>(v.object()));
        return true;
    }
    if (is_kind(v, Kind::FloatInstance)) {
        f(static_cast<FloatInstance*>(v.object()));
        return true;
    }
    if (is_kind(v, Kind::Tuple) && has_attributes(v.object())) {
        f(static_cast<TupleInstance*>(v.object()));
        return true;
    }
    if (is_kind(v, Kind::List) && has_attributes(v.object())) {
        f(static_cast<ListInstance*>(v.object()));
        return true;
    }
    if (is_kind(v, Kind::Set) && has_attributes(v.object())) {
        f(static_cast<SetInstance*>(v.object()));
        return true;
    }
    if ((is_kind(v, Kind::Bytes) || is_kind(v, Kind::ByteArray)) && has_attributes(v.object())) {
        f(static_cast<BytesInstance*>(v.object()));
        return true;
    }
    if (is_kind(v, Kind::Str) && has_attributes(v.object())) {
        f(static_cast<StrInstance*>(v.object()));
        return true;
    }
    if (is_kind(v, Kind::ComplexInstance)) {
        f(static_cast<ComplexInstance*>(v.object()));
        return true;
    }
    return false;
}
// BaseException's C fields (args, __traceback__, __cause__, __context__, __suppress_context__;
// AttributeError's name and obj, NameError's name): the object's own storage, never its __dict__
// (refmodel RefClass native). Unset reads as absent: None to the descriptors, () for args.
Obj exception_field(Obj exc, const char* name);
void set_exception_field(Obj exc, const char* name, Obj value);   // the new value kept before the old is released
[[noreturn]] void reraise();                     // bare `raise`: the exception being handled
[[noreturn]] void reraise_as_is(Obj exc);         // RERAISE of a value: no context taken, no traceback entry for this frame
Ref handled_exception();                          // sys.exception()
void set_handled_exception(Obj exc);              // PyErr_SetHandledException: the innermost handler's exception replaced
void traceback_from_current_frame(Obj exc);       // _PyTraceBack_FromFrame(NULL, f): exc's traceback, one entry for the frame running
// Inside a catch block: the caught exception goes on, as the one being propagated again (a
// finally block or an except clause's test may have raised and caught others meanwhile).
[[noreturn]] inline void rethrow(const PyError& e) {
    detail::raising() = e.exc.get();
    detail::raising_owner() = &e;
    throw;
}
// An exception nothing can propagate (from a finaliser): reported on stderr as CPython reports
// an unraisable exception, then dropped.
void report_unraisable(const std::string& context, const PyError& e);
void report_unraisable(const std::string& context, Obj exc);   // the same, for an exception a prelude caught
void report_unraisable(Obj exc);                  // one whose message did not format (PyErr_FormatUnraisable clears that error): no first line
void report_unraisable(const char* context, Obj shown, const PyError& e);   // context + repr(shown); no first line if the repr raises (RL-705)
void write_stderr(const std::string& text);       // PyFile_WriteString to sys.stderr: nothing when it is None, errors ignored
void sys_write_stderr(const std::string& text);   // PySys_WriteStderr: sys.stderr's write, else the C stream; 1000 bytes
[[noreturn]] void stop_where_nothing_leaves(const NotImplemented& e, bool refused = false);   // a stop in a finaliser, a weak reference's callback or a dying coroutine: the program's stdout, the stop's line, status 70
bool flush_std_stream(const char* name, bool report = false);   // flush_std_files' half for sys.stdout or sys.stderr: false when its flush raised, reported as ignored if asked
// While an except clause runs, its exception is the one being handled: what a bare `raise`
// re-raises and what a new exception records as __context__ (sys.exception()).
class Handling {
public:
    explicit Handling(const Ref& exc);
    ~Handling();
    Handling(const Handling&) = delete;
    Handling& operator=(const Handling&) = delete;
};

// The frame record and guard (docs/l2.md decision 5). Declared after the frame's locals, so it is
// destroyed first when an exception unwinds the function. An exception is recorded where it
// arrives in the frame (`arrived`, the first statement of each of the frame's catches, or the
// guard if none caught it); each entry holds the frame's frame object, which takes the frame's values when the frame is over
// while something else holds it, an exception that left it or one it caught and kept (RL-221, RL-222).
namespace detail {
struct FrameRecord;
void arrive(FrameRecord& f, PyError& e) noexcept;
void record_frame(FrameRecord& f) noexcept;      // an exception leaves the frame: its entry, unless the frame recorded it
// The frame is over, or a generator's resume ends: the frame object, if the frame has one, takes the frame's values when
// something else holds it (_PyFrame_ClearExceptCode), and a generator's goes on with it at a yield
void frame_ends(FrameRecord& f, Ref* const* locals, std::size_t n, bool unwinding) noexcept;
Obj frame_object(FrameRecord& f);                // _PyFrame_GetFrameObject: made at the first asking
// take_ownership: the values (moved out of where the frame had them), a class body's namespace, and f_back if the frame has a caller
void take_ownership(FrameObject* f, Ref* const* values, std::size_t n, Obj ns, FrameRecord* back) noexcept;
void clear_frame_values(FrameObject* f) noexcept;   // frame_tp_clear: the values in place, last first, then f_locals
[[noreturn, gnu::cold]] void recursion_exceeded();      // the count given back, RecursionError (call.cpp)
[[noreturn, gnu::cold]] void frame_stack_exceeded();    // the count given back, the native stack's RecursionError (RL-624)
// A Python frame's entry: RecursionError past the limit (spec D-17), and where the native stack is nearly used. A compiled call
// is a native frame, so a limit a program raised past what the stack holds is met by the stack first: RecursionError there
// too, as CPython's C raises it where its own stack is nearly used (RL-624). Inline, as each call's (C4's per-call costs)
inline void enter_frame() {
    if (++recursion_depth_v > recursion_limit_v) [[unlikely]] recursion_exceeded();
    if (static_cast<const char*>(__builtin_frame_address(0)) < stack_watch.soft_limit) [[unlikely]] frame_stack_exceeded();
}
inline void leave_frame() noexcept { --recursion_depth_v; }
void enter_hidden_frame();                       // a frame CPython does not have: the look at the native stack, and no count (RL-632)
struct FrameRecord;
void enter_quiet_frame(const FrameRecord* f);    // a quiet code's frame, for the warning its text raises (Code::quiet)
void leave_quiet_frame() noexcept;
// A generator's frame lives across its resumes, where each resume has a record of its own: what the records hand on, as
// CPython's generator keeps its one frame (its id, which its traceback entries name, and its frame object)
struct ResumedFrame {
    std::uint64_t id = 0;
    Ref frame_obj;
};
// What a frame shows to the builtins that read their caller (globals(), a lazy import's declaration).
// A frame CPython does not have (the prelude's, an inlined comprehension's) is not linked in.
struct FrameRecord {
    const Code* code;
    Module* module;
    FrameRecord* caller;
    int line;
    int comprehensions = 0;                      // the inlined comprehensions running in this frame now (PEP 709): their variables are its own
    std::uint64_t id = 0;                        // given when the frame first records an exception (its traceback entries carry it)
    Ref* const* slots = nullptr;                 // the frame's variables, as its guard was given them (Code::frame_slots says which is which)
    Obj ns{};                                    // a class body's namespace: what locals() is there (a module's is its module's)
    Ref frame_obj;                               // frame->frame_obj: made with the frame's first traceback entry, else unset
    ResumedFrame* resumed = nullptr;             // a generator's resume: where its frame goes on between resumes (Generator::resumed)
    const int* resumed_pc = nullptr;             // and its pc: the frame is over once the body has returned (GEN_RETURNED)
};
inline FrameRecord* current_frame_v = nullptr;  // the innermost Python frame running (the frame chain's head)
inline FrameRecord*& current_frame() { return current_frame_v; }
// an inlined comprehension's line is its enclosing frame's (PEP 709): the nearest shown caller takes it
inline void enclosing_line(FrameRecord& inlined, int line) {
    for (FrameRecord* f = inlined.caller; f != nullptr; f = f->caller)
        if (f->code->shown) { f->line = line; return; }
}
}
template <std::size_t N>
class FrameGuard : public detail::FrameRecord {
    std::array<Ref*, N> locals_;
    int uncaught_;
public:
    template <class... L>
    explicit FrameGuard(const Code& c, Module* m, L&... locals)
        : detail::FrameRecord{&c, m, detail::current_frame(), c.first_line}, locals_{&locals...},
          uncaught_(std::uncaught_exceptions()) {
        slots = locals_.data();
        // The recursion limit counts Python frames (sys.setrecursionlimit; CPython's py_recursion_remaining). A prelude's
        // function stands for a C function and an inlined comprehension runs in the frame around it (PEP 709): neither is
        // one, so neither is counted, and a walk a prelude makes of nested data is bounded by the native stack as CPython's
        // C is (RL-632, RL-633, RL-637)
        if (c.shown) {
            detail::enter_frame();
            detail::current_frame() = this;
        } else {
            detail::enter_hidden_frame();
            if (c.inlined && caller != nullptr) ++caller->comprehensions;
            if (c.quiet) detail::enter_quiet_frame(this);
        }
    }
    void arrived(PyError& e) noexcept { detail::arrive(*this, e); }
    // a generator's resume: the frame goes on where the last resume left it
    void resume(detail::ResumedFrame& r, const int& pc) noexcept {
        resumed = &r;
        resumed_pc = &pc;
        id = r.id;
        frame_obj = std::move(r.frame_obj);
    }
    void failing() noexcept { uncaught_ = -1; }  // an error returned to SeqIt leaves just as a throw does
    ~FrameGuard() {
        if (code->shown) detail::leave_frame();
        else if (code->quiet) detail::leave_quiet_frame();
        detail::current_frame() = caller;
        if (!code->shown && code->inlined && caller != nullptr) --caller->comprehensions;
        const bool unwinding = std::uncaught_exceptions() > uncaught_;
        if (unwinding) detail::record_frame(*this);
        if (!frame_obj.get().is_unset() || resumed != nullptr) [[unlikely]] detail::frame_ends(*this, locals_.data(), N, unwinding);
    }
    FrameGuard(const FrameGuard&) = delete;
    FrameGuard& operator=(const FrameGuard&) = delete;
};
template <class... L>
FrameGuard(const Code&, Module*, L&...) -> FrameGuard<sizeof...(L)>;
// The frame of a function or lambda with no try or with statement and none of the frontend's stack values (StackValues
// below asks for itself, so their frame is a FrameGuard): phase 2's per-call costs for a function with a typed body, which
// L3 lowers for none that has a try; every such function since phase 2.5's step for calls. A shown frame whose every
// normal exit the compiled code marks (`returning()`, written by the emitter before each return, a typed body's, a loop
// region's and the boxed body's, once the value returned is made). A return is such a function's only normal exit, and
// nothing after the mark can raise (the value is a temporary moved or a constant shared, and what ends then ends as a
// finaliser does, its errors reported and not raised), so at the frame's end "no mark" says what FrameGuard reads from
// std::uncaught_exceptions() having grown, a thread-local read at entry and at exit: an exception is leaving. Its exit
// is inline. Everything else is FrameGuard's for a shown frame: the count and the chain's link at entry, and at exit the
// entry an exception records and the frame object's values
template <std::size_t N>
class MarkedFrameGuard : public detail::FrameRecord {
    std::array<Ref*, N> locals_;
    bool returned_ = false;
public:
    template <class... L>
    explicit MarkedFrameGuard(const Code& c, Module* m, L&... locals)
        : detail::FrameRecord{&c, m, detail::current_frame(), c.first_line}, locals_{&locals...} {
        slots = locals_.data();
        detail::enter_frame();
        detail::current_frame() = this;
    }
    void arrived(PyError& e) noexcept { detail::arrive(*this, e); }
    void returning() noexcept { returned_ = true; }
    ~MarkedFrameGuard() {
        detail::leave_frame();
        detail::current_frame() = caller;
        if (!returned_) [[unlikely]] detail::record_frame(*this);
        if (!frame_obj.get().is_unset()) [[unlikely]] detail::frame_ends(*this, locals_.data(), N, !returned_);
    }
    MarkedFrameGuard(const MarkedFrameGuard&) = delete;
    MarkedFrameGuard& operator=(const MarkedFrameGuard&) = delete;
};
template <class... L>
MarkedFrameGuard(const Code&, Module*, L&...) -> MarkedFrameGuard<sizeof...(L)>;

// The variables the frontend made for values CPython keeps on its stack (a `with` statement's
// manager, a match subject, an inlined comprehension's iterator and result, ...). Declared after
// the frame guard and before the temporaries: when an exception leaves the function they die in
// unwinding, after the temporaries, in the order given (newest first), before the frame is
// recorded with the real locals (review log RL-186).
template <std::size_t N>
class StackValues {
    std::array<Ref*, N> values_;
    int uncaught_;
public:
    template <class... L>
    explicit StackValues(L&... values) : values_{&values...}, uncaught_(std::uncaught_exceptions()) {}
    void failing() noexcept { uncaught_ = -1; }  // after temporaries, before the frame records the error
    ~StackValues() {
        if (std::uncaught_exceptions() > uncaught_)
            for (Ref* v : values_) *v = Ref{};
    }
    StackValues(const StackValues&) = delete;
    StackValues& operator=(const StackValues&) = delete;
};
template <class... L>
StackValues(L&...) -> StackValues<sizeof...(L)>;

// ---- strings ----
Ref str_new(std::string_view utf8);                          // a new (counted) str
Ref str_take(std::string&& utf8);                            // the same of text built for it, taken over
Ref str_take_ascii(std::string&& ascii);                     // the same of an ASCII text: its index made without a scan
Ref str_ascii(std::string_view ascii);                       // str_new of an ASCII text: made in place, its index without a scan
Ref str_from_codepoints(std::u32string_view cps);
Ref str_from_codepoint(char32_t c);              // one code point's str: below 256 the one interned str of it (core.cpp)
const Str* as_str(Obj v);                                    // nullptr unless a str
const Str* name_arg(Obj v);                                  // a str, or the program stops by name: for a primitive's own arguments (RL-1033)
Ref str_of(Obj v);                                           // str(v)
Ref repr_of(Obj v);                                          // repr(v)
// the containers' repr (runtime/src/repr.cpp): Py_ReprEnter (1 when the object is in its list already) and Py_ReprLeave, and the
// container's own tp_repr when its type's __repr__ is the built-in slot wrapper (null otherwise: the caller asks __repr__)
using ReprFn = Ref (*)(Obj);
int repr_enter(Obj v);
void repr_leave(Obj v);
ReprFn container_repr_of(Obj v);
void init_container_reprs();

// ---- tuples, lists, dicts ----
Ref tuple_new(std::initializer_list<Obj> items);             // takes new counts of the items
Ref tuple_steal(std::vector<Obj> items);                     // takes over counts already held
Ref tuple_copy(std::span<const Obj> items);                  // takes new counts of the items
Ref list_new(std::initializer_list<Obj> items);
std::int64_t hash_of(Obj v);
inline constexpr std::int64_t SMALL_MIN = -(std::int64_t{1} << 62);   // the int immediates' range
inline constexpr std::int64_t SMALL_MAX = (std::int64_t{1} << 62) - 1;

// ---- int, whatever its size (runtime/src/bigint.cpp; the immediates' arithmetic is int.hpp) ----
// as_int (below) answers for an int that is an immediate's size; is_int for every int.
enum class BinOp : std::uint8_t;
bool is_int(Obj v);                              // PyLong_Check
void int_words(Obj v, bool& negative, std::vector<std::uint64_t>& words);   // an int's sign and magnitude, low word first (bigint.cpp)
Ref int_from_words(bool negative, std::vector<std::uint64_t> words);         // and an int from them: _decimal's import and export
Ref object_id(Obj v);                            // id(v) (call.cpp)
// the number id(v) is, never negative: an int's immediate word, odd; a float in the word its word, two more than a multiple of
// four; an object's address halved, a multiple of four. A repr that shows an address shows this one, as hex() writes it (D-01:
// hex(id(o)) is in the repr, as in CPython's)
inline std::uint64_t id_bits(Obj v) {
    if (v.is_small()) return (static_cast<std::uint64_t>(v.small_value()) << 1) | 1u;
    if (v.is_float_word()) return v.word();
    return reinterpret_cast<std::uintptr_t>(v.object()) >> 1;
}
std::string address_text(Obj v);                 // "0x" and id_bits(v) in lower-case hex (ops.cpp)
Ref int_from_decimal_text(const std::string& t); // PyLong_FromString(t, NULL, 10) of a valid text: the limit of digits (types.cpp)
bool int_fits_i64(Obj v, std::int64_t& out);     // an int within 64 bits, and its value
Ref big_from_i64(std::int64_t v);
inline Ref int_from_i64(std::int64_t v) {        // an exact int
    return v >= SMALL_MIN && v <= SMALL_MAX ? Ref::steal(Obj::small(v)) : big_from_i64(v);
}
bool int_is_negative(Obj v);
bool int_is_zero(Obj v);
Ref int_index_of(Obj v);                         // PyNumber_Index (runtime/src/ops.cpp)
std::int64_t clipped_index(Obj v);               // PyNumber_AsSsize_t(v, NULL), a slice bound's reading
Ref big_binary(BinOp op, Obj a, Obj b);          // every binary operator, on any two ints
Ref big_negate(Obj v);
Ref big_absolute(Obj v);
Ref big_invert(Obj v);
Ref big_plain(Obj v);                            // the value as an exact int
Ref big_divmod(Obj a, Obj b);
Ref number_divmod(Obj a, Obj b);                 // PyNumber_Divmod: divmod(a, b), its slots asked (bigint.cpp)
Ref big_pow_mod(Obj a, Obj b, Obj mod);          // pow(a, b, mod) on three ints
int big_compare(Obj a, Obj b);                   // -1, 0, 1
double int_as_double(Obj v);                     // PyLong_AsDouble, correctly rounded (bigint.cpp)
Ref int_from_double(double v);                   // PyLong_FromDouble
Ref int_true_divide(Obj a, Obj b);               // long_true_divide, correctly rounded
// ---- float (runtime/src/float.cpp) ----
inline bool is_float(Obj v) { return is_kind(v, Kind::Float) || is_kind(v, Kind::FloatInstance); }   // PyFloat_Check
inline double float_value(Obj v) { return v.is_float_word() ? v.word_float() : static_cast<const Float*>(v.object())->value; }
inline std::int64_t pointer_hash(const void* o) {   // _Py_HashPointer: the address rotated by 4 bits
    auto p = reinterpret_cast<std::uintptr_t>(o);
    return static_cast<std::int64_t>((p >> 4) | (p << 60));
}
// _Py_HashPointer of what `v` is. An object's word is its address, so this is pointer_hash of it. An immediate int and a float in
// the word have no address, and their word stands for it: rotated, its tag is the top four bits, which an address has clear, so no
// two different words give one number (review A75, RL-1269: the word shifted gave 1.0 and -1.0, and 1 and 2, one hash, and a dict
// then asked a key's __eq__ where CPython, whose two objects have two addresses, never does). An empty word gives 0
inline std::int64_t identity_hash(Obj v) {
    const std::uint64_t w = v.word();
    return static_cast<std::int64_t>((w >> 4) | (w << 60));
}
Ref float_ref(double v);                         // an exact float
Obj float_constant(double v);                    // a module's constant: it keeps the count
std::string float_text(double v);                // float_repr
Ref float_binary(BinOp op, Obj a, Obj b);        // nb_add and its kin: an int on either side, NotImplemented for the rest
Ref float_divmod(Obj a, Obj b);
std::int64_t float_hash(Obj self);               // _Py_HashDouble
std::int64_t tuple_hash(const Tuple* t);         // tuple_hash: the items, whatever a subclass says
// The native stack (RL-624; detail::stack_watch in bella/object.hpp). measure_native_stack reads the calling thread's bounds
// and sets the soft limit and the two marks dealloc looks at; run_main calls it first. check_native_stack is CPython's
// _Py_EnterRecursiveCall for the runtime's own recursion on a program's data (hashing a tuple of tuples, the repr and the
// str of nested containers, comparisons): below the soft limit it raises RecursionError, `Stack overflow (used N kB)` and
// `where`, where the program would otherwise end on the stack's guard page
void measure_native_stack();
// The stack the program runs on (core.cpp): run_main puts the program on a stack of the policy's size, which the main unit
// says before it (pipeline/build.py main_unit: bella.toml's main_stack_mib, 32 where the policy says nothing)
void set_main_stack_mib(std::size_t mib);
int on_main_stack(int (*body)(void*), void* arg);
[[noreturn]] void native_stack_overflow(const char* where);
inline void check_native_stack(const char* where) {
    if (static_cast<const char*>(__builtin_frame_address(0)) < detail::stack_watch.soft_limit) [[unlikely]] native_stack_overflow(where);
}
// Segmented stacks (Question 70: A; design.md "Segmented stacks"). A Python call's frame is on the native stack, where
// CPython's is on the heap; so that a recursion of Python calls is bounded by the recursion limit and by memory, as CPython's
// is, and not by one stack, a compiled Python function, class body or generator resume looks first at where its frame is:
// below the segment mark of the stack it runs on, it runs again on a new segment (a stack of its own, made or taken from the
// spare one), and what it returns or raises comes back to the stack below. A prelude's function stands for C and is bounded
// by the native stack as CPython's C is. Under AddressSanitizer there are no segments.
[[gnu::always_inline]] inline bool stack_short() {
    return static_cast<const char*>(__builtin_frame_address(0)) < detail::stack_watch.segment_below;
}
Ref run_on_segment(Ref (*thunk)(void*), void* closure);   // runtime/src/core.cpp
inline Ref on_new_segment(Ref (*entry)(PyFunction*, Args), PyFunction* fn, Args args) {
    struct Call { Ref (*entry)(PyFunction*, Args); PyFunction* fn; Args args; } call{entry, fn, args};
    return run_on_segment([](void* c) -> Ref { auto* k = static_cast<Call*>(c); return k->entry(k->fn, k->args); }, &call);
}
inline Ref on_new_segment(Ref (*resume)(Generator*), Generator* g) {
    struct Call { Ref (*resume)(Generator*); Generator* g; } call{resume, g};
    return run_on_segment([](void* c) -> Ref { auto* k = static_cast<Call*>(c); return k->resume(k->g); }, &call);
}
std::int64_t bytes_hash(Obj v);                  // bytes_hash: the bytes, whatever a subclass says
std::int64_t buffer_hash(const unsigned char* data, std::size_t len);   // Py_HashBuffer (core.cpp)
Ref capsule_new(const char* name);                // PyCapsule_New: a capsule of that name (unicodedata.cpp)
bool capsule_is(Obj v, std::string_view name);    // PyCapsule_IsValid: a capsule, and of that name
std::int64_t frozenset_hash(Obj v);              // frozenset_hash_impl: the elements, whatever a subclass says
std::int64_t frozenset_hash_kept(Obj v);         // frozenset_hash: the same, kept in the frozenset once asked for
std::int64_t double_hash(double v, const void* instance);   // _Py_HashDouble(inst, v)
double string_to_double(const char* s, const char* last, const char*& end);   // PyOS_string_to_double on [s, last), no error: `end` says where it stopped
std::string without_underscores(const std::string& given, const char* what, Obj shown);   // _Py_string_to_number_with_underscores's check
double float_as_double(Obj op);                  // PyFloat_AsDouble
void init_float();
// ---- complex (runtime/src/complex.cpp) ----
inline bool is_complex(Obj v) { return is_kind(v, Kind::Complex) || is_kind(v, Kind::ComplexInstance); }   // PyComplex_Check
Ref complex_ref(double real, double imag);       // an exact complex
Obj complex_constant(double real, double imag);  // a module's constant: it keeps the count
bool complex_truth(Obj v);                       // complex_bool
std::int64_t complex_hash(Obj self);
Ref complex_binary(BinOp op, Obj v, Obj w);      // complex_add and its kin, either operand the complex; NotImplemented for the rest
Ref complex_power(Obj v, Obj w, Obj z);          // complex_pow
std::string complex_text(double real, double imag);   // complex_repr (format.cpp)
Ref complex_format_dunder(Obj self, Args a);     // (format.cpp)
void init_complex();
std::int64_t big_hash(Obj v);                    // long_hash
std::string big_text(Obj v);                     // str(v), under the limit of digits
Ref int_round(Obj self, Obj ndigits);            // int.__round__; ndigits may be unset or None
int max_str_digits();                            // sys.get_int_max_str_digits()
// What the variables of CPython's start-up that a compiled program reads said when it started (Python/initconfig.c; the
// specification's Environment paragraph). Read once, at the first use, and the same from then on whatever the program does
// to its environment; a value CPython refuses ends the program there as CPython ends (fatal_error: two lines and an empty
// one on descriptor 2, status 1)
struct StartUp {
    bool buffered_stdio = true;                  // PYTHONUNBUFFERED: off for any text but a number below one
    bool use_hash_seed = false;                  // PYTHONHASHSEED: a number; not "random", not nothing
    unsigned long hash_seed = 0;
    int int_max_str_digits = 4300;               // PYTHONINTMAXSTRDIGITS; _PY_LONG_DEFAULT_MAX_STR_DIGITS without it
    int cpu_count = -1;                          // PYTHON_CPU_COUNT; -1: what the system says ("default", or nothing)
};
const StartUp& start_up();
void sys_set_flag(std::size_t pos, Obj value);   // _PySys_SetFlagObj: sys.flags becomes a new object with the one field changed
Ref int_from_digits(bool negative, std::string_view digits, int base);   // digits valid for the base, no underscores
Obj big_int_constant(const char* text);          // a generated program's literal, decimal or 0x; the caller keeps it
void fill_int_builtins(Dict* builtins);
void fill_int_sys(Dict* sys);
void init_bigint();
// a range's three fields and its length as ints, either kind of range; `which` is 0 start, 1 stop, 2 step
Ref range_from_ints(Obj start, Obj stop, Obj step);   // range_new, from three exact ints
Ref range_field(Obj self, int which);
Ref range_length_big(Obj self);
Ref range_item(Obj self, Obj index);             // compute_range_item, index an exact int
Ref range_slice(Obj self, Obj slice);            // compute_slice
bool range_contains_int(Obj self, Obj item);     // range_contains_long
bool range_equal(Obj a, Obj b);                  // range_equals
std::string big_range_repr(Obj self);
Ref range_iter(Obj self);                        // range_iter: range_iterator, or longrange_iterator past 64 bits
Ref big_range_reversed(Obj self);
Ref long_range_next(std::vector<Obj>& state);    // [the next value, the step, how many are left]; unset at the end
bool as_int(Obj v, std::int64_t& out);                       // an int within the immediates, a bool, a subclass's: its value
// a key's hash for a dict or a set: an unhashable key's TypeError names the container, as
// dict_unhashable_type and set_unhashable_type word it ("cannot use 'list' as a dict key (...)")
std::int64_t dict_key_hash(Obj key, const Dict* into = nullptr);   // its TypeError names a frozendict when it is one
// A frozendict is a dict (Kind::Dict, the same table, views and iterators) with a flag and its own
// class, so that what reads a dict reads it. What writes one asks is_dict (PyDict_Check) or
// is_exact_dict (PyDict_CheckExact); a frozendict is filled only while it is being made.
inline bool is_frozendict(Obj v) { return is_kind(v, Kind::Dict) && (v.object()->flags & FROZEN_DICT) != 0; }
inline bool is_dict(Obj v) { return is_kind(v, Kind::Dict) && (v.object()->flags & FROZEN_DICT) == 0; }
inline bool is_exact_dict(Obj v) { return is_dict(v) && !has_attributes(v.object()); }
inline bool is_exact_frozendict(Obj v) { return is_frozendict(v) && !has_attributes(v.object()); }
Ref frozendict_empty(ClassObject* cls);          // to be filled by its maker; a subclass's has attributes
Ref frozendict_copy(Obj v);                      // anydict_copy: an exact frozendict of v's items
std::int64_t frozendict_hash(Obj v);
Ref dict_reversed(Obj d, int which);             // dictiter_new(PyDictRevIter*_Type): 0 keys, 1 values, 2 items
std::int64_t set_key_hash(Obj key);
[[noreturn]] void set_unhashable_type(Obj key, const PyError& e);   // a key's failing hash, as a set says it (core.cpp)
std::string parsed_argument_message(const std::string& prefix, Obj v);   // getargs.c: converterr, seterror
std::string bad_argument_type(Obj v);            // _PyArg_BadArgument's "not %.50s": None by its name, a type's name cut
std::string fully_qualified_name(const ClassObject* c);     // %T: module.qualname, bare for builtins and __main__
Obj dict_get(Dict* d, Obj key);                              // borrowed, Unset if absent
void dict_set(Dict* d, Obj key, Obj value);                  // takes new counts
void dict_set_hashed(Dict* d, Obj key, std::int64_t hash, Obj value);   // a key's stored hash, not __hash__ again
bool dict_del(Dict* d, Obj key);
Ref dict_new();
Ref dict_copy(Dict* d);                                      // dict.copy() (copy_lock_held)
Obj proxy_stands_for(Obj v);                                 // a mappingproxy's mapping (a class's dict, live), anything else itself (types.cpp)
void warn_ex(const char* category, const std::string& message);   // PyErr_WarnEx(category, message, 1), through _warnings (imports.cpp)
Ref dict_subscript(Obj self, Obj key);                       // a dict's own d[k]: a subclass's __missing__, else KeyError
Ref dict_iter(Obj self);                                     // a dict's own iterator (dict.__iter__)
void dict_merge_dict(Dict* target, Dict* other);             // dict_dict_merge, override: update and {**d}

// ---- names (L2 NameRef kinds) ----
// a local's load, a truth and an If's test are in place too in a program's units (BELLA_COUNTS_HERE, object.hpp's Ref)
#ifdef BELLA_COUNTS_HERE
#define BELLA_HOT_INLINE BELLA_HERE inline
#else
#define BELLA_HOT_INLINE inline
#endif
[[noreturn, gnu::cold]] void unbound_local(const char* name);   // UnboundLocalError
BELLA_HOT_INLINE Ref load_fast(const Ref& slot, const char* name) {
    if (slot.get().is_unset()) [[unlikely]] unbound_local(name);
    return Ref::share(slot.get());
}
// LOAD_FAST_BORROW: a local read where it is used, with no count taken, where the local holds the object for as long as it
// is used (L2's views, pipeline/l2/views.py). What is left of the load is LOAD_FAST_CHECK's test, where the load stood
BELLA_HOT_INLINE void bound(const Ref& slot, const char* name) {
    if (slot.get().is_unset()) [[unlikely]] unbound_local(name);
}
Ref load_deref(const Ref& cell, const char* name, bool free);
void store_deref(const Ref& cell, Ref value);
void delete_deref(const Ref& cell, const char* name, bool free);
[[noreturn]] Obj unsupported_constant(const char* what);     // a constant the runtime cannot make yet
Obj str_constant_cps(std::initializer_list<char32_t> cps);   // an immortal str with lone surrogates
void delete_fast(Ref& slot, const char* name);
Ref load_global(Module* m, const Str* name);                 // globals, then builtins; NameError
Ref load_name(Obj ns, Module* m, const Str* name);           // the namespace, globals, builtins
// LOAD_NAME in a module's frame from a comprehension inlined into its code (PEP 709): the locals a text was run with, when
// it was given any, before the globals
inline Ref load_module_name(Module* m, const Str* name) { return m->locals != nullptr ? load_name(Obj::of(m->locals), m, name) : load_global(m, name); }
void store_name(Obj ns, const Str* name, Ref value);
void store_global(Module* m, const Str* name, Ref value);
void delete_name(Obj ns, const Str* name);
void delete_global(Module* m, const Str* name);

// ---- a module's globals in cells (phase 2's B2; refmodel global_load, global_store, global_delete; docs/l2.md decision 6) ----
// A module's compiled unit lays out its globals (`GLOBALS`); its body gives the namespace it runs into the cells of that
// layout, unless the namespace has cells already (another module's body ran into it first) or the body is a text's run with
// locals of its own. Its code reads, stores and deletes a global through the cell while the namespace's cells are its
// layout's, and the way every global took before, the dict's, otherwise: a lazy import, a general namespace, a name that is
// bound nowhere (NameError, or the runtime's refusal of a name CPython has).
inline void module_cells(Module* m, Layout* layout) {
    if (m->locals == nullptr && m->dict != nullptr && m->dict->cells == nullptr) namespace_cells(m->dict, layout);
}
inline Dict*& builtins_namespace() {             // the builtins module's namespace, set when the module is made
    static Dict* d = nullptr;
    return d;
}
Obj builtin_cell_slow(Dict* builtins, Layout* layout, std::size_t i);   // gives the builtins their cells, finds the name's
// The builtins' entry for a global the module does not bind, through the builtins' cell for its name (the module's builtins:
// a text's own, a runtime namespace's start builtins, else the builtins module's), borrowed, or Unset
inline Obj builtin_cell(const Module* m, Layout* layout, std::size_t i) {
    Dict* b = m->builtins != nullptr ? m->builtins : builtins_namespace();
    const Cells* c = b != nullptr ? b->cells.get() : nullptr;
    if (c == nullptr || layout->builtins_of != c->layout || layout->builtins_at[i] < 0) [[unlikely]] return builtin_cell_slow(b, layout, i);
    return cell_get(b, static_cast<std::size_t>(layout->builtins_at[i]));
}
// A typed body's own reference (phase 2): a Ref whose destructor is inlined where the temporary ends, so one that holds no
// object (moved from, released, an immediate) costs a test, not a call; the typed helpers below give one, so no Ref
// temporary is made and let go on their fast paths. Ref's own destructor stays out of line in the boxed code: inlined in
// every unit it cost a third more compile time (prelude__collections 40 -> 52 s, 2026-12-10). Its assignments are Ref's:
// the new value in place, then the old one let go.
class Owned {
    Obj v_;
    [[gnu::always_inline]] void set(Obj v) noexcept {
        const Obj old = std::exchange(v_, v);
        decref_here(old);
    }
public:
    Owned() = default;
    Owned(Ref&& r) noexcept : v_(r.release()) {}
    Owned(Owned&& o) noexcept : v_(o.release()) {}
    Owned(const Owned&) = delete;
    Owned& operator=(const Owned&) = delete;
    [[gnu::always_inline]] Owned& operator=(Ref&& r) noexcept { set(r.release()); return *this; }
    [[gnu::always_inline]] Owned& operator=(Owned&& o) noexcept { set(o.release()); return *this; }
    [[gnu::always_inline]] ~Owned() { decref_here(v_); }
    static Owned steal(Obj v) { Owned o; o.v_ = v; return o; }
    [[gnu::always_inline]] static Owned share(Obj v) { incref_here(v); return steal(v); }
    Obj get() const { return v_; }
    Obj release() { return std::exchange(v_, Obj{}); }
    [[gnu::always_inline]] void reset() noexcept { set(Obj{}); }
};
// A direct body's parameter: the reference its caller handed over, let go of inline at the body's end, where Ref's own end
// is a call. The boxed body reads and stores it as any local (`ref`)
class Param {
    union { Ref r_; };                           // no end of Ref's own runs: ~Param is it
public:
    [[gnu::always_inline]] explicit Param(Obj v) : r_(Ref::steal(v)) {}
    Param(const Param&) = delete;
    Param& operator=(const Param&) = delete;
    [[gnu::always_inline]] ~Param() { decref_here(r_.release()); }
    [[gnu::always_inline]] Ref& ref() { return r_; }
};
// The cell's read inlined where it stands: a typed body's (C4's per-call costs). The boxed code calls load_global below, out of
// line: inlined at each of its global loads it cost a sixth more compile time, with FrameGuard's exit inlined (2026-12-10)
[[gnu::always_inline]] inline Owned load_global_cell(Module* m, Layout* layout, std::size_t i, const Str* name) {
    Dict* d = m->dict;
    const Cells* c = d->cells.get();
    if (c != nullptr && c->layout == layout) [[likely]] {
        Obj v = cell_get(d, i);
        if (v.is_unset() && !c->general) v = builtin_cell(m, layout, i);
        if (!v.is_unset() && !is_kind(v, Kind::LazyImport)) [[likely]] return Owned::share(v);
    }
    return load_global(m, name);
}
[[gnu::noinline]] inline Ref load_global(Module* m, Layout* layout, std::size_t i, const Str* name) {
    return Ref::steal(load_global_cell(m, layout, i, name).release());
}
inline void store_global(Module* m, Layout* layout, std::size_t i, const Str* name, Ref value) {
    Dict* d = m->dict;
    const Cells* c = d->cells.get();
    if (c != nullptr && c->layout == layout) [[likely]] {
        if (std::int64_t ix = c->at[i]; ix >= 0) [[likely]] {   // insertdict: the new value in, then the old one let go of
            Obj old = std::exchange(d->entries[static_cast<std::size_t>(ix)].value, value.release());
            ++d->version;
            decref(old);
            return;
        }
    }
    store_global(m, name, std::move(value));
}
inline void delete_global(Module* m, Layout* layout, std::size_t i, const Str* name) {
    Dict* d = m->dict;
    const Cells* c = d->cells.get();
    if (c != nullptr && c->layout == layout && c->at[i] >= 0) [[likely]] {
        auto [key, value] = cell_remove(d, i);      // PyDict_Pop: the key let go of, then the value
        decref(key);
        decref(value);
        return;
    }
    delete_global(m, name);
}
// LOAD_NAME, STORE_NAME and DELETE_NAME in a module's body: its namespace is its globals, unless a text was run with locals
// of its own
inline Ref load_module_name(Module* m, Layout* layout, std::size_t i, const Str* name) {
    return m->locals != nullptr ? load_name(Obj::of(m->locals), m, name) : load_global(m, layout, i, name);
}
inline void store_module_name(Module* m, Layout* layout, std::size_t i, const Str* name, Ref value) {
    if (m->locals != nullptr) store_name(Obj::of(m->locals), name, std::move(value));
    else store_global(m, layout, i, name, std::move(value));
}
inline void delete_module_name(Module* m, Layout* layout, std::size_t i, const Str* name) {
    if (m->locals != nullptr) delete_name(Obj::of(m->locals), name);
    else delete_global(m, layout, i, name);
}
Ref eval_builtin(const Str* name);                          // _PyEval_GetBuiltin in the calling frame
Ref i_eval_builtin(Obj, Args a);
Ref builtin(const char* name);                               // the interpreter's own builtin

// ---- operations ----
enum class BinOp : std::uint8_t { Add, Sub, Mul, TrueDiv, FloorDiv, Mod, Pow, LShift, RShift, And, Or, Xor, MatMul };
enum class CmpOp : std::uint8_t { Lt, Le, Eq, Ne, Gt, Ge, In, NotIn, Is, IsNot };
// _datetime (runtime/src/datetime.cpp): the module, and the slots of an exact object of its kinds for ops.cpp and core.cpp
void fill_datetime(Module* m);
bool datetime_kind(Kind k);
bool datetime_subclassable(const ClassObject* c);
ClassObject* datetime_builtin_of(Kind k);
Ref datetime_binary(BinOp op, Obj a, Obj b);
bool exact_datetime(Obj v);
Ref datetime_operand_slot(BinOp op, Obj self, Obj other, bool reflected);
Ref datetime_compare(CmpOp op, Obj a, Obj b);
std::int64_t datetime_hash_of(Obj v);
bool datetime_truth(Obj v);
Ref native_compare(CmpOp op, Obj a, Obj b);      // the C++ types' own comparison and number slots
Ref bytes_compare(CmpOp op, Obj a, Obj b);
Ref compare_one_side(Obj self, Obj other, CmpOp op);   // one operand's method alone: NotImplemented if it declines
Ref native_binary(BinOp op, Obj a, Obj b);
Ref float_compare(CmpOp op, Obj a, Obj b);       // float_richcompare; a is the float
Ref complex_compare(CmpOp op, Obj v, Obj w);     // complex_richcompare, v the complex
Ref binary(BinOp op, Obj a, Obj b);

// ---- typed bodies (phase 2, the integer-loop slice; docs/typed-slice.md): what a typed body asks of a value before it runs,
// and the operations it does on values whose class it knows. Each gives what the generic operation gives for such values ----
constexpr std::int64_t kSmallMin = -(std::int64_t{1} << 62);   // Obj's tagged immediate: 63 bits
constexpr std::int64_t kSmallMax = (std::int64_t{1} << 62) - 1;
// a value whose class is int itself (a bool or an int subclass is not): a typed body's guard on what it is given
inline bool is_exact_int(Obj v) { return v.is_small() || (v.is_object() && v.object()->cls == types().int_); }
// the builtin range itself, where a typed loop finds the name the program wrote
inline bool is_range_type(Obj v) { return v.is_object() && v.object() == static_cast<Object*>(types().range); }
// Python's % of two machine ints, the divisor nonzero (a range certificate has proved both fit): the divisor's sign
inline std::int64_t py_mod(std::int64_t a, std::int64_t d) {
    const std::int64_t r = a % d;
    return (r != 0 && ((r < 0) != (d < 0))) ? r + d : r;
}
// an exact int plus a machine int within the immediate's range: the immediates' add, else int's own (a big int past 63 bits)
inline Owned int_add_i64(Obj a, std::int64_t b) {
    std::int64_t s;
    if (a.is_small() && !__builtin_add_overflow(a.small_value(), b, &s) && s >= kSmallMin && s <= kSmallMax)
        return Owned::steal(Obj::small(s));
    return binary(BinOp::Add, a, Obj::small(b));
}
Ref inplace(BinOp op, Obj a, Obj b);
Ref unary_neg(Obj a);
Ref unary_pos(Obj a);
Ref unary_invert(Obj a);
Ref compare(CmpOp op, Obj a, Obj b);
bool truth(Obj v);                                           // TO_BOOL
inline bool is_true_obj(Obj b) { return b == Obj::of(TRUE); }          // a bool from truth()
BELLA_HOT_INLINE Ref truth_ref(Obj v) {   // a bool is its own truth (TO_BOOL_BOOL), and nothing runs to say so
    return Ref::steal(is_true_obj(v) || v == Obj::of(FALSE) ? v : boolean(truth(v)));
}
// TO_BOOL whose answer only branches read (the emitter's truths, `_truths` in pipeline/backend/cpp.py): the same question,
// the answer a machine bool and no bool object held for it
BELLA_HOT_INLINE bool truth_here(Obj v) { return is_true_obj(v) || (v != Obj::of(FALSE) && truth(v)); }
// ---- the general code's arithmetic and comparisons (phase 2.5): two immediate ints, two floats in the word, or for the
// arithmetic one of each, here; anything else, and any result that is neither, by the protocol (binary, inplace, compare), from
// the start: nothing has run yet. An exact int or float has no method of the program's to ask, and no in-place slot. In a unit
// compiled with no optimisation, where nothing is inlined, the call alone
#ifdef __OPTIMIZE__
#define BELLA_INLINE [[gnu::always_inline]] inline
#else
#define BELLA_INLINE inline
#endif
bool is_builtin_abs(Obj f);                       // exact native callable, not a lookup by name
// C's pow for a `**` answered in place: the C library's function, called where neither operand is known to the compiler.
// Inlined at a site whose exponent is a literal, `std::pow(x, 2.0)` is written by GCC as `x * x` and `std::pow(x, -1.0)` as
// `1 / x` (at any level), and the library's pow is not always that in the last bit, nor is `x ** 0.5` the square root.
// False where the library set errno or the answer is no normal number: float_pow reads those (float.cpp)
bool pow_plain(double x, double y, double& r);
template <BinOp op, bool augmented = false>
BELLA_INLINE Ref arith(Obj a, Obj b) {
#ifdef __OPTIMIZE__
    if (a.is_small() && b.is_small()) {
        const std::int64_t x = a.small_value(), y = b.small_value();
        std::int64_t r = 0;
        bool here = false;
        if constexpr (op == BinOp::Add) here = !__builtin_add_overflow(x, y, &r);
        else if constexpr (op == BinOp::Sub) here = !__builtin_sub_overflow(x, y, &r);
        else if constexpr (op == BinOp::Mul) here = !__builtin_mul_overflow(x, y, &r);
        else if constexpr (op == BinOp::Mod) {
            if (y > 0) {
                r = py_mod(x, y);
                here = true;
            }
        } else if constexpr (op == BinOp::FloorDiv) {
            if (y > 0) {
                r = (x - py_mod(x, y)) / y;
                here = true;
            }
        }
        if (here && r >= kSmallMin && r <= kSmallMax) [[likely]] return Ref::steal(Obj::small(r));
    } else {
        // two floats in the word, or one and an immediate int: float_add and the others convert the int (CONVERT_TO_DOUBLE,
        // PyLong_AsDouble: exact to 2**53, rounded half to even beyond, which is the conversion of a 64-bit integer here),
        // in the order the operands stand; an exact int's own slot has declined a float before (NotImplemented), with
        // nothing run. `%` and `//` of floats are float_divmod's
        double x = 0.0, y = 0.0;
        bool floats = false;
        if (a.is_float_word()) {
            x = a.word_float();
            if (b.is_float_word()) y = b.word_float(), floats = true;
            else if (b.is_small()) y = static_cast<double>(b.small_value()), floats = true;
        } else if (a.is_small() && b.is_float_word()) {
            x = static_cast<double>(a.small_value()), y = b.word_float(), floats = true;
        }
        if (floats) {
            double r = 0.0;
            bool here = false;
            if constexpr (op == BinOp::Add) r = x + y, here = true;
            else if constexpr (op == BinOp::Sub) r = x - y, here = true;
            else if constexpr (op == BinOp::Mul) r = x * y, here = true;
            else if constexpr (op == BinOp::TrueDiv) {
                if (y != 0.0) r = x / y, here = true;
            } else if constexpr (op == BinOp::Pow) {
                // float_pow past its special cases: a finite base above zero and a finite exponent are C's pow, and its
                // answer where that is a normal number with errno left alone; any other base, exponent or answer is
                // float_pow's own, from the start (a zero, a negative or an infinite base, a NaN, a result out of range)
                if (x > 0.0 && std::isfinite(x) && std::isfinite(y)) here = pow_plain(x, y, r);
            }
            if (here && Obj::float_fits(r)) [[likely]] return Ref::steal(Obj::float_word(r));
        }
    }
#endif
    if constexpr (augmented) return inplace(op, a, b);
    else return binary(op, a, b);
}
// A `for` over a call of `range` written in the statement, counted where it stands (the emitter's counted_range; CPython's
// FOR_ITER_RANGE, without the range object and its iterator, which no program can reach: the one is the call's result on
// the stack until GET_ITER, the other the loop's own). True when the object the name gave is the built-in type itself and
// each argument is an immediate int (an exact int: no bool, no subclass, nothing with __index__), the step not zero: then
// the first value, the step and the number of values, as range_new and compute_range_length give them. The values lie
// between two immediates, so their distance and count fit 64 bits. False, with nothing done, for anything else: the call,
// its conversions and errors and the iterator are the statements' as written. In a unit compiled with no optimisation,
// always the statements
BELLA_INLINE bool range_here([[maybe_unused]] Obj callable, [[maybe_unused]] std::initializer_list<Obj> args,
                             [[maybe_unused]] std::int64_t& at, [[maybe_unused]] std::int64_t& step, [[maybe_unused]] std::int64_t& left) {
#ifdef __OPTIMIZE__
    if (!is_range_type(callable)) return false;
    for (Obj x : args)
        if (!x.is_small()) return false;
    const Obj* v = args.begin();
    std::int64_t first = 0, stop = 0, by = 1;
    if (args.size() == 1) {
        stop = v[0].small_value();
    } else {
        first = v[0].small_value(), stop = v[1].small_value();
        if (args.size() == 3) by = v[2].small_value();
    }
    if (by == 0) return false;                   // validate_step's ValueError is the call's
    std::int64_t n = 0;
    if (by > 0 && first < stop) n = (stop - first - 1) / by + 1;
    else if (by < 0 && first > stop) n = (first - stop - 1) / -by + 1;
    at = first, step = by, left = n;
    return true;
#else
    return false;
#endif
}
// rangeiter_next of such a loop: the end (is_end) when no value is left, else the value, an immediate, and the counter
// moved on. After the last value the counter may stand outside the immediates, and stands inside 64 bits (below 2**63)
BELLA_INLINE Ref range_step(std::int64_t& at, std::int64_t step, std::int64_t& left) {
    if (left == 0) return Ref{};
    --left;
    Ref value = Ref::steal(Obj::small(at));
    at += step;
    return value;
}
Ref getitem(Obj obj, Obj key);
void setitem(Obj obj, Obj key, Obj value);
// o[k] and o[k] = v of an exact list (or tuple) and an immediate int within it (BINARY_OP_SUBSCR_LIST_INT, _TUPLE_INT and
// STORE_SUBSCR_LIST_INT): the item, held, and the one stored over let go of once the new one is there; anything else as getitem
// and setitem
BELLA_INLINE Obj* item_here(Obj o, Obj k, bool tuple_too) {
    if (!k.is_small() || !o.is_object() || has_attributes(o.object())) return nullptr;
    std::vector<Obj>* items = o.object()->kind == Kind::List                 ? &static_cast<List*>(o.object())->items
                              : tuple_too && o.object()->kind == Kind::Tuple ? &static_cast<Tuple*>(o.object())->items
                                                                             : nullptr;
    if (items == nullptr) return nullptr;
    const std::int64_t i = k.small_value(), n = static_cast<std::int64_t>(items->size());
    const std::int64_t at = i < 0 ? i + n : i;
    return at >= 0 && at < n ? items->data() + at : nullptr;
}
BELLA_INLINE Ref subscript(Obj o, Obj k) {
#ifdef __OPTIMIZE__
    if (const Obj* item = item_here(o, k, true); item != nullptr) [[likely]] return Ref::share(*item);
#endif
    return getitem(o, k);
}
// A tail selected by sequence-end. Keep the ordinary path for every operation that can call
// Python, including an index conversion. item_here adjusts a negative immediate once.
BELLA_INLINE Ref list_end(Obj o, Obj k, SeqEnd* end) {
    if (end == nullptr) return subscript(o, k);
    if (const Obj* item = item_here(o, k, true)) [[likely]] return Ref::share(*item);
    if (!k.is_small() || !is_exact_list(o)) return getitem(o, k);
    end->list_miss();
    return Ref{};
}
BELLA_INLINE void store_subscript(Obj o, Obj k, Obj v) {
#ifdef __OPTIMIZE__
    if (Obj* item = item_here(o, k, false); item != nullptr) [[likely]] {
        incref(v);
        decref(std::exchange(*item, v));
        return;
    }
#endif
    setitem(o, k, v);
}
template <CmpOp op, class T>
constexpr bool in_order(T x, T y) {
    if constexpr (op == CmpOp::Lt) return x < y;
    else if constexpr (op == CmpOp::Le) return x <= y;
    else if constexpr (op == CmpOp::Eq) return x == y;
    else if constexpr (op == CmpOp::Ne) return x != y;
    else if constexpr (op == CmpOp::Gt) return x > y;
    else return x >= y;
}
// Two exact strs, `==` or `!=` (COMPARE_OP_STR, unicode_eq): one object, or the same text. A str's own comparison asks
// nothing of the program, and an exact str's type has no other (E-06). `a` and `b` are exact strs (is_exact_str)
BELLA_INLINE bool same_text(Obj a, Obj b) {
    return a == b || static_cast<const Str*>(a.object())->text == static_cast<const Str*>(b.object())->text;
}
template <CmpOp op>
BELLA_INLINE Ref order(Obj a, Obj b) {
#ifdef __OPTIMIZE__
    if (a.is_small() && b.is_small()) return Ref::steal(boolean(in_order<op>(a.small_value(), b.small_value())));
    if (a.is_float_word() && b.is_float_word()) return Ref::steal(boolean(in_order<op>(a.word_float(), b.word_float())));
    if constexpr (op == CmpOp::Eq || op == CmpOp::Ne)
        if (is_exact_str(a) && is_exact_str(b)) return Ref::steal(boolean(same_text(a, b) == (op == CmpOp::Eq)));
#endif
    return compare(op, a, b);
}
// A comparison whose answer only decides a branch (COMPARE_OP, TO_BOOL, POP_JUMP_IF: the emitter's branch_on_order): two
// immediate ints or two floats in the word are in order or not here, and two exact strs equal or not, and that is the
// branch; their answer would be True or False itself, whose truth nothing is asked for. Never one of each (an int against
// a float is compared exactly by the protocol, not as two doubles), and anything else is the comparison, the releases, the
// truth and the test as written, from the start. Review A74's conditions.
template <CmpOp op>
BELLA_INLINE bool order_here([[maybe_unused]] Obj a, [[maybe_unused]] Obj b, [[maybe_unused]] bool& answer) {
#ifdef __OPTIMIZE__
    if (a.is_small() && b.is_small()) { answer = in_order<op>(a.small_value(), b.small_value()); return true; }
    if (a.is_float_word() && b.is_float_word()) { answer = in_order<op>(a.word_float(), b.word_float()); return true; }
    if constexpr (op == CmpOp::Eq || op == CmpOp::Ne)
        if (is_exact_str(a) && is_exact_str(b)) { answer = same_text(a, b) == (op == CmpOp::Eq); return true; }
#endif
    return false;
}
// IS_OP where it stands (the emitter's branch_on_order, and an identity's value): the two words, which is what compare()
// answers for CmpOp::Is after a look at the native stack that IS_OP does not take; nothing is asked of either object
BELLA_INLINE bool is_here(Obj a, Obj b) { return a == b; }
// CONTAINS_OP of two exact strs where it stands: PyUnicode_Contains, here a search of the UTF-8 text (str_contains), which
// runs nothing of the program's, makes no object and raises nothing (an exact str's type has no __contains__ but its own,
// E-06; a subclass's instance is no exact str, whatever its class has). `negate`: `not in`. Anything else, and every pair
// in a unit compiled with no optimisation, is the comparison, the releases, the truth and the test as written, from the
// start
template <bool negate>
BELLA_INLINE bool in_here([[maybe_unused]] Obj item, [[maybe_unused]] Obj container, [[maybe_unused]] bool& answer) {
#ifdef __OPTIMIZE__
    if (is_exact_str(item) && is_exact_str(container)) { answer = str_contains(container, item) != negate; return true; }
#endif
    return false;
}
inline bool is_true(const Ref& b) { return is_true_obj(b.get()); }
BELLA_HOT_INLINE bool test(Ref& b) {      // an If consumes its test
    bool v = is_true(b);
    b = Ref{};
    return v;
}
// ---- typed bodies, continued (C4's fib; docs/typed-slice.md): comparisons and arithmetic with the immediates' path first ----
// two exact ints compared (COMPARE_OP then TO_BOOL: int's comparison gives a bool and runs nothing of the program's)
inline bool int_compare(CmpOp op, Obj a, Obj b) {
    if (a.is_small() && b.is_small()) {
        const std::int64_t x = a.small_value(), y = b.small_value();
        switch (op) {
            case CmpOp::Lt: return x < y;
            case CmpOp::Le: return x <= y;
            case CmpOp::Eq: return x == y;
            case CmpOp::Ne: return x != y;
            case CmpOp::Gt: return x > y;
            case CmpOp::Ge: return x >= y;
            default: break;
        }
    }
    return is_true_obj(compare(op, a, b).get());
}
// a + b, a - b: the immediates' when both are immediates and the result is one, else the protocol's (BINARY_OP, or its in-place
// form for an augmented assignment), whatever the operands are: so exact for any two objects
inline Owned add_fast(Obj a, Obj b, bool inplace_ = false) {
    std::int64_t s;
    if (a.is_small() && b.is_small() && !__builtin_add_overflow(a.small_value(), b.small_value(), &s) && s >= kSmallMin && s <= kSmallMax)
        return Owned::steal(Obj::small(s));
    return inplace_ ? inplace(BinOp::Add, a, b) : binary(BinOp::Add, a, b);
}
inline Owned sub_fast(Obj a, Obj b, bool inplace_ = false) {
    std::int64_t s;
    if (a.is_small() && b.is_small() && !__builtin_sub_overflow(a.small_value(), b.small_value(), &s) && s >= kSmallMin && s <= kSmallMax)
        return Owned::steal(Obj::small(s));
    return inplace_ ? inplace(BinOp::Sub, a, b) : binary(BinOp::Sub, a, b);
}
// a function object whose code is `code` (a direct call's guard: the name still holds a function of that code; a function
// cannot be subclassed. Installing a generator code copy makes the guard miss until the original is restored.)
inline bool is_function_of(Obj v, const Code* code) {
    return v.is_object() && v.object()->kind == Kind::PyFunction && static_cast<const PyFunction*>(v.object())->code == code;
}
inline PyFunction* as_function(Obj v) { return static_cast<PyFunction*>(v.object()); }
// a body run on a new segment when the stack it runs on is short (on_new_segment's, for a typed body's direct entry)
template <class F>
inline Ref on_new_segment_with(F& f) {
    return run_on_segment([](void* c) -> Ref { return Ref::steal((*static_cast<F*>(c))().release()); }, &f);
}
Ref getattr(Obj obj, const Str* name);
// LOAD_ATTR at a place of the program's: the lookup an instance's attribute takes is kept in the place's inline cache (refmodel
// Site, CacheEntry; design section 3), valid while the class's version is the same; anything else as getattr (Question 82)
Ref getattr_site(Obj obj, const Str* name, Site* site);       // the read at a site, whatever the object (ops.cpp)
// A read whose site's first entry answers with the object's own field (LOAD_ATTR_INSTANCE_VALUE; phase 2.5, review A74): for
// an instance of a program's class, object.hpp's field_at_site, which is plan_cached's Field case and execute's answer with
// nothing between. The version names the class and its bases' state, __getattr__ among it, and an entry is learned only by the
// read below, after what that asks of the class first (a class of its own __getattribute__ is [P2+] and never made). The
// lockstep test holds field_at_site to the generic plan at every hit (plan_at, checking); a compiled program never checks.
// Anything else: the read below, from the start
#ifdef __OPTIMIZE__
#define BELLA_AT_SITE [[gnu::always_inline]] inline
#else
#define BELLA_AT_SITE inline
#endif
BELLA_AT_SITE Ref getattr(Obj obj, const Str* name, Site* site) {
#ifdef __OPTIMIZE__
    if (site != nullptr && obj.is_object() && obj.object()->kind == Kind::Instance) [[likely]]
        if (const Obj* c = field_at_site(static_cast<Instance*>(obj.object()), name, *site); c != nullptr) [[likely]] {
            ++site->hits;
            return Ref::share(*c);
        }
#endif
    return getattr_site(obj, name, site);
}
// LOAD_ATTR's method form (_PyObject_GetMethod; phase 2's C4, refmodel Runtime.load_method): the callable, `owner` kept as the
// object to give it first when it is a function the object's class has (no bound method is made), else let go of once the
// attribute is read, as LOAD_ATTR lets go of the owner. A type whose tp_getattro is its own (a class, a module, super, a bound
// method, a class with __getattr__) reads the attribute as getattr does. An AttributeError a descriptor raises keeps no name and
// object unless the type's own lookup gave them; "no attribute" has both (C-3-102)
Ref load_method(Ref& owner, const Str* name, Site* site);
// the inline cache of the place it is written, made at its first use and never let go of (a program's sites live as long as
// the program; their entries hold no reference, a class version naming each). A site's own code is a load and a test: its
// slot is a pointer constant-initialised to null and filled out of line, with no guard of a function's static, which would
// cost each site 70 to 100 bytes more (2026-12-10, a store's site: 343 bytes a site at -O0 and 234 at -O1 with the guard and
// the construction inline; 26 and 62 now). The guard would protect nothing: the runtime is single-threaded (threads are
// [P2+]) and a site's entries are not synchronised either; the threads milestone decides every cache's, this slot's with
// them. A GNU statement expression, so that a site in a unit compiled at -O0 (the library's) is no function of its own; the
// emitter writes it only in a function's body, where one is allowed.
namespace detail { [[gnu::cold]] Site* new_site(Site*& slot); }
#define BELLA_SITE() ({ static constinit ::bella::Site* bella_site = nullptr; bella_site != nullptr ? bella_site : ::bella::detail::new_site(bella_site); })
// A built-in type's own field (RL-507; object.hpp's state_get): what a prelude unit's `self._name` is, for the names the
// prelude's classes declare as slots. An object whose type keeps a field under the name gives the field, with no lookup and
// no hook of any class; any other object is asked as getattr, setattr and delattr ask it.
Ref state_get(Obj obj, const Str* name);
// a method call's load of a prelude's own field (the emitter's GetAttr.method): the field, read as state_get reads it, and the
// object let go of as LOAD_ATTR lets go of the owner; what it gives is called as it is
inline Ref state_get_load(Ref& owner, const Str* name) {
    Ref out = state_get(owner.get(), name);
    owner = Ref{};
    return out;
}
Ref optional_state(Obj obj, const Str* name);                // Unset when the field holds nothing
void state_set(Obj obj, const Str* name, Obj value);
void state_del(Obj obj, const Str* name);
void check_member_store(const SlotDescriptor* d, Obj value);  // a member's own refusals: Py_READONLY, Py_T_BOOL; Unset: a delete
void check_member_applies(const SlotDescriptor* d, Obj obj);  // descr_check: a TypeError for an object of no class of the member's
void refuse_readonly_member(Obj obj, const Str* name, Obj value);   // the same, for the member a name finds
Ref i_held_once(Obj, Args a);                               // (obj, name): nothing but the field holds its value
Ref i_tuple_set(Obj, Args a);                               // (tuple, i, value): PyTuple_SET_ITEM and the old item let go
Ref i_bella_state_get(Obj, Args a);                          // (obj, name), where the name is a value
Ref i_bella_state_set(Obj, Args a);                          // (obj, name, value)
void setattr_site(Obj obj, const Str* name, Obj value, Site* site);   // the store at a site, or at none (ops.cpp; C-3-105)
// A store the same way (STORE_ATTR_INSTANCE_VALUE): store_cached's test, for a field that holds a value already. The first
// store of a name joins the class's keys and the object's order, and is the store's below. The old value is let go of after the
// new one is in its place, and the entry is not read again: a finaliser may change the class
BELLA_AT_SITE void setattr(Obj obj, const Str* name, Obj value, Site* site = nullptr) {
#ifdef __OPTIMIZE__
    if (site != nullptr && obj.is_object() && obj.object()->kind == Kind::Instance) [[likely]]
        if (Obj* c = store_field_at_site(static_cast<Instance*>(obj.object()), name, *site); c != nullptr) [[likely]] {
            ++site->hits;
            incref(value);
            decref(std::exchange(*c, value));
            return;
        }
#endif
    setattr_site(obj, name, value, site);
}
void delattr(Obj obj, const Str* name);
Ref getitem(Obj obj, Obj key);
void setitem(Obj obj, Obj key, Obj value);
void delitem(Obj obj, Obj key);
Ref iter(Obj obj);                                           // GET_ITER
Ref for_next(Obj it);                                        // FOR_ITER: Unset at the end, a StopIteration taken as the end
// tp_iternext: the item; Unset at a clean end; an error raised as the iterator raised it, a StopIteration of a __next__ of the
// program's among them (PyIter_Next's NULL with or without an error set). zip, map and enumerate pass on their iterators' ends
// so, and next() shows the StopIteration that ended them; a C++ iterator's end throws nothing
Ref sequence_item(Obj seq, std::int64_t index, SeqEnd* end = nullptr);             // PySequence_GetItem, no class subscription
struct IterNext {
    Ref (*native)(Obj);
    Obj written{};                                           // __next__ wrapper owned by an immutable prelude type
    Ref operator()(Obj it) const;
    Ref advance(Obj it) const;                               // as for_next, with this saved slot
};
IterNext iternext_slot(Obj it);                             // save tp_iternext for a loop within a single call
Ref iternext(Obj it);
Ref own_iternext(Obj it);                                    // native tp_iternext (iterating.cpp)
inline bool own_iternext_kind(Kind k) {
    return k == Kind::CallableIterator || k == Kind::Reversed || k == Kind::Enumerate || k == Kind::Zip || k == Kind::Map || k == Kind::Filter ||
           k == Kind::Product || k == Kind::Permutations || k == Kind::Combinations || k == Kind::Chain || k == Kind::Pairwise || k == Kind::FilterFalse ||
           k == Kind::IOBase || k == Kind::StringIO ||
           k == Kind::FileIO || k == Kind::Buffered || k == Kind::BufferedRWPair || k == Kind::TextIO;
}
Ref iobase_iter(Obj self);                       // iobase_iter: the closed check, then the object itself (io.cpp)
Ref buffered_kind_iternext(Obj it);              // a buffered object's tp_iternext: the reader's and the random's own, the writer's iobase's
Ref textio_iternext(Obj self);                   // textiowrapper_iternext: its own readline, or a subclass's
ClassObject* buffered_type_of(const ClassObject* c);   // the nearest of BufferedReader, BufferedWriter, BufferedRandom in the MRO
Object* allocate_instance(ClassObject* c);       // tp_alloc of a class of the program's or a prelude's: an object of its base's kind

// ---- a typed body's attribute sites (phase 2, the methods row; Question 87): CPython's LOAD_ATTR_INSTANCE_VALUE,
// STORE_ATTR_INSTANCE_VALUE and LOAD_ATTR_METHOD_WITH_VALUES. The site's first entry is asked inline for an object of a
// program's class (Kind::Instance) whose class has the entry's version, as plan_cached and store_cached ask it, the cell at the
// entry's place; anything else is the generic operation at the same site, which learns. A build with BELLA_CHECK_SITE_HITS
// makes the generic plan at every hit and stops on a difference ----
namespace detail {
[[gnu::always_inline]] inline const CacheEntry* first_entry(const Site* s, const Instance* i, const Str* name) {
    if (s->entries.empty()) return nullptr;
    const CacheEntry& e = s->entries.front();
    if (e.version != i->cls->version || e.name != name) return nullptr;
    // found's class is read only now, after the version matched: the class still owns found
    if (e.found_version != NO_VERSION && e.found.object()->cls->version != e.found_version) return nullptr;
    return &e;
}
void check_field_hit(Instance* i, const Str* name, Obj value);            // BELLA_CHECK_SITE_HITS: the generic plan's value
void check_store_hit(Instance* i, const Str* name, const CacheEntry& e);  // the class allows the entry's store now
void check_method_hit(Instance* i, const Str* name, Obj function);        // the method form finds the function
void store_first(Instance* i, const Str* name, Obj& cell, Obj value);     // a field's first store: the keys and the order too
}  // namespace detail
// `o.name` (LOAD_ATTR): a promoted field the object holds, read where the entry says; else getattr at the site
[[gnu::always_inline]] inline Owned attr_at(Obj o, const Str* name, Site* s) {
    if (o.is_object() && o.object()->kind == Kind::Instance) {
        auto* i = static_cast<Instance*>(o.object());
        if (const CacheEntry* e = detail::first_entry(s, i, name); e != nullptr && e->kind == Plan::Field && !i->exposed()) {
            const Obj v = i->cell(static_cast<std::size_t>(e->place));
            if (!v.is_unset()) {
#ifdef BELLA_CHECK_SITE_HITS
                detail::check_field_hit(i, name, v);
#endif
                return Owned::share(v);
            }
        }
    }
    return Owned(getattr(o, name, s));
}
// `o.name = v` (STORE_ATTR): into the promoted field the entry names, the new value kept before the old one is let go of, as
// every store; else setattr at the site
[[gnu::always_inline]] inline void set_attr_at(Obj o, const Str* name, Obj v, Site* s) {
    if (o.is_object() && o.object()->kind == Kind::Instance) {
        auto* i = static_cast<Instance*>(o.object());
        if (const CacheEntry* e = detail::first_entry(s, i, name);
            e != nullptr && e->kind == Plan::StoreField && !(i->flags & (DICT_EXPOSED | DICT_DROPPED))) {
#ifdef BELLA_CHECK_SITE_HITS
            detail::check_store_hit(i, name, *e);
#endif
            Obj& cell = i->cell(static_cast<std::size_t>(e->place));
            if (cell.is_unset()) return detail::store_first(i, name, cell, v);
            incref(v);
            const Obj old = std::exchange(cell, v);
            decref(old);
            return;
        }
    }
    setattr(o, name, v, s);
}
// LOAD_ATTR's method form on an object of a program's class: the function of `code` the class has under the name, when the
// object holds nothing of it and the class has no __getattr__ (the method form, with no bound method made); null otherwise,
// and the caller loads it generically (load_method) at the same site
[[gnu::always_inline]] inline PyFunction* method_at(Obj o, const Str* name, Site* s, const Code* code) {
    if (!o.is_object() || o.object()->kind != Kind::Instance) return nullptr;
    auto* i = static_cast<Instance*>(o.object());
    const CacheEntry* e = detail::first_entry(s, i, name);
    if (e == nullptr || e->kind != Plan::NonDataDescriptor || (i->flags & (DICT_EXPOSED | DICT_DROPPED)) || i->dict != nullptr) return nullptr;
    if (e->place >= 0 && !i->cell(static_cast<std::size_t>(e->place)).is_unset()) return nullptr;
    if (!is_function_of(e->found, code) || !detail::hook_of(i->cls).is_unset()) return nullptr;
#ifdef BELLA_CHECK_SITE_HITS
    detail::check_method_hit(i, name, e->found);
#endif
    return as_function(e->found);
}
// the generic method load of a typed body (load_method with an rt::Owned owner, which it may empty)
inline Owned load_method_owned(Owned& owner, const Str* name, Site* s) {
    Ref r = Ref::steal(owner.release());
    Ref out = load_method(r, name, s);
    owner = Owned(std::move(r));
    return Owned(std::move(out));
}
// A class's call entered directly (CALL_ALLOC_AND_ENTER_INIT): the class's __init__ when it is a function of `code` its
// entry names (init_entry_use, as type_call asks) and the class's metaclass is `type` itself; null otherwise, for the generic
// call (types.cpp)
PyFunction* init_function(Obj callable, const Code* code);
[[noreturn]] void init_not_none(Obj result);       // enter_init's TypeError: __init__ gave something other than None
// The instance made and `body`, __init__'s typed body, entered with it and the arguments, which the call keeps holding until it
// returns (the generic call's, D-45): the function held for the call and let go of before the result is asked; an __init__ that
// returns anything but None is a TypeError; an error lets go of the instance after the function and the result (enter_init)
template <class... A>
inline Owned construct_direct(Obj cls, PyFunction* init, Owned (*body)(PyFunction*, Obj, A...), A... args) {
    Owned obj = Owned(own(allocate_instance(static_cast<ClassObject*>(cls.object()))));
    Owned result;
    {
        Owned hold = Owned::share(Obj::of(init));
        result = body(init, Owned::share(obj.get()).release(), Owned::share(args).release()...);
    }
    if (result.get() != None()) init_not_none(result.get());
    return obj;
}
Ref sequence_tuple(Obj v);                                   // PySequence_Tuple, with its order of letting go when the iterator fails
// PyIter_Next in a loop of the C's: the item before is let go of before the next is asked for, where a `v = for_next(it)` in
// a loop's step would keep it across the call (review A35, RL-782's class)
inline Ref next_after(Ref& before, Obj it) {
    before = Ref{};
    return for_next(it);
}
inline bool is_end(const Ref& v) { return v.get().is_unset(); }
void unpack(Obj value, std::span<Ref> targets, int star);    // UNPACK_SEQUENCE / UNPACK_EX
// CALL. A Python function's entry is called here, where the call is: a call of one takes no frame of the runtime's (Question
// 70's third cost item; it took two, 384 bytes), and a bound method's one, invoke_method's, which puts self before the
// arguments. Any other callable goes through invoke_other (call.cpp)
Ref invoke_other(Obj f, Args a);
Ref invoke_method(Method* m, Args a);
inline Ref invoke(Obj f, Args a) {                           // any callable
    if (f.is_object()) [[likely]] {
        Object* o = f.object();
        if (o->kind == Kind::PyFunction) {
            auto* fn = static_cast<PyFunction*>(o);
            return fn->entry(fn, a);
        }
        if (o->kind == Kind::Method) return invoke_method(static_cast<Method*>(o), a);
    }
    return invoke_other(f, a);
}
inline Ref invoke(Obj f, std::initializer_list<Obj> pos) { return invoke(f, Args{pos.begin(), pos.size(), nullptr, 0}); }
// a call with keywords as the compiled program makes it: the positional arguments, then the keywords' values, in one list
inline Ref invoke_kw(Obj f, std::initializer_list<Obj> args, std::initializer_list<const Str*> names) {
    return invoke(f, Args{args.begin(), args.size() - names.size(), names.begin(), names.size()});
}
// A call that hands temporaries over (Question 30): the arguments marked in `mask` carry the count the caller held, which a
// Python function's binding takes; what is still marked when the call returns or raises is let go of here, the last first,
// as CPython's CALL drops what the callee did not take
struct Handed {
    const Obj* data;
    std::size_t n;
    Handover handover;
    Obj f;                                       // the callable, when it was handed over: it goes after the arguments
    ~Handed() {
        for (std::size_t i = n; i-- > 0;)
            if ((handover.mask >> i) & 1u) decref(data[i]);
        if (handover.callable) decref(f);
    }
};
// callable: the caller handed over its count of f too (Call.moved's -1), which a bound method nothing else holds gives up to
// its function's frame as self (CPython's method form); any other callable goes after the arguments, as CALL drops it
inline Ref invoke_moving(Obj f, std::initializer_list<Obj> args, std::uint64_t mask, bool callable = false) {
    Handed handed{args.begin(), args.size(), {mask, {}, nullptr, callable}, f};
    return invoke(f, Args{args.begin(), args.size(), nullptr, 0, &handed.handover});
}
// CPython's specialised calls a loop region makes directly where their guard holds, the generic call otherwise (Question 89's
// 1 B; pipeline/l4/lower.py): each is the call invoke_other ends in for that callable, and the arguments stay the caller's,
// which lets go of the moved ones after it, the last first, then the callable (Handed's order).
// CALL_STR_1: str of one argument, PyObject_Str (invoke_other's case for the str type)
inline bool is_str_type(Obj f) { return f == Obj::of(types().str); }
inline Ref str_call_1(Obj v) { return no_memory_as_error([&] { return str_of(v); }); }
// CALL_BUILTIN_O, CALL_BUILTIN_FAST: a built-in that is no unbound method descriptor, called with its own self (call_builtin)
inline bool is_builtin_call(Obj f) {
    if (!is_kind(f, Kind::Builtin)) return false;
    auto* b = static_cast<Builtin*>(f.object());
    return !(b->self.is_unset() && b->binding != Binding::Function);
}
inline Ref call_builtin_with(Obj f, std::initializer_list<Obj> args) {
    auto* b = static_cast<Builtin*>(f.object());
    return call_builtin(b, b->self, Args{args.begin(), args.size(), nullptr, 0});
}
inline Ref invoke_kw_moving(Obj f, std::initializer_list<Obj> args, std::initializer_list<const Str*> names, std::uint64_t mask,
                            bool callable = false) {
    Handed handed{args.begin(), args.size(), {mask, {}, nullptr, callable}, f};
    return invoke(f, Args{args.begin(), args.size() - names.size(), names.begin(), names.size(), &handed.handover});
}
Ref invoke_kw(Obj f, std::initializer_list<Obj> pos, std::initializer_list<const Str*> names,
            std::initializer_list<Obj> values);
// CALL after load_method: the first of the arguments is the object it kept, given first, or Unset when what it found is called
// as it is (the mask's first place is the object's, and goes with it)
inline Ref invoke_method_moving(Obj f, std::initializer_list<Obj> args, std::uint64_t mask, bool callable = false) {
    const Obj* data = args.begin();
    std::size_t n = args.size();
    if (data->is_unset()) {
        ++data;
        --n;
        mask >>= 1;
    }
    Handed handed{data, n, {mask, {}, nullptr, callable}, f};
    return invoke(f, Args{data, n, nullptr, 0, &handed.handover});
}
inline Ref invoke_kw_method_moving(Obj f, std::initializer_list<Obj> args, std::initializer_list<const Str*> names,
                                   std::uint64_t mask, bool callable = false) {
    const Obj* data = args.begin();
    std::size_t n = args.size();
    if (data->is_unset()) {
        ++data;
        --n;
        mask >>= 1;
    }
    Handed handed{data, n, {mask, {}, nullptr, callable}, f};
    return invoke(f, Args{data, n - names.size(), names.begin(), names.size(), &handed.handover});
}
// CALL_FUNCTION_EX; kwargs Unset for none. handed: bit 0 when the caller handed over its count of args (the tuple), bit 1 of
// kwargs (the dict), which a Python function's binding lets go of once it has its arguments, else the call when it returns
Ref call_ex(Obj f, Obj args, Obj kwargs, unsigned handed = 0);
// The tuple a starred call handed a callable written in C as itself, when `items` (n of them) are its items one for one:
// the keepers' (BaseException_new's args, a prelude's through _star_tuple); null otherwise
const Tuple* star_tuple_of(const Args& a, const Obj* items, std::size_t n);
Ref i_star_tuple(Obj, Args a);                   // _star_tuple(args, start): every prelude's (call.cpp)
Ref runtime_call(const char* intrinsic, Obj ns, Module* m, std::initializer_list<Obj> args,
                 std::initializer_list<const Str*> kwnames = {}, std::initializer_list<Obj> kwvalues = {});
// An intrinsic L2 calls by name that needs no namespace, found once for its site (D8, 2026-12-06): what the runtime's table of
// intrinsics or the builtins' copy holds under the name never changes once found there (an intrinsic is registered once; the
// copy is made before the program runs and not written again), so the site keeps it; one found in the live builtins, before
// the copy is made, is looked up again at the next call.
struct IntrinsicSite {
    Obj value;                                   // Unset until found in one of the two
};
// the site itself a static of the place, constant-initialised and never destroyed: no guard, no allocation, no code but its
// address (as BELLA_SITE, a statement expression written only in a function's body)
static_assert(std::is_trivially_destructible_v<IntrinsicSite>);
#define BELLA_INTRINSIC() ({ static constinit ::bella::IntrinsicSite bella_intrinsic; &bella_intrinsic; })
Ref intrinsic_call(IntrinsicSite* site, const char* intrinsic, std::initializer_list<Obj> args,
                   std::initializer_list<const Str*> kwnames = {}, std::initializer_list<Obj> kwvalues = {});
Ref build_slice(Obj start, Obj stop, Obj step);  // BUILD_SLICE, PySlice_New: what `x[a:b:c]` makes, with no call of the type
// A temporary let go of whose object the container just made or appended to holds (G.Release.held)
inline void release_held(Ref& t) {
    Obj v = t.release();
    if (v.is_object()) release_held(v.object());
}
Ref build_list(std::initializer_list<Obj> items);
Ref build_tuple(std::initializer_list<Obj> items);
Ref build_map(std::initializer_list<Obj> keys, std::initializer_list<Obj> values);
// The same for a display whose keys are distinct exact str constants: the table it makes is the same at every run, so its place
// keeps the hashes and the index slots from the second run on (a display that runs once keeps nothing), and the next runs copy
// them: no key is hashed, compared or looked for (Question 95's K). The place holds no object; a dict gets slots of its own
struct DictShape {
    struct Table {
        std::vector<std::int64_t> hashes, indices;
    };
    const Table* table = nullptr;                // never freed: the place lives as long as the program
    bool ran = false;
};
static_assert(std::is_trivially_destructible_v<DictShape>);
#define BELLA_DICT_SHAPE() ({ static constinit ::bella::DictShape bella_dict_shape; &bella_dict_shape; })
Ref build_map_at(DictShape* shape, std::initializer_list<Obj> keys, std::initializer_list<Obj> values);
Ref build_set(std::initializer_list<Obj> items);
void dict_update(Obj target, Obj mapping);                   // DICT_UPDATE ({**m})
void dict_merge(Obj target, Obj mapping, Obj func);          // DICT_MERGE (f(**m)): duplicates fail
void set_add(Obj set, Obj key);                              // takes a new count
void set_add_hashed(Obj set, Obj key, std::int64_t hash);   // a key's stored hash
void set_update(Obj set, Obj iterable);
bool set_contains(SetObject* s, Obj key);
bool set_contains_hashed(SetObject* s, Obj key, std::int64_t hash);
bool set_contains_by(SetObject* s, std::int64_t hash, const std::function<bool(Obj)>& eq);   // a look-up by a key not made (_abc's)
bool set_discard(SetObject* s, Obj key);
void set_clear(SetObject* s);                    // set_clear_internal: PySet_Clear
Ref set_binary(BinOp op, Obj a, Obj b);                      // | & - ^ of sets and frozensets, else NotImplemented
Ref set_inplace(BinOp op, Obj a, Obj b);                     // |= &= -= ^= of a set
Ref dictview_binary(BinOp op, Obj a, Obj b);                 // - & | ^ with a dict keys or items view on either side: a set
Ref dictview_compare(CmpOp op, Obj self, Obj other);         // a view against a set or a view, else NotImplemented
Ref dictview_isdisjoint_m(Obj self, Args a);                 // dict_keys.isdisjoint, dict_items.isdisjoint
bool set_like_view(Obj v);
const char* binop_dunder(BinOp op, bool reflected);   // "__or__", "__ror__": the slot wrappers' names                                   // a keys or items view (dict_values has no set operations)
Ref set_compare(CmpOp op, Obj a, Obj b);                     // equality, subset and superset
void init_sets();
void list_append(Obj list, Obj value);
// CALL_LIST_APPEND: an exact list's append, with no method load (list's type is immutable, and its append list_append_m)
inline Ref list_append_call(Obj list, Obj value) {
    return no_memory_as_error([&] { list_append(list, value); return none_ref(); });
}
void list_extend(Obj list, Obj value);
Ref list_to_tuple(Obj list);
Ref make_cell(Obj value = Obj{});

// MAKE_FUNCTION: the function object for a code object, with its defaults and closure cells
Ref make_function(const Code& code, Ref (*entry)(PyFunction*, Args), Module* m, Obj defaults,
                  Obj kwdefaults, std::initializer_list<Obj> closure, Obj annotate);
// Binds a call's arguments into the frame's parameter slots as CPython does (TypeError otherwise).
void bind(PyFunction* fn, Args args, std::initializer_list<Ref*> params);
// A call that gives a function exactly its positional parameters, where the function has no other kind: the emitter writes
// this for a function CPython runs in a frame of its own (Code::shown) with no *args, no **kwargs and no keyword-only
// parameter, `params` being all of them. initialize_locals' first loop is then the whole binding: each parameter takes its
// argument, with the caller's count where the call handed it over (Handover::mask, taken and cleared as `bind` does), else a
// new one. No keyword is looked for, nothing is surplus, no default is asked for and nothing can be raised. A call with a
// keyword, with another number of positional arguments, or a starred one whose tuple or dict was handed over (they go once
// the frame has its arguments) is `bind`'s from the start: nothing has run. In a unit compiled with no optimisation, `bind`
BELLA_INLINE void bind_here(PyFunction* fn, Args args, std::initializer_list<Ref*> params) {
#ifdef __OPTIMIZE__
    Handover* const handed = args.handed;
    if (args.npos == params.size() && args.nkw == 0 && params.size() <= 64 &&
        (handed == nullptr || (handed->after[0].is_unset() && handed->after[1].is_unset()))) [[likely]] {
        const std::uint64_t mine = handed != nullptr ? std::exchange(handed->mask, 0) : 0;
        std::size_t i = 0;
        for (Ref* slot : params) {
            *slot = ((mine >> i) & 1u) ? Ref::steal(args.data[i]) : Ref::share(args.data[i]);
            ++i;
        }
        return;
    }
#endif
    bind(fn, args, params);
}

// ---- classes and special methods (runtime/src/types.cpp) ----
void init_types();                                           // the builtin types' attributes
void init_super();                                           // super's methods and members (super.cpp)
Ref super_getattr(Obj su, const Str* name);                  // super_getattro
Ref super_call(Args a);                                      // super(...): super_vectorcall
Ref zero_argument_super(Obj super_name, Obj class_cell, Obj first);   // the `super` intrinsic
Obj type_lookup(ClassObject* c, const Str* name);            // _PyType_Lookup: borrowed, Unset if absent
inline bool has_sq_item(Obj v) { return !type_of(v)->mapping_getitem && !type_lookup(type_of(v), BELLA_NAME("__getitem__")).is_unset(); }   // what iter() may fall back on
bool is_subclass(ClassObject* c, ClassObject* base);
bool isinstance(Obj v, ClassObject* c);
// A special method of v's type called with v first; Unset Ref (and *found false) when the type has none.
Ref call_special(Obj v, const char* name, std::initializer_list<Obj> args, bool* found = nullptr, SeqEnd* end = nullptr);
Ref call_as_method(Obj f, Obj self, std::span<const Obj> rest, SeqEnd* end = nullptr);   // what a type has under a name, called as a method of self
Ref descr_get(Obj found, Obj obj, Obj type);                 // type(found).__get__(found, obj, type)
// The same for what a type has under a special name: held while it is bound and let go of before what came of it is called
// (lookup_maybe_method, _PyObject_LookupSpecial), as a descriptor that takes itself off its class shows (C-3-113)
Ref bind_found(Obj found, Obj obj, Obj type);
// A name CPython has and the runtime lacks yet is refused (bella::NotImplemented), never answered
// with AttributeError or NameError (runtime/src/cpython_names.inc, tools/cpython_names.py): an
// attribute of a built-in class in the MRO, of a class's metatype, of sys or builtins; a global.
void refuse_absent_attribute(Obj obj, const Str* name);
void refuse_absent_store(const Module* m, const Str* name);   // a store to a name of CPython's import system the runtime's lacks
// a store or delete of a name the runtime's classes lack where CPython's built-in base has a data
// descriptor (a member or getset: StopIteration.value): CPython sets the field, never the __dict__
void refuse_absent_data_descriptor(Obj obj, const Str* name);
void refuse_absent_global(const Module* m, const Str* name);
// An operator CPython handles for these operands' types (the table's binop, iop and cmp entries)
// and the runtime does not: refused rather than answered with a TypeError CPython would not raise.
void refuse_unimplemented_operator(const char* scope, Obj a, const std::string& sym, Obj b);
void dict_update_arg(Obj target, Obj arg);                   // dict.update's argument: a mapping or pairs
bool dict_equal(Dict* a, Dict* b);                           // dict == dict: may run __eq__
// What CPython keeps as `owner.name` (its kind: "wrapper_descriptor", "method_descriptor", ...),
// or "" when CPython's type has no such attribute.
std::string_view cpython_attribute_kind(const ClassObject* owner, std::string_view name);
// why the runtime leaves out a name of CPython's: the entry or exclusion that names it (call.cpp's ABSENT_BY_ENTRY), else "not yet"
std::string_view absent_why(std::string_view scope, std::string_view name);
// A special method's argument count, worded as CPython words it for the receiver's type.
void dunder_args(Obj self, Args a, const char* name, std::size_t n);
// The prelude's builtins look like CPython's (docs/emitter.md section 1): an exported function is
// a builtin_function_or_method, never bound as a method; an exported class is immutable.
bool presents_as_builtin(Obj f);
void module_started(Module* m);
Dict* import_builtins_of(const Module* m);       // where an import looks __import__ up (core.cpp, RL-1167)                 // a module body's first act: its __name__ kept (call.cpp, RL-1165)
void mark_cmethods(ClassObject* c);             // the class's METH_METHOD methods bind as builtin_method (types.cpp, RL-1178)
bool is_callable(Obj v);                         // PyCallable_Check
bool immutable_type(const ClassObject* c);
std::string module_text(const ClassObject* c);               // a class's module as text: its dict's entry, or a static type's tp_name's
bool c_type(const ClassObject* c);                           // a type of CPython's: static, or one the prelude presents
void note_prelude_class(const ClassObject* c);    // a class the prelude writes in Python for one CPython has in C
void allocated_state(const ClassObject* cls, Obj made);   // what tp_alloc leaves in a C type's struct: the classes' __alloc__, base first
// type(v) and v.__class__: the runtime refuses an object it cannot present as CPython's yet (a
// slot wrapper, which it holds as a method descriptor).
ClassObject* observed_type(Obj v);
// PyNumber_AsSsize_t(v, overflow): int, bool, __index__; beyond 64 bits it raises that exception
std::int64_t index_value(Obj v, const char* overflow = "OverflowError");
// a clinic's argument: Py_ssize_t and int, whose OverflowError words it their own way (_PyNumber_Index, PyLong_AsSsize_t, PyLong_AsInt)
std::int64_t ssize_state(Obj v);                             // PyLong_AsSsize_t: accepts only an int
std::int64_t ssize_arg(Obj v);
int c_int_arg(Obj v);
std::int64_t length_value(Obj v);                            // a __len__ result as len() and truth take it
Ref type_call(ClassObject* cls, Args a);                     // calling a class: __new__, then __init__
Ref type_getattr(ClassObject* cls, const Str* name, bool suppress = false);   // type_getattro; suppress: Unset when absent
void type_setattr(ClassObject* cls, const Str* name, Obj value);
bool real_isinstance(Obj inst, Obj cls);                     // _PyObject_RealIsInstance (type.__instancecheck__)
bool real_issubclass(Obj derived, Obj cls);                  // recursive_issubclass (type.__subclasscheck__)
void type_delattr(ClassObject* cls, const Str* name);
Ref generic_getattr(Obj obj, const Str* name, bool suppress = false);   // PyObject_GenericGetAttr, non-instances; the same
[[noreturn]] void raise_attribute_error(Obj obj, const Str* name, const std::string& message);
[[noreturn]] void raise_delete_failed(Obj obj, const Str* name, const std::string& what);
[[noreturn]] void raise_set_failed(Obj obj, const Str* name, const std::string& what);
Ref load_classdict(Obj mapping, Module* m, const Str* name); // LOAD_FROM_DICT_OR_GLOBALS
Ref load_classdict_free(Obj mapping, const Str* name, const Ref& cell, const char* text);
Obj cell_contents(const Ref& cell);                          // borrowed; Unset when empty
Ref mapping_get(Obj mapping, Obj key);                       // a namespace mapping's item, Unset if absent
void mapping_set(Obj mapping, Obj key, Obj value);

// ---- modules and start-up ----
Module* builtins_module();
Module* new_module(const char* name, bool counted = false);   // PyModule_New; counted: a module of the program's
using ModuleBody = Ref (*)(Module* m);
bool is_attribute_error(const PyError& e);
Ref positional_only(Args a, const char* name, std::size_t lo, std::size_t hi);   // a C function's arity check
bool cpython_has(std::string_view scope, std::string_view name);                   // the names table (cpython_names.inc)

// ---- str methods (runtime/src/str.cpp) ----
Ref str_maketrans_m(Obj, Args a);
Ref str_lower_m(Obj self, Args a);
Ref str_casefold_m(Obj self, Args a);
Ref str_upper_m(Obj self, Args a);
Ref str_swapcase_m(Obj self, Args a);
Ref str_capitalize_m(Obj self, Args a);
Ref str_title_m(Obj self, Args a);
Ref str_isalpha_m(Obj self, Args a);
Ref str_isalnum_m(Obj self, Args a);
Ref str_isdigit_m(Obj self, Args a);
Ref str_isdecimal_m(Obj self, Args a);
Ref str_isnumeric_m(Obj self, Args a);
Ref str_isspace_m(Obj self, Args a);
Ref str_isprintable_m(Obj self, Args a);
Ref str_isidentifier_m(Obj self, Args a);
Ref str_islower_m(Obj self, Args a);
Ref str_isupper_m(Obj self, Args a);
Ref str_istitle_m(Obj self, Args a);
Ref str_center_m(Obj self, Args a);
Ref str_ljust_m(Obj self, Args a);
Ref str_rjust_m(Obj self, Args a);
Ref str_zfill_m(Obj self, Args a);
Ref str_removeprefix_m(Obj self, Args a);
Ref str_removesuffix_m(Obj self, Args a);
Ref str_splitlines_m(Obj self, Args a);
Ref str_expandtabs_m(Obj self, Args a);
Ref str_translate_m(Obj self, Args a);
Ref str_getnewargs_m(Obj self, Args a);
Ref str_str_m(Obj self, Args a);
Ref str_find_m(Obj self, Args a);
Ref str_rfind_m(Obj self, Args a);
Ref str_index_m(Obj self, Args a);
Ref str_rindex_m(Obj self, Args a);
Ref str_count_m(Obj self, Args a);
Ref str_isascii_m(Obj self, Args a);
Ref str_startswith_m(Obj self, Args a);
Ref str_endswith_m(Obj self, Args a);
Ref str_partition_m(Obj self, Args a);
Ref str_rpartition_m(Obj self, Args a);
Ref str_split_m(Obj self, Args a);
Ref str_rsplit_m(Obj self, Args a);
Ref str_strip_m(Obj self, Args a);
Ref str_lstrip_m(Obj self, Args a);
Ref str_rstrip_m(Obj self, Args a);
Ref str_replace_m(Obj self, Args a);

// ---- generators (runtime/src/generator.cpp; the emitter's `generator` writes the bodies) ----
enum class GenState : std::uint8_t { Created, Suspended, Executing, Finished };
constexpr int GEN_RETURNED = -1;                 // g->pc when the body has returned
struct Generator : Object {
    bool has_origin : 1 = false;                     // in Object's tail padding; only a tracked coroutine has the extra Ref
    bool hooks_inited : 1 = false;              // cached even when neither async generator hook was installed
    bool async_running : 1 = false;              // owns a drive, including across delegated suspensions
    bool async_closed : 1 = false;               // aclose started, even if cleanup has suspended or yielded
    bool async_yield : 1 = false;                // ASYNC_GEN_WRAP tag on the next value returned to the driver
    const Code* code;
    Module* module;
    Ref (*resume)(Generator*);                   // the state machine: from `pc` to the next yield, or the end
    std::vector<Ref> slots;                      // what must outlive a resume: the frame's locals, then its temporaries
    std::vector<int> ints;                       // the completions and flags the body keeps
    std::vector<std::unique_ptr<PyError>> errors;   // the exception each handler row caught, while it runs
    int pc = 0;                                  // where the next resume goes on
    int handler = 0;                             // the row of the handler table that an exception here goes to
    int line;
    GenState state = GenState::Created;
    bool delegate_ended = false;
    bool thrown_unstarted = false;               // throw() before the first instruction: what it raises leaves as it is
    GenState state_before_resume = GenState::Created;
    std::size_t handling = 0;                    // how many of handled() are this frame's, while it runs
    std::vector<Obj> handled;                    // and those it keeps while suspended (gi_exc_state; owned)
    detail::ResumedFrame resumed;                // its frame's id and frame object between resumes (FrameGuard::resume)
    Ref function;                                // f_funcobj
    Ref name, qualname;
    Ref sent;                                    // what send() passes back
    Ref pending;                                 // what throw() raises at the resume point
    Ref delegate;                                // yield from's iterator
    Ref delegate_shown;                          // what gi_yieldfrom says when it has no iterator of its own to show
    Generator(PyFunction* fn, const Code& c, Ref (*r)(Generator*), std::size_t nslots, std::size_t nints, std::size_t nerrors);
};
Ref make_generator(PyFunction* fn, const Code& c, Ref (*r)(Generator*), std::size_t nslots, std::size_t nints, std::size_t nerrors);
Ref sys_get_coroutine_origin_tracking_depth(Obj, Args);
Ref sys_set_coroutine_origin_tracking_depth(Obj, Args);
Ref unawaited_hook();                            // warnings._warn_unawaited_coroutine, Unset if absent
Ref make_coroutine(PyFunction* fn, const Code& c, Ref (*r)(Generator*), std::size_t nslots, std::size_t nints, std::size_t nerrors);
struct AsyncGenerator : Generator {
    using Generator::Generator;
    Ref finalizer;                               // ag_origin_or_finalizer, held even after the frame is cleared
};
void init_asyncgen_hooks(AsyncGenerator* g);
Ref make_async_generator(PyFunction* fn, const Code& c, Ref (*r)(Generator*), std::size_t nslots, std::size_t nints, std::size_t nerrors);
struct AsyncDriver : Object {
    Ref owner;
    AsyncDriver(Kind k, ClassObject* type, Obj v) : Object(k), owner(Ref::share(v)) { cls = type; }
};
struct AsyncGenDriver : AsyncDriver {
    using AsyncDriver::AsyncDriver;
    enum State : std::uint8_t { Init, Iter, Closed } state = Init;
};
struct AsyncSend : AsyncGenDriver {
    Ref value;                                   // asend's argument lives until deallocation, even after substitution
    AsyncSend(Obj gen, Obj arg) : AsyncGenDriver(Kind::AsyncNext, types().async_next, gen), value(Ref::share(arg)) {}
};
struct AsyncThrow : AsyncGenDriver {
    Ref value, traceback, typ;                   // released in reverse after owner, as in async_gen_athrow_dealloc
    explicit AsyncThrow(Obj gen, Obj t = Obj{}, Obj v = Obj{}, Obj tb = Obj{})
        : AsyncGenDriver(Kind::AsyncThrow, types().async_throw, gen),
          value(Ref::share(v)), traceback(Ref::share(tb)), typ(Ref::share(t)) {}
    bool closing() const { return typ.get().is_unset(); }
};
void asend_die(Object* o);
void athrow_die(Object* o);
inline Ref gen_async_yield(Generator* g, Ref payload) {
    g->async_yield = true;
    return payload;
}
Ref gen_next(Obj gen);                           // gen_iternext: unset when it ended with None
Ref gen_close(Generator* g);
void gen_raise_pending(Generator* g);            // the top of each resume, inside the body's try
void gen_delegate_to(Generator* g, Obj iterable);   // GET_YIELD_FROM_ITER
Ref async_special(Obj obj, Obj method);
Ref async_iter(Ref source);
Ref async_slot(Obj source, const Str* name);     // slot_am_generic, Unset when the slot is absent
Ref await_iterator(Obj operand, const char* method);
struct ANextAwaitable : Object {
    Ref fallback, wrapped;                       // dealloc releases wrapped first
    ANextAwaitable(Ref result, Obj value)
        : Object(Kind::ANextAwaitable), fallback(Ref::share(value)), wrapped(std::move(result)) {
        cls = types().anext_awaitable;
    }
};
Ref builtin_aiter(Obj, Args);
Ref builtin_anext(Obj, Args);
void init_anext_awaitable();
void gen_anext(Generator* g, Obj iterator, int line);         // GET_ANEXT
void gen_await(Generator* g, Obj operand, const char* method = nullptr);          // GET_AWAITABLE
Ref gen_delegate_step(Generator* g);             // SEND
[[noreturn]] void gen_uncaught(Generator* g, PyError& e);   // an exception leaving the frame: PEP 479
void gen_caught(Generator* g, int k, const PyError& e);
void gen_handling_push(Generator* g, int k);
void gen_handling_pop(Generator* g, int k);
[[noreturn]] void gen_rethrow(Generator* g, int k);
void gen_die(Object* o);
void init_generator();
std::vector<Obj>& handled_exceptions();          // the exceptions being handled, innermost last (exc_info)
// ---- imports (runtime/src/imports.cpp; docs/emitter.md section 7) ----
struct CompilerWarning {
    const char* category;                        // the class's name among the builtins: SyntaxWarning
    const char* message;
    int line;
};
// Each warning has its own outcome under "error", including any warnings the tokenizer still gives after a parser error.
struct StagedFailure {
    const char* raises;
    std::string_view args;                       // encoded_value, pipeline/build.py
};
struct StagedWarning {
    CompilerWarning warning;
    StagedFailure error;
    std::span<const StagedWarning> after;
};
// A text the staging dry run recorded, compiled by the build (runtime/src/staged.cpp): `body` is null when it
// does not lower yet, and `why` says so. A site's own refusals come from the artefact too.
struct StagedText {
    const char* site;
    const char* kind;
    const char* source;
    std::size_t length;
    bool bytes;
    Ref (*body)(Module*);
    const char* why;
    std::span<const StagedWarning> warnings;
    StagedFailure failure;
};
struct StagedSite {
    const char* site;
    const char* message;
};
// A staged compile() (docs/staging.md section 4), keyed as the dry run keys it: the site, the source as given, and the
// parameters (flags with the caller's __future__ flags merged unless dont_inherit; `module` null for None). Its outcome is
// the code (`code` the names and counts of the one CPython made, `body` what runs it, null with `why` when it does not
// lower) or the exception CPython raised (its built-in class and arguments encoded by
// pipeline/build.py encoded_value). Code objects of rows in one `group` compare equal, as CPython's do.
struct StagedCompile {
    const char* site;
    const char* source;
    std::size_t length;
    bool bytes;
    const char* filename;
    const char* mode;
    int flags;
    int optimize;
    const char* module;
    int feature_version;
    const Code* code;
    Ref (*body)(Module*);
    const char* why;
    std::span<const StagedWarning> warnings;
    StagedFailure failure;
    int group;
    std::size_t module_length = 0;               // as for Code::doc_length, for compile's module keyword
};
void register_staged(std::span<const StagedText> texts, std::span<const StagedSite> refused, std::span<const StagedSite> unstaged,
                     std::span<const StagedCompile> compiles = {});
// The second entry point of a compiler-generated __annotate__ (decision S-1, docs/staging.md section 6), found by the function's
// code: file, qualified name, first line. `body` runs the unit that defines it (it appends to `_entries`, `index` is its place);
// nullptr: the build declined it, for `why`.
struct AnnotateEntry {
    const char* filename;
    const char* qualname;
    int first_line;
    std::vector<const char*> freevars;
    Ref (*body)(Module*);
    int index;
    const char* why;
};
void register_annotate_entries(std::span<const AnnotateEntry> entries);
Ref b_eval(Obj, Args a);
Ref b_exec(Obj, Args a);
Ref b_compile(Obj, Args a);
// What the build knows of a module: compiled into the program (its body, the file it came from:
// __file__, and whether it is a package: an __init__.py, __path__ its directory), as a source
// file or a frozen module of CPython's; a namespace package, refused when imported; or one the
// manifest omits, which behaves as not installed.
enum class ModuleKind : std::uint8_t { Source, Frozen, Namespace, Omitted, Refused, Unbuilt };   // Unbuilt: CPython has it, the build not (RL-1143)
struct ModuleEntry {
    const char* name;
    ModuleBody body;
    const char* origin;
    bool package;
    ModuleKind kind;
};
void register_modules(std::span<const ModuleEntry> modules, const char* program_dir);
const std::string& program_directory();          // sys.path[0]: the program's directory
void init_imports(Module* sys);                  // sys.modules, with sys and builtins in it
Dict* sys_modules();                             // the interpreter's sys.modules
Ref native_import(const char* name);           // PyImport_ImportModule, including a partially initialised submodule
Ref import_module_level(Obj name, Obj globals, Obj locals, Obj fromlist, std::int64_t level);
Ref import_name(Obj name, Obj fromlist, Obj level, Obj mode, Module* m, Obj ns);   // IMPORT_NAME
Ref import_from(Obj v, const Str* name);         // IMPORT_FROM
void import_star(Obj v, Obj locals);             // import *
Ref module_getattr(Obj module, const Str* name, bool suppress = false);   // _Py_module_getattro_impl
Ref optional_getattr(Obj obj, const Str* name);  // PyObject_GetOptionalAttr: Unset when absent
Ref lazy_reify(Obj placeholder, const Str* name, Obj ns);   // _PyLazyImport_Reify: resolve and write back
Ref lazy_getattr(Obj lazy, const Str* name);     // lazy_import_getattro
Ref b_lazy_import(Obj, Args a);                  // builtins.__lazy_import__
Ref b_import(Obj, Args a);                       // builtins.__import__
Ref b_dir(Obj, Args a);                          // builtins.dir
Ref module_repr_m(Obj self, Args a);
Ref module_dir_m(Obj self, Args a);
Ref module_dict_get(Obj self);
Ref module_new_m(Obj, Args a);
Ref module_init_m(Obj self, Args a);
ClassObject* builtin_type(const char* name, std::vector<ClassObject*> bases);   // a C++ type's class
void note_native_module(const char* name, Module* m);   // its absent names are refused by the table
void note_filled(const Module* m);               // a module is filled (a native module, or a program's before its body runs): the names it has
bool was_filled(const Module* m, std::string_view name);   // now are the runtime's, and one absent later is one the program deleted
void forget_filled(const Module* m);             // a counted module's memory goes: its names are no one's
std::string_view native_module_name(const Module* m);   // empty for any other module
void set_bootstrap_module(Module* m);
void set_stdlib_dir(const char* dir);             // sys._stdlib_dir, the build's interpreter's (pipeline/build.py main_unit), before run_main
std::string& stdlib_dir();
void set_external_module(Module* m);              // _frozen_importlib_external, as start-up made it
bool is_bootstrap_prelude(const Module* m);       // either of the two: their names are the names table's, as a C module's are
bool runs_import_text(const Module* m);           // the two, but not bootstrap_c.py's module: CPython's text, the live builtins
Module* stand_ins_over(Module* bootstrap);        // bootstrap_c.py's module, over bootstrap's namespace (RL-1106)
// The two modules below module level (review F17 #16). Their classes are Python's in CPython too, and the names table has each
// one's own attributes under `<module>.<class>`: the scope of such a class, "" for any other. And what the runtime keeps in
// the two namespaces for itself (bootstrap.py is also the start-up file) is no attribute of the modules: found once at the
// end of start-up, a read does not see such a name, an assignment to one stops by name, and so does the namespace as a whole
std::string bootstrap_class_scope(const ClassObject* c);
void hide_bootstrap_names();
bool bootstrap_hides(const Module* m, const Str* name);
[[noreturn]] void refuse_bootstrap_namespace(const Module* m);
[[noreturn]] void refuse_bootstrap_assignment(const Module* m, const Str* name);   // CPython would make a new attribute; here the name is the runtime's own object
Ref i_bella_ga_get(Obj, Args a);
Ref object_getattribute(Obj self, Args a);
Ref instance_dict_of(Obj self);                  // the __dict__ of a class's instance, by its getset
void drop_instance_dict(Obj self);               // the instance has no dict again, as when it was made (object.hpp's drop_dict)
void instance_dict_set(Obj self, Obj d);         // the same getset's store: the given dict is the instance's from now on
Ref i_bella_is_builtin(Obj, Args a);
Ref i_bella_plain_name(Obj, Args a);
Ref lazy_import_of(const char* name);             // a lazy import placeholder for a namespace the runtime fills (imports.cpp)
Ref i_bella_create_builtin(Obj, Args a);
Ref i_bella_native_module(Obj, Args a);
Ref i_bella_find(Obj, Args a);                   // bootstrap.py's primitives
Ref i_bella_discover(Obj, Args a);               // bootstrap_external.py's: PathFinder.discover's path entry finder
ClassObject* no_instances_yet(const char* name, const char* module = nullptr);   // a C type without instances yet, made once (imports.cpp)
Ref i_bella_exec(Obj, Args a);
Ref i_bella_refuse(Obj, Args a);
Ref i_bella_holds(Obj, Args a);                  // the program holds a module of this name (runtime/src/imports.cpp)
Ref i_bella_caller_module(Obj, Args a);                      // caller(): the nearest program frame's module name
Ref i_dict_next(Obj, Args a);                                // PyDict_Next for a prelude: (next position, key, value) or None
Ref i_float_pack(Obj, Args a);                               // PyFloat_Pack2/4/8 for a prelude: (x, size, little_endian) -> bytes
Ref i_float_unpack(Obj, Args a);                             // PyFloat_Unpack2/4/8 for a prelude: (data, little_endian) -> float
Ref i_as_c_complex(Obj, Args a);                             // PyComplex_AsCComplex for a prelude: (real, imag) (complex.cpp)
Ref i_libm(Obj, Args a);                                     // the C library's floating-point functions for a prelude (libm.cpp)
Ref i_hash_new(Obj, Args a);                                 // the digests for a prelude (hashes.cpp): (algorithm, params) -> state
Ref i_hash_update(Obj, Args a);                              // (state, data) -> state
Ref i_hash_digest(Obj, Args a);                              // (state) -> bytes
Ref i_hash_xof(Obj, Args a);                                 // (state, length) -> bytes, a SHAKE's
Ref i_zlib(Obj, Args a);                                     // runtime/src/zlib.cpp: _zlib(name, ...) over zlib 1.3.2
Ref i_mpd(Obj, Args a);                                      // runtime/src/decimal.cpp: _mpd(op, ...) over libmpdec 4.0.0
Ref i_context_var_type(Obj, Args a);                         // and contextvars.ContextVar, for _decimal's current context
Ref i_tokenizer(Obj, Args a);                                // runtime/src/tokenizer.cpp: _tokenizer(name, ...) over CPython's lexer
Ref i_bella_import_warning(Obj, Args a);
void runtime_warn(const char* category, const std::string& message);   // PyErr_WarnEx through the _warnings prelude (imports.cpp)
Ref i_bella_set_lazy_attributes(Obj, Args a);

// ---- signals (runtime/src/signals.cpp: Modules/signalmodule.c's C half, and the evaluation loop's handle_signals) ----
// A signal leaves two notes, as CPython's does: is_tripped, which check_signals() reads, and this one, the eval breaker as
// generated code tests it: CPython's signals bit and pending calls' bit in one word (a failed wakeup write queues the one
// pending call there is). It is declared volatile int and not std::sig_atomic_t (signals.cpp asserts they are one type) so that
// <csignal> stays out of this header: its macros decide which Python names the emitter renames.
namespace detail {
extern volatile int signal_breaker;
extern volatile int signal_tripped;              // is_tripped: check_signals()'s own note, here so that its first test is inline
inline int looks_held = 0;                       // HoldLooks: the one thread that runs handlers counts here
}
bool interrupt_occurred();                       // _PyOS_InterruptOccurred: whether a SIGINT came, which is then taken without its handler (input()'s read)
void check_signals();                            // PyErr_CheckSignals, where the C calls it itself: the handlers of the signals that came, lowest number first; one that raises leaves the rest tripped
// check_signals() where CPython's C calls PyErr_CheckSignals in work of its own (C-7-85): PyObject_Str and PyObject_Repr before
// they ask the object, the rows of a long product and the words of a long quotient, an int's decimal text, a match every 4096
// steps. Its first test is inline. A handler that is owed runs there, and what it raises comes out of that work. A prelude's
// function stands for a C function and calls str() and repr() where that one calls PyObject_Str and PyObject_Repr, so it
// looks where the C does; where the C function only prints a number of its own ("%zd" in a message) the prelude's str() of
// that number looks and the C does not (D-25 (e))
inline void check_signals_if_tripped() {
    if (detail::signal_tripped && detail::looks_held == 0) [[unlikely]] check_signals();
}
// While one lives those checks are left out: the runtime's report of an exception stands for traceback's Python, and a handler
// owed then runs at the look after the report (D-25 (f))
struct HoldLooks {
    HoldLooks() { ++detail::looks_held; }
    ~HoldLooks() { --detail::looks_held; }
    HoldLooks(const HoldLooks&) = delete;
    HoldLooks& operator=(const HoldLooks&) = delete;
};
std::int64_t run_collection();                   // gc_collect_main for gc.collect(): gc.callbacks around it (runtime/src/gc.cpp)
Ref i_gc(Obj, Args a);                           // _gc(name, ...): the prelude's primitives, "finalizing" among them
void run_scheduled_collection();                 // _Py_RunGC: the collection the buffer scheduled, at a look
void look_for_signals();                         // the evaluation loop's look, the breaker already tested (BELLA_LOOK): the signals bit cleared, check_signals(), set again if a handler raised; then the reports of failed wakeup writes queued when it began
void look_for_signals_now();                     // Py_MakePendingCalls: the same, whatever the breaker says (before and after the program, a lock's wait)
void finish_pending_calls();                     // _Py_FinishPendingCalls: the queued reports of failed wakeup writes, all of them, and no handler (run_main, before atexit)
inline void look_if_noted() {                    // the look when a call is over, in the runtime's own code and in both fidelities (os.killpg, a wait)
    if (detail::signal_breaker) [[unlikely]] look_for_signals();
}
void look_if_lean();                             // look_if_noted() in a lean build alone: before a call that may wait, where CPython has no look,
                                                 // since its generated code looked at the last entry or turn (docs/deviations.toml D-24)
// What CPython's compiler warns of in the main program's text (pipeline/build.py, compiler_warnings: asked of CPython at the
// build), in the order it warns. CPython compiles a main program at each start and gives them each time, before the first
// statement; the compiled program's start does (RL-572, C-8-19). A build with --syntax-warnings=off has no table (D-29)
void set_compiler_warnings(std::span<const CompilerWarning> warnings);
// A decimal integer literal of the main program with more than 640 digits (pipeline/build.py, long_literals): CPython's
// parser refuses one longer than the limit of digits at each start; the compiled program's start does (RL-555, C-8-18)
struct LongLiteral {
    int digits;                                  // without the underscores
    int line;
    const char* text;                            // the line it is on, as the SyntaxError's text has it
    const CompilerWarning* warned;               // what CPython's compiler warns of when its parser refuses this one: the warnings until
    int warned_count;                            // then and the tokenizer's of the rest of the text (RL-611); none for a literal no limit refuses first
};
void set_long_literals(std::span<const LongLiteral> literals);
void set_lean(bool lean);                        // the fidelity the program's units were compiled with (pipeline/build.py main_unit: BELLA_IS_LEAN), before run_main
void signals_init();                             // _PySignal_Init: _signal imported, which reads the dispositions and, in an exact build, takes SIGINT if it was the default's
void signals_fini();                             // _PySignal_Fini: the table emptied, each slot before its object goes; a signal Python handled is the default's again
int exit_by_sigint();                            // exit_sigint (Modules/main.c): SIGINT at its default and sent to the process itself; 130 if that came back
Ref i_signals(Obj, Args a);                      // _signal.py's, and _thread.interrupt_main's: the signal core, by name
Ref i_gc(Obj, Args a);                           // gc.py's: the collector's state, by name (runtime/src/gc.cpp)
bool gc_is_enabled();                            // PyGC_IsEnabled
void release_gc_lists();                         // _PyGC_Fini, at exit (runtime/src/gc.cpp)
void dump_gc_shutdown_stats();                   // _PyGC_DumpShutdownStats, at exit (runtime/src/gc.cpp)

// A module of the prelude, run before the program as the module it names (builtins, or
// _frozen_importlib for runtime/prelude/bootstrap.py).
struct PreludeModule {
    const char* name;
    ModuleBody body;
};
// Runs the program: the runtime, the prelude modules, then the main module (its __file__, sys.path[0]
// and the modules compiled with it); prints an uncaught exception's traceback and returns the
// process's exit status.
int run_main(int argc, char** argv, ModuleBody main_body, const char* main_file, const char* program_dir,
             std::initializer_list<PreludeModule> prelude, std::span<const ModuleEntry> modules);

}  // namespace bella

// The look generated code takes where CPython's evaluation loop does: at a function's entry (RESUME) and at a loop's turn
// (JUMP_BACKWARD). It is text and not an inline function, so that the two fidelities are one runtime library: -DBELLA_LEAN,
// given to the units compiled from the program's and the standard library's sources and never to the prelude's or the
// runtime's, leaves the test out; BELLA_IS_LEAN is what the program's main unit hands to set_lean, by one text in both
// builds. An expression and not design point 2's `if` statement: it serves the emitter's statement (`BELLA_LOOK();`, also
// after a label) and a for statement's iteration expression alike, and has no `else` to capture.
#ifdef BELLA_LEAN
#undef BELLA_LEAN                                // the build's -D goes no further than this header: a program may have a name spelled so
#define BELLA_IS_LEAN 1
#define BELLA_LOOK() ((void)0)
#else
#define BELLA_IS_LEAN 0
#define BELLA_LOOK() (__builtin_expect(::bella::detail::signal_breaker != 0, 0) ? ::bella::look_for_signals() : (void)0)
#endif
