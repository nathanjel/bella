'Subprocesses with accessible I/O streams\n\nThis module allows you to spawn processes, connect to their\ninput/output/error pipes, and obtain their return codes.\n\nFor a complete description of this module see the Python documentation.\n\nMain API\n========\nrun(...): Runs a command, waits for it to complete, then returns a\n          CompletedProcess instance.\nPopen(...): A class for flexibly executing a command in a new process\n\nConstants\n---------\nDEVNULL: Special value that indicates that os.devnull should be used\nPIPE:    Special value that indicates a pipe should be created\nSTDOUT:  Special value that indicates that stderr should go to stdout\n\n\nOlder API\n=========\ncall(...): Runs a command, waits for it to complete, then returns\n    the return code.\ncheck_call(...): Same as call() but raises CalledProcessError()\n    if return code is not 0\ncheck_output(...): Same as check_call() but returns the contents of\n    stdout instead of a return code\ngetoutput(...): Runs a command in the shell, waits for it to complete,\n    then returns the output\ngetstatusoutput(...): Runs a command in the shell, waits for it to complete,\n    then returns a (exitcode, output) tuple\n'
# Bella phase-1 shim (manifest.toml [phase1.shim]; spec section 7, the Process and signals, later row: [P2+]), written by tools/shim_names.py from
# CPython 3.15.2: do not edit. The import succeeds, for what in the closure imports it (os.popen and uuid's _get_command_stdout, inside the functions).
# A name CPython's module has stops the program when it is read, with the milestone, which no except clause catches, and so
# does dir(); any other name is an AttributeError, as CPython's module answers it. `_bella` is provided by the runtime:
# refuse(message) stops the program.

_bella_names = frozenset({
    'CalledProcessError', 'CompletedProcess', 'DEVNULL', 'PIPE', 'Popen', 'STDOUT', 'SubprocessError',
    'TimeoutExpired', '_CAN_USE_KQUEUE', '_CAN_USE_PIDFD_OPEN', '_HAVE_POSIX_SPAWN_CLOSEFROM', '_MAXIMUM_WAIT_TIMEOUT',
    '_PIPE_BUF', '_PopenSelector', '_USE_POSIX_SPAWN', '__all__', '_active', '_args_from_interpreter_flags',
    '_can_fork_exec', '_can_use_kqueue', '_can_use_pidfd_open', '_cleanup', '_communicate_io_posix',
    '_deadline_remaining', '_del_safe', '_flush_stdin', '_fork_exec', '_make_input_view', '_mswindows',
    '_optim_args_from_interpreter_flags', '_text_encoding', '_time', '_translate_newlines', '_use_posix_spawn',
    'builtins', 'call', 'check_call', 'check_output', 'contextlib', 'errno', 'fcntl', 'getoutput', 'getstatusoutput',
    'io', 'list2cmdline', 'locale', 'os', 'run', 'select', 'selectors', 'signal', 'sys', 'threading', 'time', 'types',
    'warnings',
})


def __getattr__(name):
    if name in _bella_names:
        _bella.refuse(f"{__name__}.{name} (processes: [P2+], spec section 7's Process and signals, later row)")  # type: ignore[name-defined]  # noqa: F821  # bella: provided by the runtime
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    _bella.refuse(f"dir({__name__}) (processes: [P2+], spec section 7's Process and signals, later row)")  # type: ignore[name-defined]  # noqa: F821  # bella: provided by the runtime
