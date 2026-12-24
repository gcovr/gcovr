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

import json
import re
import typing

import pytest
from pytest_check import check

from tests.conftest import (
    IS_DARWIN,
    IS_GCC,
    IS_LINUX,
    USE_GCC_JSON_INTERMEDIATE_FORMAT,
    USE_PROFDATA_POSSIBLE,
)

if typing.TYPE_CHECKING:
    from tests.conftest import GcovrExecFixture


@pytest.mark.skipif(
    not IS_LINUX,
    reason="Exclusion markers are independent of OS and we do not want to have separate data for Windows and Darwin.",
)
@pytest.mark.html
@pytest.mark.cobertura
@pytest.mark.coveralls
@pytest.mark.jacoco
@pytest.mark.json
@pytest.mark.lcov
@pytest.mark.sonarqube
@pytest.mark.txt
def test_exclude_line(gcovr_exec: "GcovrExecFixture") -> None:
    """Test excluding of functions."""
    gcovr_exec.cxx_link(
        "testcase",
        "main.cpp",
    )

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--warn-excluded-lines-with-hits",
        "--json-pretty",
        "--json=coverage.json",
        use_main=False,
    )
    check.is_in("main.cpp:8: Line with 1 hit(s) excluded.", gcovr_exec.err)
    gcovr_exec.compare_json()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--html-details=coverage.html",
    )
    gcovr_exec.compare_html()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--txt=coverage.txt",
    )
    gcovr_exec.compare_txt()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--cobertura-pretty",
        "--cobertura=cobertura.xml",
    )
    gcovr_exec.compare_cobertura()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--coveralls-pretty",
        "--coveralls=coveralls.json",
        use_main=False,
    )
    gcovr_exec.compare_coveralls()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--lcov=coverage.lcov",
    )
    gcovr_exec.compare_lcov()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--jacoco=jacoco.xml",
    )
    gcovr_exec.compare_jacoco()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--sonarqube=sonarqube.xml",
    )
    gcovr_exec.compare_sonarqube()


@pytest.mark.skipif(
    not IS_LINUX,
    reason="Exclusion markers are independent of OS and we do not want to have separate data for Windows and Darwin.",
)
@pytest.mark.html
@pytest.mark.cobertura
@pytest.mark.coveralls
@pytest.mark.jacoco
@pytest.mark.json
@pytest.mark.lcov
@pytest.mark.sonarqube
@pytest.mark.txt
def test_exclude_line_custom(gcovr_exec: "GcovrExecFixture") -> None:
    """
    Test case verifies that custom tagged lines (LINE/START/STOP) are excluded per run options.

    It uses exclude_pattern_prefix to pass a custom prefix.
    """
    gcovr_exec.cxx_link("testcase", "main.cpp")

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--exclude-pattern-prefix=CUSTOM",
        "--json-pretty",
        "--json=coverage.json",
    )
    gcovr_exec.compare_json()

    gcovr_exec.gcovr(
        "--exclude-pattern-prefix=CUSTOM",
        "--json-add-tracefile=coverage.json",
        "--html-details",
        "--html=coverage.html",
    )
    gcovr_exec.compare_html()

    gcovr_exec.gcovr(
        "--exclude-pattern-prefix=CUSTOM",
        "--json-add-tracefile=coverage.json",
        "--txt=coverage.txt",
    )
    gcovr_exec.compare_txt()

    gcovr_exec.gcovr(
        "--exclude-pattern-prefix=CUSTOM",
        "--json-add-tracefile=coverage.json",
        "--cobertura-pretty",
        "--cobertura=cobertura.xml",
    )
    gcovr_exec.compare_cobertura()

    gcovr_exec.gcovr(
        "--exclude-pattern-prefix=CUSTOM",
        "--json-add-tracefile=coverage.json",
        "--coveralls-pretty",
        "--coveralls=coveralls.json",
        use_main=False,
    )
    gcovr_exec.compare_coveralls()

    gcovr_exec.gcovr(
        "--exclude-pattern-prefix=CUSTOM",
        "--json-add-tracefile=coverage.json",
        "--lcov=coverage.lcov",
    )
    gcovr_exec.compare_lcov()

    gcovr_exec.gcovr(
        "--exclude-pattern-prefix=CUSTOM",
        "--json-add-tracefile=coverage.json",
        "--jacoco=jacoco.xml",
    )
    gcovr_exec.compare_jacoco()

    gcovr_exec.gcovr(
        "--exclude-pattern-prefix=CUSTOM",
        "--json-add-tracefile=coverage.json",
        "--sonarqube=sonarqube.xml",
    )
    gcovr_exec.compare_sonarqube()


