"""unicodedata, in Python (Modules/unicodedata.c), over the C's algorithms and the pin's databases in C++ (runtime/src/unicodedata.cpp: a
primitive `_ucd_<operation>` each, which converts its argument as the clinic does, a character or a str, before it reads the databases;
RL-436); see itertools.py beside it. What else the C does with objects is here: the calling conventions, through the runtime's checks
(`_cfunction_o`, `_cfunction_fastcall`), a name read as a str's UTF-8 or a bytes object's bytes, the module's functions and the UCD type's
methods, one C function each, given the module or the 3.2.0 database as self (UCD_Check is `old`), the UCD type and its one instance, the
grapheme cluster iterator and its segments (no names of the module, as in C), and the capsule.
"""
__all__ = ["UCD", "_ucnhash_CAPI", "bidirectional", "block", "category", "combining", "decimal", "decomposition", "digit", "east_asian_width",
           "extended_pictographic", "grapheme_cluster_break", "indic_conjunct_break", "is_normalized", "isxidcontinue", "isxidstart",
           "iter_graphemes", "lookup", "mirrored", "name", "normalize", "numeric", "ucd_3_2_0", "unidata_version"]
__name__ = "unicodedata"
__hidden_classes__ = ["Segment", "GraphemeBreakIterator"]   # types of the module that are no names of it

try:
    _ucd_category                                # noqa: B018  # the C's algorithms over the databases, one primitive each
    _cfunction_o                                 # noqa: B018  # METH_O's check
    _cfunction_fastcall                          # noqa: B018  # METH_FASTCALL's, with _PyArg_CheckPositional
    _number_index                                # noqa: B018  # PyNumber_Index
    _tp_name                                     # noqa: B018  # Py_TYPE(obj)->tp_name
    _bella_new_instance                          # noqa: B018  # tp_alloc
    _bella_refuse                                # noqa: B018  # a stop by name
    _has_slot                                    # noqa: B018  # a slot of the type, by its own MRO and dicts: the runtime's (RL-644)
except NameError:
    def _parsed_argument_message(prefix: str, value: object) -> str:
        name = "None" if value is None else _tp_name(value)
        return (prefix.encode() + name.encode()[:50]).decode()

    from collections.abc import Callable
    from typing import Any

    def _missing(*args: object) -> Any:
        raise ImportError("this file needs the runtime's primitives")

    _ucd_decimal: Callable[..., Any] = _missing
    _ucd_digit: Callable[..., Any] = _missing
    _ucd_numeric: Callable[..., Any] = _missing
    _ucd_category: Callable[..., Any] = _missing
    _ucd_bidirectional: Callable[..., Any] = _missing
    _ucd_combining: Callable[..., Any] = _missing
    _ucd_mirrored: Callable[..., Any] = _missing
    _ucd_east_asian_width: Callable[..., Any] = _missing
    _ucd_decomposition: Callable[..., Any] = _missing
    _ucd_name: Callable[..., Any] = _missing
    _ucd_lookup: Callable[..., Any] = _missing
    _ucd_is_normalized: Callable[..., Any] = _missing
    _ucd_normalize: Callable[..., Any] = _missing
    _ucd_block: Callable[..., Any] = _missing
    _ucd_grapheme_cluster_break: Callable[..., Any] = _missing
    _ucd_indic_conjunct_break: Callable[..., Any] = _missing
    _ucd_extended_pictographic: Callable[..., Any] = _missing
    _ucd_isxidstart: Callable[..., Any] = _missing
    _ucd_isxidcontinue: Callable[..., Any] = _missing
    _ucd_length: Callable[..., Any] = _missing
    _ucd_next_break: Callable[..., Any] = _missing
    _ucd_substring: Callable[..., Any] = _missing
    _ucd_unidata_version: Callable[..., Any] = _missing
    _ucd_name_maxlen: Callable[..., Any] = _missing
    _ucd_capsule: Callable[..., Any] = _missing
    _cfunction_o: Callable[..., Any] = _missing
    _cfunction_fastcall: Callable[..., Any] = _missing
    _number_index: Callable[..., int] = _missing
    _tp_name: Callable[..., str] = _missing
    _bella_new_instance: Callable[..., Any] = _missing
    _bella_refuse: Callable[..., Any] = _missing
    _has_slot: Callable[..., bool] = _missing

