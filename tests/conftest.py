#  ************************** Copyrights and license ***************************
#
# This file is part of gcovr 8.9+main, a parsing and reporting tool for gcov.
# https://gcovr.com/en/main
#
# _____________________________________________________________________________
#
# Copyright (c) 2013-2026 the gcovr authors
# Copyright (c) 2013 Sandia Corporation.
# Under the terms of Contract DE-AC04-94AL85000 with Sandia Corporation,
# the U.S. Government retains certain rights in this software.
#
# This software is distributed under the 3-clause BSD License.
# For more information, see the README.rst file.
#
# ****************************************************************************

# cspell:ignore addoption
import difflib
import fnmatch
import logging
import os
import platform
import re
import shlex
import shutil
import subprocess  # nosec: B404
import zipfile
from contextlib import contextmanager
from pathlib import Path
from sys import stderr
from typing import Any, Callable, Generator, Literal, NoReturn, TextIO
from unittest import mock

import pytest
from lxml import etree  # nosec # Data is trusted.
from pytest_check import check
from yaxmldiff import compare_xml

from gcovr.__main__ import main as gcovr_main
from gcovr.formats.gcov.parser.json import GCOV_JSON_VERSION

_BASE_DIRECTORY = Path(__file__).absolute().parent
GCOVR_ISOLATED_TEST = os.getenv("GCOVR_ISOLATED_TEST") == "zkQEVaBpXF1i"

_ARCHIVE_DIFFERENCES_FILE = _BASE_DIRECTORY / "diff.zip"

IS_LINUX = platform.system() == "Linux"
IS_DARWIN = platform.system() == "Darwin"
IS_DARWIN_HOST = os.getenv("HOST_OS") == "Darwin"
IS_WINDOWS = platform.system() == "Windows"

# Clear color environment variables to avoid colored output in tests.
# The used escape sequences may interfere with the output comparison.
for envvar in ["FORCE_COLOR", "NO_COLOR"]:
    if envvar in os.environ:
        del os.environ[envvar]

CC = Path(str(shutil.which(os.environ.get("CC", "gcc-5"))))
os.environ["CC"] = str(CC)
CXX = CC.parent / CC.name.replace("clang", "clang++").replace("gcc", "g++")
os.environ["CXX"] = str(CXX)
GCOV = [CC.parent / CC.name.replace("clang", "llvm-cov").replace("gcc", "gcov")] + (
    ["gcov"] if "clang" in CC.name else []
)
os.environ["GCOV"] = shlex.join(str(e) for e in GCOV)

# The arguments to subprocess are constructed from trusted sources.
_CC_HELP_OUTPUT = subprocess.run(  # nosec: B603  # noqa: S603
    [CC, "--help", "--verbose"],
    capture_output=True,
    text=True,
    check=False,  # Some versions return 1
    shell=False,
).stdout
_CC_VERSION_OUTPUT = subprocess.run(  # nosec: B603  # noqa: S603
    [CC, "--version"],
    capture_output=True,
    text=True,
    check=True,
    shell=False,
).stdout
_GCOV_VERSION_OUTPUT = subprocess.run(  # nosec: B603  # noqa: S603
    [*GCOV, "--version"],
    capture_output=True,
    text=True,
    check=True,
    shell=False,
).stdout

# cspell:ignore Linaro xctoolchain
# look for a line "gcc WHATEVER VERSION.WHATEVER" in output like:
#   gcc-5 (Ubuntu/Linaro 5.5.0-12ubuntu1) 5.5.0 20171010
#   Copyright (C) 2015 Free Software Foundation, Inc.
#   This is free software; see the source for copying conditions.  There is NO
#   warranty; not even for MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
if matches := re.search(r"^gcc\b.* ([0-9]+)\..+$", _CC_VERSION_OUTPUT, re.MULTILINE):
    CC_VERSION = int(matches.group(1))
    IS_GCC = True
    _REFERENCE_DIR_VERSION_LIST = [
        f"gcc-{version}" for version in range(5, CC_VERSION + 1)
    ]
# look for a line "WHATEVER clang version VERSION.WHATEVER" in output like:
#    Apple clang version 13.1.6 (clang-1316.0.21.2.5)
#    Target: arm64-apple-darwin21.5.0
#    Thread model: posix
#    InstalledDir: /Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin
elif matches := re.search(
    r"\bclang version ([0-9]+)\.", _CC_VERSION_OUTPUT, re.MULTILINE
):
    CC_VERSION = int(matches.group(1))
    IS_GCC = False
    _REFERENCE_DIR_VERSION_LIST = [
        f"clang-{version}" for version in range(10, CC_VERSION + 1)
    ]
else:
    raise AssertionError(f"Unable to get compiler version from:\n{_CC_VERSION_OUTPUT}")  # noqa: EM102, TRY003

USE_GCC_JSON_INTERMEDIATE_FORMAT = (
    IS_GCC and f"JSON format version: {GCOV_JSON_VERSION}" in _GCOV_VERSION_OUTPUT
)
USE_PROFDATA_POSSIBLE = IS_LINUX and not IS_GCC
GCOVR_TEST_USE_CXX_LAMBDA_EXPRESSIONS = (CC_VERSION >= 10 and IS_GCC) or not IS_GCC  # noqa: PLR2004
CONDITION_COVERAGE_POSSIBLE = "condition-coverage" in _CC_HELP_OUTPUT

