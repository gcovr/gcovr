#  ************************** Copyrights and license ***************************
#
# This file is part of gcovr 8.8+main, a parsing and reporting tool for gcov.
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

import re
from typing import TYPE_CHECKING

import pytest
from pytest_check import check

if TYPE_CHECKING:
    from tests.conftest import GcovrExecFixture


@pytest.mark.parametrize("activate_trace", [True, False])
def test(gcovr_exec: "GcovrExecFixture", *, activate_trace: bool) -> None:
    """Test adding a tracefile output."""
    gcovr_exec.cxx_link(
        "subdir/testcase",
        *[
            gcovr_exec.cxx_compile(source, target=source + ".o", options=["-DFOO"])
            for source in [
                "subdir/A/file1.cpp",
                "subdir/A/File2.cpp",
                "subdir/A/file3.cpp",
                "subdir/A/File4.cpp",
                "subdir/A/C/file5.cpp",
                "subdir/A/C/D/File6.cpp",
                "subdir/B/main.cpp",
            ]
        ],
    )

    additional_options = []
    if activate_trace:
        check_function = check.is_true
        additional_options += [
            "--trace-include=.*(?-i:File).*",
            "--trace-exclude=.*File6.*",
        ]
    else:
        check_function = check.is_false
    gcovr_exec.run("./subdir/testcase")
    gcovr_exec.gcovr(
        *additional_options,
        "--json-pretty",
        "--json=coverage.json",
        "--verbose",
        use_main=False,
    )
    for filename in ["File2", "File4"]:
        regex = re.compile(
            rf"^\(TRACE\) Running gcov in .+: .+/{filename}\.cpp\.gcda .+$",
            re.MULTILINE,
        )
        check_function(
            regex.search(gcovr_exec.err),
            f"{'Expected' if check_function == check.is_true else 'Unexpected'} TRACE log running gcov for {filename} found.",
        )
        regex = re.compile(rf"^\(TRACE\) STDOUT >>File .+{filename}.+$", re.MULTILINE)
        check_function(
            regex.search(gcovr_exec.err),
            f"{'Expected' if check_function == check.is_true else 'Unexpected'} TRACE log for gcov stdout of {filename} found.",
        )
        regex = re.compile(
            rf"^\(TRACE\) Parsing gcov data file .+{filename}.+:$", re.MULTILINE
        )
        check_function(
            regex.search(gcovr_exec.err),
            f"Expected TRACE log for parsing {filename} found.",
        )
    for filename in ["file1", "file3", "file5", "File6", "main"]:
        regex = re.compile(
            rf"^\(TRACE\) Running gcov in .+: .+{filename}.cpp.gcda .+$", re.MULTILINE
        )
        check.is_false(
            regex.search(gcovr_exec.err),
            f"Unexpected TRACE log running gcov for {filename} found.",
        )
        regex = re.compile(rf"^\(TRACE\) STDOUT >>File .+{filename}.+$", re.MULTILINE)
        check.is_false(
            regex.search(gcovr_exec.err),
            f"Unexpected TRACE log for gcov stdout of {filename} found",
        )
        regex = re.compile(
            rf"^\(TRACE\) Parsing gcov data file .+{filename}.+:$", re.MULTILINE
        )
        check.is_false(
            regex.search(gcovr_exec.err),
            f"Unexpected TRACE log for {filename} not found.",
        )

    if activate_trace:
        for function in ["bar", "foobar"]:
            if gcovr_exec.use_gcc_json_format():
                regex = re.compile(
                    rf"^\(TRACE\) Reading .*:\d+ of function .*{function}.*$",
                    re.MULTILINE,
                )
            else:
                regex = re.compile(
                    rf"^\(TRACE\) Processing line: _FunctionLine\(name='.*?{function}.*', call_count=\d+, blocks_covered=\d+\.\d+\)$",
                    re.MULTILINE,
                )
            check.is_true(
                regex.search(gcovr_exec.err),
                f"Expected TRACE log for function '{regex.pattern}' found.",
            )
