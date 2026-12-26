# S54 · A read of the socket's address conversions beside the C, by three readers

2026-12-25. Three Sonnet readers, each with one part of `_socket`'s third step (the conversions and the names of
services and protocols; the resolver; addresses and the `idna` conversion of a host name), read
`runtime/src/socket.cpp` beside CPython 3.15.2's `Modules/socketmodule.c`, `Python/getargs.c` and
`Lib/encodings/idna.py` while the step's codex review (A142) was running. Each wrote candidate rows where the C++ might
answer otherwise; a verifier per reader ran each candidate under CPython and tried to refute it from the code. The
readers built nothing. Fifteen candidates came back and all stood; the integrator put them into one program of 67
lines of output (the candidates and their neighbours), built it with the step's tree and compared it with CPython's
output: 52 lines differed before the repair. They fall into two classes; the program's other two lines are a
DeprecationWarning that a row of the first class causes, the same on both sides apart from the source's path.

## 1. The texts of argument errors (43 of 47 lines; the same class of exception in each)

Wording only, which D-08 leaves free; reported because one helper each makes them CPython's.

* A `None` where a `str` or a bytes-like object is wanted: the C's converters say `not None`, the step said
  `not NoneType`.
* A type's name in such a message is cut at 50 characters by `Python/getargs.c`; the step printed it whole.
* An `int` that does not fit a C `int`: the unit `i` of `PyArg_ParseTuple` has three texts (`signed integer is
  greater than maximum`, `signed integer is less than minimum`, and, beyond a C `long`, `Python int too large to
  convert to C long`), where Argument Clinic's converter has one (`Python int too large to convert to C int`); the
  step used the second for both kinds of function.
* `getnameinfo` with a host that is not a `str`: the C's own text (`getnameinfo(): illegal sockaddr argument`), not
  the converter's.

## 2. A host that is an instance of a str subclass whose `encode` is the program's own (9 of 18 lines)

`Lib/encodings/idna.py` calls the object's own `encode("ascii")`, `split`, `len` and truth; the step's C++ ran a
shorter route.

* The subclass is truthy with empty text and its `encode` raises UnicodeEncodeError: CPython goes on into the codec's
  slow path and the resolver fails (`gaierror`); the step answered `0.0.0.0`. A wrong answer.
* `encode` returns an instance of a bytes subclass whose `split` gives something that cannot be sliced: CPython
  raises KeyError with the codec's note; the step answered. A wrong answer.
* `encode` returns such an instance with a finaliser, and a later argument's `__index__` prints: CPython converts the
  later argument and then lets the encoder's result go; the step let it go first.
* `encode` raises an exception whose `__notes__` is not a list: CPython's `_PyErr_FormatNote` fails with TypeError,
  keeping the original as its context; the step's helper replaced the value with a new list and let the first
  exception through.
* `encode` raises UnicodeEncodeError for a host with an empty or an overlong label: the same class and positions; the
  exception lacked the context CPython's has.
* `encode` returns something that is not bytes: the same class, another text (D-08).

## What became of them

The step's repair made the texts of class 1 CPython's through shared helpers, and for class 2 answers only where the
host's type is exactly `str`, or it is false, or its `encode` returns exactly `bytes` or `bytearray`, or `encode`
raises something other than UnicodeEncodeError; every other path stops by name (`the idna codec for a host name whose
encode is the program's own`). The note helper follows `_PyErr_FormatNote`. After the repair the lines of the paths
that answer are CPython's, and nine rows stop by name. The candidates live on as rows of the step's kept sweeps
(`pipeline/tests/socket/argument_text.txt`, `codec_answers.txt`, `codec_stops.txt`, run by
`pipeline/tests/test_socket_review.py`). One difference remains: the finaliser of the encoder's result runs as the
stop unwinds and the later argument is never converted, where CPython converts it first and then lets the result go
(RL-1552 of the review log).
