"""Tests for pytest-cpplint using pytester."""

# C source with style violations cpplint will flag:
# - No copyright header
# - Use of tabs
C_ERROR = """\
#include <stdio.h>
int main() {
\tprintf("hello");
\treturn 0;
}
"""

# C source that passes cpplint.
C_CLEAN = """\
// Copyright 2026 test
//

int main() {
  return 0;
}
"""

# Header file that passes cpplint (needs include guard).
H_CLEAN = """\
// Copyright 2026 test
//
#ifndef CLEAN_H_
#define CLEAN_H_

void Foo();

#endif  // CLEAN_H_
"""


def _make_c_file(pytester, name, content):
    """Write a C file ensuring it ends with a newline.

    pytester.makefile() strips trailing whitespace, which causes cpplint to
    flag the missing-newline-at-end-of-file error.  Writing directly avoids
    that problem.
    """
    p = pytester.path / name
    p.write_text(content, encoding="utf-8")
    return p


def test_clean_file_passes(pytester):
    _make_c_file(pytester, "clean.c", C_CLEAN)
    result = pytester.runpytest("--cpplint", "-v")
    result.stdout.fnmatch_lines(["*PASSED*"])
    result.assert_outcomes(passed=1)


def test_error_file_fails(pytester):
    _make_c_file(pytester, "bad.c", C_ERROR)
    result = pytester.runpytest("--cpplint")
    result.assert_outcomes(failed=1)


def test_stderr_in_failure_output(pytester):
    _make_c_file(pytester, "bad.c", C_ERROR)
    result = pytester.runpytest("--cpplint")
    # cpplint reports tab errors on stderr
    result.stdout.fnmatch_lines(["*Tab found*"])


def test_not_collected_without_flag(pytester):
    _make_c_file(pytester, "clean.c", C_CLEAN)
    result = pytester.runpytest()
    result.assert_outcomes()


def test_custom_extensions(pytester):
    pytester.makeini(
        "[pytest]\n"
        "cpplint_extensions = .h\n"
        "cpplint_args = --filter=-build/header_guard\n"
    )
    _make_c_file(pytester, "header.h", H_CLEAN)
    _make_c_file(pytester, "also_clean.c", C_CLEAN)
    _make_c_file(pytester, "also_also_clean.cpp", C_CLEAN)
    result = pytester.runpytest("--cpplint")
    # only .h collected, not .c or .cpp
    result.assert_outcomes(passed=1)


def test_cpp_collected_by_default(pytester):
    _make_c_file(pytester, "clean.cpp", C_CLEAN)
    result = pytester.runpytest("--cpplint")
    result.assert_outcomes(passed=1)


def test_header_collected_by_default(pytester):
    pytester.makeini(
        "[pytest]\n"
        "cpplint_args = --filter=-build/header_guard\n"
    )
    _make_c_file(pytester, "clean.h", H_CLEAN)
    result = pytester.runpytest("--cpplint")
    result.assert_outcomes(passed=1)


def test_cpplint_args_forwarded(pytester):
    """Use --filter to suppress all checks so a bad file passes."""
    pytester.makeini(
        "[pytest]\n"
        "cpplint_args = --filter=-whitespace,-legal,-build,-readability,-runtime\n"
    )
    _make_c_file(pytester, "bad.c", C_ERROR)
    result = pytester.runpytest("--cpplint")
    result.assert_outcomes(passed=1)


def test_cache_skips_on_second_run(pytester):
    _make_c_file(pytester, "clean.c", C_CLEAN)
    # First run: passes and populates cache
    result = pytester.runpytest("--cpplint", "-p", "cacheprovider")
    result.assert_outcomes(passed=1)
    # Second run: skipped via cache
    result = pytester.runpytest("--cpplint", "-p", "cacheprovider")
    result.assert_outcomes(skipped=1)


def test_cache_reruns_after_file_change(pytester):
    import os
    path = _make_c_file(pytester, "clean.c", C_CLEAN)
    # First run
    result = pytester.runpytest("--cpplint", "-p", "cacheprovider")
    result.assert_outcomes(passed=1)
    # Bump mtime explicitly to avoid filesystem resolution issues
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
    # Second run: re-checked because mtime changed
    result = pytester.runpytest("--cpplint", "-p", "cacheprovider")
    result.assert_outcomes(passed=1)


def test_cache_reruns_after_args_change(pytester):
    _make_c_file(pytester, "clean.c", C_CLEAN)
    # First run
    result = pytester.runpytest("--cpplint", "-p", "cacheprovider")
    result.assert_outcomes(passed=1)
    # Second run with different args: re-checked
    pytester.makeini(
        "[pytest]\n"
        "cpplint_args = --linelength=120\n"
    )
    result = pytester.runpytest("--cpplint", "-p", "cacheprovider")
    result.assert_outcomes(passed=1)


def test_cache_does_not_skip_failures(pytester):
    _make_c_file(pytester, "bad.c", C_ERROR)
    # First run: fails
    result = pytester.runpytest("--cpplint", "-p", "cacheprovider")
    result.assert_outcomes(failed=1)
    # Second run: still fails (not cached)
    result = pytester.runpytest("--cpplint", "-p", "cacheprovider")
    result.assert_outcomes(failed=1)


def test_cache_clear_forces_rerun(pytester):
    _make_c_file(pytester, "clean.c", C_CLEAN)
    # First run: passes and populates cache
    result = pytester.runpytest("--cpplint", "-p", "cacheprovider")
    result.assert_outcomes(passed=1)
    # Second run with --cache-clear: re-checked
    result = pytester.runpytest("--cpplint", "--cache-clear", "-p", "cacheprovider")
    result.assert_outcomes(passed=1)
