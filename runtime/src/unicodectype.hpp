// Objects/unicodectype.c's functions that unicodedata.cpp reads besides the runtime's unicode_* (runtime.hpp): ported in unicode.cpp over
// str's records (unicodetype_db.inc), the one copy of them in the runtime
#pragma once
#include <cstdint>

namespace bella::unicodetype {
using Py_UCS4 = std::uint32_t;                    // Include/cpython/unicodeobject.h
int _PyUnicode_IsXidStart(Py_UCS4 ch);
int _PyUnicode_IsXidContinue(Py_UCS4 ch);
int _PyUnicode_ToDecimalDigit(Py_UCS4 ch);
int _PyUnicode_ToDigit(Py_UCS4 ch);
double _PyUnicode_ToNumeric(Py_UCS4 ch);
}  // namespace bella::unicodetype
