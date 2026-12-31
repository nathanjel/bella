# bella: the types and functions CPython writes in C that the runtime keeps in _frozen_importlib's namespace: types.GenericAlias,
# the sentinel type, typing.Union, types.SimpleNamespace (Objects/genericaliasobject.c, sentinelobject.c, unionobject.c,
# namespaceobject.c), the struct sequences (Objects/structseq.c), what sys holds as named tuples (Python/sysmodule.c) and what
# object says to whoever copies an instance (Objects/typeobject.c). The file runs after bootstrap.py over the same namespace, so
# each name here is one of that module's, but through a module of its own: the C these stand for calls its C functions and sees
# nothing a program does to the builtins, so a builtin is found here in the builtins as they were at the program's start, where
# bootstrap.py, CPython's import text, reads the builtins module's as CPython's does (RL-1106). No docstring: the namespace's
# __doc__ is bootstrap.py's.

# ---- types.GenericAlias ----

# bella: Objects/genericaliasobject.c in Python; present_as_c_types names it types.GenericAlias and
# gives it __parameters__ and __typing_unpacked_tuple_args__ as getsets. Its tp_getattro, which
# passes every other name on to the origin, is the runtime's (getattr_impl): a program's class
# overriding __getattribute__ is [P2+], and a read here would find this class's own __doc__.

_ga_absent = object()
_GA_OWN = ('__class__', '__origin__', '__args__', '__unpacked__', '__parameters__',
           '__typing_unpacked_tuple_args__', '__mro_entries__', '__reduce_ex__', '__reduce__')


def _ga_check(value, kind):
    # bella: PyTuple_Check and the others read the type, never __class__
    return issubclass(type(value), kind)


def _ga_type_name(value):
    # bella: %T, PyType_GetFullyQualifiedName: the runtime's, which asks no attribute of the class (RL-754)
    return _type_fullname(value)


def _ga_index(params, item):
    i = 0
    for p in params:
        if p is item:
            return i
        i += 1
    return -1


def _typing_type_repr(p):
    """_Py_typing_type_repr."""
    if p is ...:
        return '...'
    if p is type(None):
        return 'None'
    # what the C has in hand it writes with PyUnicodeWriter_WriteStr, which is str() of it: of the repr's result too, so a
    # __repr__ that returns an instance of a str subclass has that instance's __str__ asked (RL-748's class)
    if hasattr(p, '__origin__') and hasattr(p, '__args__'):
        return _str_text(repr(p))               # it looks like a GenericAlias
    qualname = getattr(p, '__qualname__', _ga_absent)
    if qualname is _ga_absent:
        return _str_text(repr(p))
    module = getattr(p, '__module__', None)
    if module is None:
        return _str_text(repr(p))
    if _ga_check(module, str) and _own_data(module) == 'builtins':
        return _str_text(str(qualname))                # builtins don't need a module name
    return _str_text(module) + '.' + _str_text(qualname)   # "%S.%S"


def _make_parameters(args):
    """_Py_make_parameters."""
    parameters = []

    def add(item):
        if _ga_index(parameters, item) < 0:
            parameters.append(item)

    # a tuple is read with PyTuple_GET_SIZE and PyTuple_GET_ITEM: its own items, whatever its class defines (RL-781); a
    # list goes through PySequence_Tuple, which iterates it
    for t in (_own_data(args) if _ga_check(args, tuple) else tuple(args)):
        if _ga_check(t, type):                         # not __parameters__ of a bare Python class
            continue
        if hasattr(t, '__typing_subst__'):
            add(t)
            continue
        subparams = getattr(t, '__parameters__', _ga_absent)
        if subparams is _ga_absent and (_ga_check(t, tuple) or _ga_check(t, list)):
            subparams = _make_parameters(t)            # lists and tuples, recursively
        if subparams is not _ga_absent and _ga_check(subparams, tuple):
            for t2 in _own_data(subparams):
                add(t2)
    return tuple(parameters)


def _ga_has_iter(param):
    # bella: Py_TYPE(param)->tp_iter: a TypeVarTuple
    return _has_slot(param, '__iter__')


def _subs_tvars(obj, params, argitems):
    """subs_tvars: list[T] with params (T, S) and argitems (str, int) is list[str]."""
    subparams = getattr(obj, '__parameters__', _ga_absent)
    if subparams is _ga_absent or not _ga_check(subparams, tuple):
        return obj
    subparams = _own_data(subparams)                   # PyTuple_GET_SIZE and PyTuple_GET_ITEM (RL-781)
    if not subparams:
        return obj
    subargs = []
    for arg in subparams:
        iparam = _ga_index(params, arg)
        if iparam >= 0:
            param = params[iparam]
            arg = argitems[iparam]
            if _ga_has_iter(param) and _ga_check(arg, tuple):
                subargs.extend(_own_data(arg))         # tuple_extend, from the tuple's own items
                continue
        subargs.append(arg)
    return obj[tuple(subargs)]


def _is_unpacked_typevartuple(arg):
    if _ga_check(arg, type):
        return False
    return bool(getattr(arg, '__typing_is_unpacked_typevartuple__', False))


def _unpacked_tuple_args(arg):
    if _ga_check(arg, GenericAlias) and arg.__unpacked__ and arg.__origin__ is tuple:
        return arg.__args__
    result = getattr(arg, '__typing_unpacked_tuple_args__', None)
    return result