unidata_version = _ucd_unidata_version()         # UNIDATA_VERSION, as the copied database says it
_NAME_MAXLEN = _ucd_name_maxlen()                # NAME_MAXLEN, as the copied names say it
_SSIZE_MAX = 2**63 - 1                           # PY_SSIZE_T_MAX


# ---- the clinic's converters (the calling conventions' checks are the runtime's, _cfunction_o and _cfunction_fastcall; the
# character and str conversions of the functions below are their primitives') ----
def _type_name(value: object) -> str:            # _PyArg_BadArgument's "not %.50s": 50 bytes of the UTF-8, no character cut
    return "None" if value is None else bytes.decode(str.encode(_tp_name(value), "utf-8")[:50], "utf-8", "ignore")


def _unicode(name: str, which: str, value: object) -> object:   # unicode: PyUnicode_Check, for iter_graphemes
    if not issubclass(type(value), str):
        raise TypeError(name + "() " + which + " must be str, not " + _type_name(value))
    return value


def _ssize(value: object) -> int:                # Py_ssize_t's converter
    out = _number_index(value)
    if not -(2**63) <= out < 2**63:
        raise OverflowError("Python int too large to convert to C ssize_t")
    return out


def _name_bytes(value: object) -> object:        # PyArg_Parse's "s#": a str's UTF-8, or a buffer that need not be released (bytes)
    if issubclass(type(value), str):
        return str.encode(value, "utf-8")  # type: ignore[arg-type]
    if issubclass(type(value), bytes):
        return value
    if issubclass(type(value), (bytearray, memoryview)):
        raise TypeError(_parsed_argument_message("lookup() argument must be read-only bytes-like object, not ", value))
    if _has_slot(value, "__buffer__"):
        _bella_refuse("[P2+] the buffer protocol (__buffer__)")
    raise TypeError("a bytes-like object is required, not '" + _tp_name(value, 100) + "'")


# ---- the C's functions: each one serves the module (old is False) and the UCD type (old is True) ----
def _decimal(qualname: str, old: bool, args: tuple[object, ...], kwds: dict[str, object]) -> object:
    _cfunction_fastcall(qualname, "decimal", args, kwds, 1, 2)
    rc = _ucd_decimal(args[0], old)
    if rc < 0:
        if len(args) < 2:
            raise ValueError("not a decimal")
        return args[1]
    return rc


def _digit(qualname: str, old: bool, args: tuple[object, ...], kwds: dict[str, object]) -> object:
    _cfunction_fastcall(qualname, "digit", args, kwds, 1, 2)
    rc = _ucd_digit(args[0])
    if rc < 0:
        if len(args) < 2:
            raise ValueError("not a digit")
        return args[1]
    return rc


def _numeric(qualname: str, old: bool, args: tuple[object, ...], kwds: dict[str, object]) -> object:
    _cfunction_fastcall(qualname, "numeric", args, kwds, 1, 2)
    rc = _ucd_numeric(args[0], old)
    if rc == -1.0:
        if len(args) < 2:
            raise ValueError("not a numeric character")
        return args[1]
    return rc


def _is_normalized(qualname: str, old: bool, args: tuple[object, ...], kwds: dict[str, object]) -> object:
    _cfunction_fastcall(qualname, "is_normalized", args, kwds, 2, 2)
    return _ucd_is_normalized(args[0], args[1], old)


def _normalize(qualname: str, old: bool, args: tuple[object, ...], kwds: dict[str, object]) -> object:
    _cfunction_fastcall(qualname, "normalize", args, kwds, 2, 2)
    return _ucd_normalize(args[0], args[1], old)