_CFLAGS = [
    "-fPIC",
    "-fprofile-arcs",
    "-ftest-coverage",
]
if CONDITION_COVERAGE_POSSIBLE:
    _CFLAGS.append("-fcondition-coverage")

_CFLAGS_PROFDATA = [
    "-fprofile-instr-generate",
    "-fcoverage-mapping",
]

_CXXFLAGS = _CFLAGS.copy()
_CXXFLAGS_PROFDATA = _CFLAGS_PROFDATA.copy()
if GCOVR_TEST_USE_CXX_LAMBDA_EXPRESSIONS:
    _CXXFLAGS += ["-std=c++20", "-DGCOVR_TEST_USE_CXX_LAMBDA_EXPRESSIONS"]
    _CXXFLAGS_PROFDATA += ["-std=c++20", "-DGCOVR_TEST_USE_CXX_LAMBDA_EXPRESSIONS"]

_REFERENCE_DIR_OS_SUFFIX = "" if IS_LINUX else f"-{platform.system()}"
REFERENCE_DIRS = list[str]()
for ref in _REFERENCE_DIR_VERSION_LIST:  # pragma: no cover
    REFERENCE_DIRS.append(ref)
    if _REFERENCE_DIR_OS_SUFFIX:
        REFERENCE_DIRS.append(f"{REFERENCE_DIRS[-1]}{_REFERENCE_DIR_OS_SUFFIX}")
REFERENCE_DIRS.reverse()


def pytest_report_header(config: pytest.Config) -> tuple[str, ...]:  # noqa: ARG001
    """Get additional info printed in pytest header."""
    if cmake := shutil.which("cmake"):
        cmake_version = subprocess.check_output(  # nosec: B603  # noqa: S603
            [cmake, "--version"],
            shell=False,
            text=True,
        ).splitlines()[0]
    else:
        cmake_version = "No cmake found"
    if make := shutil.which("make"):
        make_version = subprocess.check_output(  # nosec: B603  # noqa: S603
            [make, "--version"],
            shell=False,
            text=True,
        ).splitlines()[0]
    else:
        make_version = "No make found"
    if ninja := shutil.which("ninja"):
        ninja_version = (
            "ninja "
            + subprocess.check_output(  # nosec: B603  # noqa: S603
                [ninja, "--version"],
                shell=False,
                text=True,
            ).splitlines()[0]
        )
    else:
        ninja_version = "No ninja found"
    return (
        "GCOVR test configuration:",
        f"   {_CC_VERSION_OUTPUT.splitlines()[0]}",
        f"      C:   {CC} {shlex.join(_CFLAGS)}{(' (with profdata: ' + shlex.join(_CFLAGS_PROFDATA) + ')') if USE_PROFDATA_POSSIBLE else ''}",
        f"      C++: {CXX} {shlex.join(_CXXFLAGS)}{(' (with profdata: ' + shlex.join(_CXXFLAGS_PROFDATA) + ')') if USE_PROFDATA_POSSIBLE else ''}",
        f"      gcov: {shlex.join(str(e) for e in GCOV)}",
        f"   {cmake_version}",
        f"   {make_version}",
        f"   {ninja_version}",
        f"   Gcc JSON intermediate format used: {USE_GCC_JSON_INTERMEDIATE_FORMAT}",
        f"   Clang profdata possible: {USE_PROFDATA_POSSIBLE}",
        f"   Lambda expressions supported: {GCOVR_TEST_USE_CXX_LAMBDA_EXPRESSIONS}",
        f"   Condition coverage possible: {CONDITION_COVERAGE_POSSIBLE}",
        f"   Reference directories: {', '.join(REFERENCE_DIRS)}",
    )


def pytest_addoption(parser: pytest.Parser) -> None:  # pragma: no cover
    """Set the additional options for pytest."""
    parser.addoption(
        "--generate-reference", action="store_true", help="Generate the reference"
    )
    parser.addoption(
        "--update-reference", action="store_true", help="Update the reference"
    )
    parser.addoption(
        "--archive-differences", action="store_true", help="Archive the different files"
    )
    parser.addoption(
        "--skip-clean", action="store_true", help="Skip the clean after the test"
    )


@contextmanager
def _chdir(directory: Path) -> Generator[None, None, None]:
    """Context manager for changing the working directory."""
    current_dir = Path.cwd()
    os.chdir(directory)
    try:
        yield
    finally:
        os.chdir(current_dir)


def _get_subprocess_cmd(cwd: Path, *args: Path | str) -> tuple[str, ...]:
    """Get the subprocess command from the given arguments."""
    if not IS_WINDOWS or not str(args[0]).startswith("./"):
        return tuple(str(arg) for arg in args)
    return (str(cwd / args[0]), *(str(arg) for arg in args[1:]))


@contextmanager
def create_output(
    test_id: str | None,
    request: pytest.FixtureRequest,
) -> Generator[Path, None, None]:
    """Context manager for creating a output directory."""
    output_dir = Path.cwd() / "output"
    if test_id is not None:
        output_dir /= test_id
    try:
        if output_dir.exists():
            shutil.rmtree(output_dir)
        output_dir.mkdir(parents=True)
        yield output_dir
    finally:
        if not request.config.getoption("skip_clean") and output_dir.is_dir():
            shutil.rmtree(output_dir, ignore_errors=True)


