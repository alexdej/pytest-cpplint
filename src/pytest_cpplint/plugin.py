import subprocess
import sys

import pytest

CACHE_KEY = "cpplint/mtimes"


def pytest_addoption(parser):
    group = parser.getgroup("cpplint", "cpplint style checking")
    group.addoption(
        "--cpplint",
        action="store_true",
        default=False,
        help="run cpplint on C/C++ source files",
    )
    parser.addini(
        "cpplint_extensions",
        type="args",
        default=[".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hxx"],
        help="file extensions to collect for cpplint (default: .c .cc .cpp .cxx .h .hpp .hxx)",
    )
    parser.addini(
        "cpplint_args",
        type="args",
        default=[],
        help="extra arguments forwarded to every cpplint invocation",
    )


def pytest_configure(config):
    config.addinivalue_line("markers", "cpplint: cpplint style checking test")
    if not config.getoption("cpplint"):
        return
    cache = getattr(config, "cache", None)
    config._cpplint_mtimes = cache.get(CACHE_KEY, {}) if cache else {}


def pytest_unconfigure(config):
    mtimes = getattr(config, "_cpplint_mtimes", None)
    if mtimes is None:
        return
    cache = getattr(config, "cache", None)
    if cache:
        cache.set(CACHE_KEY, mtimes)


def pytest_collect_file(parent, file_path):
    if not parent.config.getoption("cpplint"):
        return None
    extensions = parent.config.getini("cpplint_extensions")
    if file_path.suffix in extensions:
        return CpplintFile.from_parent(parent, path=file_path)
    return None


class CpplintError(Exception):
    pass


class CpplintFile(pytest.File):
    def collect(self):
        item = CpplintItem.from_parent(self, name="CPPLINT")
        item.add_marker(pytest.mark.cpplint)
        yield item


class CpplintItem(pytest.Item):
    def setup(self):
        mtimes = getattr(self.config, "_cpplint_mtimes", {})
        self._mtime = self.path.stat().st_mtime_ns
        args = self.config.getini("cpplint_args")
        old = mtimes.get(str(self.path))
        if old == [self._mtime, args]:
            pytest.skip("previously passed cpplint")

    def runtest(self):
        args = self.config.getini("cpplint_args")
        cmd = [sys.executable, "-m", "cpplint"] + args + [str(self.path)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            # cpplint writes diagnostics to stderr
            output = result.stderr or result.stdout
            if not output:
                output = f"cpplint exited with code {result.returncode}"
            raise CpplintError(output)
        # Cache only on success
        if hasattr(self.config, "_cpplint_mtimes"):
            self._mtime = getattr(self, "_mtime", self.path.stat().st_mtime_ns)
            self.config._cpplint_mtimes[str(self.path)] = [
                self._mtime,
                args,
            ]

    def repr_failure(self, excinfo):
        if excinfo.errisinstance(CpplintError):
            return str(excinfo.value)
        return super().repr_failure(excinfo)

    def reportinfo(self):
        return self.path, None, f"{self.path}::CPPLINT"