PARAMETERS = [
    (
        "",
        [],
    ),
    (
        "all",
        [
            "--exclude-branches-by-pattern",
            ".*",
        ],
    ),
]


@pytest.mark.skipif(
    not IS_LINUX,
    reason="Exclusion markers are independent of OS and we do not want to have separate data for Windows and Darwin.",
)
@pytest.mark.html
@pytest.mark.clover
@pytest.mark.cobertura
@pytest.mark.coveralls
@pytest.mark.jacoco
@pytest.mark.json
@pytest.mark.lcov
@pytest.mark.sonarqube
@pytest.mark.txt
@pytest.mark.parametrize(
    ("_test_id", "options"),
    PARAMETERS,
    ids=[p[0] for p in PARAMETERS],
)
def test_exclude_line_branch(
    gcovr_exec: "GcovrExecFixture", _test_id: str, options: list[str]
) -> None:
    """
    Test for --exclude-unreachable-branches option.

    The test attempts to test both GCOV/LCOV exclusion markers
    and auto-detection of compiler-generated code.
    """
    gcovr_exec.cxx_link(
        "testcase",
        "main.cpp",
        "foo.cpp",
        "bar.cpp",
    )

    cwd = gcovr_exec.output_dir.parent

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--exclude-unreachable-branches",
        "--keep-intermediate-files",
        *options,
        "--json-pretty",
        "--json",
        gcovr_exec.output_dir / "coverage.json",
        gcovr_exec.output_dir,
        cwd=cwd,
    )
    gcovr_exec.gcovr(
        "--exclude-unreachable-branches",
        "--json-summary-pretty",
        "--json-summary",
        gcovr_exec.output_dir / "coverage_summary.json",
        gcovr_exec.output_dir,
        cwd=cwd,
    )
    gcovr_exec.compare_json()

    for theme in ["github", "boost"]:
        gcovr_exec.gcovr(
            f"--json-add-tracefile={gcovr_exec.output_dir}/coverage.json",
            f"--html-theme={theme}.green",
            f"--html-nested={gcovr_exec.output_dir}/coverage.{theme}.html",
            cwd=cwd,
        )
    gcovr_exec.compare_html()

    gcovr_exec.gcovr(
        "--json-add-tracefile",
        gcovr_exec.output_dir / "coverage.json",
        "--txt",
        gcovr_exec.output_dir / "coverage.txt",
        cwd=cwd,
    )
    gcovr_exec.compare_txt()

    gcovr_exec.gcovr(
        "--json-add-tracefile",
        gcovr_exec.output_dir / "coverage.json",
        "--clover-pretty",
        "--clover",
        gcovr_exec.output_dir / "clover.xml",
        cwd=cwd,
    )
    gcovr_exec.compare_clover()

    gcovr_exec.gcovr(
        "--json-add-tracefile",
        gcovr_exec.output_dir / "coverage.json",
        "--cobertura-pretty",
        "--cobertura",
        gcovr_exec.output_dir / "cobertura.xml",
        cwd=cwd,
    )
    gcovr_exec.compare_cobertura()

    gcovr_exec.gcovr(
        "--json-add-tracefile",
        gcovr_exec.output_dir / "coverage.json",
        "--coveralls-pretty",
        "--coveralls",
        gcovr_exec.output_dir / "coveralls.json",
        cwd=cwd,
        use_main=False,
    )
    gcovr_exec.compare_coveralls()

    gcovr_exec.gcovr(
        "--json-add-tracefile",
        gcovr_exec.output_dir / "coverage.json",
        "--jacoco",
        gcovr_exec.output_dir / "jacoco.xml",
        cwd=cwd,
    )
    gcovr_exec.compare_jacoco()

    gcovr_exec.gcovr(
        "--json-add-tracefile",
        gcovr_exec.output_dir / "coverage.json",
        "--lcov",
        gcovr_exec.output_dir / "coverage.lcov",
        cwd=cwd,
    )
    gcovr_exec.compare_lcov()

    gcovr_exec.gcovr(
        "--json-add-tracefile",
        gcovr_exec.output_dir / "coverage.json",
        "--sonarqube",
        gcovr_exec.output_dir / "sonarqube.xml",
        cwd=cwd,
    )
    gcovr_exec.compare_sonarqube()


