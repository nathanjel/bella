// CPython 3.15.2, Modules/_posixsubprocess.c and clinic/_posixsubprocess.c.h.
// Only the parent-side conversion and validation preceding child creation.
#include "bella/runtime.hpp"

#include <climits>
#include <cstring>
#include <memory>

namespace bella {
Ref fs_converter(Obj arg);                       // PyUnicode_FSConverter (io.cpp)
bool interpreter_finalizing();                   // sys.is_finalizing(), including the flush before finalize_modules (call.cpp)
namespace {

std::int64_t sequence_size(Obj seq) {
    return length_value(i_sequence_size(Obj{}, Args{&seq, 1}).get());
}

// _PySequence_BytesToCharpArray reads via the sequence slots, including on
// subclasses. Reserve the pointer array before the first item lookup, as in C.
using Strings = std::vector<std::unique_ptr<char[]>>;
Strings bytes_array(Obj seq) {
    auto n = static_cast<std::size_t>(sequence_size(seq));
    if (n >= static_cast<std::size_t>(PTRDIFF_MAX) / sizeof(char*)) raise_no_memory();
    Strings array;
    array.reserve(n + 1);
    for (std::size_t i = 0; i < n; ++i) {
        Ref item = sequence_item(seq, i);
        if (!is_kind(item.get(), Kind::Bytes))
            raise_new("TypeError", "expected bytes, " + name_cut(type_of(item.get())->name, 200) + " found");
        const auto& bytes = static_cast<BytesObject*>(item.get().object())->data;
        if (bytes.find('\0') != std::string::npos) raise_new("ValueError", "embedded null byte");
        auto copy = std::make_unique_for_overwrite<char[]>(bytes.size() + 1);
        std::memcpy(copy.get(), bytes.c_str(), bytes.size() + 1);
        array.push_back(std::move(copy));
    }
    array.emplace_back();
    return array;
}

Strings convert_argv(Obj argv) {
    Ref fast = sequence_fast(argv, "argv must be a tuple");
    const auto& items = is_kind(fast.get(), Kind::Tuple) ? static_cast<Tuple*>(fast.get().object())->items
                                                       : static_cast<List*>(fast.get().object())->items;
    // The converted tuple holds the paths until the last conversion and drops
    // them from the end. __fspath__ may remove even its receiver from argv.
    const auto count = items.size();
    Ref converted = tuple_steal(std::vector<Obj>(count));
    auto& paths = static_cast<Tuple*>(converted.get().object())->items;
    for (std::size_t i = 0; i < count; ++i) {
        if (items.size() != count) raise_new("RuntimeError", "args changed during iteration");
        Ref arg = Ref::share(items[i]);
        paths[i] = fs_converter(arg.get()).release();
    }
    return bytes_array(converted.get());
}

void check_fds(Obj keep) {
    std::int64_t prev = -1;
    for (Obj item : static_cast<Tuple*>(keep.object())->items) {
        std::int64_t fd;
        if (!is_int(item) || !int_fits_i64(item, fd) || fd <= prev || fd > INT_MAX)
            raise_new("ValueError", "bad value(s) in fds_to_keep");
        prev = fd;
    }
}

// posixmodule.c, _Py_Uid_Converter and _Py_Gid_Converter on Linux.
// A positive value that fits long but is truncated to 32 bits goes to
// underflow in both converters. -1 has a special meaning and is accepted.
void check_id(Obj value, const std::string& kind) {
    Ref index;
    try {
        index = int_index_of(value);
    } catch (const PyError&) {
        Obj args[] = {value, Obj::small(200)};
        Ref name = i_type_name(Obj{}, Args{args, 2});
        raise_new("TypeError", kind + " should be integer, not " + as_str(name.get())->text);
    }
    std::int64_t n;
    if (!int_fits_i64(index.get(), n)) {
        if (!int_is_negative(index.get())) raise_new("OverflowError", kind + " is greater than maximum");
    } else if (n >= -1 && n <= UINT32_MAX) {
        return;
    }
    raise_new("OverflowError", kind + " is less than minimum");
}

void check_groups(Obj groups) {
    if (!is_kind(groups, Kind::List)) raise_new("TypeError", "setgroups argument must be a list");
    auto n = sequence_size(groups);
    if (n > NGROUPS_MAX) raise_new("ValueError", "too many extra_groups");
    for (std::int64_t i = 0; i < n; ++i) {
        Ref item = sequence_item(groups, i);
        if (!is_int(item.get())) raise_new("TypeError", "extra_groups must be integers");
        try {
            check_id(item.get(), "gid");
        } catch (const PyError&) {
            raise_new("ValueError", "invalid group id");
        }
    }
}

struct PreexecGC {
    bool restore;
    explicit PreexecGC(bool preexec) : restore(preexec && gc_is_enabled()) {
        if (restore) detail::collector().enabled = false;
    }
    ~PreexecGC() {
        if (restore) detail::collector().enabled = true;
    }
};

Ref fork_exec(Obj, Args a) {
    clinic(a, "fork_exec", "_posixsubprocess.fork_exec", 22, 22);
    bool close_fds = truth(a.pos(2));
    if (!is_kind(a.pos(3), Kind::Tuple))
        raise_new("TypeError", "fork_exec() argument 4 must be tuple, not " + bad_argument_type(a.pos(3)));
    for (int i = 6; i < 13; ++i) c_int_arg(a.pos(i));
    int errpipe_write = c_int_arg(a.pos(13));
    truth(a.pos(14));
    truth(a.pos(15));
    c_int_arg(a.pos(16));  // pid_t
    c_int_arg(a.pos(20));  // child_umask

    bool preexec = a.pos(21) != None();
    if (preexec && interpreter_finalizing())
        raise_new("PythonFinalizationError", "preexec_fn not supported at interpreter shutdown");
    if (close_fds && errpipe_write < 3) raise_new("ValueError", "errpipe_write must be >= 3");
    check_fds(a.pos(3));

    PreexecGC gc(preexec);
    Strings executables = bytes_array(a.pos(1));
    Strings argv, env;
    if (a.pos(0) != None()) argv = convert_argv(a.pos(0));
    if (a.pos(5) != None()) env = bytes_array(a.pos(5));
    Ref cwd;
    if (a.pos(4) != None()) cwd = fs_converter(a.pos(4));
    if (a.pos(18) != None()) check_groups(a.pos(18));
    if (a.pos(17) != None()) check_id(a.pos(17), "gid");
    if (a.pos(19) != None()) check_id(a.pos(19), "uid");
    throw NotImplemented("_posixsubprocess.fork_exec (child processes)");
}

}  // namespace

void fill_posixsubprocess(Module* m) {
    dict_set(m->dict, Obj::of(BELLA_NAME("__doc__")), cpython_doc("_posixsubprocess"));
    dict_set(m->dict, Obj::of(BELLA_NAME("fork_exec")), own(new Builtin("fork_exec", fork_exec)).get());
}
}  // namespace bella