def _unpack_args(item):
    newargs = []
    for one in (_own_data(item) if _ga_check(item, tuple) else (item,)):
        if not _ga_check(one, type):
            subargs = _unpacked_tuple_args(one)
            if subargs is not None and _ga_check(subargs, tuple):
                own = _own_data(subargs)               # the size and the last item are the tuple's own (RL-781)
                if not (own and own[-1] is ...):
                    newargs[len(newargs):] = subargs   # PyList_SetSlice, which iterates a tuple of a class of the program's
                    continue
        newargs.append(one)
    return tuple(newargs)


def _subs_parameters(self, args, parameters, item):
    """_Py_subs_parameters: t = dict[T, list[S]]; t[str, int] has the new args (str, list[int])."""
    nparams = len(parameters)
    if nparams == 0:
        raise TypeError(_repr_text(self) + ' is not a generic class')
    item = _unpack_args(item)
    for param in parameters:
        prepare = getattr(param, '__typing_prepare_subst__', None)
        if prepare is not None:
            item = prepare(self, item if _ga_check(item, tuple) else (item,))
    argitems = _own_data(item) if _ga_check(item, tuple) else (item,)
    nitems = len(argitems)
    if nitems != nparams:
        raise TypeError(f"Too {'many' if nitems > nparams else 'few'} arguments for {_repr_text(self)}; "
                        f'actual {nitems}, expected {nparams}')
    newargs = []
    for arg in (_own_data(args) if _ga_check(args, tuple) else tuple(args)):
        if _ga_check(arg, type):
            newargs.append(arg)
            continue
        if _ga_check(arg, tuple) or _ga_check(arg, list):      # recursively, in lists and tuples
            subargs = _subs_parameters(self, arg, parameters, item)
            newargs.append(subargs if _ga_check(arg, tuple) else list(subargs))
            continue
        unpack = _is_unpacked_typevartuple(arg)
        subst = getattr(arg, '__typing_subst__', _ga_absent)
        if subst is not _ga_absent:
            iparam = _ga_index(parameters, arg)
            if iparam < 0:                             # stale: it gained __typing_subst__ later
                raise TypeError(f'argument {_repr_text(arg)} with __typing_subst__ was not found in __parameters__')
            new = subst(argitems[iparam])
        else:
            new = _subs_tvars(arg, parameters, argitems)
        if unpack:
            if not _ga_check(new, tuple):
                raise TypeError(f'expected __typing_subst__ of {_ga_type_name(arg)} objects to return a tuple, '
                                f'not {_ga_type_name(new)}')
            newargs.extend(_own_data(new))             # tuple_extend, from the tuple's own items
        else:
            newargs.append(new)
    return tuple(newargs)


def _ga_parameters(self):
    parameters = self._ga_parameters
    if parameters is None:
        parameters = _make_parameters(self.__args__)
        self._ga_parameters = parameters
    return parameters


def _ga_unpacked_tuple_args(self):
    if self.__unpacked__ and self.__origin__ is tuple:
        return self.__args__
    return None


def _ga_make(cls, origin, args, starred=False):
    """setup_ga, and Py_GenericAlias with cls GenericAlias."""
    self = _bella_new_instance(cls)
    self.__origin__ = origin
    self.__args__ = args if _ga_check(args, tuple) else (args,)
    self.__unpacked__ = starred
    self._ga_parameters = None
    return self


class generic_alias_iterator:

    __module__ = 'builtins'
    __slots__ = ('_ga_obj',)

    def __iter__(self):
        return self

    def __next__(self):
        obj = self._ga_obj
        self._ga_obj = None
        if obj is None:
            raise StopIteration
        return _ga_make(GenericAlias, obj.__origin__, obj.__args__, True)

    def __reduce__(self):
        return (_eval_builtin("iter"), (self._ga_obj,) if self._ga_obj is not None else ((),))


class GenericAlias:
    """Represent a PEP 585 generic type

For example, for t = list[int], t.__origin__ is list and t.__args__
is (int,)."""

    __module__ = 'types'
    __slots__ = ('__origin__', '__args__', '__unpacked__', '_ga_parameters')
    __readonly__ = ('__origin__', '__args__', '__unpacked__')   # bella: ga_members' Py_READONLY (runtime/src/call.cpp, note_prelude_class)

    def __new__(cls, *args, **kwds):
        if kwds:
            raise TypeError('GenericAlias() takes no keyword arguments')
        if len(args) != 2:
            raise TypeError(f'GenericAlias expected 2 arguments, got {len(args)}')
        return _ga_make(cls, args[0], args[1])

    def __repr__(self):
        parts = []
        for p in _own_data(self.__args__):             # PyTuple_GET_ITEM: a tuple of a class of the program's is its items
            if type(p) is list:                        # a ParamSpec's list of type arguments
                parts.append('[' + ', '.join([_typing_type_repr(x) for x in p]) + ']')
            else:
                parts.append(_typing_type_repr(p))
        inner = ', '.join(parts) if parts else '()'    # tuple[()]
        star = '*' if self.__unpacked__ else ''
        return star + _typing_type_repr(self.__origin__) + '[' + inner + ']'

    def __getitem__(self, item):
        newargs = _subs_parameters(self, self.__args__, _ga_parameters(self), item)
        return _ga_make(GenericAlias, self.__origin__, newargs, self.__unpacked__)

    def __hash__(self):
        return hash(self.__origin__) ^ hash(self.__args__)

    def __call__(self, /, *args, **kwds):
        obj = self.__origin__(*args, **kwds)
        try:
            obj.__orig_class__ = self
        except (AttributeError, TypeError):
            pass
        return obj

    def __eq__(self, other):
        if not _ga_check(other, GenericAlias):
            return NotImplemented
        if self.__unpacked__ != other.__unpacked__:
            return False
        a, b = self.__origin__, other.__origin__
        if not (a is b or a == b):                     # PyObject_RichCompareBool
            return False
        return self.__args__ == other.__args__

    def __ne__(self, other):
        if not _ga_check(other, GenericAlias):
            return NotImplemented
        return GenericAlias.__eq__(self, other) is not True

    def __lt__(self, other):   # ga_richcompare: only == and != compare
        return NotImplemented

    def __le__(self, other):
        return NotImplemented

    def __gt__(self, other):
        return NotImplemented

    def __ge__(self, other):
        return NotImplemented

    def __or__(self, other):
        return _union_type_or(self, other)

    def __ror__(self, other):
        return _union_type_or(other, self)

    def __mro_entries__(self, bases, /):
        return (self.__origin__,)

    def __instancecheck__(self, instance, /):
        raise TypeError('isinstance() argument 2 cannot be a parameterized generic')

    def __subclasscheck__(self, subclass, /):
        raise TypeError('issubclass() argument 2 cannot be a parameterized generic')

    def __reduce__(self):
        origin, args = self.__origin__, self.__args__
        if self.__unpacked__:
            it = iter(_ga_make(GenericAlias, origin, args))
            return (_eval_builtin("next"), (it,))
        return (type(self), (origin, args))

    def __dir__(self):
        names = dir(self.__origin__)
        for name in _GA_OWN:
            if name not in names:
                names.append(name)
        return names

    def __iter__(self):
        it = _bella_new_instance(generic_alias_iterator)
        it._ga_obj = self
        return it


