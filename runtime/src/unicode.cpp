// str's character properties and case mappings: a C++ port of CPython 3.15.2's Objects/unicodectype.c whole, over the records it reads
// (Objects/unicodetype_db.h, copied as unicodetype_db.inc by tools/unicodedata_source.py; licence register L-03), with
// Include/cpython/unicodeobject.h's Py_UNICODE_* macros over them. The str methods, `_sre`, the parsers of int(), float() and
// complex(), a format's digits and unicodedata's decimal, digit, numeric and identifier properties all read these records, as CPython's
// do: one copy of the data, the pin's own (RL-438).
//
// Unicode character type helpers.
//
// Written by Marc-Andre Lemburg (mal@lemburg.com).
// Modified for Python 2.0 by Fredrik Lundh (fredrik@pythonware.com)
//
// Copyright (c) Corporation for National Research Initiatives.
#include <cstdint>

#include "bella/runtime.hpp"
#include "unicodectype.hpp"

namespace bella {
// The C's names, as the C has them: the header's index1, index2 and SHIFT are its own, beside unicodedata_db.inc's
namespace unicodetype {
#define ALPHA_MASK 0x01
#define DECIMAL_MASK 0x02
#define DIGIT_MASK 0x04
#define LOWER_MASK 0x08
#define TITLE_MASK 0x40
#define UPPER_MASK 0x80
#define XID_START_MASK 0x100
#define XID_CONTINUE_MASK 0x200
#define PRINTABLE_MASK 0x400
#define NUMERIC_MASK 0x800
#define CASE_IGNORABLE_MASK 0x1000
#define CASED_MASK 0x2000
#define EXTENDED_CASE_MASK 0x4000

typedef struct {
    /*
       These are either deltas to the character or offsets in
       _PyUnicode_ExtendedCase.
    */
    const int upper;
    const int lower;
    const int title;
    /* Note if more flag space is needed, decimal and digit could be unified. */
    const unsigned char decimal;
    const unsigned char digit;
    const unsigned short flags;
} _PyUnicode_TypeRecord;

#include "unicodetype_db.inc"

static const _PyUnicode_TypeRecord *
gettyperecord(Py_UCS4 code)
{
    int index;

    if (code >= 0x110000)
        index = 0;
    else
    {
        index = index1[(code>>SHIFT)];
        index = index2[(index<<SHIFT)+(code&((1<<SHIFT)-1))];
    }

    return &_PyUnicode_TypeRecords[index];
}

/* Returns the titlecase Unicode characters corresponding to ch or just
   ch if no titlecase mapping is known. */

Py_UCS4 _PyUnicode_ToTitlecase(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    if (ctype->flags & EXTENDED_CASE_MASK)
        return _PyUnicode_ExtendedCase[ctype->title & 0xFFFF];
    return ch + ctype->title;
}

/* Returns 1 for Unicode characters having the category 'Lt', 0
   otherwise. */

int _PyUnicode_IsTitlecase(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & TITLE_MASK) != 0;
}

/* Returns 1 for Unicode characters having the XID_Start property, 0
   otherwise. */

int _PyUnicode_IsXidStart(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & XID_START_MASK) != 0;
}

/* Returns 1 for Unicode characters having the XID_Continue property,
   0 otherwise. */

int _PyUnicode_IsXidContinue(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & XID_CONTINUE_MASK) != 0;
}

/* Returns the integer decimal (0-9) for Unicode characters having
   this property, -1 otherwise. */

int _PyUnicode_ToDecimalDigit(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & DECIMAL_MASK) ? ctype->decimal : -1;
}

int _PyUnicode_IsDecimalDigit(Py_UCS4 ch)
{
    if (_PyUnicode_ToDecimalDigit(ch) < 0)
        return 0;
    return 1;
}

/* Returns the integer digit (0-9) for Unicode characters having
   this property, -1 otherwise. */

int _PyUnicode_ToDigit(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & DIGIT_MASK) ? ctype->digit : -1;
}

int _PyUnicode_IsDigit(Py_UCS4 ch)
{
    if (_PyUnicode_ToDigit(ch) < 0)
        return 0;
    return 1;
}

/* Returns the numeric value as double for Unicode characters having
   this property, -1.0 otherwise. */

int _PyUnicode_IsNumeric(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & NUMERIC_MASK) != 0;
}

/* Returns 1 for Unicode characters that repr() may use in its output,
   and 0 for characters to be hex-escaped.

   See documentation of `str.isprintable` for details.
*/
int _PyUnicode_IsPrintable(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & PRINTABLE_MASK) != 0;
}