def _name(qualname: str, old: bool, args: tuple[object, ...], kwds: dict[str, object]) -> object:
    _cfunction_fastcall(qualname, "name", args, kwds, 1, 2)
    result = _ucd_name(args[0], old)
    if result is None:
        if len(args) < 2:
            raise ValueError("no such name")
        return args[1]
    return result


def _lookup(qualname: str, old: bool, args: tuple[object, ...], kwds: dict[str, object]) -> object:
    name = _name_bytes(_cfunction_o(qualname, args, kwds))
    if bytes.__len__(name) > _NAME_MAXLEN:  # type: ignore[arg-type]
        raise KeyError("name too long")
    result = _ucd_lookup(name, old)
    if result is None:                           # "%s": the name up to its first NUL, decoded as UTF-8 with replacements
        shown = bytes.decode(bytes.partition(name, b"\x00")[0], "utf-8", "replace")  # type: ignore[arg-type]
        raise KeyError("undefined character name '" + shown + "'")
    return result


# ---- the module's functions ----
def decimal(*args: object, **kwds: object) -> object:
    """Converts a Unicode character into its equivalent decimal value.

Returns the decimal value assigned to the character chr as integer.
If no such value is defined, default is returned, or, if not given,
ValueError is raised."""
    return _decimal("unicodedata.decimal", False, args, kwds)


def digit(*args: object, **kwds: object) -> object:
    """Converts a Unicode character into its equivalent digit value.

Returns the digit value assigned to the character chr as integer.
If no such value is defined, default is returned, or, if not given,
ValueError is raised."""
    return _digit("unicodedata.digit", False, args, kwds)


def numeric(*args: object, **kwds: object) -> object:
    """Converts a Unicode character into its equivalent numeric value.

Returns the numeric value assigned to the character chr as float.
If no such value is defined, default is returned, or, if not given,
ValueError is raised."""
    return _numeric("unicodedata.numeric", False, args, kwds)


def category(*args: object, **kwds: object) -> object:
    """Returns the general category assigned to the character chr as string."""
    return _ucd_category(_cfunction_o("unicodedata.category", args, kwds), False)


def bidirectional(*args: object, **kwds: object) -> object:
    """Returns the bidirectional class assigned to the character chr as string.

If no such value is defined, an empty string is returned."""
    return _ucd_bidirectional(_cfunction_o("unicodedata.bidirectional", args, kwds), False)


def combining(*args: object, **kwds: object) -> object:
    """Returns the canonical combining class assigned to the character chr as integer.

Returns 0 if no combining class is defined."""
    return _ucd_combining(_cfunction_o("unicodedata.combining", args, kwds), False)


def mirrored(*args: object, **kwds: object) -> object:
    """Returns the mirrored property assigned to the character chr as integer.

Returns 1 if the character has been identified as a "mirrored"
character in bidirectional text, 0 otherwise."""
    return _ucd_mirrored(_cfunction_o("unicodedata.mirrored", args, kwds), False)


def east_asian_width(*args: object, **kwds: object) -> object:
    """Returns the east asian width assigned to the character chr as string."""
    return _ucd_east_asian_width(_cfunction_o("unicodedata.east_asian_width", args, kwds), False)


def decomposition(*args: object, **kwds: object) -> object:
    """Returns the character decomposition mapping assigned to the character chr as string.

An empty string is returned in case no such mapping is defined."""
    return _ucd_decomposition(_cfunction_o("unicodedata.decomposition", args, kwds), False)


def name(*args: object, **kwds: object) -> object:
    """Returns the name assigned to the character chr as a string.

If no name is defined, default is returned, or, if not given,
ValueError is raised."""
    return _name("unicodedata.name", False, args, kwds)


def lookup(*args: object, **kwds: object) -> object:
    """Look up character by name.

If a character with the given name is found, return the
corresponding character.  If not found, KeyError is raised."""
    return _lookup("unicodedata.lookup", False, args, kwds)


def is_normalized(*args: object, **kwds: object) -> object:
    """Return whether the Unicode string unistr is in the normal form 'form'.

Valid values for form are 'NFC', 'NFKC', 'NFD', and 'NFKD'."""
    return _is_normalized("unicodedata.is_normalized", False, args, kwds)