class GcovrTestCompare:
    """Class for comparing files."""

    # Regular expressions for scrubbing data
    RE_DECIMAL = re.compile(r"(\d+\.\d+)")

    RE_CRLF = re.compile(r"\r\n")

    RE_TXT_WHITESPACE_AT_EOL = re.compile(r"[ ]+$", flags=re.MULTILINE)

    RE_LCOV_PATH = re.compile(
        r"(SF:)(?:.:)?/.+?((?:tests|doc)/.+?)?$", flags=re.MULTILINE
    )

    RE_COBERTURA_SOURCE_DIR = re.compile(
        r"(<source>)(?:.:)?/.+?((?:tests/.+?)?</source>)"
    )

    RE_COVERALLS_CLEAN_KEYS = re.compile(r'"(commit_sha|repo_token)": "[^"]*"')
    RE_COVERALLS_GIT = re.compile(
        r'"git": \{(?:"[^"]*": (?:"[^"]*"|\{[^\}]*\}|\[[^\]]*\])(?:, )?)+\}, '
    )
    RE_COVERALLS_GIT_PRETTY = re.compile(
        r'\s+"git": \{\s+"head": \{(?:\s+"[^"]+":.+\n)+\s+\},\s+"branch": "branch",\s+"remotes": \[[^\]]+\]\s+\},'
    )

    def __init__(
        self,
        *,
        output_dir: Path,
        test_id: str | None,
        capsys: pytest.CaptureFixture[str],
        generate_reference: bool,
        update_reference: bool,
        archive_differences: bool,
    ) -> None:
        """Init the object."""
        self.output_dir = output_dir
        reference_root = Path.cwd() / "reference"
        if test_id is not None:
            reference_root /= test_id
        self.capsys = capsys
        self.main_reference = reference_root / REFERENCE_DIRS[0]
        self.generate_reference = generate_reference
        self.update_reference = update_reference
        self.archive_differences = archive_differences
        # Get a list of all reference files. Compared files are removed, at the end all files must be compared.
        seen_files = set[str]()
        reference_files = set[Path]()
        for reference_dir in self.reference_dirs():
            if reference_dir.exists():
                for reference_file in reference_dir.glob("*"):
                    if reference_file.name not in seen_files:
                        seen_files.add(reference_file.name)
                        reference_files.add(
                            (self.main_reference / reference_file.name)
                            if self.generate_reference
                            else reference_file
                        )
        self.reference_files = sorted(reference_files)
        if reference_files:
            files = "\n  - ".join(str(p) for p in reference_files)
            self.print(f"Expect following file(s) to be compared:\n  - {files}")

    def print(self, msg: str, *, file: TextIO | Any = stderr) -> None:
        """Print a message to file."""
        with self.capsys.disabled():
            print(msg, file=file)

    def reference_dirs(self) -> Generator[Path, None, None]:
        """Yield all reference directories."""
        yield from [
            self.main_reference.parent / reference_dir
            for reference_dir in REFERENCE_DIRS
        ]

    @staticmethod
    def __translate_newlines_if_windows(contents: str) -> str:
        return (
            GcovrTestCompare.RE_CRLF.sub(r"\n", contents)
            if platform.system() == "Windows"
            else contents
        )

    @staticmethod
    def scrub_txt(contents: str) -> str:
        """Scrub data for compare."""
        return GcovrTestCompare.RE_TXT_WHITESPACE_AT_EOL.sub("", contents)

    @staticmethod
    def scrub_lcov(contents: str) -> str:
        """Scrub data for compare."""
        return GcovrTestCompare.RE_LCOV_PATH.sub(r"\1\2", contents)

    @staticmethod
    def scrub_xml(contents: str) -> str:
        """Scrub data for compare."""
        return GcovrTestCompare.RE_DECIMAL.sub(
            lambda m: str(round(float(m.group(1)), 5)), contents
        )

    @staticmethod
    def scrub_cobertura(contents: str) -> str:
        """Scrub data for compare."""
        contents = GcovrTestCompare.scrub_xml(contents)
        return GcovrTestCompare.RE_COBERTURA_SOURCE_DIR.sub(r"\1\2", contents)

    @staticmethod
    def scrub_coveralls(contents: str) -> str:
        """Scrub data for compare."""
        contents = GcovrTestCompare.RE_COVERALLS_CLEAN_KEYS.sub('"\\1": ""', contents)
        contents = GcovrTestCompare.RE_COVERALLS_GIT_PRETTY.sub("", contents)
        return GcovrTestCompare.RE_COVERALLS_GIT.sub("", contents)

    def __find_reference_files(
        self, output_pattern: list[str]
    ) -> Generator[tuple[Path, Path], None, None]:
        seen_files = set[str]()
        missing_files = set[str]()
        for pattern in output_pattern:
            # Iterate over a shallow copy to allow removal during iteration
            for reference_file in list(self.reference_files):
                if fnmatch.fnmatch(reference_file.name, pattern):
                    seen_files.add(reference_file.name)
                    test_file = self.output_dir / reference_file.name
                    if test_file.is_file():
                        self.reference_files.remove(reference_file)
                        yield test_file, reference_file
                    else:
                        missing_files.add(test_file.name)

        assert seen_files, f"Reference files for pattern {' '.join(output_pattern)}."
        assert not missing_files, (
            f"Missing test files for pattern {' '.join(output_pattern)}: {', '.join(missing_files)}"
        )

    def __update_reference_data(  # pragma: no cover
        self, reference_file: Path, content: str, encoding: str
    ) -> Path:
        reference_file = self.main_reference / reference_file.name
        reference_file.parent.mkdir(parents=True, exist_ok=True)
        reference_file.write_text(content, newline="", encoding=encoding)

        return reference_file

    def __archive_difference_data(  # pragma: no cover
        self, data: str, reference_file: Path, encoding: str
    ) -> None:
        with zipfile.ZipFile(_ARCHIVE_DIFFERENCES_FILE, mode="a") as fh_zip:
            fh_zip.writestr(
                (self.main_reference / reference_file.name)
                .relative_to(Path.cwd().parent)
                .as_posix(),
                data.encode(encoding),
            )

    def __remove_duplicate_data(  # pragma: no cover
        self,
        encoding: str,
        coverage: str,
        test_file: Path,
        reference_file: Path,
    ) -> None:
        # Loop over the other coverage data
        for reference_dir in self.reference_dirs():  # pragma: no cover
            other_reference_file = reference_dir / test_file.name
            # ... and unlink the current file if it's identical to the other one.
            if (
                other_reference_file != reference_file
                and other_reference_file.is_file()
            ):  # pragma: no cover
                # Only remove it if we have no suffix or the other file has the same.
                if not _REFERENCE_DIR_OS_SUFFIX or other_reference_file.name.endswith(
                    _REFERENCE_DIR_OS_SUFFIX
                ):
                    with other_reference_file.open(encoding=encoding, newline="") as f:
                        if coverage == f.read():
                            Path(reference_file).unlink()
                break

        for reference_dir in self.reference_dirs():  # pragma: no cover
            # Check if folder is empty
            if reference_dir.exists() and len(list(reference_dir.glob("*"))) == 0:
                Path(reference_dir).rmdir()

    @staticmethod
    def assert_equals(
        reference_file: Path, reference: str, test_file: Path, test: str, encoding: str
    ) -> None:
        """Assert that the given files are equal."""
        extension = reference_file.suffix
        check_output: list[str] = []
        if extension in [".html", ".xml"]:
            if extension == ".html":
                el_reference = etree.fromstringlist(  # nosec # We parse our reference files here
                    reference.encode().split(b"\n"), etree.HTMLParser(encoding=encoding)
                )
                el_test = etree.fromstringlist(  # nosec # We parse our test files here
                    test.encode().split(b"\n"), etree.HTMLParser(encoding=encoding)
                )
            else:
                el_reference = etree.fromstringlist(  # nosec # We parse our reference files here
                    reference.encode().split(b"\n")
                )
                el_test = etree.fromstringlist(  # nosec # We parse our test files here
                    test.encode().split(b"\n")
                )

            if (
                compare_output := compare_xml(el_reference, el_test)
            ) is not None:  # pragma: no cover
                check_output.append(
                    f"-- {reference_file}\n++ {test_file}\n{compare_output}"
                )
        else:
            reference_list = reference.splitlines(keepends=True)
            reference_list.append("\n")
            test_list = test.splitlines(keepends=True)
            test_list.append("\n")
            diff_lines = list[str](
                difflib.unified_diff(
                    reference_list,
                    test_list,
                    fromfile=str(reference_file),
                    tofile=str(test_file),
                )
            )

            if diff_lines:  # pragma: no cover
                check_output.append("".join(diff_lines))

        if extension == ".xml":
            schema: Path | None = None
            if "cobertura" in reference_file.name:
                schema = _BASE_DIRECTORY / "cobertura.coverage-04.dtd"
            elif "jacoco" in reference_file.name:
                schema = _BASE_DIRECTORY / "JaCoCo.report.dtd"
            elif "clover" in reference_file.name:
                schema = _BASE_DIRECTORY / "clover.xsd"
            elif "sonarqube" in reference_file.name:
                schema = _BASE_DIRECTORY / "sonar-generic-coverage.xsd"

            if schema is not None:
                if schema.suffix == ".dtd":

                    def run_xmllint() -> str | None:
                        dtd_schema = etree.DTD(str(schema))  # nosec # We parse our trusted XSD files here
                        doc = etree.parse(str(test_file))  # nosec # We parse our test files here
                        return (
                            None
                            if dtd_schema.validate(doc)
                            else f"DTD validation error for {test_file}:\n{dtd_schema.error_log}"
                        )

                else:

                    def run_xmllint() -> str | None:
                        xmlschema_doc = etree.parse(str(schema))  # nosec # We parse our trusted XSD files here
                        xmlschema = etree.XMLSchema(xmlschema_doc)
                        doc = etree.parse(str(test_file))  # nosec # We parse our test files here
                        return (
                            None
                            if xmlschema.validate(doc)
                            else f"XSD validation error for {test_file}:\n{xmlschema.error_log}"
                        )

                if (validation_error := run_xmllint()) is not None:
                    check_output.append(validation_error)

        if check_output:  # pragma: no cover
            raise AssertionError("\n\n".join(check_output))

    def compare_files(
        self,
        *,
        output_pattern: list[str],
        scrub: Callable[[str], str] | None = None,
        translate_new_line: bool = True,
        encoding: str = "utf-8",
        lambda_force_files_present: Callable[[Path, Path], bool] | None = None,
    ) -> None:
        """Compare the files with the given patterns."""
        if self.generate_reference:  # pragma: no cover
            for pattern in output_pattern:
                for generated_file in self.output_dir.glob(pattern):
                    reference_file = self.main_reference / generated_file.name
                    if not reference_file.exists():
                        reference_file.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(generated_file, reference_file)

        all_compare_errors = []
        for test_file, reference_file in self.__find_reference_files(output_pattern):
            with test_file.open(encoding=encoding, newline="") as fh_in:
                try:
                    test_content = fh_in.read()
                    if scrub is not None:
                        test_content = scrub(test_content)
                except UnicodeDecodeError as e:  # pragma: no cover
                    msg = f"Unable to read test file {test_file}: {e}"
                    raise AssertionError(msg) from e

            # Overwrite the file created above with the scrubbed content
            if self.generate_reference:  # pragma: no cover
                with reference_file.open("w", encoding=encoding, newline="") as fh_out:
                    fh_out.write(test_content)
                reference_content = test_content
            else:
                with reference_file.open(encoding=encoding, newline="") as fh_in:
                    reference_content = fh_in.read()

            # This files should always be created if there is an HTML report
            force_file_present = (
                lambda_force_files_present
                and lambda_force_files_present(self.main_reference, test_file)
            )
            try:
                self.assert_equals(
                    reference_file,
                    self.__translate_newlines_if_windows(reference_content)
                    if translate_new_line
                    else reference_content,
                    test_file,
                    self.__translate_newlines_if_windows(test_content)
                    if translate_new_line
                    else test_content,
                    encoding,
                )

                if force_file_present and reference_file.parent != self.main_reference:
                    reference_file = self.__update_reference_data(  # noqa: PLW2901
                        reference_file, test_content, encoding
                    )
                    if self.archive_differences:
                        self.__archive_difference_data(
                            test_content, reference_file, encoding
                        )
            except AssertionError as e:  # pragma: no cover
                all_compare_errors.append(str(e) + "\n")
                if self.update_reference:
                    reference_file = self.__update_reference_data(  # noqa: PLW2901
                        reference_file, test_content, encoding
                    )
                if self.archive_differences:
                    self.__archive_difference_data(
                        test_content, reference_file, encoding
                    )

            if (
                (self.generate_reference or self.update_reference)
                and reference_file.parent == self.main_reference
                and not force_file_present
            ):  # pragma: no cover
                self.__remove_duplicate_data(
                    encoding, test_content, test_file, reference_file
                )

        if all_compare_errors:  # pragma: no cover
            msg = f"Differences found:\n{''.join(all_compare_errors)}"
            raise AssertionError(msg)

    def raise_not_compared_reference_files(self) -> None:
        """Must be called at the end of the test to get the missing compare calls."""
        not_compared_files = len(self.reference_files) == 0
        message = f"Not compared files found, update the test: {', '.join(str(p) for p in self.reference_files)}"
        self.reference_files.clear()
        if not not_compared_files:
            raise AssertionError(message)


