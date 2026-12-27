"""importlib._bootstrap: the import system of a compiled program (step 3b, compiled imports).

CPython's import system is written in Python (Lib/importlib/_bootstrap.py, frozen into the
interpreter as `_frozen_importlib`) under a fast path in C (Python/import.c). Bella keeps the
same split: the runtime's `__import__` is import.c's `PyImport_ImportModuleLevelObject`, in
C++ (runtime/src/imports.cpp), and it calls this module's `_find_and_load` and
`_handle_fromlist` where import.c calls them. This module is CPython 3.15.2's text for the parts
a closed world uses (licences.md L-01), unchanged except where a line says `bella:`:

* The finder is the closed world's: every module the build found is compiled into the program
  (spec section 8), and `_find_spec` asks the runtime's registry (`_bella_find`) where CPython
  walks sys.meta_path; a module the registry does not have is not installed. The spec and loader
  are the ones CPython's path finder makes for a source file: a `ModuleSpec` with a location and
  a `SourceFileLoader` (of `_frozen_importlib_external`), whose `exec_module` runs the module's
  compiled body in the module's namespace (`_bella_exec`) where CPython execs its code.
* A program has one thread in phase 1, so a module lock is always this thread's own: taking it
  waits for nothing and never deadlocks, and `_find_and_load` does what CPython's does when the
  lock is free.
* What phase 1 lacks is refused where it would run (`_bella_refuse`, exit 70): the loader's
  methods that read files. A warning of the import system's is CPython's own call of
  `_warnings.warn`, which `_setup` binds as CPython's does.
* The types CPython writes in C that the runtime keeps in this namespace (types.GenericAlias, typing.Union, SimpleNamespace,
  the struct sequences, object's copy protocol) are in bootstrap_c.py, which runs after this file over the same namespace,
  through a module that finds a builtin in the builtins as they were at the start, as the C sees none a program replaced;
  this text reads the builtins module's, as CPython's does (RL-1106).

The module runs as `_frozen_importlib`, so its classes say so in `__module__`, as CPython's do.
"""
import sys

__intrinsics__ = ["_find_and_load", "_find_and_load_lazy_submodule", "_handle_fromlist", "_module_repr", "_setup"]

_bootstrap_external = None

# bella: CPython's C makes _imp before any import can run and hands it to _setup. The text that imports a built-in module
# asks it (BuiltinImporter.find_spec), and the second module's body imports before _setup runs: made here, not handed out
_imp = _bella_native_module('_imp')

_NOT_GIVEN = object()
_repr_running = []


def _wrap(new, old):
    """Simple substitute for functools.update_wrapper."""
    for replace in ['__module__', '__name__', '__qualname__', '__doc__']:
        if hasattr(old, replace):
            setattr(new, replace, getattr(old, replace))
    new.__dict__.update(old.__dict__)


def _new_module(name):
    return type(sys)(name)


def _lock_unlock_module(name):
    """Acquires then releases the module lock for a given module name.

    This is used to ensure a module is completely initialized, in the
    event it is being imported by another thread.
    """
    # bella: one thread: the lock is free or this thread's own, so taking it waits for nothing
    return None  # cpython: 472


def _call_with_frames_removed(f, *args, **kwds):
    """remove_importlib_frames in import.c will always remove sequences
    of importlib frames that end with a call to this function

    Use it instead of a normal call in places where including the importlib
    frames introduces unwanted noise into the traceback (e.g. when executing
    module code)
    """
    return f(*args, **kwds)


def _verbose_message(message, *args, verbosity=1):
    """Print the message to stderr if -v/PYTHONVERBOSE is turned on."""
    if sys.flags.verbose >= verbosity:
        if not message.startswith(('#', 'import ')):
            message = '# ' + message
        print(message.format(*args), file=sys.stderr)


def _requires_builtin(fxn):
    """Decorator to verify the named module is built-in."""
    def _requires_builtin_wrapper(self, fullname):
        if fullname not in sys.builtin_module_names:
            raise ImportError(f'{fullname!r} is not a built-in module',
                              name=fullname)
        return fxn(self, fullname)
    _wrap(_requires_builtin_wrapper, fxn)
    return _requires_builtin_wrapper


def _requires_frozen(fxn):
    """Decorator to verify the named module is frozen."""
    def _requires_frozen_wrapper(self, fullname):
        if not _imp.is_frozen(fullname):
            raise ImportError(f'{fullname!r} is not a frozen module',
                              name=fullname)
        return fxn(self, fullname)
    _wrap(_requires_frozen_wrapper, fxn)
    return _requires_frozen_wrapper


# Module specifications #######################################################

def _module_repr(module):
    """The implementation of ModuleType.__repr__()."""
    loader = getattr(module, '__loader__', None)
    if spec := getattr(module, "__spec__", None):
        return _module_repr_from_spec(spec)
    # Fall through to a catch-all which always succeeds.
    try:
        name = module.__name__
    except AttributeError:
        name = '?'
    try:
        filename = module.__file__
    except AttributeError:
        if loader is None:
            return f'<module {name!r}>'
        else:
            return f'<module {name!r} ({loader!r})>'
    else:
        return f'<module {name!r} from {filename!r}>'