/* Returns 1 for Unicode characters having the category 'Ll', 0
   otherwise. */

int _PyUnicode_IsLowercase(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & LOWER_MASK) != 0;
}

/* Returns 1 for Unicode characters having the category 'Lu', 0
   otherwise. */

int _PyUnicode_IsUppercase(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & UPPER_MASK) != 0;
}

/* Returns the uppercase Unicode characters corresponding to ch or just
   ch if no uppercase mapping is known. */

Py_UCS4 _PyUnicode_ToUppercase(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    if (ctype->flags & EXTENDED_CASE_MASK)
        return _PyUnicode_ExtendedCase[ctype->upper & 0xFFFF];
    return ch + ctype->upper;
}

/* Returns the lowercase Unicode characters corresponding to ch or just
   ch if no lowercase mapping is known. */

Py_UCS4 _PyUnicode_ToLowercase(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    if (ctype->flags & EXTENDED_CASE_MASK)
        return _PyUnicode_ExtendedCase[ctype->lower & 0xFFFF];
    return ch + ctype->lower;
}

int _PyUnicode_ToLowerFull(Py_UCS4 ch, Py_UCS4 *res)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    if (ctype->flags & EXTENDED_CASE_MASK) {
        int index = ctype->lower & 0xFFFF;
        int n = ctype->lower >> 24;
        int i;
        for (i = 0; i < n; i++)
            res[i] = _PyUnicode_ExtendedCase[index + i];
        return n;
    }
    res[0] = ch + ctype->lower;
    return 1;
}

int _PyUnicode_ToTitleFull(Py_UCS4 ch, Py_UCS4 *res)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    if (ctype->flags & EXTENDED_CASE_MASK) {
        int index = ctype->title & 0xFFFF;
        int n = ctype->title >> 24;
        int i;
        for (i = 0; i < n; i++)
            res[i] = _PyUnicode_ExtendedCase[index + i];
        return n;
    }
    res[0] = ch + ctype->title;
    return 1;
}

int _PyUnicode_ToUpperFull(Py_UCS4 ch, Py_UCS4 *res)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    if (ctype->flags & EXTENDED_CASE_MASK) {
        int index = ctype->upper & 0xFFFF;
        int n = ctype->upper >> 24;
        int i;
        for (i = 0; i < n; i++)
            res[i] = _PyUnicode_ExtendedCase[index + i];
        return n;
    }
    res[0] = ch + ctype->upper;
    return 1;
}

int _PyUnicode_ToFoldedFull(Py_UCS4 ch, Py_UCS4 *res)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    if (ctype->flags & EXTENDED_CASE_MASK && (ctype->lower >> 20) & 7) {
        int index = (ctype->lower & 0xFFFF) + (ctype->lower >> 24);
        int n = (ctype->lower >> 20) & 7;
        int i;
        for (i = 0; i < n; i++)
            res[i] = _PyUnicode_ExtendedCase[index + i];
        return n;
    }
    return _PyUnicode_ToLowerFull(ch, res);
}

int _PyUnicode_IsCased(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & CASED_MASK) != 0;
}

int _PyUnicode_IsCaseIgnorable(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & CASE_IGNORABLE_MASK) != 0;
}

/* Returns 1 for Unicode characters having the category 'Ll', 'Lu', 'Lt',
   'Lo' or 'Lm',  0 otherwise. */

int _PyUnicode_IsAlpha(Py_UCS4 ch)
{
    const _PyUnicode_TypeRecord *ctype = gettyperecord(ch);

    return (ctype->flags & ALPHA_MASK) != 0;
}


// Objects/unicodeobject.c: the helper array of Py_UNICODE_ISSPACE
static const unsigned char _Py_ascii_whitespace[] = {
    0, 0, 0, 0, 0, 0, 0, 0,
/*     case 0x0009: * CHARACTER TABULATION */
/*     case 0x000A: * LINE FEED */
/*     case 0x000B: * LINE TABULATION */
/*     case 0x000C: * FORM FEED */
/*     case 0x000D: * CARRIAGE RETURN */
    0, 1, 1, 1, 1, 1, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,
/*     case 0x001C: * FILE SEPARATOR */
/*     case 0x001D: * GROUP SEPARATOR */
/*     case 0x001E: * RECORD SEPARATOR */
/*     case 0x001F: * UNIT SEPARATOR */
    0, 0, 0, 0, 1, 1, 1, 1,
/*     case 0x0020: * SPACE */
    1, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,

    0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0
};
}  // namespace unicodetype

