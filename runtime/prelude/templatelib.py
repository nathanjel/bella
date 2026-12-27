"""The t-string types, in Python (Objects/templateobject.c, Objects/interpolationobject.c): Template, Interpolation and the template
iterator, which string.templatelib takes from type(t""); the intrinsics `template` and `interpolation` are what BUILD_TEMPLATE and
BUILD_INTERPOLATION make. The three are built-in types of no module's namespace: __hidden_classes__ presents them as C types."""

__all__: list[str] = []
__intrinsics__ = ["template", "interpolation"]
__hidden_classes__ = ["Template", "Interpolation", "TemplateIter"]

try:
    _tp_name                                     # noqa: B018  # Py_TYPE(obj)->tp_name
    _bella_new_instance                          # noqa: B018  # tp_alloc: this type's __new__ makes its instance
    _repr_text                                   # noqa: B018  # %R: the characters of an object's repr, an exact str (RL-748's class)
    _type_name                                   # noqa: B018  # _PyType_Name(Py_TYPE(x)): tp_name after its last dot, no attribute of the class (RL-767)
    _class_name                                  # noqa: B018  # _PyType_Name of a class itself
    _type_fullname                               # noqa: B018  # %T: the fully qualified name of an object's type
except NameError:
    from typing import Any

    def _import_module_attr(module: str, name: str) -> Any:
        raise ImportError("this file needs the runtime's primitives")

    def _arg_type(value: object) -> str:
        return "None" if value is None else _tp_name(value).encode()[:50].decode("utf-8", "ignore")

    _bella_new_instance = object.__new__

    def _tp_name(obj: object) -> str:
        t = type(obj)
        return t.__name__ if t.__module__ in ("builtins", "__main__") else t.__module__ + "." + t.__name__

    def _repr_text(value: object) -> str:        # a stand-in for CPython's run of this file
        return str.__str__(repr(value))

    def _type_fullname(value: object) -> str:    # a stand-in for CPython's run of this file
        cls = type(value)
        return cls.__qualname__ if cls.__module__ in ("builtins", "__main__") else cls.__module__ + "." + cls.__qualname__

    def _type_name(value: object) -> str:        # a stand-in for CPython's run of this file
        return type(value).__name__

    def _class_name(cls: type) -> str:           # a stand-in for CPython's run of this file
        return cls.__name__


def _new_receiver(args: tuple[object, ...], owner: type, shown: str) -> None:   # tp_new_wrapper's checks
    if not args:
        raise TypeError(shown + ".__new__(): not enough arguments")
    cls = args[0]
    if not issubclass(type(cls), type):
        raise TypeError(shown + ".__new__(X): X is not a type object (" + _tp_name(cls) + ")")
    if not issubclass(cls, owner):  # type: ignore[arg-type]
        raise TypeError(shown + ".__new__(" + _class_name(cls) + "): " + _class_name(cls) + " is not a subtype of " + shown)  # type: ignore[attr-defined]


class Interpolation:
    """Interpolation object"""

    __module__ = "string.templatelib"
    __slots__ = ("_value", "_expression", "_conversion", "_format_spec")
    __match_args__ = ("value", "expression", "conversion", "format_spec")

    def __new__(*args: object, **kwds: object) -> Interpolation:   # noqa: N805  # interpolation_new (Argument Clinic)
        _new_receiver(args, Interpolation, "string.templatelib.Interpolation")
        names = ("value", "expression", "conversion", "format_spec")
        given = args[1:]
        if len(given) + len(kwds) > 4:
            raise TypeError("Interpolation() takes at most 4 " + ("keyword " if not given else "") + "arguments (" + str(len(given) + len(kwds)) + " given)")
        values: list[object] = list(given)
        for name in names[len(given):]:
            if name in kwds:
                values.append(kwds.pop(name))
            else:
                values.append(_ABSENT)
        if values[0] is _ABSENT:                 # _PyArg_UnpackKeywords: a missing argument, then the leftover keywords (RL-1173)
            raise TypeError("Interpolation() missing required argument 'value' (pos 1)")
        for key in kwds:
            if key in names:
                raise TypeError("argument for Interpolation() given by name ('" + key + "') and position (" + str(names.index(key) + 1) + ")")
        for key in kwds:
            raise TypeError("Interpolation() got an unexpected keyword argument '" + key + "'")
        value, expression, conversion, format_spec = values
        if expression is _ABSENT:
            expression = ""
        elif not issubclass(type(expression), str):
            raise TypeError("Interpolation() argument 'expression' must be str, not " + _arg_type(expression))
        if conversion is _ABSENT:
            conversion = None
        elif conversion is not None:             # _conversion_converter
            if not issubclass(type(conversion), str):
                raise TypeError("Interpolation() argument 'conversion' must be str, not " + _type_fullname(conversion))   # %T
            if len(conversion) != 1 or conversion not in ("a", "r", "s"):
                raise ValueError("Interpolation() argument 'conversion' must be one of 's', 'a' or 'r'")
        if format_spec is _ABSENT:
            format_spec = ""
        elif not issubclass(type(format_spec), str):
            raise TypeError("Interpolation() argument 'format_spec' must be str, not " + _arg_type(format_spec))
        self: Interpolation = _bella_new_instance(args[0])
        self._value = value
        self._expression = expression
        self._conversion = conversion
        self._format_spec = format_spec
        return self

    @property
    def value(self) -> object:
        return self._value

    @property
    def expression(self) -> object:
        return self._expression

    @property
    def conversion(self) -> object:
        return self._conversion

    @property
    def format_spec(self) -> object:
        return self._format_spec

    def __repr__(self) -> str:                   # interpolation_repr: %s(%R, %R, %R, %R) with _PyType_Name
        return _type_name(self) + "(" + _repr_text(self._value) + ", " + _repr_text(self._expression) + ", " + _repr_text(self._conversion) + ", " + _repr_text(self._format_spec) + ")"

    def __reduce__(self) -> object:
        """__reduce__() -> (cls, state)"""
        return (type(self), (self._value, self._expression, self._conversion, self._format_spec))