class ModuleSpec:
    """The specification for a module, used for loading.

    A module's spec is the source for information about the module.  For
    data associated with the module, including source, use the spec's
    loader.

    `name` is the absolute name of the module.  `loader` is the loader
    to use when loading the module.  `parent` is the name of the
    package the module is in.  The parent is derived from the name.

    `is_package` determines if the module is considered a package or
    not.  On modules this is reflected by the `__path__` attribute.

    `origin` is the specific location used by the loader from which to
    load the module, if that information is available.  When filename is
    set, origin will match.

    `has_location` indicates that a spec's "origin" reflects a location.
    When this is True, `__file__` attribute of the module is set.

    `cached` is the location of the cached bytecode file, if any.

    `submodule_search_locations` is the sequence of path entries to
    search when importing submodules.  If set, is_package should be
    True--and False otherwise.

    Packages are simply modules that (may) have submodules.  If a spec
    has a non-None value in `submodule_search_locations`, the import
    system will consider modules loaded from the spec as packages.

    Only finders (see importlib.abc.MetaPathFinder and
    importlib.abc.PathEntryFinder) should modify ModuleSpec instances.

    """

    def __init__(self, name, loader, *, origin=None, loader_state=None,
                 is_package=None):
        self.name = name
        self.loader = loader
        self.origin = origin
        self.loader_state = loader_state
        self.submodule_search_locations = [] if is_package else None
        self._uninitialized_submodules = []

        # file-location attributes
        self._set_fileattr = False
        self._cached = None

    def __repr__(self):
        args = [f'name={self.name!r}', f'loader={self.loader!r}']
        if self.origin is not None:
            args.append(f'origin={self.origin!r}')
        if self.submodule_search_locations is not None:
            args.append(f'submodule_search_locations={self.submodule_search_locations}')
        return f'{self.__class__.__name__}({", ".join(args)})'

    def __eq__(self, other):
        smsl = self.submodule_search_locations
        try:
            return (self.name == other.name and
                    self.loader == other.loader and
                    self.origin == other.origin and
                    smsl == other.submodule_search_locations and
                    self.cached == other.cached and
                    self.has_location == other.has_location)
        except AttributeError:
            return NotImplemented

    @property
    def cached(self):
        if self._cached is None:
            if self.origin is not None and self._set_fileattr:
                # bella: _bootstrap_external's _get_cached, below
                self._cached = _get_cached(self.origin)  # cpython: 622
        return self._cached

    @cached.setter
    def cached(self, cached):
        self._cached = cached

    @property
    def parent(self):
        """The name of the module's parent."""
        if self.submodule_search_locations is None:
            return self.name.rpartition('.')[0]
        else:
            return self.name

    @property
    def has_location(self):
        return self._set_fileattr

    @has_location.setter
    def has_location(self, value):
        self._set_fileattr = bool(value)


def _spec_from_module(module, loader=None, origin=None):
    # This function is meant for use in _setup().
    try:
        spec = module.__spec__
    except AttributeError:
        pass
    else:
        if spec is not None:
            return spec

    name = module.__name__
    if loader is None:
        try:
            loader = module.__loader__
        except AttributeError:
            # loader will stay None.
            pass
    try:
        location = module.__file__
    except AttributeError:
        location = None
    if origin is None:
        if loader is not None:
            origin = getattr(loader, '_ORIGIN', None)
        if not origin and location is not None:
            origin = location
    try:
        submodule_search_locations = list(module.__path__)
    except AttributeError:
        submodule_search_locations = None

    spec = ModuleSpec(name, loader, origin=origin)
    spec._set_fileattr = False if location is None else (origin == location)
    spec.cached = None
    spec.submodule_search_locations = submodule_search_locations
    return spec


def spec_from_loader(name, loader, *, origin=None, is_package=None):
    """Return a module spec based on various loader methods."""
    if origin is None:
        origin = getattr(loader, '_ORIGIN', None)

    if not origin and hasattr(loader, 'get_filename'):
        if _bootstrap_external is None:
            raise NotImplementedError
        spec_from_file_location = _bootstrap_external.spec_from_file_location

        if is_package is None:
            return spec_from_file_location(name, loader=loader)
        search = [] if is_package else None
        return spec_from_file_location(name, loader=loader,
                                       submodule_search_locations=search)

    if is_package is None:
        if hasattr(loader, 'is_package'):
            try:
                is_package = loader.is_package(name)
            except ImportError:
                is_package = None  # aka, undefined
        else:
            # the default
            is_package = False

    return ModuleSpec(name, loader, origin=origin, is_package=is_package)


def _init_module_attrs(spec, module, *, override=False):
    # The passed-in module may be not support attribute assignment,
    # in which case we simply don't set the attributes.
    # __name__
    if (override or getattr(module, '__name__', None) is None):
        try:
            module.__name__ = spec.name
        except AttributeError:
            pass
    # __loader__
    if override or getattr(module, '__loader__', None) is None:
        loader = spec.loader
        if loader is None:
            # A backward compatibility hack.
            if spec.submodule_search_locations is not None:
                if _bootstrap_external is None:
                    raise NotImplementedError
                NamespaceLoader = _bootstrap_external.NamespaceLoader

                loader = NamespaceLoader.__new__(NamespaceLoader)
                loader._path = spec.submodule_search_locations
                spec.loader = loader
                # While the docs say that module.__file__ is not set for
                # built-in modules, and the code below will avoid setting it if
                # spec.has_location is false, this is incorrect for namespace
                # packages.  Namespace packages have no location, but their
                # __spec__.origin is None, and thus their module.__file__
                # should also be None for consistency.  While a bit of a hack,
                # this is the best place to ensure this consistency.
                #
                # See bpo-32305
                module.__file__ = None
        try:
            module.__loader__ = loader
        except AttributeError:
            pass
    # __package__
    if override or getattr(module, '__package__', None) is None:
        try:
            module.__package__ = spec.parent
        except AttributeError:
            pass
    # __spec__
    try:
        module.__spec__ = spec
    except AttributeError:
        pass
    # __path__
    if override or getattr(module, '__path__', None) is None:
        if spec.submodule_search_locations is not None:
            # XXX We should extend __path__ if it's already a list.
            try:
                module.__path__ = spec.submodule_search_locations
            except AttributeError:
                pass
    # __file__
    if spec.has_location:
        if override or getattr(module, '__file__', None) is None:
            try:
                module.__file__ = spec.origin
            except AttributeError:
                pass

    return module