class GcovrExecFixture:
    """Builder to compile the test executable."""

    def __init__(
        self,
        *,
        output_dir: Path,
        test_name: str | None,
        test_id: str,
        capsys: pytest.CaptureFixture[str],
        caplog: pytest.LogCaptureFixture,
        markers: list[pytest.Mark],
        compare: GcovrTestCompare,
    ) -> None:
        """Init the builder."""
        self.output_dir = output_dir
        self.test_name = test_name
        self.test_id = test_id
        self.capsys = capsys
        self.caplog = caplog
        self.out = ""
        self.err = ""
        self.__exitcode = 0
        self.__record_tuples = list[tuple[str, int, str]]()
        self.markers = markers
        self.compare = compare
        self.use_llvm_profdata = False

    @staticmethod
    def is_linux() -> bool:
        """Query if we are running under Linux."""
        return IS_LINUX

    @staticmethod
    def is_darwin() -> bool:
        """Query if we are running under MacOs."""
        return IS_DARWIN

    @staticmethod
    def is_windows() -> bool:
        """Query if we are running under Windows."""
        return IS_WINDOWS

    @staticmethod
    def is_gcc() -> bool:
        """Query if we are testing with GCC."""
        return IS_GCC

    @staticmethod
    def is_llvm() -> bool:
        """Query if we are testing with LLVM/clang."""
        return not IS_GCC

    @staticmethod
    def cc_version() -> int:
        """Query the version of CC."""
        return CC_VERSION

    @staticmethod
    def is_cxx_lambda_expression_available() -> bool:
        """Query if we are testing with LLVM/clang."""
        return not GCOVR_TEST_USE_CXX_LAMBDA_EXPRESSIONS

    @staticmethod
    def is_in_gcc_help(string: str) -> bool:
        """Check if the given string is in part of the GCC help."""
        return string in _CC_HELP_OUTPUT

    @staticmethod
    def use_gcc_json_format() -> bool:
        """Query if we can use the GCC JSON intermediate format."""
        return USE_GCC_JSON_INTERMEDIATE_FORMAT

    @staticmethod
    def gcov() -> list[str]:
        """Get the gcov command to use."""
        return [str(e) for e in GCOV]

    def copy_source(self, source: Path | None = None) -> None:
        """Copy the test data to the output."""
        if source is None:
            source = Path.cwd() / "source"
            if (source / self.test_id).exists():
                self.print(f"Copy files from test id {self.test_id}...")
                source = source / self.test_id
            elif self.test_name is not None and (source / self.test_name).exists():
                self.print(f"Copy files from test name {self.test_name}...")
                source = source / self.test_name
            elif not source.exists():
                self.print(f"Skip file copy because {source} does not exist.")
                return
            else:
                self.print(f"Copy files from source {source}...")

            if source.is_file():
                source = Path(
                    Path.cwd().parent
                    / source.read_text(encoding="utf-8").splitlines()[0]
                    / "source"
                )
            self.print(f"   using {source}")
        else:
            self.print(f"Copy given source {source}...")

        if not source.exists():
            msg = f"Source data {source.absolute()} does not exist."
            raise ValueError(msg)
        if source.is_file():
            self.print(f"   {source}")
            shutil.copy(source, self.output_dir)
        else:
            for entry in source.glob("*"):
                self.print(f"   {entry}")
                if entry.is_dir():
                    shutil.copytree(entry, self.output_dir / entry.name)
                else:
                    shutil.copy(entry, self.output_dir)
        self.print("done.")

    def skip(self, message: str) -> NoReturn:
        """Skip the current test."""
        self.compare.reference_files.clear()
        pytest.skip(message)

    def __get_env(self, env: dict[str, str] | None) -> dict[str, str]:
        if env is None:
            env = os.environ.copy()
        for name in ["CFLAGS", "CXXFLAGS"]:
            if name in env:
                del env[name]

        if self.use_llvm_profdata:
            env["LLVM_PROFDATA"] = str(
                CC.parent / CC.name.replace("clang", "llvm-profdata")
            )

        env["CC"] = str(CC)
        env["CXX"] = str(CXX)
        env["GCOV"] = shlex.join(str(e) for e in GCOV)

        return env

    def print(self, msg: str, *, file: TextIO | Any = stderr) -> None:
        """Print a message to file."""
        with self.capsys.disabled():
            print(msg, file=file)

    @contextmanager
    def log_command(
        self, cwd: Path, args: list[Path | str]
    ) -> Generator[None, None, None]:
        """Context manager to log the start and end of a command to stderr."""
        try:
            cmd_quoted = shlex.join([str(arg) for arg in args])
            self.print(f"\nRunning in {cwd}: {cmd_quoted}")
            yield
        finally:
            self.print(
                f"Exitcode {self.__exitcode}\nSTDOUT >>>{self.out}<<<\nSTDERR >>>{self.err}<<<"
            )

    def run(
        self,
        cmd: Callable[[list[str] | None], int] | Path | str,
        *args: Path | str,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        level: int = logging.WARNING,
        exitcode_ok: int = 0,
    ) -> None:
        """Run the given arguments."""
        if cwd is None:
            cwd = self.output_dir
        elif not cwd.is_absolute():
            cwd = self.output_dir / cwd

        self.__exitcode = -1

        with (
            _chdir(cwd),
            self.log_command(cwd, [str(cmd), *args]),
            self.caplog.at_level(level, "gcovr"),
        ):
            self.caplog.clear()
            self.__record_tuples.clear()

            if isinstance(cmd, (Path, str)):
                process = subprocess.run(  # nosec: B603  # noqa: S603
                    _get_subprocess_cmd(cwd, cmd, *args),
                    capture_output=True,
                    encoding="utf-8",
                    env=self.__get_env(env),
                    check=False,
                )
                self.__exitcode = process.returncode
                self.out = process.stdout
                self.err = process.stderr
            else:
                with mock.patch.dict(
                    "os.environ",
                    self.__get_env(env),
                    clear=True,
                ):
                    self.__exitcode = cmd([str(arg) for arg in args])
                self.__record_tuples.extend(self.caplog.record_tuples)
                self.out, self.err = self.capsys.readouterr()
            assert self.__exitcode == exitcode_ok, f"Exitcode is {exitcode_ok}."

    def run_parallel_from_directories(
        self,
        *args: str,
        cwd: list[Path],
        env: dict[str, str] | None = None,
        level: int = logging.WARNING,
    ) -> None:
        """Run the given arguments."""
        processes = list[subprocess.Popen[str]]()
        with (
            self.caplog.at_level(level, "gcovr"),
        ):
            self.caplog.clear()
            self.__record_tuples.clear()
            try:
                for index, current_cwd in enumerate(cwd, start=1):
                    self.print(
                        f"\n[{index}] Starting in {current_cwd}: {' '.join(args)}",
                    )
                    processes.append(
                        subprocess.Popen(  # nosec: B603  # noqa: S603
                            _get_subprocess_cmd(current_cwd, *args),
                            encoding="utf-8",
                            env=self.__get_env(env),
                            cwd=str(current_cwd),
                        )
                    )
            finally:
                for index, process in enumerate(processes, start=1):
                    process.wait()
                    self.print(f"\n[{index}] done with exitcode {process.returncode}")

            if any(process.returncode != 0 for process in processes):
                raise subprocess.CalledProcessError(
                    1, ["Not all processes are successful"]
                )

    def cc(
        self,
        *args: str | Path,
        cwd: Path | None = None,
        launcher: str | None = None,
    ) -> None:
        """Run CC with the given arguments."""
        args = (
            CC,
            *(_CFLAGS_PROFDATA if self.use_llvm_profdata else _CFLAGS),
            *args,
        )
        if launcher is not None:
            args = (launcher, *args)
        self.run(*args, cwd=cwd)

    def cxx(
        self,
        *args: str | Path,
        cwd: Path | None = None,
        launcher: str | None = None,
    ) -> None:
        """Run CXX with the given arguments."""
        args = (
            CXX,
            *(_CXXFLAGS_PROFDATA if self.use_llvm_profdata else _CXXFLAGS),
            *args,
        )
        if launcher is not None:
            args = (launcher, *args)
        self.run(*args, cwd=cwd)

    def cc_compile(
        self,
        source: str | Path,
        *,
        target: str | None = None,
        options: list[str] | None = None,
        cwd: Path | None = None,
        launcher: str | None = None,
    ) -> str:
        """Compile the given source and return the target."""
        target = str(Path(source).with_suffix(".o")) if target is None else target
        if options is None:
            options = []
        self.cc("-c", "-o", target, *options, source, cwd=cwd, launcher=launcher)
        return target

    def cxx_compile(
        self,
        source: str | Path,
        *,
        target: str | None = None,
        options: list[str] | None = None,
        cwd: Path | None = None,
        launcher: str | None = None,
    ) -> str:
        """Compile the given source and return the target."""
        target = str(Path(source).with_suffix(".o")) if target is None else target
        if options is None:
            options = []
        self.cxx("-c", "-o", target, *options, source, cwd=cwd, launcher=launcher)
        return target

    def cc_link(
        self,
        executable: str | Path,
        *options: str | Path,
        cwd: Path | None = None,
        launcher: str | None = None,
    ) -> None:
        """Link the given objects and return the full path of the executable."""
        self.cc("-o", executable, *options, cwd=cwd, launcher=launcher)

    def cxx_link(
        self,
        executable: str,
        *options: str | Path,
        cwd: Path | None = None,
        launcher: str | None = None,
    ) -> None:
        """Link the given objects and return the full path of the executable."""
        self.cxx("-o", executable, *options, cwd=cwd, launcher=launcher)

    def gcovr(
        self,
        *args: str | Path,
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
        use_main: bool = True,
        level: int = logging.WARNING,
        exitcode_ok: int = 0,
    ) -> None:
        """Run GCOVR with the given arguments."""
        self.run(
            gcovr_main if use_main else "gcovr",
            "--gcov-executable",
            shlex.join(str(e) for e in GCOV),
            *[str(arg) for arg in args],
            cwd=cwd,
            env=env,
            level=level,
            exitcode_ok=exitcode_ok,
        )

    def __check_and_update_marker(self, required_marker: str) -> None:
        if not any(m.name == required_marker for m in self.markers):
            msg = f"Marker '{required_marker}' not found in test markers."
            raise RuntimeError(msg)
        self.markers = [m for m in self.markers if m.name != required_marker]

    def check_log(
        self,
        *expected_records: tuple[int, str | re.Pattern[str]],
        expected_only: bool = True,
        compare: Literal["startswith", "contains"] | None = None,
    ) -> None:
        """Ensure that the given log messages are found."""
        if compare == "startswith":

            def compare_function(
                _got: str, _expected: str | re.Pattern[str]
            ) -> tuple[bool, str]:
                if isinstance(_expected, re.Pattern):
                    msg = "Expected value cannot be a regex pattern for 'startswith' comparison."
                    raise TypeError(msg)
                return (_got.startswith(_expected), f"Message starts with {_expected}")

        elif compare == "contains":

            def compare_function(
                _got: str, _expected: str | re.Pattern[str]
            ) -> tuple[bool, str]:
                if isinstance(_expected, re.Pattern):
                    msg = "Expected value cannot be a regex pattern for 'startswith' comparison."
                    raise TypeError(msg)
                return (_expected in _got, f"Message contains {_expected}")

        else:

            def compare_function(
                _got: str, _expected: str | re.Pattern[str]
            ) -> tuple[bool, str]:
                if isinstance(_expected, re.Pattern):
                    return (_expected.search(_got) is not None, "Message matches regex")
                return (_expected == _got, "Message equal.")

        if expected_only:
            assert len(expected_records) == len(self.__record_tuples)
            for index, expected_record, record in zip(
                range(len(expected_records)),
                expected_records,
                self.__record_tuples,
                strict=True,
            ):
                assert expected_record[0] == record[1], f"Record type for index {index}"
                result, msg = compare_function(record[2], expected_record[1])
                assert result, msg
        else:
            for expected_record in expected_records:
                assert any(
                    expected_record[0] == r[1]
                    and compare_function(r[2], expected_record[1])[0]
                    for r in self.__record_tuples
                )

    # Compare methods for our own formats
    def compare_csv(self) -> None:
        """Compare the CSV output files."""
        with check:
            self.__check_and_update_marker("csv")
            self.compare.compare_files(
                output_pattern=["coverage*.csv"],
                translate_new_line=False,
            )

    def compare_json(self) -> None:
        """Compare the JSON output files."""
        with check:
            self.__check_and_update_marker("json")
            self.compare.compare_files(
                output_pattern=["coverage*.json"],
            )

    def compare_html(self, encoding: str = "utf8") -> None:
        """Compare the HTML report files."""
        with check:
            self.__check_and_update_marker("html")
            self.compare.compare_files(
                output_pattern=["coverage*.html", "coverage*.js", "coverage*.css"],
                encoding=encoding,
                lambda_force_files_present=(
                    lambda reference_dir, test_file: bool(
                        test_file.suffix in (".css", ".js")
                        and list(reference_dir.glob("*.html"))
                    )
                ),
            )

    def compare_txt(self) -> None:
        """Compare the text output files."""
        with check:
            self.__check_and_update_marker("txt")
            self.compare.compare_files(
                output_pattern=["coverage*.txt"],
                scrub=self.compare.scrub_txt,
            )

    def compare_markdown(self) -> None:
        """Compare the markdown output files."""
        with check:
            self.__check_and_update_marker("markdown")
            self.compare.compare_files(
                output_pattern=["coverage*.md"],
            )

    # Compare methods for other formats

    def compare_clover(self) -> None:
        """Compare the clover output files."""
        with check:
            self.__check_and_update_marker("clover")
            self.compare.compare_files(
                output_pattern=["clover*.xml"],
                scrub=self.compare.scrub_xml,
            )

    def compare_cobertura(self) -> None:
        """Compare the cobertura output files."""
        with check:
            self.__check_and_update_marker("cobertura")
            self.compare.compare_files(
                output_pattern=["cobertura*.xml"],
                scrub=self.compare.scrub_cobertura,
            )

    def compare_coveralls(self) -> None:
        """Compare the coveralls output files."""
        with check:
            self.__check_and_update_marker("coveralls")
            self.compare.compare_files(
                output_pattern=["coveralls*.json"],
                scrub=self.compare.scrub_coveralls,
            )

    def compare_jacoco(self) -> None:
        """Compare the jacoco output files."""
        with check:
            self.__check_and_update_marker("jacoco")
            self.compare.compare_files(
                output_pattern=["jacoco*.xml"],
                scrub=self.compare.scrub_xml,
            )

    def compare_lcov(self) -> None:
        """Compare the LCOV output files."""
        with check:
            self.__check_and_update_marker("lcov")
            self.compare.compare_files(
                output_pattern=["coverage*.lcov"],
                scrub=self.compare.scrub_lcov,
            )

    def compare_sonarqube(self) -> None:
        """Compare the sonarqube output files."""
        with check:
            self.__check_and_update_marker("sonarqube")
            self.compare.compare_files(
                output_pattern=["sonarqube*.xml"],
            )

    def raise_not_used_markers(self) -> None:
        """Must be called at the end of the test to get the markers which were not used."""
        if self.markers:
            raise AssertionError(
                "Following markers were not used: "
                + ", ".join(m.name for m in self.markers)
            )