# ---- sentinel ----

# bella: Objects/sentinelobject.c in Python; present_as_c_types puts it in builtins, and gives it __name__ and __module__
# as members, which a class statement cannot have, since a class has those of its own.

class sentinel:
    """sentinel(name, /, *, repr=None)
--

Create a unique sentinel object with the given name."""

    __slots__ = ('_s_name', '_s_module', '_s_repr')

    def __new__(*args, **kwds):                        # sentinel_new_impl
        if not args:
            raise TypeError('sentinel.__new__(): not enough arguments')
        cls = args[0]
        if not _ga_check(cls, type):
            raise TypeError(f'sentinel.__new__(X): X is not a type object ({_ga_type_name(cls)})')
        if not issubclass(cls, sentinel):
            raise TypeError(f'sentinel.__new__({_class_name(cls)}): {_class_name(cls)} is not a subtype of sentinel')
        given = len(args) - 1                          # _PyArg_UnpackKeywords's order (RL-1173): the counts, then the keywords
        if given + len(kwds) > 2:
            raise TypeError(f"sentinel() takes at most 2 {'keyword ' if given == 0 else ''}arguments ({given + len(kwds)} given)")
        if given != 1:
            raise TypeError(f'sentinel() takes exactly 1 positional argument ({given} given)')
        for key in kwds:
            if key != 'repr':
                raise TypeError(f"sentinel() got an unexpected keyword argument '{key}'")
        name = args[1]
        if not _ga_check(name, str):
            raise TypeError(f'sentinel() argument 1 must be str, not {_arg_type(name)}')
        given = kwds.get('repr')
        if given is not None and not _ga_check(given, str):
            raise TypeError(f"sentinel() argument 'repr' must be str or None, not {_arg_type(given)}")
        self = _bella_new_instance(cls)
        self._s_name = name
        self._s_module = _bella_caller_module()
        self._s_repr = given
        return self

    def __repr__(self):
        given = self._s_repr
        return self._s_name if given is None else given

    def __copy__(self):
        return self

    def __deepcopy__(self, memo, /):
        return self

    def __reduce__(self):
        return self._s_name

    def __or__(self, other):
        return _union_type_or(self, other)

    def __ror__(self, other):
        return _union_type_or(other, self)

    # tp_hash = PyObject_GenericHash and tp_richcompare = _Py_BaseObject_RichCompare: object's, as the type's own slots
    def __hash__(self):
        return object.__hash__(self)

    def __eq__(self, other):
        return object.__eq__(self, other)

    def __ne__(self, other):
        return object.__ne__(self, other)

    def __lt__(self, other):
        return object.__lt__(self, other)

    def __le__(self, other):
        return object.__le__(self, other)

    def __gt__(self, other):
        return object.__gt__(self, other)

    def __ge__(self, other):
        return object.__ge__(self, other)


# ---- typing.Union ----

# bella: Objects/unionobject.c in Python; present_as_c_types names it typing.Union, has no __new__ of its own to show
# (make_union alone makes one, as _bella_new_instance), and gives it __name__, __qualname__, __origin__ and
# __parameters__ as getsets. type.__or__ and type.__ror__ are the runtime's and come here, as _union_type_or.

_UNION_OWN = ('_union_hashable', '_union_unhashable', '_union_params')


_typealias_type = None                           # typing.TypeAliasType, once _typing has made it


def _set_typealias_type(t):
    global _typealias_type
    _typealias_type = t


def _is_unionable(obj):
    """is_unionable"""
    return obj is None or _ga_check(obj, type) or type(obj) is sentinel or _ga_check(obj, GenericAlias) or type(obj) is Union \
        or (_typealias_type is not None and type(obj) is _typealias_type)


def _union_type_check(arg, msg):
    """type_check: the unionable ones without asking typing, which has the last word on the rest."""
    if arg is None:
        return type(None)
    if _is_unionable(arg):
        return arg
    _module, check = _import_module_attr("typing", "_type_check", True)  # noqa: F821  # provided by stand_ins_over
    return check(arg, msg)