def module_from_spec(spec):
    """Create a module based on the provided spec."""
    # Typically loaders will not implement create_module().
    module = None
    if hasattr(spec.loader, 'create_module'):
        # If create_module() returns `None` then it means default
        # module creation should be used.
        module = spec.loader.create_module(spec)
    elif hasattr(spec.loader, 'exec_module'):
        raise ImportError('loaders that define exec_module() '
                          'must also define create_module()')
    if module is None:
        module = _new_module(spec.name)
    _init_module_attrs(spec, module)
    return module


def _module_repr_from_spec(spec):
    """Return the repr to use for the module."""
    name = '?' if spec.name is None else spec.name
    if spec.origin is None:
        loader = spec.loader
        if loader is None:
            return f'<module {name!r}>'
        elif (
            _bootstrap_external is not None
            and isinstance(loader, _bootstrap_external.NamespaceLoader)
        ):
            return f'<module {name!r} (namespace) from {list(loader._path)}>'
        else:
            return f'<module {name!r} ({loader!r})>'
    else:
        if spec.has_location:
            return f'<module {name!r} from {spec.origin!r}>'
        else:
            return f'<module {spec.name!r} ({spec.origin})>'


def _load_unlocked(spec):
    # A helper for direct use by the import system.
    module = module_from_spec(spec)

    # This must be done before putting the module in sys.modules
    # (otherwise an optimization shortcut in import.c becomes
    # wrong).
    spec._initializing = True
    try:
        sys.modules[spec.name] = module
        try:
            if spec.loader is None:
                if spec.submodule_search_locations is None:
                    raise ImportError('missing loader', name=spec.name)
                # A namespace package so do nothing.
            else:
                spec.loader.exec_module(module)
        except:
            try:
                del sys.modules[spec.name]
            except KeyError:
                pass
            raise
        # Move the module to the end of sys.modules.
        # We don't ensure that the import-related module attributes get
        # set in the sys.modules replacement case.  Such modules are on
        # their own.
        module = sys.modules.pop(spec.name)
        sys.modules[spec.name] = module
        _verbose_message('import {!r} # {!r}', spec.name, spec.loader)
    finally:
        spec._initializing = False

    return module


# Loaders #####################################################################

class BuiltinImporter:

    """Meta path import for built-in modules.

    All methods are either class or static methods to avoid the need to
    instantiate the class.

    """

    _ORIGIN = "built-in"

    @classmethod
    def find_spec(cls, fullname, path=None, target=None):
        if _imp.is_builtin(fullname):
            return spec_from_loader(fullname, cls, origin=cls._ORIGIN)
        else:
            return None

    @staticmethod
    def create_module(spec):
        """Create a built-in module"""
        if spec.name not in sys.builtin_module_names:
            raise ImportError(f'{spec.name!r} is not a built-in module',
                              name=spec.name)
        return _call_with_frames_removed(_imp.create_builtin, spec)

    @staticmethod
    def exec_module(module):
        """Exec a built-in module"""
        _call_with_frames_removed(_imp.exec_builtin, module)
        # bella: native execution runs here with the module in sys.modules

    @classmethod
    @_requires_builtin
    def get_code(cls, fullname):
        """Return None as built-in modules do not have code objects."""
        return None

    @classmethod
    @_requires_builtin
    def get_source(cls, fullname):
        """Return None as built-in modules do not have source code."""
        return None

    @classmethod
    @_requires_builtin
    def is_package(cls, fullname):
        """Return False as built-in modules are never packages."""
        return False