@pytest.mark.html
@pytest.mark.cobertura
@pytest.mark.coveralls
@pytest.mark.jacoco
@pytest.mark.lcov
@pytest.mark.sonarqube
@pytest.mark.txt
def test_exclude_lines_by_pattern(gcovr_exec: "GcovrExecFixture") -> None:
    """
    Test case verifies that custom tagged lines (LINE/START/STOP) are excluded per run options.

    It uses exclude_pattern_prefix to pass a custom prefix.
    """
    gcovr_exec.cxx_link("testcase", "main.cpp")

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--delete-input-files",
        "--config=config/gcovr.config",
        "--html-details",
        "--html=coverage.html",
    )
    gcovr_exec.compare_html()

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--delete-input-files",
        "--exclude-lines-by-pattern= *panic\\([^)]*\\);",
        "--txt=coverage.txt",
    )
    gcovr_exec.compare_txt()

    (gcovr_exec.output_dir / "config" / "pyproject.toml").rename(
        gcovr_exec.output_dir / "pyproject.toml"
    )

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--delete-input-files",
        "--cobertura-pretty",
        "--cobertura=cobertura.xml",
    )
    gcovr_exec.compare_cobertura()

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--delete-input-files",
        "--coveralls-pretty",
        "--coveralls=coveralls.json",
        use_main=False,
    )
    gcovr_exec.compare_coveralls()

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--delete-input-files",
        "--lcov=coverage.lcov",
    )
    gcovr_exec.compare_lcov()

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--delete-input-files",
        "--jacoco=jacoco.xml",
    )
    gcovr_exec.compare_jacoco()

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--delete-input-files",
        "--sonarqube=sonarqube.xml",
    )
    gcovr_exec.compare_sonarqube()


@pytest.mark.skipif(
    not IS_LINUX,
    reason="Exclusion markers are independent of OS and we do not want to have separate data for Windows and Darwin.",
)
@pytest.mark.html
@pytest.mark.cobertura
@pytest.mark.coveralls
@pytest.mark.jacoco
@pytest.mark.json
@pytest.mark.lcov
@pytest.mark.sonarqube
@pytest.mark.txt
def test_exclude_branch(gcovr_exec: "GcovrExecFixture") -> None:
    """Test case verifies that tagged lines (BR_LINE/BR_START/BR_STOP) are excluded per run options."""
    gcovr_exec.cxx_link(
        "testcase",
        "main.cpp",
    )

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--no-markers",
        "--json-pretty",
        "--json=coverage.no-markers.json",
    )
    gcovr_exec.gcovr(
        "--json-pretty",
        "--json=coverage.json",
    )
    gcovr_exec.compare_json()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--html-details=coverage.html",
    )
    gcovr_exec.compare_html()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--txt=coverage.txt",
    )
    gcovr_exec.compare_txt()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--cobertura-pretty",
        "--cobertura=cobertura.xml",
    )
    gcovr_exec.compare_cobertura()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--coveralls-pretty",
        "--coveralls=coveralls.json",
        use_main=False,
    )
    gcovr_exec.compare_coveralls()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--jacoco=jacoco.xml",
    )
    gcovr_exec.compare_jacoco()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--lcov=coverage.lcov",
    )
    gcovr_exec.compare_lcov()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--sonarqube=sonarqube.xml",
    )
    gcovr_exec.compare_sonarqube()


