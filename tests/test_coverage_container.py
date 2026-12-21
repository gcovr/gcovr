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

import pytest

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

    assert covdata.dirname == tmp_path / "project"
    assert set(covdata.data) == {tmp_path / "project" / "_test", outside.parent}
    for directory in covdata.dircov(recurse=True):
        if directory is not covdata:
            assert directory.parent is not None
            assert directory.parent.dirname == directory.dirname.parent
            assert directory.parent[directory.dirname] is directory


@pytest.mark.parametrize("outside_first", [False, True])
def test_merge_expanded_root(tmp_path: Path, *, outside_first: bool) -> None:
    """Workers can expand their roots independently before merging."""
    root = tmp_path / "src"
    inside = root / "lib" / "inside.c"
    outside = tmp_path / "outside.c"
    left = CoverageContainer(root)
    right = CoverageContainer(root)
    for filename in (inside, outside):
        right.insert_file_coverage(
            FileCoverage(Path("test.gcov"), filename=filename), MergeOptions()
        )
    left.insert_file_coverage(
        FileCoverage(Path("test.gcov"), filename=inside), MergeOptions()
    )
    if outside_first:
        left, right = right, left
    left.merge(right, MergeOptions())
    assert left.dirname == tmp_path
    assert set(left.data) == {root, outside}
    assert sorted(f.filename for f in left.filecov(recurse=True)) == sorted(
        [inside, outside]
    )


@pytest.mark.skipif(not Path("C:/").is_absolute(), reason="Windows drive paths")
def test_insert_file_coverage_other_drive() -> None:
    """Keep files on another drive at the root, even when the root expands."""
    covdata = CoverageContainer(Path("C:/project/src"))
    other = Path("D:/lib/util.c")
    for filename in (other, Path("C:/project/main.c"), other):
        covdata.insert_file_coverage(
            FileCoverage(Path("test.gcov"), filename=filename), MergeOptions()
        )
    assert covdata.dirname == Path("C:/project")
    assert set(covdata.data) == {other, Path("C:/project/main.c")}
    assert isinstance(covdata[other], FileCoverage)