class _UnionBuilder:
    """unionbuilder."""

    __slots__ = ('args', 'hashable', 'unhashable', 'checked')

    def __init__(self, checked):
        self.args = []
        self.hashable = set()
        self.unhashable = None
        self.checked = checked

    def add_unchecked(self, arg):
        try:
            hash(arg)
            hashable = True
        except BaseException:                          # the C clears whatever it was
            hashable = False
        if hashable:
            if arg in self.hashable:
                return
            self.hashable.add(arg)
        elif self.unhashable is None:
            self.unhashable = [arg]
        else:
            if arg in self.unhashable:
                return
            self.unhashable.append(arg)
        self.args.append(arg)

    def add_tuple(self, items):
        for item in items:
            self.add(item)

    def add(self, arg):
        if arg is None:
            arg = type(None)
        elif type(arg) is Union:
            self.add_tuple(arg.__args__)
            return
        if self.checked:
            self.add_unchecked(_union_type_check(arg, 'Union[arg, ...]: each arg must be a type.'))
        else:
            self.add_unchecked(arg)

    def make(self):                                    # make_union
        n = len(self.args)
        if n == 0:
            raise TypeError('Cannot take a Union of no types.')
        if n == 1:
            return self.args[0]
        result = _bella_new_instance(Union)
        result.__args__ = tuple(self.args)
        result._union_hashable = frozenset(self.hashable)
        result._union_unhashable = None if self.unhashable is None else tuple(self.unhashable)
        result._union_params = None
        return result


def _union_type_or(a, b):
    """_Py_union_type_or: unchecked, because is_unionable said so."""
    if not _is_unionable(a) or not _is_unionable(b):
        return NotImplemented
    ub = _UnionBuilder(False)
    ub.add(a)
    ub.add(b)
    return ub.make()


def _union_from_tuple(args):
    """_Py_union_from_tuple."""
    ub = _UnionBuilder(True)
    if type(args) is tuple:
        ub.add_tuple(args)
    else:
        ub.add(args)
    return ub.make()


def _union_nb_or(a, b):
    ub = _UnionBuilder(True)
    ub.add(a)
    ub.add(b)
    return ub.make()


def _union_parameters(self):
    parameters = self._union_params
    if parameters is None:                             # union_init_parameters: once
        parameters = _make_parameters(self.__args__)
        self._union_params = parameters
    return parameters


def _unions_equal(a, b):
    """unions_equal."""
    ha, hb = a._union_hashable, b._union_hashable
    if not (ha is hb or ha == hb):
        return False
    ua, ub = a._union_unhashable, b._union_unhashable
    if ua is not None and ub is not None:
        if len(ua) != len(ub):
            return False
        for arg in ua:
            if arg not in ub:
                return False
        for arg in ub:
            if arg not in ua:
                return False
    elif ua is not None or ub is not None:
        return False
    return True


def _union_wrapper(args, kwds, name, n):
    """A slot wrapper's checks: the receiver's type, wrapper_call, check_num_args."""
    if not args:
        raise TypeError(f"descriptor '{name}' of 'typing.Union' object needs an argument")
    if type(args[0]) is not Union:
        raise TypeError(f"descriptor '{name}' requires a 'typing.Union' object but received a '{_tp_name(args[0], 100)}'")
    if kwds:
        raise TypeError(f'wrapper {name}() takes no keyword arguments')
    if len(args) - 1 != n:
        raise TypeError(f"expected {n} argument{'' if n == 1 else 's'}, got {len(args) - 1}")


class Union:
    """Represent a union type

E.g. for int | str"""

    __module__ = 'typing'
    __slots__ = ('__args__',) + _UNION_OWN
    __readonly__ = ('__args__',)                 # bella: union_members' Py_READONLY

    def __repr__(*args, **kwds):
        _union_wrapper(args, kwds, '__repr__', 0)
        return ' | '.join([_typing_type_repr(p) for p in args[0].__args__])

    def __hash__(*args, **kwds):
        _union_wrapper(args, kwds, '__hash__', 0)
        self = args[0]
        unhashable = self._union_unhashable
        if unhashable is not None:
            for arg in unhashable:                     # an error from one of them, if it can
                hash(arg)
            raise TypeError(f'union contains {len(unhashable)} unhashable elements')
        return hash(self._union_hashable)

    def __eq__(*args, **kwds):
        _union_wrapper(args, kwds, '__eq__', 1)
        if type(args[1]) is not Union:
            return NotImplemented
        return _unions_equal(args[0], args[1])

    def __ne__(*args, **kwds):
        _union_wrapper(args, kwds, '__ne__', 1)
        if type(args[1]) is not Union:
            return NotImplemented
        return not _unions_equal(args[0], args[1])

    def __lt__(*args, **kwds):
        _union_wrapper(args, kwds, '__lt__', 1)
        return NotImplemented

    def __le__(*args, **kwds):
        _union_wrapper(args, kwds, '__le__', 1)
        return NotImplemented

    def __gt__(*args, **kwds):
        _union_wrapper(args, kwds, '__gt__', 1)
        return NotImplemented

    def __ge__(*args, **kwds):
        _union_wrapper(args, kwds, '__ge__', 1)
        return NotImplemented

    def __getitem__(*args, **kwds):
        _union_wrapper(args, kwds, '__getitem__', 1)
        self, item = args
        return _union_from_tuple(_subs_parameters(self, self.__args__, _union_parameters(self), item))

    def __or__(*args, **kwds):
        _union_wrapper(args, kwds, '__or__', 1)
        return _union_nb_or(args[0], args[1])

    def __ror__(*args, **kwds):
        _union_wrapper(args, kwds, '__ror__', 1)
        return _union_nb_or(args[1], args[0])

    def __mro_entries__(*args, **kwds):
        if kwds:
            raise TypeError('Union.__mro_entries__() takes no keyword arguments')
        if len(args) != 2:
            raise TypeError(f'Union.__mro_entries__() takes exactly one argument ({len(args) - 1} given)')
        raise TypeError(f'Cannot subclass {_repr_text(args[0])}')

    @classmethod
    def __class_getitem__(*args, **kwds):
        """Create a union containing the given types"""
        if kwds:
            raise TypeError('Union.__class_getitem__() takes no keyword arguments')
        if len(args) != 2:
            raise TypeError(f'Union.__class_getitem__() takes exactly one argument ({len(args) - 1} given)')
        return _union_from_tuple(args[1])


