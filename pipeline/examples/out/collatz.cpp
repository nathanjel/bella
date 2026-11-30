// collatz.py, compiled by Bella (L2 -> C++26). Generated: do not edit.
#include "bella/runtime.hpp"

namespace bella::m_main {
namespace rt = ::bella;
using rt::Obj;
using rt::Ref;

static bool constants_made = false;      // made once, by the module's first run
static const rt::Str* const S_arg = rt::intern("arg");
static const rt::Str* const S_int = rt::intern("int");
static const rt::Str* const S_longest = rt::intern("longest");
static const rt::Str* const S_print = rt::intern("print");
static const rt::Str* const S_range = rt::intern("range");
static const rt::Str* const S_s = rt::intern("s");
static const rt::Str* const S_start = rt::intern("start");
static const rt::Str* const S_steps = rt::intern("steps");
static Obj K_1, K_2, K_3, K_4;

static const rt::Code code_module{"<module>", "<module>", "collatz.py", 1, 0, 0, 0, false, false, {}, nullptr, true, {}, {}, 0, false, {}};
static const rt::Code code_steps_annotate{"__annotate__", "steps.__annotate__", "collatz.py", 4, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {}, 3, false, {0}};
static const rt::Code code_steps{"steps", "steps", "collatz.py", 4, 1, 0, 0, false, false, {"n", "count"}, nullptr, true, {}, {}, 3, false, {0, 2}};

static Ref f_steps_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_steps(rt::PyFunction* fn, rt::Args args);

static void init_constants() {
    if (constants_made) return;
    constants_made = true;
    K_1 = Obj::of(rt::intern("longest collatz chain below 300:"));
    K_2 = Obj::of(rt::intern("evaluation order:"));
    K_3 = Obj::of(rt::intern("n"));
    K_4 = Obj::of(rt::intern("return"));
}

// the module body of collatz.py
rt::Ref module_body(rt::Module* m) {
    rt::Module* M = m;
    init_constants();
    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);
    rt::FrameGuard frame(code_module, M);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, t11, t12;
    frame.line = 4;
    t1 = rt::make_function(code_steps_annotate, f_steps_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_steps, f_steps, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_name(ns, S_steps, std::move(t2));
    frame.line = 15;
    rt::store_name(ns, S_longest, Ref::share(Obj::small(0)));
    frame.line = 16;
    rt::store_name(ns, S_arg, Ref::share(Obj::small(0)));
    frame.line = 17;
    t1 = rt::load_name(ns, M, S_range);
    t2 = rt::invoke(t1.get(), {Obj::small(1), Obj::small(300)});
    t1 = Ref{};
    t3 = rt::iter(t2.get());
    t2 = Ref{};
    for (;; BELLA_LOOK()) {
        frame.line = 17;
        t4 = rt::for_next(t3.get());
        if (rt::is_end(t4)) {
            t3 = Ref{};
            break;
        } else {
            rt::store_name(ns, S_start, std::move(t4));
            frame.line = 18;
            t4 = rt::load_name(ns, M, S_steps);
            t5 = rt::load_name(ns, M, S_start);
            t6 = rt::invoke(t4.get(), {t5.get()});
            t5 = Ref{};
            t4 = Ref{};
            rt::store_name(ns, S_s, std::move(t6));
            frame.line = 19;
            t4 = rt::load_name(ns, M, S_s);
            t5 = rt::load_name(ns, M, S_longest);
            t6 = rt::compare(rt::CmpOp::Gt, t4.get(), t5.get());
            t5 = Ref{};
            t4 = Ref{};
            t7 = rt::truth_ref(t6.get());
            t6 = Ref{};
            if (rt::test(t7)) {
                frame.line = 20;
                t4 = rt::load_name(ns, M, S_s);
                rt::store_name(ns, S_longest, std::move(t4));
                frame.line = 21;
                t4 = rt::load_name(ns, M, S_start);
                rt::store_name(ns, S_arg, std::move(t4));
            }
        }
    }
    frame.line = 22;
    t1 = rt::load_name(ns, M, S_print);
    t2 = rt::load_name(ns, M, S_arg);
    t3 = rt::load_name(ns, M, S_longest);
    t4 = rt::invoke(t1.get(), {K_1, t2.get(), t3.get()});
    t3 = Ref{};
    t2 = Ref{};
    t1 = Ref{};
    t4 = Ref{};
    frame.line = 23;
    t1 = rt::load_name(ns, M, S_print);
    t2 = rt::load_name(ns, M, S_steps);
    t3 = rt::invoke(t2.get(), {Obj::small(27)});
    t2 = Ref{};
    t4 = rt::load_name(ns, M, S_steps);
    t5 = rt::invoke(t4.get(), {Obj::small(9)});
    t4 = Ref{};
    t6 = rt::binary(rt::BinOp::Sub, t3.get(), t5.get());
    t5 = Ref{};
    t3 = Ref{};
    t7 = rt::load_name(ns, M, S_steps);
    t8 = rt::invoke(t7.get(), {Obj::small(97)});
    t7 = Ref{};
    t9 = rt::load_name(ns, M, S_steps);
    t10 = rt::invoke(t9.get(), {Obj::small(871)});
    t9 = Ref{};
    t11 = rt::binary(rt::BinOp::Add, t8.get(), t10.get());
    t10 = Ref{};
    t8 = Ref{};
    t12 = rt::invoke(t1.get(), {K_2, t6.get(), t11.get()});
    t11 = Ref{};
    t6 = Ref{};
    t1 = Ref{};
    t12 = Ref{};
    return rt::none_ref();
}

// function steps.__annotate__  (collatz.py:4)
static Ref f_steps_annotate(rt::PyFunction* fn, rt::Args args) {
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
    t2 = rt::compare(rt::CmpOp::Gt, t1.get(), Obj::small(2));
    t1 = Ref{};
    t3 = rt::truth_ref(t2.get());
    t2 = Ref{};
    if (rt::test(t3)) {
        t1 = rt::builtin("NotImplementedError");
        rt::raise_type(t1.get(), Obj{}, false);
    }
    t1 = rt::build_map({}, {});
    _ann1 = std::move(t1);
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::setitem(t2.get(), K_3, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::setitem(t2.get(), K_4, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    return std::move(t1);
}

// function steps  (collatz.py:4)
static Ref f_steps(rt::PyFunction* fn, rt::Args args) {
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
        t2 = rt::compare(rt::CmpOp::Ne, t1.get(), Obj::small(1));
        t1 = Ref{};
        t3 = rt::truth_ref(t2.get());
        t2 = Ref{};
        if (rt::test(t3)) {
            frame.line = 7;
            t1 = rt::load_fast(n, "n");
            t2 = rt::binary(rt::BinOp::Mod, t1.get(), Obj::small(2));
            t1 = Ref{};
            t3 = rt::compare(rt::CmpOp::Eq, t2.get(), Obj::small(0));
            t2 = Ref{};
            t4 = rt::truth_ref(t3.get());
            t3 = Ref{};
            if (rt::test(t4)) {
                frame.line = 8;
                t1 = rt::load_fast(n, "n");
                t2 = rt::inplace(rt::BinOp::FloorDiv, t1.get(), Obj::small(2));
                t1 = Ref{};
                n = std::move(t2);
            } else {
                frame.line = 10;
                t1 = rt::load_fast(n, "n");
                t2 = rt::binary(rt::BinOp::Mul, Obj::small(3), t1.get());
                t1 = Ref{};
                t3 = rt::binary(rt::BinOp::Add, t2.get(), Obj::small(1));
                t2 = Ref{};
                n = std::move(t3);
            }
            frame.line = 11;
            t1 = rt::load_fast(count, "count");
            t2 = rt::inplace(rt::BinOp::Add, t1.get(), Obj::small(1));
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