@pytest.mark.skipif(
    not IS_LINUX,
    reason="Exclusion markers are independent of OS and we do not want to have separate data for Windows and Darwin.",
)
@pytest.mark.html
@pytest.mark.cobertura
@pytest.mark.coveralls
@pytest.mark.jacoco
@pytest.mark.json
@pytest.mark.lcov
@pytest.mark.sonarqube
@pytest.mark.txt
def test_exclude_branch_source(gcovr_exec: "GcovrExecFixture") -> None:
    """Test exclusion of source branches, following the output order from exclude-line-custom."""
    gcovr_exec.cxx_link(
        "testcase",
        "main.cpp",
    )

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--no-markers",
        "--json-pretty",
        "--json=coverage.no-markers.json",
    )
    gcovr_exec.gcovr(
        "--verbose",
        "--json-pretty",
        "--json=coverage.json",
        "--trace-include=.*main.cpp",
        use_main=False,
    )
    gcovr_exec.compare_json()

    file = gcovr_exec.output_dir / "main.cpp"
    check.is_in(
        f"Found marker for source branch exclusion at {file}:4:7 without coverage information",
        gcovr_exec.err,
    )
    # If block_ids entry is found the compiler supports the function excludes else we need to see a warning.
    if '"block_ids"' in (gcovr_exec.output_dir / "coverage.json").read_text(
        encoding="utf-8"
    ):
        check.is_in(
            f"Source branch exclusion at {file}:11:20 is excluding branch 2->5 of line 5",
            gcovr_exec.err,
        )
        check.is_in(
            f"Source branch exclusion at {file}:19:39 found but no block ids defined at this line",
            gcovr_exec.err,
        )
        check.is_in(
            f"Source branch exclusion at {file}:24:45 is excluding branch 8->11 of line 20",
            gcovr_exec.err,
        )
    else:
        check.is_in(
            f"Source branch exclusion at {file}:11:20 needs at least gcc-14 with supported JSON format.",
            gcovr_exec.err,
        )
        check.is_in(
            f"Source branch exclusion at {file}:19:39 needs at least gcc-14 with supported JSON format.",
            gcovr_exec.err,
        )
        check.is_in(
            f"Source branch exclusion at {file}:24:45 needs at least gcc-14 with supported JSON format.",
            gcovr_exec.err,
        )

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--html-details",
        "--html=coverage.html",
    )
    gcovr_exec.compare_html()

    gcovr_exec.gcovr("--json-add-tracefile=coverage.json", "--txt", "coverage.txt")
    gcovr_exec.compare_txt()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--cobertura-pretty",
        "--cobertura=cobertura.xml",
    )
    gcovr_exec.compare_cobertura()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--coveralls-pretty",
        "--coveralls=coveralls.json",
        use_main=False,
    )
    gcovr_exec.compare_coveralls()

    gcovr_exec.gcovr("--json-add-tracefile=coverage.json", "--lcov", "coverage.lcov")
    gcovr_exec.compare_lcov()

    gcovr_exec.gcovr("--json-add-tracefile=coverage.json", "--jacoco", "jacoco.xml")
    gcovr_exec.compare_jacoco()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json", "--sonarqube", "sonarqube.xml"
    )
    gcovr_exec.compare_sonarqube()