def _namespace_self(name, self):
    # bella: what a C method's descriptor checks before it runs
    if not issubclass(type(self), SimpleNamespace):
        raise TypeError(f"descriptor '{name}' requires a 'types.SimpleNamespace' object but received a '{_tp_name(self, 100)}'")


class SimpleNamespace:
    """A simple attribute-based namespace."""

    # bella: Objects/namespaceobject.c in Python; the class is types.SimpleNamespace

    __module__ = 'types'
    __slots__ = ("__dict__",)                    # ns_dict, and no list of weak references (RL-508)

    def __init__(self, /, *args, **kwargs):
        _namespace_self('__init__', self)
        if len(args) > 1:
            raise TypeError(f'SimpleNamespace expected at most 1 argument, got {len(args)}')
        if args:
            mapping_or_iterable = args[0]
            d = mapping_or_iterable if type(mapping_or_iterable) is dict else dict(mapping_or_iterable)
            for key in d:  # PyArg_ValidateKeywordArguments
                if not issubclass(type(key), str):
                    raise TypeError('keywords must be strings')
            dict.update(_own_dict(self), d)
        dict.update(_own_dict(self), kwargs)     # ns_dict: the struct's field, whatever a class has under __dict__ (RL-769)

    def __repr__(self):                          # namespace_repr
        _namespace_self('__repr__', self)
        name = 'namespace' if type(self) is SimpleNamespace else _tp_name(self)   # Py_TYPE(ns)->tp_name (RL-767)
        for entered in _repr_running:            # Py_ReprEnter: by identity, no __eq__ of a subclass (RL-770)
            if entered is self:
                return name + '(...)'
        _repr_running.append(self)
        try:
            pairs = []
            d = _own_dict(self)
            for key in list(dict.keys(d)):       # PyDict_Keys, then each key as it is in the dict now
                if issubclass(type(key), str) and str.__len__(key) > 0:   # PyUnicode_Check, PyUnicode_GET_LENGTH
                    value = dict.get(d, key, _ga_absent)   # PyDict_GetItemRef: a key an earlier repr removed is skipped (RL-768)
                    if value is not _ga_absent:
                        pairs.append(_own_data(key) + '=' + _repr_text(value))   # "%U=%R"
                    del value
            return name + '(' + ', '.join(pairs) + ')'
        finally:
            _repr_running.pop()

    def __eq__(self, other):
        if issubclass(type(self), SimpleNamespace) and issubclass(type(other), SimpleNamespace):
            return _own_dict(self) == _own_dict(other)
        return NotImplemented

    def __ne__(self, other):                     # namespace_richcompare: == and != are the two dicts', the orderings decline
        if issubclass(type(self), SimpleNamespace) and issubclass(type(other), SimpleNamespace):
            return _own_dict(self) != _own_dict(other)
        return NotImplemented

    def __lt__(self, other):   # a type with a comparison of its own has all six names
        return NotImplemented

    def __le__(self, other):
        return NotImplemented

    def __gt__(self, other):
        return NotImplemented

    def __ge__(self, other):
        return NotImplemented

    __hash__ = None

    def __reduce__(self):
        return (type(self), (), _own_dict(self))

    def __replace__(self, /, *args, **kwargs):
        _namespace_self('__replace__', self)
        if args:
            raise TypeError('__replace__() takes no positional arguments')
        result = type(self)()
        if not issubclass(type(result), SimpleNamespace):
            raise TypeError(f'expect types.SimpleNamespace type, but {_type_fullname(self)}() returned '   # %N ... %T ... %T
                            f"'{_type_fullname(result)}' object")
        dict.update(_own_dict(result), _own_dict(self))
        dict.update(_own_dict(result), kwargs)
        return result


# ---- structseq (Objects/structseq.c): a type of named tuples for the modules written in Python