class FrozenImporter:

    """Meta path import for frozen modules.

    All methods are either class or static methods to avoid the need to
    instantiate the class.

    """

    _ORIGIN = "frozen"

    # bella: a frozen module's code is compiled into the program like any other module's, and the import system finds it
    # in the registry (_spec_from_compiled). The class's own finder and loader methods are CPython's text over _imp, whose
    # answers are the pin's (the names table): what CPython freezes, whether or not this program has it

    @classmethod
    def _fix_up_module(cls, module):
        spec = module.__spec__
        state = spec.loader_state
        if state is None:
            # The module is missing FrozenImporter-specific values.

            # Fix up the spec attrs.
            origname = vars(module).pop('__origname__', None)
            assert origname, 'see PyImport_ImportFrozenModuleObject()'
            ispkg = hasattr(module, '__path__')
            assert _imp.is_frozen_package(module.__name__) == ispkg, ispkg
            filename, pkgdir = cls._resolve_filename(origname, spec.name, ispkg)
            spec.loader_state = type(sys.implementation)(
                filename=filename,
                origname=origname,
            )
            __path__ = spec.submodule_search_locations
            if ispkg:
                assert __path__ == [], __path__
                if pkgdir:
                    spec.submodule_search_locations.insert(0, pkgdir)
            else:
                assert __path__ is None, __path__

            # Fix up the module attrs (the bare minimum).
            assert not hasattr(module, '__file__'), module.__file__
            if filename:
                try:
                    module.__file__ = filename
                except AttributeError:
                    pass
            if ispkg:
                if module.__path__ != __path__:
                    assert module.__path__ == [], module.__path__
                    module.__path__.extend(__path__)
        else:
            # These checks ensure that _fix_up_module() is only called
            # in the right places.
            __path__ = spec.submodule_search_locations
            ispkg = __path__ is not None
            # Check the loader state.
            assert sorted(vars(state)) == ['filename', 'origname'], state
            if state.origname:
                # The only frozen modules with "origname" set are stdlib modules.
                (__file__, pkgdir,
                 ) = cls._resolve_filename(state.origname, spec.name, ispkg)
                assert state.filename == __file__, (state.filename, __file__)
                if pkgdir:
                    assert __path__ == [pkgdir], (__path__, pkgdir)
                else:
                    assert __path__ == ([] if ispkg else None), __path__
            else:
                __file__ = None
                assert state.filename is None, state.filename
                assert __path__ == ([] if ispkg else None), __path__
            # Check the file attrs.
            if __file__:
                assert hasattr(module, '__file__')
                assert module.__file__ == __file__, (module.__file__, __file__)
            else:
                assert not hasattr(module, '__file__'), module.__file__
            if ispkg:
                assert hasattr(module, '__path__')
                assert module.__path__ == __path__, (module.__path__, __path__)
            else:
                assert not hasattr(module, '__path__'), module.__path__
        assert not spec.has_location

    @classmethod
    def _resolve_filename(cls, fullname, alias=None, ispkg=False):
        if not fullname or not getattr(sys, '_stdlib_dir', None):
            return None, None
        try:
            sep = cls._SEP
        except AttributeError:
            sep = cls._SEP = '\\' if sys.platform == 'win32' else '/'

        if fullname != alias:
            if fullname.startswith('<'):
                fullname = fullname[1:]
                if not ispkg:
                    fullname = f'{fullname}.__init__'
            else:
                ispkg = False
        relfile = fullname.replace('.', sep)
        if ispkg:
            pkgdir = f'{sys._stdlib_dir}{sep}{relfile}'
            filename = f'{pkgdir}{sep}__init__.py'
        else:
            pkgdir = None
            filename = f'{sys._stdlib_dir}{sep}{relfile}.py'
        return filename, pkgdir

    @classmethod
    def find_spec(cls, fullname, path=None, target=None):
        info = _call_with_frames_removed(_imp.find_frozen, fullname)
        if info is None:
            return None
        # We get the marshaled data in exec_module() (the loader
        # part of the importer), instead of here (the finder part).
        # The loader is the usual place to get the data that will
        # be loaded into the module.  (For example, see _LoaderBasics
        # in _bootstrap_external.py.)  Most importantly, this importer
        # is simpler if we wait to get the data.
        # However, getting as much data in the finder as possible
        # to later load the module is okay, and sometimes important.
        # (That's why ModuleSpec.loader_state exists.)  This is
        # especially true if it avoids throwing away expensive data
        # the loader would otherwise duplicate later and can be done
        # efficiently.  In this case it isn't worth it.
        _, ispkg, origname = info
        spec = spec_from_loader(fullname, cls,
                                origin=cls._ORIGIN,
                                is_package=ispkg)
        filename, pkgdir = cls._resolve_filename(origname, fullname, ispkg)
        spec.loader_state = type(sys.implementation)(
            filename=filename,
            origname=origname,
        )
        if pkgdir:
            spec.submodule_search_locations.insert(0, pkgdir)
        return spec

    @staticmethod
    def create_module(spec):
        """Set __file__, if able."""
        module = _new_module(spec.name)
        try:
            filename = spec.loader_state.filename
        except AttributeError:
            pass
        else:
            if filename:
                module.__file__ = filename
        return module

    @staticmethod
    def exec_module(module):
        spec = module.__spec__
        name = spec.name
        # bella: _imp.get_frozen_object and exec, the module's compiled body
        _bella_exec(name, module)  # cpython: 1095

    @classmethod
    @_requires_frozen
    def get_code(cls, fullname):
        """Return the code object for the frozen module."""
        return _imp.get_frozen_object(fullname)

    @classmethod
    @_requires_frozen
    def get_source(cls, fullname):
        """Return None as frozen modules do not have source code."""
        return None

    @classmethod
    @_requires_frozen
    def is_package(cls, fullname):
        """Return True if the frozen module is a package."""
        return _imp.is_frozen_package(fullname)


# bella: _bootstrap_external's source loader, as its path finder makes one for a .py file. A
# compiled program has no source to read at runtime, so the methods that read files are refused;
# what a module's namespace shows (the loader's type, name and path, its equality) is CPython's.

def _path_split(path):
    """Replacement for os.path.split()."""
    i = path.rfind('/')  # bella: path_separators is '/' on the targets (posix)  # cpython: 139
    if i < 0:
        return '', path
    return path[:i], path[i + 1:]


def cache_from_source(path):  # cpython: 239
    # bella: _bootstrap_external's, for _get_cached below: sys.implementation.cache_tag is None (D-16), so a compiled
    # program has no bytecode cache to name. The module's own function, with CPython's parameters, is bootstrap_external.py's
    raise NotImplementedError('sys.implementation.cache_tag is None')


def _get_cached(filename):
    if filename.endswith('.py'):  # bella: SOURCE_SUFFIXES  # cpython: 359
        try:
            return cache_from_source(filename)
        except NotImplementedError:
            pass
    elif filename.endswith('.pyc'):  # cpython: 364
        return filename
    else:
        return None


