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

# pylint: disable=missing-function-docstring,missing-module-docstring

import pytest

from gcovr.formats.llvm.read import Segment, _get_line_count


@pytest.mark.parametrize(
    ("segments", "wrapped", "expected"),
    [
        pytest.param([(1, True, True, False)], None, 1, id="region entry"),
        pytest.param([(0, False, False, False)], (4, True, True, False), 4, id="end"),
        pytest.param(
            [(4, True, False, False)], (0, True, True, False), 0, id="end of unexecuted"
        ),
        pytest.param(
            [(9, True, True, True), (2, True, True, False)],
            (1, True, True, False),
            2,
            id="gap region ignored",
        ),
        pytest.param([(9, True, True, True)], None, 0, id="only gap region"),
        pytest.param(
            [(0, False, True, False)], (4, True, True, False), None, id="skipped"
        ),
        pytest.param(
            [(4, True, False, False)],
            (0, False, True, False),
            None,
            id="end of skipped",
        ),
        pytest.param([(0, False, False, False)], None, None, id="not mapped"),
    ],
)
def test_line_count(
    segments: list[tuple[int, bool, bool, bool]],
    wrapped: tuple[int, bool, bool, bool] | None,
    expected: int | None,
) -> None:
    """The count must be the same as reported by llvm-cov."""
    assert (
        _get_line_count(
            [Segment(2, 1, *segment) for segment in segments],
            None if wrapped is None else Segment(1, 1, *wrapped),
        )
        == expected
    )
