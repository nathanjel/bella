"""The functions of logging (CPython 3.15.2, Lib/logging/__init__.py) that its adaptation replaces (manifest.toml
[adaptations] and [replaced]): each def stands for the one of the same qualified name, whose signature it repeats; the
frontend puts its body there and keeps CPython's docstring (pipeline/l1/frontend.py, replace_functions).

findCaller walks the call sites the compiler gives each frame (its file, the line it is at, its function's name), this
frame's first, where CPython walks frame objects (E-02): the same walk, the same test of _is_internal_frame on each file,
and with stack_info the stack as traceback.print_stack prints it, file and line (D-06).

Handler.handleError reports a failed emit as CPython's does, but its "Call stack:" walks the running stack the runtime gives
(`__bella_stack__`, this frame first) where CPython walks the traceback's frame objects (E-02): logging's own frames skipped,
by their code's directory as CPython tests each frame's, then the rest as traceback.print_stack prints it (RL-1149)."""
# ruff: noqa: N802


class Logger:
    def findCaller(self, stack_info=False, stacklevel=1):  # type: ignore[no-untyped-def]
        sites = __bella_call_sites__()  # type: ignore[name-defined]  # noqa: F821  # [(file, line, name)], this frame's first
        if not sites:
            return "(unknown file)", 0, "(unknown function)", None
        at = 0
        while stacklevel > 0:
            if at + 1 >= len(sites):
                break
            at += 1
            filename = os.path.normcase(sites[at][0])  # type: ignore[name-defined]  # noqa: F821  # _is_internal_frame
            if not (filename == _srcfile or ("importlib" in filename and "_bootstrap" in filename)):  # type: ignore[name-defined]  # noqa: F821
                stacklevel -= 1
        sinfo = None
        if stack_info:
            sinfo = "Stack (most recent call last):\n" + "".join(
                f'  File "{file}", line {line}, in {name}\n' for file, line, name in reversed(sites[at:]))
            if sinfo[-1] == '\n':
                sinfo = sinfo[:-1]
        return sites[at][0], sites[at][1], sites[at][2], sinfo


class Handler:
    def handleError(self, record):  # type: ignore[no-untyped-def]
        if raiseExceptions and sys.stderr:  # type: ignore[name-defined]  # noqa: F821  # see issue 13807
            exc = sys.exception()  # type: ignore[name-defined]  # noqa: F821
            try:
                sys.stderr.write('--- Logging error ---\n')  # type: ignore[name-defined]  # noqa: F821
                traceback.print_exception(exc, limit=None, file=sys.stderr)  # type: ignore[name-defined]  # noqa: F821
                sys.stderr.write('Call stack:\n')  # type: ignore[name-defined]  # noqa: F821
                # Walk the stack up until we're out of logging, so as to print the calling context.
                frames = __bella_stack__()  # type: ignore[name-defined]  # noqa: F821  # [(frame, line)], this frame first
                at = 0
                while (at < len(frames) and os.path.dirname(__bella_frame_code__(frames[at][0], False).co_filename) ==  # type: ignore[name-defined]  # noqa: F821
                       __path__[0]):  # type: ignore[name-defined]  # noqa: F821
                    at += 1
                if at < len(frames):
                    stack = traceback.StackSummary.extract(frames[at:])  # type: ignore[name-defined]  # noqa: F821
                    stack.reverse()
                    traceback.print_list(stack, file=sys.stderr)  # type: ignore[name-defined]  # noqa: F821
                else:
                    # couldn't find the right stack frame, for some reason
                    sys.stderr.write('Logged from file %s, line %s\n' % (  # type: ignore[name-defined]  # noqa: F821, UP031  # CPython's text
                                     record.filename, record.lineno))
                # Issue 18671: output logging message and arguments
                try:
                    sys.stderr.write('Message: %r\n'  # type: ignore[name-defined]  # noqa: F821, UP031  # CPython's text
                                     'Arguments: %s\n' % (record.msg,
                                                          record.args))
                except RecursionError:  # See issue 36272
                    raise
                except Exception:
                    sys.stderr.write('Unable to print the message and arguments'  # type: ignore[name-defined]  # noqa: F821
                                     ' - possible formatting error.\nUse the'
                                     ' traceback above to help find the error.\n'
                                     )
            except OSError:  # pragma: no cover
                pass    # see issue 5971
            finally:
                del exc