class _LoaderBasics:

    """Base class of common code needed by both SourceLoader and
    SourcelessFileLoader."""

    __module__ = '_frozen_importlib_external'

    def is_package(self, fullname):
        """Concrete implementation of InspectLoader.is_package by checking if
        the path returned by get_filename has a filename of '__init__.py'."""
        filename = _path_split(self.get_filename(fullname))[1]
        filename_base = filename.rsplit('.', 1)[0]
        tail_name = fullname.rpartition('.')[2]
        return filename_base == '__init__' and tail_name != '__init__'

    def create_module(self, spec):
        """Use default semantics for module creation."""

    def exec_module(self, module):
        """Execute the module."""
        # bella: CPython gets the code (get_code(module.__name__), which checks the name) and execs
        # it in module.__dict__; a compiled program runs the module's compiled body there, through
        # _call_with_frames_removed as CPython's exec does (its frame is on the stack: C-8-22)
        self.get_filename(module.__name__)  # cpython: 747
        _call_with_frames_removed(_bella_exec, self.name, module)  # cpython: 751


class SourceLoader(_LoaderBasics):

    __module__ = '_frozen_importlib_external'

    # bella: the methods below read or write files, which a compiled program does not do; their docstrings are CPython's
    def path_mtime(self, path):
        """Optional method that returns the modification time (an int) for the
        specified path (a str).

        Raises OSError when the path cannot be handled.
        """
        _bella_refuse("a source loader's path_mtime (a compiled program has no source to read)")

    def path_stats(self, path):
        """Optional method returning a metadata dict for the specified
        path (a str).

        Possible keys:
        - 'mtime' (mandatory) is the numeric timestamp of last source
          code modification;
        - 'size' (optional) is the size in bytes of the source code.

        Implementing this method allows the loader to read bytecode files.
        Raises OSError when the path cannot be handled.
        """
        _bella_refuse("a source loader's path_stats (a compiled program has no source to read)")

    def _cache_bytecode(self, source_path, cache_path, data):
        """Optional method which writes data (bytes) to a file path (a str).

        Implementing this method allows for the writing of bytecode files.

        The source path is needed in order to correctly transfer permissions
        """
        _bella_refuse("a source loader's _cache_bytecode (a compiled program has no bytecode)")

    def set_data(self, path, data):
        """Optional method which writes data (bytes) to a file path (a str).

        Implementing this method allows for the writing of bytecode files.
        """

    def get_source(self, fullname):
        """Concrete implementation of InspectLoader.get_source."""
        _bella_refuse("a source loader's get_source (step 3b: reading files)")

    def source_to_code(self, data, path, fullname=None, *, _optimize=-1):
        """Return the code object compiled from source.

        The 'data' argument can be any object type that compile() supports.
        """
        _bella_refuse("a source loader's source_to_code (E-01: no compiler at runtime)")

    def get_code(self, fullname):
        """Concrete implementation of InspectLoader.get_code.

        Reading of bytecode requires path_stats to be implemented. To write
        bytecode, set_data must also be implemented.

        """
        _bella_refuse("a source loader's get_code (a compiled program has no code objects to load)")


def _check_name(method):
    """Decorator to verify that the module being requested matches the one the
    loader can handle.

    The first argument (self) must define _name which the second argument is
    compared against. If the comparison fails then ImportError is raised.

    """
    def _check_name_wrapper(self, name=None, *args, **kwargs):
        if name is None:
            name = self.name
        elif self.name != name:
            raise ImportError('loader for %s cannot handle %s' %
                                (self.name, name), name=name)
        return method(self, name, *args, **kwargs)

    # FIXME: @_check_name is used to define class methods before the
    # _bootstrap module is set by _set_bootstrap_module().
    # bella: written here, in _bootstrap, for the external module's FileLoader, which this one makes: the branch CPython's
    # takes while there is no _bootstrap yet, as there is none when its classes are made
    def _wrap(new, old):
        for replace in ['__module__', '__name__', '__qualname__', '__doc__']:
            if hasattr(old, replace):
                setattr(new, replace, getattr(old, replace))
        new.__dict__.update(old.__dict__)

    _wrap(_check_name_wrapper, method)
    return _check_name_wrapper


class FileLoader:

    """Base file loader class which implements the loader protocol methods that
    require file system usage."""

    __module__ = '_frozen_importlib_external'

    def __init__(self, fullname, path):
        """Cache the module name and the path to the file found by the
        finder."""
        self.name = fullname
        self.path = path

    def __eq__(self, other):
        return (self.__class__ == other.__class__ and
                self.__dict__ == other.__dict__)

    def __hash__(self):
        return hash(self.name) ^ hash(self.path)

    @_check_name
    def get_filename(self, fullname):
        """Return the path to the source file as found by the finder."""
        return self.path

    def get_data(self, path):
        """Return the data from path as raw bytes."""
        _bella_refuse("a file loader's get_data (step 3b: reading files)")

    @_check_name
    def get_resource_reader(self, module):
        _bella_refuse("a source loader's get_resource_reader (importlib.resources is [P2+])")  # bella: FileReader(self)


class SourceFileLoader(FileLoader, SourceLoader):

    """Concrete implementation of SourceLoader using the file system."""

    __module__ = '_frozen_importlib_external'

    def path_stats(self, path):
        """Return the metadata for the path."""
        _bella_refuse("a source loader's path_stats (a compiled program has no source to read)")

    def _cache_bytecode(self, source_path, bytecode_path, data):
        _bella_refuse("a source loader's _cache_bytecode (a compiled program has no bytecode)")

    def set_data(self, path, data, *, _mode=0o666):
        """Write bytes data to a file."""
        _bella_refuse("a source loader's set_data (a compiled program writes no bytecode)")


