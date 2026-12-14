"""Minimal test harness — stdlib only, runs in Pythonista/iSH/Termux."""

from __future__ import annotations
import sys
import time
import traceback

RESULTS = []


def test(name):
    """Decorator: register a test function."""
    def wrap(fn):
        fn._test_name = name
        RESULTS.append(fn)
        return fn
    return wrap


def run_all(pattern: str | None = None) -> int:
    passed = failed = 0
    for fn in RESULTS:
        name = fn._test_name
        if pattern and pattern not in name:
            continue
        t0 = time.time()
        try:
            fn()
            passed += 1
            print(f"  PASS  {name}  ({time.time() - t0:.3f}s)")
        except AssertionError as e:
            failed += 1
            print(f"  FAIL  {name}  ({time.time() - t0:.3f}s)")
            print(f"        {e}")
        except Exception:
            failed += 1
            print(f"  ERR   {name}")
            traceback.print_exc()
    print(f"\n{passed} passed, {failed} failed, {passed + failed} total")
    return 1 if failed else 0


if __name__ == "__main__":
    pattern = sys.argv[1] if len(sys.argv) > 1 else None
    sys.exit(run_all(pattern))