def _bella_structseq(name, module, fields, visible, settle=None, has_new=True, says_module=True, parse=None, reduced=None):
    """`fields` in order, None for one with no name; the first `visible` are the tuple's. CPython names the type's
    constructor `structseq` in its messages. What makes the result look as C makes it is _bella_structseq_finish.
    `settle(items, past)`: what a type's own tp_new does to a new one after the common part (statresult_new). With no
    `has_new` a program cannot make one (Py_TPFLAGS_DISALLOW_INSTANTIATION); with no `says_module` its __module__ is its tp_name's, not in its dict.
    `parse(args, kwds)`: the visible items, for a type whose tp_new takes its fields one by one (os.sched_param), and
    `reduced(self)`: the arguments its own __reduce__ gives beside the type."""
    shown = name if module == "builtins" else module + "." + name   # the tp_name: a type of no module's is in builtins
    named = [f for f in fields if f is not None]
    total = len(fields)
    unnamed = total - len(named)

    def receiver(args, method):                  # a method descriptor's
        if not args:
            raise TypeError("unbound method " + name + "." + method + "() needs an argument")
        if not issubclass(type(args[0]), cls):
            raise TypeError("descriptor '" + method + "' for '" + shown + "' objects doesn't apply to a '" + _tp_name(args[0], 100) + "' object")

    def __new__(*args, **kwds):                  # tp_new_wrapper, then structseq_new_impl
        if not args:
            raise TypeError(shown + ".__new__(): not enough arguments")
        wanted = args[0]
        if not issubclass(type(wanted), type):
            raise TypeError(shown + ".__new__(X): X is not a type object (" + _type_name(wanted) + ")")
        if not issubclass(wanted, cls):
            raise TypeError(shown + ".__new__(" + wanted.__name__ + "): " + wanted.__name__ + " is not a subtype of " + shown)
        rest = args[1:]
        if parse is not None:
            return _bella_structseq_make(cls, parse(rest, kwds), [])
        given = len(rest) + len(kwds)
        if given > 2:
            raise TypeError("structseq() takes at most 2 " + ("keyword " if not rest else "") + "arguments (" + str(given) + " given)")
        if not rest and "sequence" not in kwds:  # _PyArg_UnpackKeywords: a missing argument, then the leftover keywords (RL-1173)
            raise TypeError("structseq() missing required argument 'sequence' (pos 1)")
        if rest and "sequence" in kwds:
            raise TypeError("argument for structseq() given by name ('sequence') and position (1)")
        if len(rest) > 1 and "dict" in kwds:
            raise TypeError("argument for structseq() given by name ('dict') and position (2)")
        for key in kwds:
            if key not in ("sequence", "dict"):
                suggestion = _bella_keyword_suggestion(("sequence", "dict"), key)
                raise TypeError("structseq() got an unexpected keyword argument '" + key + "'" + ("" if suggestion is None else ". Did you mean '" + suggestion + "'?"))
        arg = rest[0] if rest else kwds["sequence"]
        if len(rest) > 1:
            extra, has_extra = rest[1], True
        elif "dict" in kwds:
            extra, has_extra = kwds["dict"], True
        else:
            extra, has_extra = None, False
        it = None
        try:                                     # PySequence_Fast: only a failure to iterate has its words, set over the pending error
            it = iter(arg)
        except TypeError:
            pass
        if it is None:
            raise TypeError("constructor requires a sequence")
        items = list(it)
        if has_extra and not issubclass(type(extra), dict):
            raise TypeError(shown + "() takes a dict as second arg, if any")
        size = len(items)
        if visible != total:
            if size < visible:
                raise TypeError(shown + "() takes an at least " + str(visible) + "-sequence (" + str(size) + "-sequence given)")
            if size > total:
                raise TypeError(shown + "() takes an at most " + str(total) + "-sequence (" + str(size) + "-sequence given)")
        elif size != visible:
            raise TypeError(shown + "() takes a " + str(visible) + "-sequence (" + str(size) + "-sequence given)")
        past = items[visible:]
        if has_extra and dict.__len__(extra) > 0:   # the dict itself: PyDict_GET_SIZE, PyDict_GetItemStringRef
            found = 0
            for field in fields[size:]:
                value = dict.get(extra, field, _ABSENT_SLOT)   # PyDict_GetItemStringRef: one lookup (RL-703)
                if value is not _ABSENT_SLOT:
                    found += 1
                    past.append(value)
                else:
                    past.append(None)
            if dict.__len__(extra) > found:
                raise TypeError(shown + "() got duplicate or unexpected field name(s)")
        else:
            past += [None] * (total - size)
        if settle is not None:
            settle(items, past)
        return _bella_structseq_make(cls, items[:visible], past)

    def __repr__(*args, **kwds):                 # wrapper_call, then structseq_repr
        if not args:
            raise TypeError("descriptor '__repr__' of '" + shown + "' object needs an argument")
        if not issubclass(type(args[0]), cls):
            raise TypeError("descriptor '__repr__' requires a '" + shown + "' object but received a '" + _tp_name(args[0], 100) + "'")
        if kwds:
            raise TypeError("wrapper __repr__() takes no keyword arguments")
        if len(args) != 1:
            raise TypeError("expected 0 arguments, got " + str(len(args) - 1))
        # structseq_repr writes the current tp_name before any field's repr.
        values = tuple.__iter__(args[0])
        return _bella_tp_name_of(cls) + "(" + ", ".join([field + "=" + _repr_text(next(values)) for field in labels]) + ")"

    def __reduce__(*args, **kwds):               # structseq_reduce
        receiver(args, "__reduce__")
        if kwds:
            raise TypeError(name + ".__reduce__() takes no keyword arguments")
        if len(args) != 1:
            raise TypeError(name + ".__reduce__() takes no arguments (" + str(len(args) - 1) + " given)")
        if reduced is not None:
            return (type(args[0]), reduced(args[0]))
        past = {}
        for field, value in zip(fields[visible:], _bella_structseq_hidden(args[0])):
            past[field] = value
        return (cls, (tuple(tuple.__iter__(args[0])), past))

    def __replace__(*args, **kwds):              # structseq_replace
        receiver(args, "__replace__")
        if len(args) != 1:
            raise TypeError("__replace__() takes no positional arguments")
        if unnamed > 0:
            raise TypeError("__replace__() is not supported for " + shown + " because it has unnamed field(s)")
        values = [*tuple.__iter__(args[0]), *_bella_structseq_hidden(args[0])]
        for i, field in enumerate(fields):
            if field in kwds:
                values[i] = kwds.pop(field)
        if kwds:
            raise TypeError("Got unexpected field name(s): " + _repr_text(list(kwds)))
        return _bella_structseq_make(cls, values[:visible], values[visible:])

    body = {"__new__": __new__, "__repr__": __repr__, "__reduce__": __reduce__, "__replace__": __replace__}
    if not has_new:
        del body["__new__"]
    for method in body.values():
        method.__qualname__ = name + "." + method.__name__
    for field in named:                          # where the members go, in CPython's order
        body[field] = None
    body["__doc__"] = None
    if says_module:
        body["__module__"] = module
    body["n_sequence_fields"] = visible
    body["n_fields"] = total
    body["n_unnamed_fields"] = unnamed
    match_args = tuple([f for f in fields[:visible] if f is not None])
    body["__match_args__"] = match_args
    # tp_members skips unnamed slots *before* taking the visible count
    # (stat_result). Keep these labels independently of later class writes.
    labels = named[:visible] if unnamed else match_args
    body["__slots__"] = ("_s_past",)
    cls = type(name, (tuple,), body)
    _bella_structseq_finish(cls, module, fields, has_new)
    return cls


