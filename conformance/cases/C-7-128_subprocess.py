# clause: C-7-128
# spec: section 7 (Process and signals)
# status: P1
# source: Lib/subprocess.py, Linux, before process creation
"""Subprocess results, exceptions, command lines and platform probes."""
import subprocess as sp
import sys

print(sp.PIPE, sp.STDOUT, sp.DEVNULL)
print(sp.__all__)
print(dir(sp))
for name in ("_USE_POSIX_SPAWN", "_can_fork_exec", "_mswindows", "_HAVE_POSIX_SPAWN_CLOSEFROM",
             "_CAN_USE_PIDFD_OPEN", "_CAN_USE_KQUEUE", "_PIPE_BUF"):
    print(name, getattr(sp, name))
print(sp._optim_args_from_interpreter_flags())  # type: ignore[attr-defined]
options: list[str] = sp._args_from_interpreter_flags()  # type: ignore[attr-defined]
print(options, ("-P" in options) == sys.flags.safe_path)

cmd: list[str] = ["echo", "two words"]
for status in (0, 7, -15, -999):
    result: sp.CompletedProcess[bytes] = sp.CompletedProcess(cmd, status, b"out", b"err")
    print(result.args, result.returncode, result.stdout, result.stderr, repr(result))
    try:
        result.check_returncode()
        print("success")
    except sp.CalledProcessError as error:
        print(isinstance(error, sp.SubprocessError), error.cmd, error.returncode,
              error.output, error.stdout, error.stderr)
        message: str = str(error)
        print(message.startswith("Command "), message.endswith("exit status 7."),
              "Signals.SIGTERM" in message, message.endswith("unknown signal 999."))
        error.stdout = b"changed"
        print(error.output)
empty: sp.CompletedProcess[None] = sp.CompletedProcess("true", 0)
print(empty.stdout, empty.stderr, repr(empty))
timeout: sp.TimeoutExpired = sp.TimeoutExpired("sleep", 1.5, b"partial", b"err")
print(isinstance(timeout, sp.SubprocessError), timeout.cmd, timeout.timeout, timeout.output,
      timeout.stdout, timeout.stderr, str(timeout) == "Command 'sleep' timed out after 1.5 seconds")
timeout.stdout = b"new"
print(timeout.output)
print(sp.list2cmdline([]))
print(sp.list2cmdline(["", "a b", "a\tb", '"', 'a\\"', "end \\", "end\\", b"bytes"]))
