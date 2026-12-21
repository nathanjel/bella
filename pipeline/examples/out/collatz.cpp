// collatz.py, compiled by Bella (L2 -> C++26). Generated: do not edit.
#include "bella/runtime.hpp"

namespace bella::m_main {
namespace rt = ::bella;
using rt::Obj;
using rt::Ref;

static bool constants_made = false;      // made once, by the module's first run
static const rt::Str* S_arg = nullptr;
static const rt::Str* S_int = nullptr;
static const rt::Str* S_longest = nullptr;
static const rt::Str* S_print = nullptr;
static const rt::Str* S_range = nullptr;
static const rt::Str* S_s = nullptr;
static const rt::Str* S_start = nullptr;
static const rt::Str* S_steps = nullptr;
static Obj K_1, K_2, K_3, K_4;
static rt::Layout* GLOBALS = nullptr;   // the module's globals, a cell each (made once, lives to the end)

static const rt::Code code_module{"<module>", "<module>", "collatz.py", 1, 0, 0, 0, false, false, {}, nullptr, true, {}, {}, 0, false, {}};
static const rt::Code code_steps_annotate{"__annotate__", "steps.__annotate__", "collatz.py", 4, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {}, 3, false, {0}};
static const rt::Code code_steps{"steps", "steps", "collatz.py", 4, 1, 0, 0, false, false, {"n", "count"}, nullptr, true, {}, {}, 3, false, {0, 2}};

static Ref f_steps_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_steps(rt::PyFunction* fn, rt::Args args);

static void init_constants() {
    if (constants_made) return;
    constants_made = true;
    S_arg = rt::intern("arg");
    S_int = rt::intern("int");
    S_longest = rt::intern("longest");
    S_print = rt::intern("print");
    S_range = rt::intern("range");
    S_s = rt::intern("s");
    S_start = rt::intern("start");
    S_steps = rt::intern("steps");
    K_1 = Obj::of(rt::intern("longest collatz chain below 300:"));
    K_2 = Obj::of(rt::intern("evaluation order:"));
    K_3 = Obj::of(rt::intern("n"));
    K_4 = Obj::of(rt::intern("return"));
    GLOBALS = new rt::Layout(std::vector<const rt::Str*>{S_steps, S_longest, S_arg, S_range, S_start, S_s, S_print, S_int});
}

// the module body of collatz.py
rt::Ref module_body(rt::Module* m) {
    rt::Module* M = m;
    init_constants();
    rt::module_started(m);                     // the __name__ its functions are made under (RL-1165)
    rt::module_cells(m, GLOBALS);
    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);
    rt::FrameGuard frame(code_module, M);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7;
    frame.line = 4;
    t1 = rt::make_function(code_steps_annotate, f_steps_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_steps, f_steps, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_module_name(M, GLOBALS, 0, S_steps, std::move(t2));
    frame.line = 15;
    rt::store_module_name(M, GLOBALS, 1, S_longest, Ref::share(Obj::small(0)));
    frame.line = 16;
    rt::store_module_name(M, GLOBALS, 2, S_arg, Ref::share(Obj::small(0)));
    frame.line = 17;
    t1 = rt::load_module_name(M, GLOBALS, 3, S_range);
    t1 = rt::invoke_moving(t1.release(), {Obj::small(1), Obj::small(300)}, 0x0, true);
    t2 = rt::iter(t1.get());
    t1 = Ref{};
    for (;; BELLA_LOOK()) {
        frame.line = 17;
        t3 = rt::for_next(t2.get());
        if (rt::is_end(t3)) {
            t2 = Ref{};
            break;
        } else {
            rt::store_module_name(M, GLOBALS, 4, S_start, std::move(t3));
            frame.line = 18;
            t3 = rt::load_module_name(M, GLOBALS, 0, S_steps);
            t4 = rt::load_module_name(M, GLOBALS, 4, S_start);
            t3 = rt::invoke_moving(t3.release(), {t4.release()}, 0x1, true);
            rt::store_module_name(M, GLOBALS, 5, S_s, std::move(t3));
            frame.line = 19;
            t3 = rt::load_module_name(M, GLOBALS, 5, S_s);
            t4 = rt::load_module_name(M, GLOBALS, 1, S_longest);
            bool taken1;
            if (rt::order_here<rt::CmpOp::Gt>(t3.get(), t4.get(), taken1)) {
                t4 = Ref{};
                t3 = Ref{};
            } else {
                t5 = rt::order<rt::CmpOp::Gt>(t3.get(), t4.get());
                t4 = Ref{};
                t3 = Ref{};
                t6 = rt::truth_ref(t5.get());
                t5 = Ref{};
                taken1 = rt::test(t6);
            }
            if (taken1) {
                frame.line = 20;
                t3 = rt::load_module_name(M, GLOBALS, 5, S_s);
                rt::store_module_name(M, GLOBALS, 1, S_longest, std::move(t3));
                frame.line = 21;
                t3 = rt::load_module_name(M, GLOBALS, 4, S_start);
                rt::store_module_name(M, GLOBALS, 2, S_arg, std::move(t3));
            }
        }
    }
    frame.line = 22;
    t1 = rt::load_module_name(M, GLOBALS, 6, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 2, S_arg);
    t3 = rt::load_module_name(M, GLOBALS, 1, S_longest);
    t1 = rt::invoke_moving(t1.release(), {K_1, t2.release(), t3.release()}, 0x6, true);
    t1 = Ref{};
    frame.line = 23;
    t1 = rt::load_module_name(M, GLOBALS, 6, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 0, S_steps);
    t2 = rt::invoke_moving(t2.release(), {Obj::small(27)}, 0x0, true);
    t3 = rt::load_module_name(M, GLOBALS, 0, S_steps);
    t3 = rt::invoke_moving(t3.release(), {Obj::small(9)}, 0x0, true);
    t4 = rt::arith<rt::BinOp::Sub>(t2.get(), t3.get());
    t3 = Ref{};
    t2 = Ref{};
    t5 = rt::load_module_name(M, GLOBALS, 0, S_steps);
    t5 = rt::invoke_moving(t5.release(), {Obj::small(97)}, 0x0, true);
    t6 = rt::load_module_name(M, GLOBALS, 0, S_steps);
    t6 = rt::invoke_moving(t6.release(), {Obj::small(871)}, 0x0, true);
    t7 = rt::arith<rt::BinOp::Add>(t5.get(), t6.get());
    t6 = Ref{};
    t5 = Ref{};
    t1 = rt::invoke_moving(t1.release(), {K_2, t4.release(), t7.release()}, 0x6, true);
    t1 = Ref{};
    return rt::none_ref();
}

// function steps.__annotate__  (collatz.py:4)
static Ref f_steps_annotate(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_steps_annotate, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref _format0;
    Ref _ann1;
    rt::bind(fn, args, {&_format0});
    rt::FrameGuard frame(code_steps_annotate, M, _format0, _ann1);
    rt::StackValues stack_values(_ann1, _format0);
    BELLA_LOOK();
    Ref t1, t2, t3;
    frame.line = 4;
    t1 = rt::load_fast(_format0, "_format0");
    bool taken1;
    if (rt::order_here<rt::CmpOp::Gt>(t1.get(), Obj::small(2), taken1)) {
        t1 = Ref{};
    } else {
        t2 = rt::order<rt::CmpOp::Gt>(t1.get(), Obj::small(2));
        t1 = Ref{};
        t3 = rt::truth_ref(t2.get());
        t2 = Ref{};
        taken1 = rt::test(t3);
    }
    if (taken1) {
        t1 = rt::builtin("NotImplementedError");
        rt::raise_type(t1.get(), Obj{}, false);
    }
    t1 = rt::build_map({}, {});
    _ann1 = std::move(t1);
    t1 = rt::load_global(M, GLOBALS, 7, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_3, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 7, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_4, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    return std::move(t1);
}

// function steps  (collatz.py:4)
static Ref f_steps(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_steps, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref n;
    Ref count;
    rt::bind(fn, args, {&n});
    rt::FrameGuard frame(code_steps, M, n, count);
    BELLA_LOOK();
    Ref t1, t2, t3, t4;
    frame.line = 5;
    count = Ref::share(Obj::small(0));
    frame.line = 6;
    for (;; BELLA_LOOK()) {
        frame.line = 6;
        t1 = rt::load_fast(n, "n");
        bool taken1;
        if (rt::order_here<rt::CmpOp::Ne>(t1.get(), Obj::small(1), taken1)) {
            t1 = Ref{};
        } else {
            t2 = rt::order<rt::CmpOp::Ne>(t1.get(), Obj::small(1));
            t1 = Ref{};
            t3 = rt::truth_ref(t2.get());
            t2 = Ref{};
            taken1 = rt::test(t3);
        }
        if (taken1) {
            frame.line = 7;
            t1 = rt::load_fast(n, "n");
            t2 = rt::arith<rt::BinOp::Mod>(t1.get(), Obj::small(2));
            t1 = Ref{};
            bool taken2;
            if (rt::order_here<rt::CmpOp::Eq>(t2.get(), Obj::small(0), taken2)) {
                t2 = Ref{};
            } else {
                t3 = rt::order<rt::CmpOp::Eq>(t2.get(), Obj::small(0));
                t2 = Ref{};
                t4 = rt::truth_ref(t3.get());
                t3 = Ref{};
                taken2 = rt::test(t4);
            }
            if (taken2) {
                frame.line = 8;
                t1 = rt::load_fast(n, "n");
                t2 = rt::arith<rt::BinOp::FloorDiv, true>(t1.get(), Obj::small(2));
                t1 = Ref{};
                n = std::move(t2);
            } else {
                frame.line = 10;
                t1 = rt::load_fast(n, "n");
                t2 = rt::arith<rt::BinOp::Mul>(Obj::small(3), t1.get());
                t1 = Ref{};
                t3 = rt::arith<rt::BinOp::Add>(t2.get(), Obj::small(1));
                t2 = Ref{};
                n = std::move(t3);
            }
            frame.line = 11;
            t1 = rt::load_fast(count, "count");
            t2 = rt::arith<rt::BinOp::Add, true>(t1.get(), Obj::small(1));
            t1 = Ref{};
            count = std::move(t2);
        } else {
            break;
        }
    }
    frame.line = 12;
    t1 = rt::load_fast(count, "count");
    return std::move(t1);
}

}  // namespace bella::m_main
