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

import typing
from pathlib import Path

import pytest
from pytest_check import check

from tests.conftest import (
    CC_VERSION,
    IS_GCC,
    IS_LINUX,
    USE_GCC_JSON_INTERMEDIATE_FORMAT,
    USE_PROFDATA_POSSIBLE,
)

if typing.TYPE_CHECKING:
    from tests.conftest import GcovrExecFixture


@pytest.mark.skipif(
    not IS_LINUX,
    reason="Parsing of decision is independent of OS and we do not want to have separate data for Windows and Darwin.",
)
@pytest.mark.json
@pytest.mark.parametrize(
    "input_format",
    ["gcov", "llvm"] if USE_PROFDATA_POSSIBLE else ["gcov"],
)
def test_issue_679(
    gcovr_exec: "GcovrExecFixture",
    input_format: str,
) -> None:
    """Test of decision parsing."""
    gcovr_exec.use_llvm_profdata = input_format == "llvm"
    gcovr_exec.cxx_link(
        "testcase",
        "main.cpp",
    )

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        *(["--llvm-cov-binary=./testcase"] if gcovr_exec.use_llvm_profdata else []),
        "--keep-intermediate-files",
        "--verbose",
        "--decisions",
        "--json-pretty",
        "--json=coverage.json",
        use_main=not gcovr_exec.use_llvm_profdata,
    )
    gcovr_exec.compare_json()


@pytest.mark.skipif(
    USE_GCC_JSON_INTERMEDIATE_FORMAT,
    reason="We only have the problem in text reports.",
)
@pytest.mark.json
@pytest.mark.html
def test_issue_1166(gcovr_exec: "GcovrExecFixture") -> None:
    """A test that verifies reading of text reports without a function line."""
    gcovr_exec.cxx_link(
        "testcase",
        "main.cpp",
    )
    gcovr_exec.run("./testcase")
    gcovr_exec.run(
        *gcovr_exec.gcov(),
        *list(gcovr_exec.output_dir.glob("*.gcda")),
        "--branch-counts",
        "--preserve-paths",
    )
    gcovr_exec.gcovr(
        "--verbose",
        "--gcov-use-existing-files",
        "--json-pretty",
        "--json=coverage.json",
        use_main=False,
    )
    check.is_in("(WARNING) No function line found in gcov file:", gcovr_exec.err)
    check.is_in(
        "/tests/issues/output/issue-1166/main.cpp.gcov",
        gcovr_exec.err,
    )
    gcovr_exec.compare_json()

    gcovr_exec.gcovr(
        "--verbose",
        "--json-add-tracefile=coverage.json",
        "--html-details=coverage.html",
    )
    gcovr_exec.compare_html()


@pytest.mark.skipif(
    not IS_GCC,
    reason="We use an existing file and this is independent from compiler",
)
@pytest.mark.json
def test_issue_1168(gcovr_exec: "GcovrExecFixture") -> None:
    """A test that verifies correct parsing of template functions (specializations)."""
    gcov_file = (
        gcovr_exec.output_dir / "ParamWithIntArray_test.cpp.gcda.ParamWithValue.h.gcov"
    )
    gcov_file_content = gcov_file.read_text().replace(
        "/home/abrown/Catena/sdks/cpp/common/include",  # cspell:disable-line
        str(gcovr_exec.output_dir),
    )
    gcov_file.write_text(gcov_file_content)
    gcovr_exec.gcovr(
        "--gcov-use-existing-files",
        "--filter=.*ParamWithValue.*",
        "--trace-include=.*ParamWithValue.*",
        "--json-pretty",
        "--json=coverage.json",
        ".",
        use_main=False,
    )
    gcovr_exec.compare_json()


@pytest.mark.skipif(
    not IS_LINUX,
    reason="Exclusion markers are independent of OS and we do not want to have separate data for Windows and Darwin.",
)
@pytest.mark.json
@pytest.mark.parametrize(
    "input_format",
    ["gcov", "llvm"] if USE_PROFDATA_POSSIBLE else ["gcov"],
)
def test_issue_1319(
    gcovr_exec: "GcovrExecFixture",
    input_format: str,
) -> None:
    """Test excluding of functions."""
    gcovr_exec.use_llvm_profdata = input_format == "llvm"
    gcovr_exec.cc_link(
        "testcase",
        "main.c",
    )

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        *(["--llvm-cov-binary=./testcase"] if gcovr_exec.use_llvm_profdata else []),
        "--json-pretty",
        "--json=coverage.json",
        use_main=not gcovr_exec.use_llvm_profdata,
    )

    gcovr_exec.compare_json()


@pytest.mark.skipif(
    not IS_LINUX or not IS_GCC or CC_VERSION < 8,  # noqa: PLR2004
    reason="Test is independent of OS and needs at least GCC 8.",
)
@pytest.mark.json
def test_issue_1331(gcovr_exec: "GcovrExecFixture") -> None:
    """
    Test for relative working directory.

    Test is based on reproduce.sh from https://github.com/gcovr/gcovr/issues/1331#issue-6070779196.
    """
    source_dir = gcovr_exec.output_dir / "source"
    source_dir.mkdir(parents=True)
    (gcovr_exec.output_dir / "main.c").rename(source_dir / "main.c")

    build_dir = gcovr_exec.output_dir / "build"
    build_dir.mkdir(parents=True)
    gcovr_exec.cc_link(
        "testcase",
        gcovr_exec.cc_compile(
            source_dir / "main.c",
            target=str(build_dir / "main.o"),
            options=[f"-ffile-prefix-map={gcovr_exec.output_dir}=."],
            cwd=build_dir,
        ),
        cwd=build_dir,
    )

    gcovr_exec.run("./testcase", cwd=build_dir)

    exitcode_ok = 64 if CC_VERSION >= 15 else 0  # noqa: PLR2004

    def __check_json(file: Path) -> None:
        if exitcode_ok:
            check.is_in(
                "Cannot resolve filenames in /",
                gcovr_exec.err,
            )
            check.is_in(
                ".gcov.json.gz because current working directory ./build is relative and not accessible.",
                gcovr_exec.err,
            )
            check.is_false(file.exists())
            file.write_text(
                "{}",
                encoding="UTF-8",
            )
        else:
            check.is_true(file.exists())

    gcovr_exec.gcovr(
        "--keep-intermediate-files",
        "--verbose",
        "--json-pretty",
        "--json=../coverage.build.json",
        "--gcov-filter=.*",
        "--filter=.*",
        f"--root={gcovr_exec.output_dir}",
        ".",
        cwd=build_dir,
        exitcode_ok=exitcode_ok,
        use_main=False,
    )
    __check_json(gcovr_exec.output_dir / "coverage.build.json")

    if CC_VERSION >= 15:  # noqa: PLR2004
        exitcode_ok = 0
    gcovr_exec.gcovr(
        "--keep-intermediate-files",
        "--verbose",
        "--json-pretty",
        "--json=coverage.root.json",
        use_main=False,
        exitcode_ok=exitcode_ok,
    )
    __check_json(gcovr_exec.output_dir / "coverage.root.json")

    gcovr_exec.compare_json()