@pytest.mark.html
@pytest.mark.cobertura
@pytest.mark.coveralls
@pytest.mark.jacoco
@pytest.mark.json
@pytest.mark.lcov
@pytest.mark.sonarqube
@pytest.mark.txt
def test_exclude_branch_without_hit(gcovr_exec: "GcovrExecFixture") -> None:
    """Test exclusion of source branches, following the output order from exclude-line-custom."""
    gcovr_exec.cxx_link(
        "testcase",
        "main.cpp",
    )

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--no-markers",
        "--json-pretty",
        "--json=coverage.no-markers.json",
    )
    gcovr_exec.gcovr(
        "--verbose",
        "--json-pretty",
        "--json=coverage.json",
        "--trace-include=.*main.cpp",
        use_main=False,
    )
    gcovr_exec.compare_json()

    file = gcovr_exec.output_dir / "main.cpp"
    check.is_in(
        f"Found marker for exclusion of branches without hits at {file}:4:7 without coverage information",
        gcovr_exec.err,
    )
    if '"block_ids"' in (gcovr_exec.output_dir / "coverage.json").read_text(
        encoding="utf-8"
    ):
        check.is_in(
            f"Exclusion of branches without hits at {file}:5:24 is excluding 2 branch(es)",
            gcovr_exec.err,
        )
    else:
        check.is_in(
            f"Exclusion of branches without hits (2/4) at {file}:5:24 is wrong. There are 3 out of 5 branches uncovered",
            gcovr_exec.err,
        )
    x_out_of_y = "2 out of 4" if gcovr_exec.is_llvm() else "3 out of 6"
    check.is_in(
        f"Exclusion of branches without hits (2/6) at {file}:20:31 is wrong. There are {x_out_of_y} branches uncovered",
        gcovr_exec.err,
    )

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--html-details",
        "--html=coverage.html",
    )
    gcovr_exec.compare_html()

    gcovr_exec.gcovr("--json-add-tracefile=coverage.json", "--txt", "coverage.txt")
    gcovr_exec.compare_txt()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--cobertura-pretty",
        "--cobertura=cobertura.xml",
    )
    gcovr_exec.compare_cobertura()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--coveralls-pretty",
        "--coveralls=coveralls.json",
        use_main=False,
    )
    gcovr_exec.compare_coveralls()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--lcov=coverage.lcov",
    )
    gcovr_exec.compare_lcov()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--jacoco=jacoco.xml",
    )
    gcovr_exec.compare_jacoco()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--sonarqube=sonarqube.xml",
    )
    gcovr_exec.compare_sonarqube()


@pytest.mark.skipif(
    not IS_LINUX,
    reason="Exclusion of throw branches is independent of OS and we do not want to have separate data for Windows and Darwin.",
)
@pytest.mark.html
@pytest.mark.cobertura
@pytest.mark.coveralls
@pytest.mark.jacoco
@pytest.mark.json
@pytest.mark.lcov
@pytest.mark.sonarqube
@pytest.mark.txt
def test_exclude_throw_branches(gcovr_exec: "GcovrExecFixture") -> None:
    """Test exclude-throw-branches option."""
    gcovr_exec.cxx_link(
        "testcase",
        "main.cpp",
    )

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr("--json-pretty", "--json=coverage-throw.json")
    gcovr_exec.gcovr(
        "--exclude-throw-branches",
        "--trace-include=.*",
        "--json-pretty",
        "--json=coverage-exclude-throw.json",
        "--verbose",
        use_main=False,
    )
    lines = [5, 28, 33, 36, 41] if IS_GCC else []
    for line in lines:
        check.is_true(
            re.search(
                rf"main.cpp:{line}: Removing \d+ unreachable branch\(es\) detected as exception-only code",
                gcovr_exec.err,
            ),
            f"Expected exclusion message for throw branch at line {line} not found in stderr.",
        )
    gcovr_exec.compare_json()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-throw.json",
        "--html-details",
        "--html=coverage-throw.html",
    )
    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-exclude-throw.json",
        "--html-details",
        "--html=coverage-exclude-throw.html",
    )
    gcovr_exec.compare_html()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-throw.json", "--txt=coverage-throw.txt"
    )
    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-exclude-throw.json",
        "--txt=coverage-exclude-throw.txt",
    )
    gcovr_exec.compare_txt()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-throw.json", "--cobertura=cobertura-throw.xml"
    )
    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-exclude-throw.json",
        "--cobertura=cobertura-exclude-throw.xml",
    )
    gcovr_exec.compare_cobertura()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-throw.json",
        "--coveralls-pretty",
        "--coveralls=coveralls-throw.json",
        use_main=False,
    )
    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-exclude-throw.json",
        "--coveralls-pretty",
        "--coveralls=coveralls-exclude-throw.json",
        use_main=False,
    )
    gcovr_exec.compare_coveralls()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-throw.json", "--lcov=coverage-throw.lcov"
    )
    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-exclude-throw.json",
        "--lcov=coverage-exclude-throw.lcov",
    )
    gcovr_exec.compare_lcov()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-throw.json", "--jacoco=jacoco-throw.xml"
    )
    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-exclude-throw.json",
        "--jacoco=jacoco-exclude-throw.xml",
    )
    gcovr_exec.compare_jacoco()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-throw.json", "--sonarqube=sonarqube-throw.xml"
    )
    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage-exclude-throw.json",
        "--sonarqube=sonarqube-exclude-throw.xml",
    )
    gcovr_exec.compare_sonarqube()