def normalize(*args: object, **kwds: object) -> object:
    """Return the normal form 'form' for the Unicode string unistr.

Valid values for form are 'NFC', 'NFKC', 'NFD', and 'NFKD'."""
    return _normalize("unicodedata.normalize", False, args, kwds)


# the module's own: no UCD method has them
def block(*args: object, **kwds: object) -> object:
    """Return block assigned to the character chr."""
    return _ucd_block(_cfunction_o("unicodedata.block", args, kwds))


def grapheme_cluster_break(*args: object, **kwds: object) -> object:
    """Returns the Grapheme_Cluster_Break property assigned to the character."""
    return _ucd_grapheme_cluster_break(_cfunction_o("unicodedata.grapheme_cluster_break", args, kwds))


def indic_conjunct_break(*args: object, **kwds: object) -> object:
    """Returns the Indic_Conjunct_Break property assigned to the character."""
    return _ucd_indic_conjunct_break(_cfunction_o("unicodedata.indic_conjunct_break", args, kwds))


def extended_pictographic(*args: object, **kwds: object) -> object:
    """Returns the Extended_Pictographic property assigned to the character, as boolean."""
    return _ucd_extended_pictographic(_cfunction_o("unicodedata.extended_pictographic", args, kwds))


def isxidstart(*args: object, **kwds: object) -> object:
    """Return True if the character has the XID_Start property, else False."""
    return _ucd_isxidstart(_cfunction_o("unicodedata.isxidstart", args, kwds))


def isxidcontinue(*args: object, **kwds: object) -> object:
    """Return True if the character has the XID_Continue property, else False."""
    return _ucd_isxidcontinue(_cfunction_o("unicodedata.isxidcontinue", args, kwds))


def iter_graphemes(*args: object, **kwds: object) -> object:
    """Returns an iterator to iterate over grapheme clusters.

It uses extended grapheme cluster rules from TR29."""
    _cfunction_fastcall("unicodedata.iter_graphemes", "iter_graphemes", args, kwds, 1, 3)
    unistr = _unicode("iter_graphemes", "argument 1", args[0])
    start = _ssize(args[1]) if len(args) > 1 else 0
    end = _ssize(args[2]) if len(args) > 2 else _SSIZE_MAX
    length = _ucd_length(unistr)
    if end > length:                             # ADJUST_INDICES
        end = length
    elif end < 0:
        end += length
        end = max(end, 0)
    if start < 0:
        start += length
        start = max(start, 0)
    it = _bella_new_instance(GraphemeBreakIterator)
    it._a_string = unistr                        # _Py_InitGraphemeBreak
    it._b_state = (start, start, end, 0, 0, 0, 0)   # start, pos, end, gcb, ep_state, incb_state, ri_flag
    return it


