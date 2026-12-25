# clause: C-7-127
# spec: section 7 (Concurrency), section 3 (Imports, PEP 810)
# status: P1
# source: Lib/concurrent/futures/__init__.py and _base.py, Question 100
"""Future state transitions, callbacks and completed collections on one thread."""
import concurrent.futures as cf
import logging


def bindings() -> None:
    for name in ("ThreadPoolExecutor", "ProcessPoolExecutor", "InterpreterPoolExecutor"):
        print(name, name in dir(cf), name in cf.__all__, type(vars(cf)[name]).__name__)


class Records(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        info = record.exc_info
        print("logged", record.name, record.levelname, info is not None and info[2] is not None)


def first(future: cf.Future[int]) -> None:
    print("first", future is success, future.done(), future.result())


def raises(future: cf.Future[int]) -> None:
    print("raises", future.running())
    raise ValueError


def last(future: cf.Future[int]) -> None:
    print("last", future.result())


bindings()
for cls in (cf.InvalidStateError, cf.CancelledError, cf.TimeoutError):
    print(cls.__module__, [base.__name__ for base in cls.__mro__])
print("timeout alias", cf.TimeoutError is TimeoutError)

logging.getLogger("concurrent.futures").addHandler(Records())
success: cf.Future[int] = cf.Future()
print("pending", success.done(), success.running(), success.cancelled())
try:
    success.result(timeout=0)
except cf.TimeoutError as timeout:
    print("poll", type(timeout).__name__)
success.add_done_callback(first)
success.add_done_callback(raises)
success.add_done_callback(last)
print("running", success.set_running_or_notify_cancel(), success.running(), success.cancel())
success.set_result(42)
print("finished", success.result(), success.exception(), success.done(), success.cancel())
success.add_done_callback(last)
print("returned")
try:
    success.set_exception(ValueError())
except cf.InvalidStateError as invalid:
    print("repeat", type(invalid).__name__)

failed: cf.Future[int] = cf.Future()
error: ValueError = ValueError()
failed.set_exception(error)
print("failed", failed.done(), failed.exception() is error)
try:
    failed.result()
except ValueError as caught:
    print("raised", caught is error)
try:
    failed.set_result(0)
except cf.InvalidStateError as invalid:
    print("repeat", type(invalid).__name__)

cancelled: cf.Future[int] = cf.Future()
print("cancel", cancelled.cancel(), cancelled.cancel(), cancelled.done(), cancelled.cancelled())
print("notify", cancelled.set_running_or_notify_cancel(), cancelled.running())
try:
    cancelled.result()
except cf.CancelledError as stopped:
    print("result", type(stopped).__name__)
try:
    cancelled.exception()
except cf.CancelledError as stopped:
    print("exception", type(stopped).__name__)

items: list[cf.Future[int]] = [success, failed, cancelled, success]
for mode in (cf.FIRST_COMPLETED, cf.FIRST_EXCEPTION, cf.ALL_COMPLETED):
    done, pending = cf.wait(items, return_when=mode)
    print(mode, done == set(items), len(pending))
print("completed", sorted(items.index(item) for item in cf.as_completed(items)))
bindings()