@pytest.mark.html
@pytest.mark.cobertura
@pytest.mark.coveralls
@pytest.mark.jacoco
@pytest.mark.json
@pytest.mark.lcov
@pytest.mark.sonarqube
@pytest.mark.txt
def test_exclude_directories_relative(gcovr_exec: "GcovrExecFixture") -> None:
    """A simple test for excluding gcov files using relative directory paths."""
    (gcovr_exec.output_dir / "build" / "a").mkdir(parents=True)
    (gcovr_exec.output_dir / "build" / "b").mkdir(parents=True)
    gcovr_exec.cxx_link(
        "testcase",
        gcovr_exec.cxx_compile("a/file1.cpp", target="build/a/file.o"),
        gcovr_exec.cxx_compile("b/main.cpp", target="build/b/main.o"),
    )

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--gcov-exclude-directory",
        "build/a",
        "--json-pretty",
        "--json=coverage.json",
    )
    gcovr_exec.compare_json()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--txt=coverage.txt",
    )
    gcovr_exec.compare_txt()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--html-details=coverage.html",
    )
    gcovr_exec.compare_html()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--cobertura-pretty",
        "--cobertura=cobertura.xml",
    )
    gcovr_exec.compare_cobertura()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--coveralls-pretty",
        "--coveralls=coveralls.json",
        use_main=False,
    )
    gcovr_exec.compare_coveralls()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--jacoco=jacoco.xml",
    )
    gcovr_exec.compare_jacoco()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--lcov=coverage.lcov",
    )
    gcovr_exec.compare_lcov()

    gcovr_exec.gcovr(
        "--json-add-tracefile=coverage.json",
        "--sonarqube=sonarqube.xml",
    )
    gcovr_exec.compare_sonarqube()


@pytest.mark.json
def test_exclude_file_relative(gcovr_exec: "GcovrExecFixture") -> None:
    """A simple test for excluding source files using relative filepaths."""
    gcovr_exec.cxx_link("testcase", "main.cpp", "file1.cpp")

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--json-pretty",
        "--json=coverage.no-markers.json",
    )
    gcovr_exec.gcovr(
        f"--exclude={'File1.cpp' if gcovr_exec.is_windows() else 'file1.cpp'}",
        "--json-pretty",
        "--json=coverage.json",
    )
    gcovr_exec.compare_json()


@pytest.mark.skipif(
    not IS_LINUX,
    reason="Exclusion markers are independent of OS and we do not want to have separate data for Windows and Darwin.",
)
@pytest.mark.json
def test_exclude_function(gcovr_exec: "GcovrExecFixture") -> None:
    """Test excluding of functions."""
    gcovr_exec.cxx_link(
        "testcase",
        "main.cpp",
    )

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--exclude-function",
        "sort_excluded_both()::{lambda(int, int)#2}::operator()(int, int) const",
        "--exclude-function",
        "/bar.+/",
        "--json-pretty",
        "--json=coverage.json",
        use_main=False,
    )
    coverage_json_content = (gcovr_exec.output_dir / "coverage.json").read_text(
        encoding="utf-8"
    )
    if '"pos"' in coverage_json_content:
        for pos in ["9:8", "50:19"]:
            with check:
                assert (
                    f"Function exclude marker found on line {pos} but no function definition found"
                    in gcovr_exec.err
                )

        def assert_stderr(string: str) -> None:
            assert string not in gcovr_exec.err
    else:

        def assert_stderr(string: str) -> None:
            assert string in gcovr_exec.err

    positions = ["9:8", "50:19"]
    if gcovr_exec.is_cxx_lambda_expression_available():
        positions += ["44:29", "50:19", "57:29", "66:34", "73:29"]
    for pos in positions:
        with check:
            assert_stderr(
                f"Function exclude marker found on line {pos} but not supported for this compiler"
            )

    gcovr_exec.compare_json()


