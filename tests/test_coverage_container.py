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

from pathlib import Path

from gcovr.data_model.container import CoverageContainer
from gcovr.data_model.coverage import FileCoverage
from gcovr.data_model.merging import MergeOptions


def test_insert_file_coverage_outside_root(tmp_path: Path) -> None:
    """A file outside the root directory, let in by a filter, is kept (#1347)."""
    root = tmp_path / "project" / "_test" / "mod"
    inside = root / "test_mod.c"
    outside = tmp_path / "project" / "mod" / "mod.c"
    covdata = CoverageContainer(root)
    for filename in (inside, outside):
        covdata.insert_file_coverage(
            FileCoverage(Path("test.gcov"), filename=filename), MergeOptions()
        )

    filenames = {filecov.filename for filecov in covdata.filecov(recurse=True)}
    assert filenames == {inside, outside}
