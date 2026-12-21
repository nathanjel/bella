// methods.py, compiled by Bella (L2 -> C++26). Generated: do not edit.
#include "bella/runtime.hpp"

namespace bella::m_main {
namespace rt = ::bella;
using rt::Obj;
using rt::Ref;

static bool constants_made = false;      // made once, by the module's first run
static const rt::Str* S_Point = nullptr;
static const rt::Str* S_dunder_classdictcell = nullptr;
static const rt::Str* S_dunder_firstlineno = nullptr;
static const rt::Str* S_dunder_init = nullptr;
static const rt::Str* S_dunder_module = nullptr;
static const rt::Str* S_dunder_qualname = nullptr;
static const rt::Str* S_dunder_static_attributes = nullptr;
static const rt::Str* S_int = nullptr;
static const rt::Str* S_moved = nullptr;
static const rt::Str* S_p = nullptr;
static const rt::Str* S_print = nullptr;
static const rt::Str* S_q = nullptr;
static const rt::Str* S_range = nullptr;
static const rt::Str* S_walk = nullptr;
static const rt::Str* S_x = nullptr;
static const rt::Str* S_y = nullptr;
static Obj K_1, K_2, K_3, K_4, K_5, K_6, K_7, K_8;
static rt::Layout* GLOBALS = nullptr;   // the module's globals, a cell each (made once, lives to the end)

static const rt::Code code_module{"<module>", "<module>", "methods.py", 1, 0, 0, 0, false, false, {}, nullptr, true, {}, {}, 0, false, {}};
static const rt::Code code_Point{"Point", "Point", "methods.py", 5, 0, 0, 0, false, false, {}, nullptr, true, {"__classdict__"}, {}, 0, false, {1}};
static const rt::Code code_Point_init_annotate{"__annotate__", "Point.__init__.__annotate__", "methods.py", 6, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {"__classdict__"}, 134217731, false, {0, 5}};
static const rt::Code code_Point_init{"__init__", "Point.__init__", "methods.py", 6, 3, 0, 0, false, false, {"self", "x", "y"}, nullptr, true, {}, {}, 134217731, false, {0, 2, 4}};
static const rt::Code code_Point_moved_annotate{"__annotate__", "Point.moved.__annotate__", "methods.py", 10, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {"__classdict__"}, 134217731, false, {0, 5}};
static const rt::Code code_Point_moved{"moved", "Point.moved", "methods.py", 10, 2, 0, 0, false, false, {"self", "d"}, nullptr, true, {}, {}, 134217731, false, {0, 2}};
static const rt::Code code_walk_annotate{"__annotate__", "walk.__annotate__", "methods.py", 14, 1, 1, 0, false, false, {"format"}, nullptr, true, {}, {}, 3, false, {0}};
static const rt::Code code_walk{"walk", "walk", "methods.py", 14, 2, 0, 0, false, false, {"p", "n", "_"}, nullptr, true, {}, {}, 3, false, {0, 2, 4}};

static Ref f_Point(rt::PyFunction* fn, rt::Args args);
static Ref f_Point_init_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_Point_init(rt::PyFunction* fn, rt::Args args);
static rt::Owned f_Point_init_body(rt::PyFunction* fn, Obj tva0, Obj tva1, Obj tva2);
static Ref f_Point_moved_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_Point_moved(rt::PyFunction* fn, rt::Args args);
static rt::Owned f_Point_moved_body(rt::PyFunction* fn, Obj tva0, Obj tva1);
static Ref f_walk_annotate(rt::PyFunction* fn, rt::Args args);
static Ref f_walk(rt::PyFunction* fn, rt::Args args);
static rt::Owned f_walk_body(rt::PyFunction* fn, Obj tva0, Obj tva1);

static void init_constants() {
    if (constants_made) return;
    constants_made = true;
    S_Point = rt::intern("Point");
    S_dunder_classdictcell = rt::intern("__classdictcell__");
    S_dunder_firstlineno = rt::intern("__firstlineno__");
    S_dunder_init = rt::intern("__init__");
    S_dunder_module = rt::intern("__module__");
    S_dunder_qualname = rt::intern("__qualname__");
    S_dunder_static_attributes = rt::intern("__static_attributes__");
    S_int = rt::intern("int");
    S_moved = rt::intern("moved");
    S_p = rt::intern("p");
    S_print = rt::intern("print");
    S_q = rt::intern("q");
    S_range = rt::intern("range");
    S_walk = rt::intern("walk");
    S_x = rt::intern("x");
    S_y = rt::intern("y");
    K_1 = Obj::of(rt::intern("Point"));
    K_2 = rt::big_int_constant("4611686018427387904");
    K_3 = Obj::of(rt::intern("x"));
    K_4 = Obj::of(rt::intern("y"));
    K_5 = Obj::of(rt::intern("return"));
    K_6 = Obj::of(rt::intern("d"));
    K_7 = Obj::of(rt::intern("p"));
    K_8 = Obj::of(rt::intern("n"));
    GLOBALS = new rt::Layout(std::vector<const rt::Str*>{S_Point, S_walk, S_p, S_print, S_q, S_int, S_range});
}

// the module body of methods.py
rt::Ref module_body(rt::Module* m) {
    rt::Module* M = m;
    init_constants();
    rt::module_started(m);                     // the __name__ its functions are made under (RL-1165)
    rt::module_cells(m, GLOBALS);
    Obj ns = Obj::of(m->locals != nullptr ? m->locals : m->dict);
    rt::FrameGuard frame(code_module, M);
    BELLA_LOOK();
    Ref t1, t2, t3, t4, t5, t6, t7, t8;
    frame.line = 5;
    t1 = rt::intrinsic_call(BELLA_INTRINSIC(), "load_build_class", {});
    t2 = rt::make_function(code_Point, f_Point, M, Obj{}, Obj{}, {}, Obj{});
    t1 = rt::invoke_moving(t1.release(), {t2.release(), K_1}, 0x1, true);
    rt::store_module_name(M, GLOBALS, 0, S_Point, std::move(t1));
    frame.line = 14;
    t1 = rt::make_function(code_walk_annotate, f_walk_annotate, M, Obj{}, Obj{}, {}, Obj{});
    t2 = rt::make_function(code_walk, f_walk, M, Obj{}, Obj{}, {}, t1.get());
    t1 = Ref{};
    rt::store_module_name(M, GLOBALS, 1, S_walk, std::move(t2));
    frame.line = 20;
    t1 = rt::load_module_name(M, GLOBALS, 1, S_walk);
    t2 = rt::load_module_name(M, GLOBALS, 0, S_Point);
    t2 = rt::invoke_moving(t2.release(), {Obj::small(0), Obj::small(0)}, 0x0, true);
    t1 = rt::invoke_moving(t1.release(), {t2.release(), Obj::small(1000)}, 0x1, true);
    rt::store_module_name(M, GLOBALS, 2, S_p, std::move(t1));
    frame.line = 21;
    t1 = rt::load_module_name(M, GLOBALS, 3, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 2, S_p);
    t3 = rt::getattr(t2.get(), S_x, BELLA_SITE());
    t2 = Ref{};
    t4 = rt::load_module_name(M, GLOBALS, 2, S_p);
    t5 = rt::getattr(t4.get(), S_y, BELLA_SITE());
    t4 = Ref{};
    t1 = rt::invoke_moving(t1.release(), {t3.release(), t5.release()}, 0x3, true);
    t1 = Ref{};
    frame.line = 22;
    t1 = rt::load_module_name(M, GLOBALS, 1, S_walk);
    t2 = rt::load_module_name(M, GLOBALS, 0, S_Point);
    t2 = rt::invoke_moving(t2.release(), {Obj::small(4611686018427387901LL), Obj::small(-4611686018427387901LL)}, 0x0, true);
    t1 = rt::invoke_moving(t1.release(), {t2.release(), Obj::small(6)}, 0x1, true);
    rt::store_module_name(M, GLOBALS, 4, S_q, std::move(t1));
    frame.line = 23;
    t1 = rt::load_module_name(M, GLOBALS, 3, S_print);
    t2 = rt::load_module_name(M, GLOBALS, 4, S_q);
    t3 = rt::getattr(t2.get(), S_x, BELLA_SITE());
    t2 = Ref{};
    t4 = rt::load_module_name(M, GLOBALS, 4, S_q);
    t5 = rt::getattr(t4.get(), S_y, BELLA_SITE());
    t4 = Ref{};
    t6 = rt::load_module_name(M, GLOBALS, 4, S_q);
    t7 = rt::getattr(t6.get(), S_x, BELLA_SITE());
    t6 = Ref{};
    t8 = rt::order<rt::CmpOp::Gt>(t7.get(), K_2);
    t7 = Ref{};
    t1 = rt::invoke_moving(t1.release(), {t3.release(), t5.release(), t8.release()}, 0x7, true);
    t1 = Ref{};
    return rt::none_ref();
}

// the body of class Point  (methods.py:5)
static Ref f_Point(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_Point, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Obj ns = args.pos(0);
    Ref py_1_1classdict_1_1;
    rt::FrameGuard frame(code_Point, M, py_1_1classdict_1_1);
    frame.ns = ns;                             // what locals() is in a class body
    py_1_1classdict_1_1 = rt::make_cell();
    BELLA_LOOK();
    Ref t1, t2, t3;
    frame.line = 5;
    t1 = Ref::share(ns);
    rt::store_deref(py_1_1classdict_1_1, std::move(t1));
    t1 = rt::runtime_call("class_module", ns, M, {});
    rt::store_name(ns, S_dunder_module, std::move(t1));
    rt::store_name(ns, S_dunder_qualname, Ref::share(K_1));
    rt::store_name(ns, S_dunder_firstlineno, Ref::share(Obj::small(5)));
    frame.line = 6;
    t1 = Ref::share(py_1_1classdict_1_1.get());
    t2 = rt::make_function(code_Point_init_annotate, f_Point_init_annotate, M, Obj{}, Obj{}, {t1.get()}, Obj{});
    t1 = Ref{};
    t3 = rt::make_function(code_Point_init, f_Point_init, M, Obj{}, Obj{}, {}, t2.get());
    t2 = Ref{};
    rt::store_name(ns, S_dunder_init, std::move(t3));
    frame.line = 10;
    t1 = Ref::share(py_1_1classdict_1_1.get());
    t2 = rt::make_function(code_Point_moved_annotate, f_Point_moved_annotate, M, Obj{}, Obj{}, {t1.get()}, Obj{});
    t1 = Ref{};
    t3 = rt::make_function(code_Point_moved, f_Point_moved, M, Obj{}, Obj{}, {}, t2.get());
    t2 = Ref{};
    rt::store_name(ns, S_moved, std::move(t3));
    t1 = rt::build_tuple({K_3, K_4});
    rt::store_name(ns, S_dunder_static_attributes, std::move(t1));
    t1 = Ref::share(py_1_1classdict_1_1.get());
    rt::store_name(ns, S_dunder_classdictcell, std::move(t1));
    return rt::none_ref();
}

// function Point.__init__.__annotate__  (methods.py:6)
static Ref f_Point_init_annotate(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_Point_init_annotate, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref _format0;
    Ref _ann1;
    Ref py_1_1classdict_1_1;
    rt::bind(fn, args, {&_format0});
    rt::FrameGuard frame(code_Point_init_annotate, M, _format0, _ann1, py_1_1classdict_1_1);
    rt::StackValues stack_values(_ann1, _format0);
    py_1_1classdict_1_1 = fn->closure[0];
    BELLA_LOOK();
    Ref t1, t2, t3;
    frame.line = 6;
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
    t1 = rt::load_classdict(rt::cell_contents(py_1_1classdict_1_1), M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_3, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_classdict(rt::cell_contents(py_1_1classdict_1_1), M, S_int);
    t2 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t2.get(), K_4, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    rt::store_subscript(t1.get(), K_5, rt::None());
    t1 = Ref{};
    t1 = rt::load_fast(_ann1, "_ann1");
    return std::move(t1);
}

// function Point.__init__  (methods.py:6)
static Ref f_Point_init(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_Point_init, fn, args);
    Ref self;
    Ref x;
    Ref y;
    rt::bind(fn, args, {&self, &x, &y});
    return Ref::steal(f_Point_init_body(fn, self.release(), x.release(), y.release()).release());
}
// the body of Point.__init__: from its entry, or entered directly by a typed body's call; its parameters'
// references are handed to it, and it lets them go as the function's frame does
static rt::Owned f_Point_init_body(rt::PyFunction* fn, Obj tva0, Obj tva1, Obj tva2) {
    rt::Param tvp0{tva0}; Ref& self = tvp0.ref();
    rt::Param tvp1{tva1}; Ref& x = tvp1.ref();
    rt::Param tvp2{tva2}; Ref& y = tvp2.ref();
    if (rt::stack_short()) [[unlikely]] { auto again = [&] { return f_Point_init_body(fn, self.release(), x.release(), y.release()); }; return rt::on_new_segment_with(again); }
    [[maybe_unused]] rt::Module* M = fn->module;
    rt::MarkedFrameGuard frame(code_Point_init, M, self, x, y);
    BELLA_LOOK();
    // typed body of Point.__init__ (phase 2): what its guards prove, entered directly; the boxed body below runs otherwise
    {
        // int admits bool and subclasses: they take the boxed body (the author, 2026-11-03)
        if (!rt::is_exact_int(x.get()) || !rt::is_exact_int(y.get())) goto boxed_0;
        frame.line = 7;
        const Obj tv1 = x.get();
        const Obj tv2 = self.get();
        rt::set_attr_at(tv2, S_x, tv1, BELLA_SITE());
        frame.line = 8;
        const Obj tv3 = y.get();
        const Obj tv4 = self.get();
        rt::set_attr_at(tv4, S_y, tv3, BELLA_SITE());
        frame.returning();
        return rt::Owned::steal(rt::None());
    }
    // the boxed body: what runs when a guard of the typed body does not hold
boxed_0:;
    Ref t1, t2;
    frame.line = 7;
    t1 = rt::load_fast(x, "x");
    t2 = rt::load_fast(self, "self");
    rt::setattr(t2.get(), S_x, t1.get(), BELLA_SITE());
    t2 = Ref{};
    t1 = Ref{};
    frame.line = 8;
    t1 = rt::load_fast(y, "y");
    t2 = rt::load_fast(self, "self");
    rt::setattr(t2.get(), S_y, t1.get(), BELLA_SITE());
    t2 = Ref{};
    t1 = Ref{};
    frame.returning();
    return Ref::share(rt::None());
}

// function Point.moved.__annotate__  (methods.py:10)
static Ref f_Point_moved_annotate(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_Point_moved_annotate, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref _format3;
    Ref _ann4;
    Ref py_1_1classdict_1_1;
    rt::bind(fn, args, {&_format3});
    rt::FrameGuard frame(code_Point_moved_annotate, M, _format3, _ann4, py_1_1classdict_1_1);
    rt::StackValues stack_values(_ann4, _format3);
    py_1_1classdict_1_1 = fn->closure[0];
    BELLA_LOOK();
    Ref t1, t2, t3;
    frame.line = 10;
    t1 = rt::load_fast(_format3, "_format3");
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
    _ann4 = std::move(t1);
    t1 = rt::load_classdict(rt::cell_contents(py_1_1classdict_1_1), M, S_int);
    t2 = rt::load_fast(_ann4, "_ann4");
    rt::store_subscript(t2.get(), K_6, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_classdict(rt::cell_contents(py_1_1classdict_1_1), M, S_Point);
    t2 = rt::load_fast(_ann4, "_ann4");
    rt::store_subscript(t2.get(), K_5, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann4, "_ann4");
    return std::move(t1);
}

// function Point.moved  (methods.py:10)
static Ref f_Point_moved(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_Point_moved, fn, args);
    Ref self;
    Ref d;
    rt::bind(fn, args, {&self, &d});
    return Ref::steal(f_Point_moved_body(fn, self.release(), d.release()).release());
}
// the body of Point.moved: from its entry, or entered directly by a typed body's call; its parameters'
// references are handed to it, and it lets them go as the function's frame does
static rt::Owned f_Point_moved_body(rt::PyFunction* fn, Obj tva0, Obj tva1) {
    rt::Param tvp0{tva0}; Ref& self = tvp0.ref();
    rt::Param tvp1{tva1}; Ref& d = tvp1.ref();
    if (rt::stack_short()) [[unlikely]] { auto again = [&] { return f_Point_moved_body(fn, self.release(), d.release()); }; return rt::on_new_segment_with(again); }
    [[maybe_unused]] rt::Module* M = fn->module;
    rt::MarkedFrameGuard frame(code_Point_moved, M, self, d);
    BELLA_LOOK();
    // typed body of Point.moved (phase 2): what its guards prove, entered directly; the boxed body below runs otherwise
    {
        // int admits bool and subclasses: they take the boxed body (the author, 2026-11-03)
        if (!rt::is_exact_int(d.get())) goto boxed_0;
        frame.line = 11;
        rt::Owned tv1 = rt::load_global_cell(M, GLOBALS, 0, S_Point);
        const Obj tv2 = self.get();
        rt::Owned tv3 = rt::attr_at(tv2, S_x, BELLA_SITE());
        const Obj tv4 = d.get();
        rt::Owned tv5 = rt::add_fast(tv3.get(), tv4);
        tv3.reset();
        const Obj tv6 = self.get();
        rt::Owned tv7 = rt::attr_at(tv6, S_y, BELLA_SITE());
        const Obj tv8 = d.get();
        rt::Owned tv9 = rt::sub_fast(tv7.get(), tv8);
        tv7.reset();
        rt::Owned tv10;
        rt::PyFunction* init_tv10 = rt::init_function(tv1.get(), &code_Point_init);
        if (init_tv10) {
            {
                rt::Owned hold_tv10_f = std::move(tv1);
                rt::Owned hold_tv10_0 = std::move(tv5);
                rt::Owned hold_tv10_1 = std::move(tv9);
                tv10 = rt::construct_direct(hold_tv10_f.get(), init_tv10, f_Point_init_body, hold_tv10_0.get(), hold_tv10_1.get());
            }
        } else {
            tv10 = rt::invoke_moving(tv1.release(), {tv5.release(), tv9.release()}, 3, true);
        }
        frame.returning();
        return std::move(tv10);
    }
    // the boxed body: what runs when a guard of the typed body does not hold
boxed_0:;
    Ref t1, t2, t3, t4, t5, t6, t7, t8, t9;
    frame.line = 11;
    t1 = rt::load_global(M, GLOBALS, 0, S_Point);
    t2 = rt::load_fast(self, "self");
    t3 = rt::getattr(t2.get(), S_x, BELLA_SITE());
    t2 = Ref{};
    t4 = rt::load_fast(d, "d");
    t5 = rt::arith<rt::BinOp::Add>(t3.get(), t4.get());
    t4 = Ref{};
    t3 = Ref{};
    t6 = rt::load_fast(self, "self");
    t7 = rt::getattr(t6.get(), S_y, BELLA_SITE());
    t6 = Ref{};
    t8 = rt::load_fast(d, "d");
    t9 = rt::arith<rt::BinOp::Sub>(t7.get(), t8.get());
    t8 = Ref{};
    t7 = Ref{};
    t1 = rt::invoke_moving(t1.release(), {t5.release(), t9.release()}, 0x3, true);
    frame.returning();
    return std::move(t1);
}

// function walk.__annotate__  (methods.py:14)
static Ref f_walk_annotate(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_walk_annotate, fn, args);
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref _format6;
    Ref _ann7;
    rt::bind(fn, args, {&_format6});
    rt::FrameGuard frame(code_walk_annotate, M, _format6, _ann7);
    rt::StackValues stack_values(_ann7, _format6);
    BELLA_LOOK();
    Ref t1, t2, t3;
    frame.line = 14;
    t1 = rt::load_fast(_format6, "_format6");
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
    _ann7 = std::move(t1);
    t1 = rt::load_global(M, GLOBALS, 0, S_Point);
    t2 = rt::load_fast(_ann7, "_ann7");
    rt::store_subscript(t2.get(), K_7, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 5, S_int);
    t2 = rt::load_fast(_ann7, "_ann7");
    rt::store_subscript(t2.get(), K_8, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_global(M, GLOBALS, 0, S_Point);
    t2 = rt::load_fast(_ann7, "_ann7");
    rt::store_subscript(t2.get(), K_5, t1.get());
    t2 = Ref{};
    t1 = Ref{};
    t1 = rt::load_fast(_ann7, "_ann7");
    return std::move(t1);
}

// function walk  (methods.py:14)
static Ref f_walk(rt::PyFunction* fn, rt::Args args) {
    if (rt::stack_short()) [[unlikely]] return rt::on_new_segment(f_walk, fn, args);
    Ref p;
    Ref n;
    rt::bind(fn, args, {&p, &n});
    return Ref::steal(f_walk_body(fn, p.release(), n.release()).release());
}
// the body of walk: from its entry, or entered directly by a typed body's call; its parameters'
// references are handed to it, and it lets them go as the function's frame does
static rt::Owned f_walk_body(rt::PyFunction* fn, Obj tva0, Obj tva1) {
    rt::Param tvp0{tva0}; Ref& p = tvp0.ref();
    rt::Param tvp1{tva1}; Ref& n = tvp1.ref();
    if (rt::stack_short()) [[unlikely]] { auto again = [&] { return f_walk_body(fn, p.release(), n.release()); }; return rt::on_new_segment_with(again); }
    [[maybe_unused]] rt::Module* M = fn->module;
    Ref _;
    rt::MarkedFrameGuard frame(code_walk, M, p, n, _);
    BELLA_LOOK();
    Ref t1, t2, t3, t4;
    // typed body of walk (phase 2): what its guards prove, entered directly; the boxed body below runs otherwise
    {
        // int admits bool and subclasses: they take the boxed body (the author, 2026-11-03)
        if (!rt::is_exact_int(n.get())) goto boxed_0;
        frame.line = 15;
        {
            // for _ in range(...): _ a machine int in [0, 4611686018427387902] (certificate); when range is not the builtin or a bound no immediate, the boxed loop
            rt::Owned ctr___range = rt::load_global_cell(M, GLOBALS, 6, S_range);
            const Obj tv2 = n.get();
            if (!rt::is_range_type(ctr___range.get()) || !tv2.is_small()) {
                t1 = Ref::steal(ctr___range.release());
                goto boxed_2;
            }
            ctr___range.reset();
            const std::int64_t ctr___stop = tv2.small_value();
            for (std::int64_t ctr__ = 0;; ctr__ += 1, BELLA_LOOK()) {
                frame.line = 15;
                if (!(ctr__ < ctr___stop)) break;
                _ = Ref::share(Obj::small(ctr__));
                frame.line = 16;
                rt::Owned tv6;
                rt::Owned tv7 = rt::Owned::share(p.get());
                rt::Site* site_tv6 = BELLA_SITE();
                rt::PyFunction* fn_tv6 = rt::method_at(tv7.get(), S_moved, site_tv6, &code_Point_moved);
                if (fn_tv6) {
                    tv6 = rt::Owned::share(Obj::of(fn_tv6));
                } else {
                    tv6 = rt::load_method_owned(tv7, S_moved, site_tv6);
                }
                rt::Owned tv8;
                if (fn_tv6) {
                    {
                        rt::Owned held_tv8 = std::move(tv6);
                        tv8 = f_Point_moved_body(fn_tv6, tv7.release(), rt::Owned::share(Obj::small(1)).release());
                    }
                } else {
                    tv8 = rt::invoke_method_moving(tv6.release(), {tv7.release(), Obj::small(1)}, 1, true);
                }
                p = Ref::steal(tv8.release());
            }
        }
        frame.line = 17;
        const Obj tv9 = p.get();
        frame.returning();
        return rt::Owned::share(tv9);
    }
    // the boxed body: what runs when a guard of the typed body does not hold
boxed_0:;
    frame.line = 15;
    t1 = rt::load_global(M, GLOBALS, 6, S_range);
boxed_2:;
    t2 = rt::load_fast(n, "n");
    t1 = rt::invoke_moving(t1.release(), {t2.release()}, 0x1, true);
    t2 = rt::iter(t1.get());
    t1 = Ref{};
    for (;; BELLA_LOOK()) {
        frame.line = 15;
        t3 = rt::for_next(t2.get());
        if (rt::is_end(t3)) {
            t2 = Ref{};
            break;
        } else {
            _ = std::move(t3);
            frame.line = 16;
            t4 = rt::load_fast(p, "p");
            t3 = rt::load_method(t4, S_moved, BELLA_SITE());
            t3 = rt::invoke_method_moving(t3.release(), {t4.release(), Obj::small(1)}, 0x1, true);
            p = std::move(t3);
        }
    }
    frame.line = 17;
    t1 = rt::load_fast(p, "p");
    frame.returning();
    return std::move(t1);
}

}  // namespace bella::m_main
