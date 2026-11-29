# clause: C-7-98
# spec: section 7 (Development: unittest)
# status: P1
# source: Lib/unittest/loader.py, Lib/unittest/runner.py, Lib/unittest/result.py, Lib/unittest/suite.py, Lib/unittest/case.py
"""unittest's loader and runner. The loader takes a TestCase's methods that begin with its prefix, sorted by name or by the
key it is given (none: in the order dir() gives), into a suite; one for a class with none is a suite of runTest when the class
has it; a suite counts and iterates its tests, nested suites flattened in the count. The runner, over a StringIO, writes
for each test what its verbosity says (a mark at 1, the test's description and outcome at 2, nothing at 0), then each
failure and error with its test and the last line of its traceback, and the summary; failfast stops after the first
failure, buffer holds a test's output and shows it only for one that fails. A subTest's failures are each their own. The
result's lists and wasSuccessful say what ran. Traceback lines and the run's time differ by where and when: the case keeps
a traceback's last line and masks the time."""
import io
import re
import sys
import unittest
from collections.abc import Callable


class Sample(unittest.TestCase):
    def test_b_pass(self) -> None:
        """Passes, with a docstring the verbose runner shows."""
        self.assertEqual(1 + 1, 2)

    def test_a_fail(self) -> None:
        self.assertEqual([1, 2], [1, 3], "lists differ")

    def test_c_error(self) -> None:
        raise ValueError("the program's own error")

    @unittest.skip("not today")
    def test_d_skip(self) -> None:
        pass

    @unittest.expectedFailure
    def test_e_expected(self) -> None:
        self.assertTrue(False)

    @unittest.expectedFailure
    def test_f_unexpected(self) -> None:
        pass

    def test_g_subtests(self) -> None:
        for i in range(3):
            with self.subTest(i=i):
                self.assertNotEqual(i, 1)

    def test_h_output(self) -> None:
        print("printed by a test")
        self.fail("after printing")

    def helper(self) -> None:
        """Not a test: no prefix."""


class Bare(unittest.TestCase):
    def runTest(self) -> None:
        pass


class Empty(unittest.TestCase):
    pass


def attempt(thunk: Callable[[], object]) -> str:
    try:
        result = thunk()
    except Exception as exc:  # noqa: BLE001  # which exception, by class
        return type(exc).__name__
    return ascii(result)


def cleaned(text: str) -> list[str]:
    """The runner's lines, each traceback cut to its last line and the time masked."""
    out: list[str] = []
    in_traceback = False
    for line in text.splitlines():
        if line == "Traceback (most recent call last):":
            in_traceback = True
            continue
        if in_traceback:
            if line.startswith(" ") or not line:
                continue
            in_traceback = False
        out.append(re.sub(r"in \d+\.\d+s", "in <time>", line))
    return out


def run(suite: unittest.TestSuite, **options: object) -> tuple[list[str], tuple[int, ...], bool]:
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, **options).run(suite)  # type: ignore[arg-type]
    counts = (result.testsRun, len(result.failures), len(result.errors), len(result.skipped), len(result.expectedFailures),
              len(result.unexpectedSuccesses))
    return cleaned(stream.getvalue()), counts, result.wasSuccessful()


loader = unittest.TestLoader()
print("names:", loader.getTestCaseNames(Sample), loader.testMethodPrefix, loader.sortTestMethodsUsing is not None)
suite = loader.loadTestsFromTestCase(Sample)
print("suite:", type(suite).__name__, suite.countTestCases(), [t.id() for t in suite], [str(t) for t in suite][:2])  # type: ignore[union-attr]
print("bare and empty:", [t.id() for t in loader.loadTestsFromTestCase(Bare)], loader.loadTestsFromTestCase(Empty).countTestCases(),  # type: ignore[union-attr]
      attempt(lambda: loader.loadTestsFromTestCase(unittest.TestSuite)))  # type: ignore[arg-type]
reversed_loader = unittest.TestLoader()
reversed_loader.sortTestMethodsUsing = lambda a, b: (a < b) - (a > b)
print("sorted by the program's key:", reversed_loader.getTestCaseNames(Sample))
unsorted = unittest.TestLoader()
unsorted.sortTestMethodsUsing = None  # type: ignore[assignment]
print("in dir()'s order:", unsorted.getTestCaseNames(Sample))
prefixed = unittest.TestLoader()
prefixed.testMethodPrefix = "help"
print("another prefix:", prefixed.getTestCaseNames(Sample))
nested = unittest.TestSuite([unittest.TestSuite([Sample("test_b_pass")]), Sample("test_a_fail"), Bare()])
print("nested:", nested.countTestCases(), [type(t).__name__ for t in nested])
for verbosity in (0, 1, 2):
    print("verbosity", verbosity, run(loader.loadTestsFromTestCase(Sample), verbosity=verbosity))
print("failfast:", run(loader.loadTestsFromTestCase(Sample), verbosity=2, failfast=True))
kept = sys.stdout
print("buffer:", run(loader.loadTestsFromTestCase(Sample), verbosity=1, buffer=True), sys.stdout is kept)
print("all pass:", run(unittest.TestSuite([Sample("test_b_pass"), Bare()]), verbosity=1))
print("nothing:", run(unittest.TestSuite(), verbosity=1))