@pytest.fixture
def gcovr_exec(
    request: pytest.FixtureRequest,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> Generator[GcovrExecFixture, None, None]:
    """Test fixture to build an object/executable and run gcovr tool with comparison of files."""
    function_name: str = request.node.name
    parameter: str | None = None
    if "[" in function_name:
        function_name, parameter = function_name.split("[", maxsplit=1)
        parameter = None if len(parameter) == 1 else parameter.removesuffix("]")
    test_id_parts = list[str]()
    if function_name != "test":
        test_id_parts.append(function_name[5:].replace("_", "-"))
    if parameter is not None:
        test_id_parts.append(parameter.replace("_", "-"))
    test_id = "-".join(test_id_parts)
    with (
        _chdir(request.path.parent) as _test_dir,
        create_output(test_id, request) as output_dir,
    ):
        test_exec = GcovrExecFixture(
            output_dir=output_dir,
            test_name=test_id_parts[0] if test_id_parts else None,
            test_id=test_id,
            capsys=capsys,
            caplog=caplog,
            markers=[
                m
                for m in request.node.iter_markers()
                if m.name not in ("skipif", "parametrize")
            ],
            compare=GcovrTestCompare(
                output_dir=output_dir,
                test_id=test_id,
                capsys=capsys,
                generate_reference=bool(request.config.getoption("generate_reference")),
                update_reference=bool(request.config.getoption("update_reference")),
                archive_differences=bool(
                    request.config.getoption("archive_differences")
                ),
            ),
        )
        test_exec.copy_source()

        yield test_exec
        test_exec.raise_not_used_markers()
        test_exec.compare.raise_not_compared_reference_files()
