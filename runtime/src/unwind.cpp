// GCC's DWARF unwinder calls the personality at the same return address on every
// trip through a frame. Let libstdc++ interpret the LSDA once per site and type.
// Only for the dynamically linked GNU ABI we build with. Code and its exception
// tables live for the process (invalidate before supporting unloading DSOs).
#if defined(__linux__) && defined(__x86_64__) && !defined(__ILP32__)
#include "bella/runtime.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <typeinfo>
#include <unwind.h>

namespace {

// Itanium C++ ABI 2.2.1, GNU primary exceptions. Describe just the offsets.
// Access the library's storage as bytes, without aliasing its private type.
struct HandlerPointers {
    const unsigned char* action;
    const unsigned char* lsda;
    void* landing;
    bool operator==(const HandlerPointers&) const = default;
};

struct Header {
    const std::type_info* type;
    void (*destructor)(void*);
    void (*unexpected)();
    void (*terminate)();
    Header* next;
    int count;
    int selector;
    HandlerPointers pointers;
    void* adjusted;
    _Unwind_Exception unwind;
};
static_assert(offsetof(Header, unwind) == 80 && sizeof(Header) == 112);

constexpr _Unwind_Exception_Class primary = 0x474e5543432b2b00ULL;  // GNUCC++ followed by NUL
inline int exception_reg() { return __builtin_eh_return_data_regno(0); }
inline int selector_reg() { return __builtin_eh_return_data_regno(1); }

struct Answer {
    _Unwind_Reason_Code code;
    int selector;
    HandlerPointers pointers;
    _Unwind_Word data;
    bool operator==(const Answer&) const = default;
};

struct Entry {
    _Unwind_Ptr ip;
    const std::type_info* type;
    Answer answer;
};

// Separate tables so that phase two cannot evict phase one. All storage
// belongs to the executable, including the TLS, with no lazy allocation.
constexpr unsigned slots = 2048;
constinit thread_local Entry table[2][slots];

struct Frame {
    _Unwind_Exception* exception;
    _Unwind_Context* context;
    unsigned char* header;

    // The two per-throw addresses are implicit. Never retain one in the table.
    bool read(_Unwind_Action phase, _Unwind_Reason_Code code, Answer& out) const {
        out = {code, 0, {}, 0};
        if (code == _URC_CONTINUE_UNWIND) return true;
        if (phase == _UA_SEARCH_PHASE && code == _URC_HANDLER_FOUND) {
            void* adjusted;
            std::memcpy(&adjusted, header + offsetof(Header, adjusted), sizeof adjusted);
            if (adjusted != exception + 1) return false;
            std::memcpy(&out.selector, header + offsetof(Header, selector), sizeof out.selector);
            std::memcpy(&out.pointers, header + offsetof(Header, pointers), sizeof out.pointers);
            return out.pointers.landing && out.selector > 0;
        }
        if (phase == _UA_CLEANUP_PHASE && code == _URC_INSTALL_CONTEXT) {
            if (_Unwind_GetGR(context, exception_reg()) != reinterpret_cast<_Unwind_Word>(exception)) return false;
            out.data = _Unwind_GetGR(context, selector_reg());
            out.pointers.landing = reinterpret_cast<void*>(_Unwind_GetIP(context));
            return true;
        }
        return false;
    }

    _Unwind_Reason_Code replay(const Answer& answer) const {
        if (answer.code == _URC_HANDLER_FOUND) {
            void* adjusted = exception + 1;
            std::memcpy(header + offsetof(Header, selector), &answer.selector, sizeof answer.selector);
            std::memcpy(header + offsetof(Header, pointers), &answer.pointers, sizeof answer.pointers);
            std::memcpy(header + offsetof(Header, adjusted), &adjusted, sizeof adjusted);
        } else if (answer.code == _URC_INSTALL_CONTEXT) {
            _Unwind_SetGR(context, exception_reg(), reinterpret_cast<_Unwind_Word>(exception));
            _Unwind_SetGR(context, selector_reg(), answer.data);
            _Unwind_SetIP(context, reinterpret_cast<_Unwind_Ptr>(answer.pointers.landing));
        }
        return answer.code;
    }
};

}  // namespace

extern "C" _Unwind_Reason_Code __gxx_personality_v0(int version, _Unwind_Action phase, _Unwind_Exception_Class kind,
                                                  _Unwind_Exception* exception, _Unwind_Context* context) {
    static const auto library = reinterpret_cast<_Unwind_Personality_Fn>(dlsym(RTLD_NEXT, "__gxx_personality_v0"));
    if (!library) std::abort();
    // Exact equality excludes forced unwinds, dependent exceptions, and the
    // handler frame where the library itself restores its phase-one answer.
    if (version != 1 || kind != primary || (phase != _UA_SEARCH_PHASE && phase != _UA_CLEANUP_PHASE))
        return library(version, phase, kind, exception, context);

    Frame frame{exception, context, reinterpret_cast<unsigned char*>(exception) - offsetof(Header, unwind)};
    const std::type_info* type;
    std::memcpy(&type, frame.header, sizeof type);
    if (type != &typeid(bella::PyError) && type != &typeid(bella::AttributeError) &&
        type != &typeid(bella::TypeError) && type != &typeid(bella::NotImplemented))
        return library(version, phase, kind, exception, context);

    int before;
    const auto ip = _Unwind_GetIPInfo(context, &before);
    if (before) return library(version, phase, kind, exception, context);
    const auto hash = (ip ^ (ip >> 11) ^ (reinterpret_cast<std::uintptr_t>(type) >> 4));
    Entry& entry = table[phase == _UA_CLEANUP_PHASE][hash % slots];
    if (entry.ip == ip && entry.type == type) {
#ifdef BELLA_CHECK_UNWIND
        Answer actual, replayed;
        const auto result = library(version, phase, kind, exception, context);
        if (!frame.read(phase, result, actual) || actual != entry.answer ||
            !frame.read(phase, frame.replay(entry.answer), replayed) || actual != replayed) {
            std::fprintf(stderr, "bella: personality mismatch at %p, phase %d, type %s\n",
                         reinterpret_cast<void*>(ip), phase, type->name());
            std::abort();
        }
        return result;
#else
        return frame.replay(entry.answer);
#endif
    }

    const auto result = library(version, phase, kind, exception, context);
    Answer answer;
    if (frame.read(phase, result, answer)) entry = {ip, type, answer};
    return result;
}
#endif