class _Absent:
    pass


_ABSENT = _Absent()


def _build(strings: tuple[str, ...], interpolations: tuple[Interpolation, ...]) -> Template:   # _PyTemplate_Build
    self: Template = _bella_new_instance(Template)
    self._strings = strings
    self._interpolations = interpolations
    return self


class Template:
    """Template object"""

    __module__ = "string.templatelib"
    __slots__ = ("_strings", "_interpolations")

    def __new__(*args: object, **kwds: object) -> Template:   # noqa: N805  # template_new
        _new_receiver(args, Template, "string.templatelib.Template")
        if kwds:
            raise TypeError("Template.__new__ only accepts *args arguments")
        for item in args[1:]:
            if not issubclass(type(item), str) and type(item) is not Interpolation:
                raise TypeError("Template.__new__ *args need to be of type 'str' or 'Interpolation', got " + _type_fullname(item))   # %T
        strings: list[str] = []
        interpolations: list[Interpolation] = []
        last_was_str = False
        for item in args[1:]:
            if issubclass(type(item), str):
                if last_was_str:
                    strings[-1] = str.__add__(strings[-1], item)   # PyUnicode_Concat
                else:
                    strings.append(item)
                last_was_str = True
            else:
                if not last_was_str:
                    strings.append("")
                interpolations.append(item)  # type: ignore[arg-type]
                last_was_str = False
        if not last_was_str:
            strings.append("")
        return _build(tuple(strings), tuple(interpolations))

    @property
    def strings(self) -> object:
        return self._strings

    @property
    def interpolations(self) -> object:
        return self._interpolations

    @property
    def values(self) -> object:                  # template_values_get
        return tuple(i._value for i in self._interpolations)

    def __repr__(self) -> str:                   # template_repr
        return _type_name(self) + "(strings=" + _repr_text(self._strings) + ", interpolations=" + _repr_text(self._interpolations) + ")"

    def __iter__(self) -> TemplateIter:        # template_iter
        it: TemplateIter = _bella_new_instance(TemplateIter)
        it._stringsiter = iter(self._strings)
        it._interpolationsiter = iter(self._interpolations)
        it._from_strings = True
        return it

    def __add__(self, other: object) -> Template:   # sq_concat: _PyTemplate_Concat
        if type(other) is not Template:
            raise TypeError('can only concatenate string.templatelib.Template (not "' + _type_fullname(other) + '") to string.templatelib.Template')
        left, right = self._strings, other._strings
        strings = (*left[:-1], str.__add__(left[-1], right[0]), *right[1:])   # template_strings_concat
        return _build(strings, self._interpolations + other._interpolations)

    def __reduce__(self) -> object:             # template_reduce
        unpickle = _import_module_attr("string.templatelib", "_template_unpickle")
        return (unpickle, (self._strings, self._interpolations))


class TemplateIter:
    """Template iterator object"""

    __module__ = "string.templatelib"
    __slots__ = ("_stringsiter", "_interpolationsiter", "_from_strings")

    def __iter__(self) -> TemplateIter:
        return self

    def __next__(self) -> object:                # templateiter_next: a string, then an interpolation; an empty string is skipped
        if self._from_strings:
            self._from_strings = False
            item = next(self._stringsiter)
            if str.__len__(item) == 0:           # PyUnicode_GET_LENGTH: the string's own length, not a subclass's __len__ (A13 #6)
                item = next(self._interpolationsiter)
                self._from_strings = True
            return item
        self._from_strings = True
        return next(self._interpolationsiter)


template = Template
interpolation = Interpolation