# ---- what sys has as named tuples and values: Python/sysmodule.c, and what the library reads when it imports

def _bella_sys_surface(thread_version, hash_randomization, int_max_str_digits):
    version_info = _bella_structseq("version_info", "sys", ["major", "minor", "micro", "releaselevel", "serial"], 5, has_new=False, says_module=False)
    flags = _bella_structseq("flags", "sys", ["debug", "inspect", "interactive", "optimize", "dont_write_bytecode", "no_user_site", "no_site", "ignore_environment", "verbose", "bytes_warning", "quiet",
                                              "hash_randomization", "isolated", "dev_mode", "utf8_mode", "warn_default_encoding", "safe_path", "int_max_str_digits", "gil", "thread_inherit_context",
                                              "context_aware_warnings", "lazy_imports"], 18, has_new=False, says_module=False)
    float_info = _bella_structseq("float_info", "sys", ["max", "max_exp", "max_10_exp", "min", "min_exp", "min_10_exp", "dig", "mant_dig", "epsilon", "radix", "rounds"], 11, says_module=False)
    int_info = _bella_structseq("int_info", "sys", ["bits_per_digit", "sizeof_digit", "default_max_str_digits", "str_digits_check_threshold"], 4, says_module=False)
    hash_info = _bella_structseq("hash_info", "sys", ["width", "modulus", "inf", "nan", "imag", "algorithm", "hash_bits", "seed_bits", "cutoff"], 9, says_module=False)
    thread_info = _bella_structseq("thread_info", "sys", ["name", "lock", "version"], 3, says_module=False)
    # Python/errors.c's UnraisableHookArgs, what sys.unraisablehook is called with; no module holds it
    unraisable_args = _bella_structseq("UnraisableHookArgs", "builtins", ["exc_type", "exc_value", "exc_traceback", "err_msg", "object"], 5, says_module=False)
    version = _bella_structseq_make(version_info, [3, 15, 2, "final", 0], [])
    return {
        "version_info": version,
        "flags": _bella_structseq_make(flags, [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, hash_randomization, 0, False, 1, 0, False, int_max_str_digits], [1, 0, 0, -1]),
        "float_info": float_info([1.7976931348623157e+308, 1024, 308, 2.2250738585072014e-308, -1021, -307, 15, 53, 2.220446049250313e-16, 2, 1]),
        "int_info": int_info([30, 4, 4300, 640]),
        "hash_info": hash_info([64, 2305843009213693951, 314159, 0, 1000003, "siphash13", 64, 128, 0]),
        "thread_info": thread_info(["pthread", "pymutex", thread_version]),
        "implementation": SimpleNamespace(name="bella", cache_tag=None, version=version, hexversion=51315440, _multiarch="x86_64-linux-gnu", supports_isolated_interpreters=False),
        # the ABI the compiled program has (Question 76: A): 64-bit pointers, the GIL, no debug build, little-endian
        "abi_info": SimpleNamespace(pointer_bits=64, free_threaded=False, debug=False, byteorder="little"),
        "_bella_asyncgen_hooks": _bella_structseq("asyncgen_hooks", "builtins", ["firstiter", "finalizer"], 2, says_module=False),
        "_bella_unraisable_args": unraisable_args,   # the runtime's own: it takes it out of what goes into sys
    }


# ---- what object says to whoever would copy an instance (Objects/typeobject.c)

_ABSENT_SLOT = object()


def _type_pickle_name(cls):                     # object_getstate_default, reduce_newobj and _PyType_GetSlotNames: %.200s
    return _bella_tp_name_of(cls).encode()[:200].decode("utf-8", "ignore")


def _get_slotnames(cls):                         # _PyType_GetSlotNames
    found = type.__dict__["__dict__"].__get__(cls).get("__slotnames__", _ABSENT_SLOT)
    if found is not _ABSENT_SLOT:
        if found is not None and not issubclass(type(found), list):
            raise TypeError(_type_pickle_name(cls) + ".__slotnames__ should be a list or None, not " + _tp_name(found, 200))
        return found
    import copyreg
    names = copyreg._slotnames(cls)
    if names is not None and not issubclass(type(names), list):
        raise TypeError("copyreg._slotnames didn't return a list or None")
    return names