# bella: they are _bootstrap_external's, whose module runs apart from this one in CPython
for _cls in (_LoaderBasics, SourceLoader, FileLoader, SourceFileLoader):
    for _name in _cls.__dict__:
        _f = _cls.__dict__[_name]
        if callable(_f):
            _f.__module__ = '_frozen_importlib_external'
            for _cell in getattr(_f, '__closure__', None) or ():   # what _check_name wraps
                if callable(_cell.cell_contents):
                    _cell.cell_contents.__module__ = '_frozen_importlib_external'


def _spec_from_compiled(name):
    """bella: what CPython's finders return for a module the closed world has: FrozenImporter's spec
    (find_spec), or the path finder's for a source file (FileFinder.find_spec through
    spec_from_file_location): a spec with a location, its loader, and for a package the
    package's directory to search."""
    found = _bella_find(name)
    if found is None:
        return None
    origin, is_package, frozen = found
    if frozen:
        spec = spec_from_loader(name, FrozenImporter, origin=FrozenImporter._ORIGIN, is_package=is_package)
        spec.loader_state = SimpleNamespace(filename=origin, origname=name)
        if is_package:
            spec.submodule_search_locations.append(_path_split(origin)[0])
        return spec
    spec = ModuleSpec(name, SourceFileLoader(name, origin), origin=origin)
    spec._set_fileattr = True
    if is_package:
        spec.submodule_search_locations = [_path_split(origin)[0]]
    return spec


# Import itself ###############################################################

def _find_spec(name, path, target=None):
    """Find a module's spec."""
    # bella: the closed world's registry stands for sys.meta_path's finders (spec section 8); a list changed stops (E-04)
    if _bella_shutting_down() or _bella_meta_path_is_none():  # cpython: 1143
        # CPython: sys.meta_path is None once finalize_modules has begun
        raise ImportError("sys.meta_path is None, Python is likely shutting down")  # cpython: 1144

    # We check sys.modules here for the reload case.  While a passed-in
    # target will usually indicate a reload there is no guarantee, whereas
    # sys.modules provides one.
    is_reload = name in sys.modules
    spec = BuiltinImporter.find_spec(name, path, target)  # cpython: 1164
    if spec is None:  # cpython: 1157
        spec = _spec_from_compiled(name)  # cpython: 1164
    if spec is not None:
        # The parent import may have already imported this module.
        if not is_reload and name in sys.modules:
            module = sys.modules[name]
            try:
                __spec__ = module.__spec__
            except AttributeError:
                # We use the found spec since that is the one that
                # we would have used if the parent module hadn't
                # beaten us to the punch.
                return spec
            else:
                if __spec__ is None:
                    return spec
                else:
                    return __spec__
        else:
            return spec
    else:
        return None


_ERR_MSG_PREFIX = 'No module named '

# bella: CPython's start has imported os through site, and genericpath with it, before a program's first statement; the
# compiled start has not (D-30). genericpath's body imports os, whose posixpath reads genericpath._splitext at its module
# level, so genericpath imported first would meet the circular import CPython meets only under -S. Its first load imports
# os first, as the start would have, and then finds it whole; once, so a later import runs as CPython's does (Question 77,
# C-8-26)
_bella_os_before_genericpath = True


def _find_and_load_unlocked(name, import_, *, lazy_submodule=False):
    global _bella_os_before_genericpath  # cpython: 1206
    if name == 'genericpath' and _bella_os_before_genericpath:  # cpython: 1206
        _bella_os_before_genericpath = False  # cpython: 1206
        if 'os' not in sys.modules:  # cpython: 1206
            _call_with_frames_removed(import_, 'os')  # cpython: 1206
            # bella: no local of its own, so the code object's are CPython's
            if sys.modules.get(name) is not None:  # cpython: 1206
                return sys.modules[name]  # cpython: 1206
    path = None
    parent = name.rpartition('.')[0]
    parent_spec = None
    if parent:
        # _resolve_parents() has normally imported the parent already.  It can
        # be missing again by now if its import failed in another thread or
        # something removed it from sys.modules; it is then imported afresh,
        # like any other module that is not in sys.modules.  That import runs
        # while holding name's lock, the lock order _resolve_parents() exists
        # to avoid; it is tolerated here because the case is so rare.
        if parent not in sys.modules:
            _call_with_frames_removed(import_, parent)
        # Crazy side-effects!
        module = sys.modules.get(name)
        if module is not None:
            return module
        parent_module = sys.modules[parent]
        try:
            path = parent_module.__path__
        except AttributeError:
            if lazy_submodule:
                return None
            msg = f'{_ERR_MSG_PREFIX}{name!r}; {parent!r} is not a package'
            raise ModuleNotFoundError(msg, name=name) from None
        parent_spec = parent_module.__spec__
        if getattr(parent_spec, '_initializing', False):
            _call_with_frames_removed(import_, parent)
        # Crazy side-effects (again)!
        module = sys.modules.get(name)
        if module is not None:
            return module
        child = name.rpartition('.')[2]
    spec = _find_spec(name, path)
    if spec is None:
        if lazy_submodule:
            return None
        raise ModuleNotFoundError(f'{_ERR_MSG_PREFIX}{name!r}', name=name)
    else:
        if parent_spec:
            # Temporarily add child we are currently importing to parent's
            # _uninitialized_submodules for circular import tracking.
            parent_spec._uninitialized_submodules.append(child)
        try:
            module = _load_unlocked(spec)
        finally:
            if parent_spec:
                parent_spec._uninitialized_submodules.pop()
    if parent:
        # Set the module as an attribute on its parent.
        parent_module = sys.modules[parent]
        try:
            setattr(parent_module, child, module)
        except AttributeError:
            msg = f"Cannot set an attribute on {parent!r} for child module {child!r}"
            _warnings.warn(msg, ImportWarning)
    # Set attributes to lazy submodules on the module.
    try:
        _imp._set_lazy_attributes(module, name)
    except Exception as e:
        msg = f"Cannot set lazy attributes on {name!r}: {e!r}"
        _warnings.warn(msg, ImportWarning)
    return module


