#!/usr/bin/env python3
"""Run TJAPlaylister tests with a compact end-of-run failure summary.

Default output is intentionally concise so test results are easy to share.
Pass --full-trace to restore unittest's full per-test output and tracebacks.
Optional positional arguments are unittest module/class/test names.
"""
from __future__ import annotations

import argparse
import io
import sys
import time
import unittest
from pathlib import Path


def _short_reason(trace: str, limit: int = 170) -> str:
    lines = [line.strip() for line in trace.splitlines() if line.strip()]
    if not lines:
        return "No diagnostic text was returned."
    exception_lines = [
        line for line in lines
        if line.startswith(("AssertionError:", "Exception:", "RuntimeError:", "TypeError:",
                            "ValueError:", "KeyError:", "AttributeError:", "ImportError:",
                            "ModuleNotFoundError:", "OSError:"))
    ]
    reason = exception_lines[-1] if exception_lines else lines[-1]
    if len(reason) > limit:
        if reason.startswith("AssertionError:"):
            detail = reason[len("AssertionError:"):].strip()
            if detail.startswith("Lists differ") or detail.startswith("Items in the"):
                return "AssertionError: " + detail.split(":", 1)[0] + " (full diff omitted)."
            return f"AssertionError: comparison/detail omitted ({len(reason):,} characters)."
        return reason[: limit - 1] + "…"
    return reason


def _build_suite(names: list[str]) -> unittest.TestSuite:
    loader = unittest.defaultTestLoader
    if names:
        suite = unittest.TestSuite()
        for name in names:
            suite.addTests(loader.loadTestsFromName(name))
        return suite
    return loader.discover(str(Path(__file__).resolve().parent / "tests"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full-trace", action="store_true", help="Show full unittest output and tracebacks.")
    parser.add_argument("tests", nargs="*", help="Optional unittest module/class/test names.")
    args = parser.parse_args(argv)

    suite = _build_suite(args.tests)
    started = time.perf_counter()

    if args.full_trace:
        runner = unittest.TextTestRunner(stream=sys.stdout, verbosity=2)
        result = runner.run(suite)
    else:
        sink = io.StringIO()
        runner = unittest.TextTestRunner(stream=sink, verbosity=0)
        result = runner.run(suite)

    elapsed = time.perf_counter() - started
    failed = len(result.failures)
    errors = len(result.errors)
    skipped = len(result.skipped)
    expected = len(getattr(result, "expectedFailures", []))
    unexpected = len(getattr(result, "unexpectedSuccesses", []))
    passed = max(0, result.testsRun - failed - errors - skipped - expected - unexpected)

    print("\nTJAPlaylister test summary")
    print("-" * 48)
    print(f"Passed: {passed:,}   Failed: {failed:,}   Errors: {errors:,}   Skipped: {skipped:,}")
    print(f"Total:  {result.testsRun:,}   Time: {elapsed:.2f}s")

    if failed or errors or unexpected:
        print("\nFailures / errors")
        for label, entries in (("FAIL", result.failures), ("ERROR", result.errors)):
            for test, trace in entries:
                print(f"{label}  {test.id()}")
                print(f"      {_short_reason(trace)}")
        for test in getattr(result, "unexpectedSuccesses", []):
            print(f"UNEXPECTED SUCCESS  {test.id()}")
        print("\nUse --full-trace for complete diagnostics.")
    else:
        print("\nAll tests passed.")

    return 1 if failed or errors or unexpected else 0


if __name__ == "__main__":
    raise SystemExit(main())
