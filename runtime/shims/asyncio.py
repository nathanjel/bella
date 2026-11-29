'The asyncio package, tracking PEP 3156.'
# Bella phase-1 shim (manifest.toml [phase1.shim]; spec section 7, the Concurrency row: [P2+]), written by tools/shim_names.py from
# CPython 3.15.2: do not edit. The import succeeds, for what in the closure imports it (unittest.async_case, which unittest imports when IsolatedAsyncioTestCase is read).
# A name CPython's module has stops the program when it is read, with the milestone, which no except clause catches, and so
# does dir(); any other name is an AttributeError, as CPython's module answers it. `_bella` is provided by the runtime:
# refuse(message) stops the program.

_bella_names = frozenset({
    'ALL_COMPLETED', 'AbstractEventLoop', 'AbstractEventLoopPolicy', 'AbstractServer', 'Barrier', 'BaseEventLoop',
    'BaseProtocol', 'BaseTransport', 'BoundedSemaphore', 'BrokenBarrierError', 'BufferedProtocol', 'CancelledError',
    'Condition', 'DatagramProtocol', 'DatagramTransport', 'DefaultEventLoopPolicy', 'Event', 'EventLoop',
    'FIRST_COMPLETED', 'FIRST_EXCEPTION', 'FrameCallGraphEntry', 'Future', 'FutureCallGraph', 'Handle',
    'IncompleteReadError', 'InvalidStateError', 'LifoQueue', 'LimitOverrunError', 'Lock', 'PriorityQueue', 'Protocol',
    'Queue', 'QueueEmpty', 'QueueFull', 'QueueShutDown', 'ReadTransport', 'Runner', 'SelectorEventLoop', 'Semaphore',
    'SendfileNotAvailableError', 'Server', 'StreamReader', 'StreamReaderProtocol', 'StreamWriter',
    'SubprocessProtocol', 'SubprocessTransport', 'Task', 'TaskGroup', 'Timeout', 'TimeoutError', 'TimerHandle',
    'Transport', 'WriteTransport', '__all__', '__path__', '_enter_task', '_get_running_loop', '_leave_task',
    '_register_task', '_set_running_loop', '_unregister_task', 'all_tasks', 'as_completed', 'base_events',
    'base_futures', 'base_subprocess', 'base_tasks', 'capture_call_graph', 'constants', 'coroutines',
    'create_eager_task_factory', 'create_subprocess_exec', 'create_subprocess_shell', 'create_task', 'current_task',
    'eager_task_factory', 'ensure_future', 'events', 'exceptions', 'format_call_graph', 'format_helpers',
    'future_add_to_awaited_by', 'future_discard_from_awaited_by', 'futures', 'gather', 'get_event_loop',
    'get_event_loop_policy', 'get_running_loop', 'graph', 'iscoroutine', 'iscoroutinefunction', 'isfuture', 'locks',
    'log', 'mixins', 'new_event_loop', 'open_connection', 'open_unix_connection', 'print_call_graph', 'protocols',
    'queues', 'run', 'run_coroutine_threadsafe', 'runners', 'selector_events', 'set_event_loop',
    'set_event_loop_policy', 'shield', 'sleep', 'sslproto', 'staggered', 'start_server', 'start_unix_server',
    'streams', 'subprocess', 'sys', 'taskgroups', 'tasks', 'threads', 'timeout', 'timeout_at', 'timeouts', 'to_thread',
    'transports', 'trsock', 'unix_events', 'wait', 'wait_for', 'wrap_future',
})


def __getattr__(name):
    if name in _bella_names:
        _bella.refuse(f"{__name__}.{name} (the async milestone: [P2+], spec section 7's Concurrency row)")  # type: ignore[name-defined]  # noqa: F821  # bella: provided by the runtime
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    _bella.refuse(f"dir({__name__}) (the async milestone: [P2+], spec section 7's Concurrency row)")  # type: ignore[name-defined]  # noqa: F821  # bella: provided by the runtime