_NEEDS_LOADING = object()


# Return whether module (a sys.modules value) is still executing.
def _is_initializing(module):
    return getattr(getattr(module, '__spec__', None), '_initializing', False)


# Import, or wait for, the parent packages of name.
#
# _find_and_load() calls this before taking name's module lock, so that no
# thread holds a submodule's lock while waiting for its parent.  This avoids
# the deadlocks and import errors of gh-83065 and gh-159963.
def _resolve_parents(name, import_):
    # Wait for each ancestor package that another thread is still
    # initializing, outermost first.  Importing beneath a package while its
    # __init__ is part way through its own imports could give one of the two
    # threads a partially initialized module.  Missing ancestors are not
    # imported: only the immediate parent has to exist.
    parts = name.split('.')
    for i in range(1, len(parts) - 1):
        ancestor = '.'.join(parts[:i])
        if _is_initializing(sys.modules.get(ancestor)):
            _lock_unlock_module(ancestor)
    # Import the immediate parent, or wait for it likewise.
    parent = name.rpartition('.')[0]
    if parent:
        module = sys.modules.get(parent, _NEEDS_LOADING)
        if module is _NEEDS_LOADING or _is_initializing(module):
            _call_with_frames_removed(import_, parent)


def _find_and_load(name, import_, *, lazy_submodule=False):
    """Find and load the module."""

    # Optimization: we avoid unneeded module locking if the module
    # already exists in sys.modules and is fully initialized.
    module = sys.modules.get(name, _NEEDS_LOADING)
    if module is _NEEDS_LOADING or _is_initializing(module):
        if module is not _NEEDS_LOADING:
            # bella: waiting for the thread executing the module: it is this one, so the lock is
            # taken at once; the module is gone if its body failed
            module = sys.modules.get(name, _NEEDS_LOADING)

        if module is _NEEDS_LOADING:
            # bella: sys.audit("import", ...) calls no hook (a program cannot add one in phase 1)
            _resolve_parents(name, import_)
            # bella: the module lock, taken at once (one thread)
            module = sys.modules.get(name, _NEEDS_LOADING)
            if module is _NEEDS_LOADING:
                return _find_and_load_unlocked(
                    name, import_, lazy_submodule=lazy_submodule)
    else:
        # Verify the module is still in sys.modules. Another thread may have
        # removed it (due to import failure) between our sys.modules.get()
        # above and the _initializing check. If removed, we retry the import
        # to preserve normal semantics: the caller gets the exception from
        # the actual import failure rather than a synthetic error.
        if sys.modules.get(name) is not module:
            return _find_and_load(name, import_, lazy_submodule=lazy_submodule)

    if module is None:
        message = f'import of {name} halted; None in sys.modules'
        raise ModuleNotFoundError(message, name=name)

    return module


def _find_and_load_lazy_submodule(name, import_):
    return _find_and_load(name, import_, lazy_submodule=True)


def _handle_fromlist(module, fromlist, import_, *, recursive=False):
    """Figure out what __import__ should return.

    The import_ parameter is a callable which takes the name of module to
    import. It is required to decouple the function from assuming importlib's
    import implementation is desired.

    """
    # The hell that is fromlist ...
    # If a package was imported, try to import stuff from fromlist.
    for x in fromlist:
        if not isinstance(x, str):
            if recursive:
                where = module.__name__ + '.__all__'
            else:
                where = "``from list''"
            raise TypeError(f"Item in {where} must be str, "
                            f"not {type(x).__name__}")
        elif x == '*':
            if not recursive and hasattr(module, '__all__'):
                _handle_fromlist(module, module.__all__, import_,
                                 recursive=True)
        elif not hasattr(module, x):
            from_name = f'{module.__name__}.{x}'
            try:
                _call_with_frames_removed(import_, from_name)
            except ModuleNotFoundError as exc:
                # Backwards-compatibility dictates we ignore failed
                # imports triggered by fromlist for modules that don't
                # exist.
                if (exc.name == from_name and
                    sys.modules.get(from_name, _NEEDS_LOADING) is not None):
                    continue
                raise
    return module


def _resolve_name(name, package, level):
    """Resolve a relative module name to an absolute one."""
    bits = package.rsplit('.', level - 1)
    if len(bits) < level:
        raise ImportError('attempted relative import beyond top-level package')
    base = bits[0]
    return f'{base}.{name}' if name else base


def _sanity_check(name, package, level):
    """Verify arguments are "sane"."""
    if not isinstance(name, str):
        raise TypeError(f'module name must be str, not {type(name)}')
    if level < 0:
        raise ValueError('level must be >= 0')
    if level > 0:
        if not isinstance(package, str):
            raise TypeError('__package__ not set to a string')
        elif not package:
            raise ImportError('attempted relative import with no known parent '
                              'package')
    if not name and level == 0:
        raise ValueError('Empty module name')