// Include/cpython/unicodeobject.h's macros, by the runtime's names
using namespace unicodetype;
bool unicode_is_space(std::uint32_t ch) { return ch < 128 ? _Py_ascii_whitespace[ch] != 0 : _PyUnicode_IsWhitespace(ch) != 0; }   // Py_UNICODE_ISSPACE
bool unicode_is_lowercase(std::uint32_t ch) { return _PyUnicode_IsLowercase(ch) != 0; }
bool unicode_is_uppercase(std::uint32_t ch) { return _PyUnicode_IsUppercase(ch) != 0; }
bool unicode_is_titlecase(std::uint32_t ch) { return _PyUnicode_IsTitlecase(ch) != 0; }
bool unicode_is_linebreak(std::uint32_t ch) { return _PyUnicode_IsLinebreak(ch) != 0; }
std::uint32_t unicode_to_lower(std::uint32_t ch) { return _PyUnicode_ToLowercase(ch); }
std::uint32_t unicode_to_upper(std::uint32_t ch) { return _PyUnicode_ToUppercase(ch); }
bool unicode_is_decimal(std::uint32_t ch) { return _PyUnicode_IsDecimalDigit(ch) != 0; }
bool unicode_is_digit(std::uint32_t ch) { return _PyUnicode_IsDigit(ch) != 0; }
bool unicode_is_numeric(std::uint32_t ch) { return _PyUnicode_IsNumeric(ch) != 0; }
bool unicode_is_printable(std::uint32_t ch) { return _PyUnicode_IsPrintable(ch) != 0; }
int unicode_to_decimal(std::uint32_t ch) { return _PyUnicode_ToDecimalDigit(ch); }   // Py_UNICODE_TODECIMAL
bool unicode_is_alpha(std::uint32_t ch) { return _PyUnicode_IsAlpha(ch) != 0; }
bool unicode_is_alnum(std::uint32_t ch) {         // Py_UNICODE_ISALNUM
    return _PyUnicode_IsAlpha(ch) || _PyUnicode_IsDecimalDigit(ch) || _PyUnicode_IsDigit(ch) || _PyUnicode_IsNumeric(ch);
}
// the functions the C calls by their own names
bool unicode_is_cased(std::uint32_t ch) { return _PyUnicode_IsCased(ch) != 0; }
bool unicode_is_case_ignorable(std::uint32_t ch) { return _PyUnicode_IsCaseIgnorable(ch) != 0; }
bool unicode_is_xid_start(std::uint32_t ch) { return _PyUnicode_IsXidStart(ch) != 0; }
bool unicode_is_xid_continue(std::uint32_t ch) { return _PyUnicode_IsXidContinue(ch) != 0; }
int unicode_lower_full(std::uint32_t ch, std::uint32_t* out) { return _PyUnicode_ToLowerFull(ch, out); }
int unicode_upper_full(std::uint32_t ch, std::uint32_t* out) { return _PyUnicode_ToUpperFull(ch, out); }
int unicode_title_full(std::uint32_t ch, std::uint32_t* out) { return _PyUnicode_ToTitleFull(ch, out); }
int unicode_fold_full(std::uint32_t ch, std::uint32_t* out) { return _PyUnicode_ToFoldedFull(ch, out); }

// Objects/unicodeobject.c: what int(), float() and complex() parse a str as. ASCII is itself; past it a Unicode space is a space and a
// decimal digit its ASCII digit, and the first character that is neither (DEL among them) is a '?' that ends the text
const std::string& decimal_and_space_to_ascii(const Str* s, std::string& out) {
    if (s->ascii) return s->text;                // "If the string is already ASCII, just return the same string"
    out.clear();
    out.reserve(s->length);
    for (std::size_t i = 0; i < s->length; ++i) {
        std::uint32_t ch = s->at(i);
        if (ch < 127) {
            out += static_cast<char>(ch);
        } else if (unicode_is_space(ch)) {
            out += ' ';
        } else {
            int decimal = unicode_to_decimal(ch);
            if (decimal < 0) {
                out += '?';
                break;
            }
            out += static_cast<char>('0' + decimal);
        }
    }
    return out;
}
bool is_identifier(const Str* s) {               // PyUnicode_IsIdentifier: XID_Start or '_', then XID_Continue
    if (s->length == 0) return false;
    if (s->at(0) != U'_' && !unicode_is_xid_start(s->at(0))) return false;
    for (std::size_t i = 1; i < s->length; ++i)
        if (!unicode_is_xid_continue(s->at(i))) return false;
    return true;
}
}  // namespace bella