# ---- the types ----
class UCD:
    __slots__ = ("_a_name",)

    @property
    def unidata_version(self) -> str:            # a read-only member
        return self._a_name

    def decimal(*args: object, **kwds: object) -> object:  # noqa: N805
        """Converts a Unicode character into its equivalent decimal value.

Returns the decimal value assigned to the character chr as integer.
If no such value is defined, default is returned, or, if not given,
ValueError is raised."""
        return _decimal("UCD.decimal", True, args[1:], kwds)

    def digit(*args: object, **kwds: object) -> object:  # noqa: N805
        """Converts a Unicode character into its equivalent digit value.

Returns the digit value assigned to the character chr as integer.
If no such value is defined, default is returned, or, if not given,
ValueError is raised."""
        return _digit("UCD.digit", True, args[1:], kwds)

    def numeric(*args: object, **kwds: object) -> object:  # noqa: N805
        """Converts a Unicode character into its equivalent numeric value.

Returns the numeric value assigned to the character chr as float.
If no such value is defined, default is returned, or, if not given,
ValueError is raised."""
        return _numeric("UCD.numeric", True, args[1:], kwds)

    def category(*args: object, **kwds: object) -> object:  # noqa: N805
        """Returns the general category assigned to the character chr as string."""
        return _ucd_category(_cfunction_o("UCD.category", args[1:], kwds), True)

    def bidirectional(*args: object, **kwds: object) -> object:  # noqa: N805
        """Returns the bidirectional class assigned to the character chr as string.

If no such value is defined, an empty string is returned."""
        return _ucd_bidirectional(_cfunction_o("UCD.bidirectional", args[1:], kwds), True)

    def combining(*args: object, **kwds: object) -> object:  # noqa: N805
        """Returns the canonical combining class assigned to the character chr as integer.

Returns 0 if no combining class is defined."""
        return _ucd_combining(_cfunction_o("UCD.combining", args[1:], kwds), True)

    def mirrored(*args: object, **kwds: object) -> object:  # noqa: N805
        """Returns the mirrored property assigned to the character chr as integer.

Returns 1 if the character has been identified as a "mirrored"
character in bidirectional text, 0 otherwise."""
        return _ucd_mirrored(_cfunction_o("UCD.mirrored", args[1:], kwds), True)

    def east_asian_width(*args: object, **kwds: object) -> object:  # noqa: N805
        """Returns the east asian width assigned to the character chr as string."""
        return _ucd_east_asian_width(_cfunction_o("UCD.east_asian_width", args[1:], kwds), True)

    def decomposition(*args: object, **kwds: object) -> object:  # noqa: N805
        """Returns the character decomposition mapping assigned to the character chr as string.

An empty string is returned in case no such mapping is defined."""
        return _ucd_decomposition(_cfunction_o("UCD.decomposition", args[1:], kwds), True)

    def name(*args: object, **kwds: object) -> object:  # noqa: N805
        """Returns the name assigned to the character chr as a string.

If no name is defined, default is returned, or, if not given,
ValueError is raised."""
        return _name("UCD.name", True, args[1:], kwds)

    def lookup(*args: object, **kwds: object) -> object:  # noqa: N805
        """Look up character by name.

If a character with the given name is found, return the
corresponding character.  If not found, KeyError is raised."""
        return _lookup("UCD.lookup", True, args[1:], kwds)

    def is_normalized(*args: object, **kwds: object) -> object:  # noqa: N805
        """Return whether the Unicode string unistr is in the normal form 'form'.

Valid values for form are 'NFC', 'NFKC', 'NFD', and 'NFKD'."""
        return _is_normalized("UCD.is_normalized", True, args[1:], kwds)

    def normalize(*args: object, **kwds: object) -> object:  # noqa: N805
        """Return the normal form 'form' for the Unicode string unistr.

Valid values for form are 'NFC', 'NFKC', 'NFD', and 'NFKD'."""
        return _normalize("UCD.normalize", True, args[1:], kwds)


class Segment:
    __slots__ = ("_a_string", "_b_start", "_c_end")

    @property
    def start(self) -> int:                      # a read-only member
        return self._b_start

    @property
    def end(self) -> int:
        return self._c_end

    def __str__(self) -> str:                    # Segment_str: PyUnicode_Substring
        return _ucd_substring(self._a_string, self._b_start, self._c_end)  # type: ignore[no-any-return]

    def __repr__(self) -> str:
        return "<Segment " + str(self._b_start) + ":" + str(self._c_end) + ">"


class GraphemeBreakIterator:
    __slots__ = ("_a_string", "_b_state")

    def __iter__(self) -> GraphemeBreakIterator:   # PyObject_SelfIter
        return self

    def __next__(self) -> Segment:               # GBI_iternext
        start = self._b_state[0]
        pos, self._b_state = _ucd_next_break(self._a_string, self._b_state)
        if pos < 0:
            raise StopIteration
        s = _bella_new_instance(Segment)
        s._a_string = self._a_string
        s._b_start = start
        s._c_end = pos
        return s  # type: ignore[no-any-return]


ucd_3_2_0 = _bella_new_instance(UCD)             # new_previous_version: Unicode database version 3.2.0 used by the IDNA encoding
ucd_3_2_0._a_name = "3.2.0"
_ucnhash_CAPI = _ucd_capsule()
