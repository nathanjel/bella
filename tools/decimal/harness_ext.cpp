// The tests' CPython extension `_bella_mpd`: runtime/src/decimal_core.hpp's primitives for the _decimal prelude when CPython
// runs it (tools/decimal/harness.py), so that the prelude can be compared with the C module in one process. It converts
// CPython's objects to the core's Values and back, as runtime/src/decimal.cpp does for the compiled prelude. Built with its
// own copy of libmpdec, its symbols bound inside the extension (-fvisibility=hidden, -Bsymbolic): CPython's _decimal has
// the library too. Not part of any build of a program.
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include "../../runtime/src/decimal_core.hpp"

namespace {

bool to_value(PyObject* o, deccore::Value& out) {
    if (o == Py_None) {
        out = deccore::Value::none();
        return true;
    }
    if (PyBytes_Check(o)) {
        out = deccore::Value::bytes(std::string(PyBytes_AS_STRING(o), static_cast<std::size_t>(PyBytes_GET_SIZE(o))));
        return true;
    }
    if (PyUnicode_Check(o)) {
        Py_ssize_t size = 0;
        const char* s = PyUnicode_AsUTF8AndSize(o, &size);
        if (s == nullptr) return false;
        out = deccore::Value::text(std::string(s, static_cast<std::size_t>(size)));
        return true;
    }
    if (PyLong_Check(o)) {
        deccore::Int v;
        int negative = 0;
        if (PyLong_GetSign(o, &negative) < 0) return false;
        v.neg = negative < 0;
        PyObject* mag = PyNumber_Absolute(o);
        if (mag == nullptr) return false;
        Py_ssize_t n = PyLong_AsNativeBytes(mag, nullptr, 0, Py_ASNATIVEBYTES_LITTLE_ENDIAN | Py_ASNATIVEBYTES_UNSIGNED_BUFFER);
        if (n < 0) {
            Py_DECREF(mag);
            return false;
        }
        std::vector<unsigned char> buf(static_cast<std::size_t>(n) + 8, 0);
        if (PyLong_AsNativeBytes(mag, buf.data(), n, Py_ASNATIVEBYTES_LITTLE_ENDIAN | Py_ASNATIVEBYTES_UNSIGNED_BUFFER) < 0) {
            Py_DECREF(mag);
            return false;
        }
        Py_DECREF(mag);
        v.words.assign((static_cast<std::size_t>(n) + 7) / 8, 0);
        for (std::size_t i = 0; i < static_cast<std::size_t>(n); ++i) v.words[i / 8] |= static_cast<std::uint64_t>(buf[i]) << (8 * (i % 8));
        while (!v.words.empty() && v.words.back() == 0) v.words.pop_back();
        out = deccore::Value::of(std::move(v));
        return true;
    }
    PyErr_Format(PyExc_TypeError, "_bella_mpd: no Value for %T", o);
    return false;
}

PyObject* from_value(const deccore::Value& v) {
    switch (v.kind) {
    case deccore::Value::Kind::None: Py_RETURN_NONE;
    case deccore::Value::Kind::Bytes: return PyBytes_FromStringAndSize(v.data.data(), static_cast<Py_ssize_t>(v.data.size()));
    case deccore::Value::Kind::Text: return PyUnicode_DecodeUTF8(v.data.data(), static_cast<Py_ssize_t>(v.data.size()), nullptr);
    case deccore::Value::Kind::Int: {
        std::vector<unsigned char> buf(v.integer.words.size() * 8 + 1, 0);
        for (std::size_t i = 0; i < v.integer.words.size() * 8; ++i) buf[i] = static_cast<unsigned char>(v.integer.words[i / 8] >> (8 * (i % 8)));
        PyObject* mag = PyLong_FromNativeBytes(buf.data(), buf.size(), Py_ASNATIVEBYTES_LITTLE_ENDIAN | Py_ASNATIVEBYTES_UNSIGNED_BUFFER);
        if (mag == nullptr || !v.integer.neg) return mag;
        PyObject* out = PyNumber_Negative(mag);
        Py_DECREF(mag);
        return out;
    }
    }
    Py_RETURN_NONE;
}

PyObject* mpd(PyObject*, PyObject* const* args, Py_ssize_t nargs) {
    if (nargs < 1 || !PyLong_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "_bella_mpd.mpd(op, ...)");
        return nullptr;
    }
    int op = PyLong_AsInt(args[0]);
    if (op == -1 && PyErr_Occurred()) return nullptr;
    deccore::Values in(static_cast<std::size_t>(nargs - 1));
    for (Py_ssize_t i = 1; i < nargs; ++i)
        if (!to_value(args[i], in[static_cast<std::size_t>(i - 1)])) return nullptr;
    deccore::Values out;
    try {
        out = deccore::run(op, in);
    } catch (const deccore::NoMemory&) {
        return PyErr_NoMemory();
    } catch (const deccore::Misuse& e) {
        PyErr_SetString(PyExc_SystemError, e.what());
        return nullptr;
    }
    if (out.size() == 1) return from_value(out[0]);
    PyObject* t = PyTuple_New(static_cast<Py_ssize_t>(out.size()));
    if (t == nullptr) return nullptr;
    for (std::size_t i = 0; i < out.size(); ++i) {
        PyObject* item = from_value(out[i]);
        if (item == nullptr) {
            Py_DECREF(t);
            return nullptr;
        }
        PyTuple_SET_ITEM(t, static_cast<Py_ssize_t>(i), item);
    }
    return t;
}

PyMethodDef methods[] = {
    {"mpd", reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(mpd)), METH_FASTCALL, "mpd(op, *args): one primitive of the _decimal prelude"},
    {nullptr, nullptr, 0, nullptr},
};
PyModuleDef module = {PyModuleDef_HEAD_INIT, "_bella_mpd", nullptr, -1, methods, nullptr, nullptr, nullptr, nullptr};

}  // namespace

PyMODINIT_FUNC PyInit__bella_mpd() { return PyModule_Create(&module); }