@pytest.mark.skipif(
    IS_DARWIN,
    reason="Exclude Darwin to not have separate reference.",
)
@pytest.mark.json
def test_gcov_exclude(gcovr_exec: "GcovrExecFixture") -> None:
    gcovr_exec.cxx_link(
        "subdir/testcase",
        gcovr_exec.cxx_compile("subdir/B/main.cpp"),
        gcovr_exec.cxx_compile("subdir/A/file1.cpp"),
        gcovr_exec.cxx_compile("subdir/A/File2.cpp"),
        gcovr_exec.cxx_compile("subdir/A/file3.cpp"),
        gcovr_exec.cxx_compile("subdir/A/File4.cpp"),
        gcovr_exec.cxx_compile("subdir/A/C/file5.cpp"),
        gcovr_exec.cxx_compile("subdir/A/C/D/File6.cpp"),
        gcovr_exec.cxx_compile("subdir/A/file7.cpp"),
    )

    gcovr_exec.run("./subdir/testcase")
    gcovr_options = [
        "--verbose",
        "--trace-include=.*",
        "--root=subdir",
        "--gcov-exclude-directory=.*/A/C(?:/.*)?",
        "--gcov-filter=.*",
        *(
            ("--gcov-exclude=subdir/[Ff]ile.##.*",)
            if USE_GCC_JSON_INTERMEDIATE_FORMAT
            else (
                "--gcov-exclude=subdir#A#[Ff]ile.\\.cpp\\.gcov",
                "--gcov-exclude=[Ff]ile.\\.cpp##.*",
            )
        ),
        "--json-pretty",
        "--json=coverage.json",
    ]
    if not USE_GCC_JSON_INTERMEDIATE_FORMAT:
        gcovr_exec.gcovr(
            *gcovr_options,
            "--gcov-allowed-working-directory-root=subdir",
            use_main=False,
            exitcode_ok=64,
        )
        assert (
            "To fix this error check your --gcov-allowed-working-directory-roots."
            in gcovr_exec.err
        )
    gcovr_exec.gcovr(
        *gcovr_options,
        "--gcov-allowed-working-directory-root=.",
        use_main=False,
    )
    assert (
        "To fix this error check your --gcov-allowed-working-directory-roots."
        not in gcovr_exec.err
    )
    gcovr_exec.compare_json()


@pytest.mark.skipif(
    not USE_PROFDATA_POSSIBLE,
    reason="LLVM profdata is needed.",
)
def test_exclude_noncode_llvm_profdata(gcovr_exec: "GcovrExecFixture") -> None:
    """Test the exclusions which need the source code."""
    gcovr_exec.use_llvm_profdata = True
    gcovr_exec.cxx_link("testcase", "main.cpp")

    gcovr_exec.run("./testcase")
    gcovr_exec.gcovr(
        "--exclude-unreachable-branches",
        "--exclude-noncode-lines",
        "--llvm-cov-binary=./testcase",
        "--json=coverage.json",
        "default.profraw",
        use_main=False,
    )
    report = json.loads(
        (gcovr_exec.output_dir / "coverage.json").read_text(encoding="utf-8")
    )
    # Branches are only exported since clang 12
    expected_lines = [3, 4] if gcovr_exec.cc_version() >= 12 else []  # noqa: PLR2004
    assert [
        line["line_number"] for line in report["files"][0]["lines"] if line["branches"]
    ] == expected_lines