def _gcd_import(name, package=None, level=0):
    """Import and return the module based on its name, the package the call is
    being made from, and the level adjustment.

    This function represents the greatest common denominator of functionality
    between import_module and __import__. This includes setting __package__ if
    the loader did not.

    """
    _bella_plain_name(name)  # bella: a name whose class overrides a method of str stops the program (E-04)  # cpython: 1386
    _sanity_check(name, package, level)
    if level > 0:
        name = _resolve_name(name, package, level)
    return _find_and_load(name, _gcd_import)


def _calc___package__(globals):
    """Calculate what __package__ should be.

    __package__ is not guaranteed to be defined or could be set to None
    to represent that its proper value is unknown.

    """
    package = globals.get('__package__')
    spec = globals.get('__spec__')
    if package is not None:
        if spec is not None and package != spec.parent:
            _warnings.warn("__package__ != __spec__.parent "
                           f"({package!r} != {spec.parent!r})",
                           DeprecationWarning, stacklevel=3)
        return package
    elif spec is not None:
        return spec.parent
    else:
        _warnings.warn("can't resolve package from __spec__ or __package__, "
                       "falling back on __name__ and __path__",
                       ImportWarning, stacklevel=3)
        package = globals['__name__']
        if '__path__' not in globals:
            package = package.rpartition('.')[0]
    return package


def __import__(name, globals=None, locals=None, fromlist=(), level=0):
    """Import a module.

    The 'globals' argument is used to infer where the import is occurring from
    to handle relative imports. The 'locals' argument is ignored. The
    'fromlist' argument specifies what should exist as attributes on the module
    being imported (e.g. ``from module import <fromlist>``).  The 'level'
    argument represents the package location to import from in a relative
    import (e.g. ``from ..pkg import mod`` would have a 'level' of 2).

    """
    if level == 0:
        module = _gcd_import(name)
    else:
        globals_ = globals if globals is not None else {}
        package = _calc___package__(globals_)
        module = _gcd_import(name, package, level)
    if not fromlist:
        # Return up to the first dot in 'name'. This is complicated by the fact
        # that 'name' may be relative.
        if level == 0:
            return _gcd_import(name.partition('.')[0])
        elif not name:
            return module
        else:
            # Figure out where to slice the module's name up to the first dot
            # in 'name'.
            cut_off = len(name) - len(name.partition('.')[0])
            # Slice end needs to be positive to alleviate need to special-case
            # when ``'.' not in name``.
            return sys.modules[module.__name__[:len(module.__name__)-cut_off]]
    elif hasattr(module, '__path__'):
        return _handle_fromlist(module, fromlist, _gcd_import)
    else:
        return module


def _exec(spec, module):
    """Execute the spec's specified module in an existing module's namespace."""
    # bella: importlib.reload reaches here (E-04): a compiled module's body ran once, when the build's closed world first imported it
    _bella_refuse("importlib.reload (running a module's body again is import-system customisation, E-04)")


def _setup(builtin_names):  # cpython: 1500
    """Setup importlib by importing needed built-in modules and injecting them
    into the global namespace.

    As sys is needed for sys.modules access and _imp is needed to load built-in
    modules, those two modules must be explicitly passed in.

    """
    # bella: CPython's _setup is given _imp (`_imp = _imp_module`) and binds _warnings among the modules it loads itself
    # (_builtin_from_name). _imp is this module's from its first line (see there); importing it gives it its spec
    global _imp, _warnings  # cpython: 1508
    import _imp  # cpython: 1509
    import _warnings  # cpython: 1531
    # bella: the part of _setup a compiled program observes: the specs and loaders of the built-in
    # modules the runtime made before this module ran (sys.builtin_module_names among them), and of
    # the import system's two frozen modules (_imp.is_frozen of the others is the registry's)
    module_type = type(sys)
    for name, module in sys.modules.items():
        if isinstance(module, module_type):
            if name in builtin_names:  # cpython: 1516
                loader = BuiltinImporter
            elif name == '_frozen_importlib':  # cpython: 1518
                loader = FrozenImporter
            elif name == '_frozen_importlib_external':  # cpython: 1518
                _bella_import_external(module)  # cpython: 1519
                continue  # cpython: 1521
            else:
                continue
            spec = _spec_from_module(module, loader)
            _init_module_attrs(spec, module)
            if loader is FrozenImporter:
                # bella: FrozenImporter._fix_up_module, which runs before sys._stdlib_dir is known: no file
                spec.loader_state = SimpleNamespace(filename=None, origname='importlib._bootstrap')  # cpython: 1525


def _bella_import_external(module):
    """bella: what _install_external_importers' import of _frozen_importlib_external gives the module start-up made:
    FrozenImporter.find_spec's spec (_imp.find_frozen's original name, _resolve_filename's file under sys._stdlib_dir),
    create_module's __file__, then _init_module_attrs."""
    origname = 'importlib._bootstrap_external'   # Python/frozen.c's alias
    spec = spec_from_loader(module.__name__, FrozenImporter, origin=FrozenImporter._ORIGIN, is_package=False)
    filename, _ = FrozenImporter._resolve_filename(origname, module.__name__, False)   # as find_spec does: the class's _SEP is set here
    spec.loader_state = SimpleNamespace(filename=filename, origname=origname)
    if filename:
        module.__file__ = filename
    _init_module_attrs(spec, module)