def _getstate_default(obj, required):            # object_getstate_default
    cls = type(obj)
    itemsize = _bella_type_itemsize(cls)         # tp_itemsize
    if required and itemsize:
        raise TypeError("cannot pickle " + _type_pickle_name(cls) + " objects")
    state = _bella_instance_dict(obj)
    slotnames = _get_slotnames(cls)
    # tp_basicsize against what the dict, the weak list and the names account for: a C type's own fields, or more slots
    # in the object than names (a class that sets __slotnames__ itself; copyreg's has a name for each declaration, RL-567)
    if required and _bella_pickle_short(cls, list.__len__(slotnames) if slotnames is not None else -1):
        raise TypeError("cannot pickle '" + _type_pickle_name(cls) + "' object")
    if slotnames is not None and list.__len__(slotnames) > 0:
        slots = {}
        size = list.__len__(slotnames)
        i = 0
        while i < size:
            name = list.__getitem__(slotnames, i)
            try:
                slots[name] = getattr(obj, name)
            except AttributeError:               # It is not an error if the attribute is not present
                pass
            if size != list.__len__(slotnames):  # it is stored on the class, so it may mutate
                raise RuntimeError("__slotnames__ changed size during iteration")
            i += 1
        if len(slots) > 0:
            state = (state, slots)
    return state


def _getstate(obj, required):                    # object_getstate
    getstate = obj.__getstate__
    # "PyCFunction_GET_SELF(getstate) == obj && PyCFunction_GET_FUNCTION(getstate) == object___getstate__": what the type's
    # own lookup finds, no attribute of the class (which a metaclass's descriptor of the name would answer, RL-780)
    if type(getstate) is type(len) and getstate.__self__ is obj and _type_lookup(obj, "__getstate__", None) is object.__dict__["__getstate__"]:
        return _getstate_default(obj, required)  # not overridden: pass the required argument
    return getstate()


def _get_new_arguments(obj):                     # _PyObject_GetNewArguments
    found = _lookup_special(obj, "__getnewargs_ex__")
    if found:
        newargs = found[0]()
        if not issubclass(type(newargs), tuple):
            raise TypeError("__getnewargs_ex__ should return a tuple, not '" + _tp_name(newargs, 200) + "'")
        if tuple.__len__(newargs) != 2:          # PyTuple_GET_SIZE: what the tuple holds, whatever a subclass says
            raise ValueError("__getnewargs_ex__ should return a tuple of length 2, not " + str(tuple.__len__(newargs)))
        args = tuple.__getitem__(newargs, 0)
        kwargs = tuple.__getitem__(newargs, 1)
        if not issubclass(type(args), tuple):
            raise TypeError("first item of the tuple returned by __getnewargs_ex__ must be a tuple, not '" + _tp_name(args, 200) + "'")
        if not issubclass(type(kwargs), dict):
            raise TypeError("second item of the tuple returned by __getnewargs_ex__ must be a dict, not '" + _tp_name(kwargs, 200) + "'")
        return args, kwargs
    found = _lookup_special(obj, "__getnewargs__")
    if found:
        args = found[0]()
        if not issubclass(type(args), tuple):
            raise TypeError("__getnewargs__ should return a tuple, not '" + _tp_name(args, 200) + "'")
        return args, None
    return None, None


def _reduce_newobj(obj):                         # reduce_newobj
    cls = type(obj)
    if _bella_no_tp_new(cls):
        raise TypeError("cannot pickle '" + _type_pickle_name(cls) + "' object")
    args, kwargs = _get_new_arguments(obj)
    import copyreg
    hasargs = args is not None
    if kwargs is None or dict.__len__(kwargs) == 0:
        newobj = copyreg.__newobj__
        newargs = (cls, *(tuple.__iter__(args) if hasargs else ()))
    elif args is not None:
        newobj = copyreg.__newobj_ex__
        newargs = (cls, args, kwargs)
    else:
        raise SystemError("bad argument to internal function")
    state = _getstate(obj, not (hasargs or issubclass(cls, list) or issubclass(cls, dict)))
    listitems = iter(obj) if issubclass(cls, list) else None     # _PyObject_GetItemsIter
    dictitems = iter(obj.items()) if issubclass(cls, dict) else None
    return (newobj, newargs, state, listitems, dictitems)


def _common_reduce(obj, proto):                  # _common_reduce
    if proto >= 2:
        return _reduce_newobj(obj)
    import copyreg
    return copyreg._reduce_ex(obj, proto)


def _object_reduce_ex(*args, **kwds):            # object___reduce___ex___impl: METH_O, with its int
    obj = args[0]
    if kwds:
        raise TypeError("object.__reduce_ex__() takes no keyword arguments")
    if len(args) != 2:
        raise TypeError("object.__reduce_ex__() takes exactly one argument (" + str(len(args) - 1) + " given)")
    proto = _number_index(args[1])
    if not -2147483648 <= proto <= 2147483647:
        raise OverflowError("Python int too large to convert to C int")
    try:
        reduce = obj.__reduce__
    except AttributeError:
        return _common_reduce(obj, proto)
    if type(obj).__reduce__ is not object.__dict__["__reduce__"]:   # overridden
        return reduce()
    return _common_reduce(obj, proto)


def _object_reduce(*args, **kwds):               # object___reduce___impl
    if kwds:
        raise TypeError("object.__reduce__() takes no keyword arguments")
    if len(args) != 1:
        raise TypeError("object.__reduce__() takes no arguments (" + str(len(args) - 1) + " given)")
    return _common_reduce(args[0], 0)


def _object_getstate(*args, **kwds):             # object___getstate___impl
    if kwds:
        raise TypeError("object.__getstate__() takes no keyword arguments")
    if len(args) != 1:
        raise TypeError("object.__getstate__() takes no arguments (" + str(len(args) - 1) + " given)")
    return _getstate_default(args[0], False)
