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

"""GCOVR coverage container."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterator, Literal, ValuesView, overload

from ..filter import is_file_excluded
from ..logging import LOGGER
from ..utils import commonpath, relpath
from .coverage import CoverageDiff, FileCoverage, summarize_coverage_diff
from .coverage_dict import CoverageDict
from .stats import CoverageStat, DecisionCoverageStat, SummarizedStats

if TYPE_CHECKING:
    from ..options import Options
    from .merging import MergeOptions


class CoverageContainer:
    """Coverage container holding all the coverage data."""

    def __init__(self, dirname: Path, parent: CoverageContainer | None = None) -> None:
        """Initialize a coverage container."""
        self.data = CoverageDict[Path, CoverageContainer | FileCoverage]()
        self.dirname = dirname.absolute()
        self.parent = parent
        self.diff: CoverageDiff = CoverageDiff.UNDEFINED
        self._properties = dict[str, Any]()
        self._stats: SummarizedStats | None = None

    def __getitem__(self, key: Path) -> CoverageContainer | FileCoverage:
        """Get item."""
        return self.data[key]

    def __setitem__(
        self, key: Path, value: CoverageContainer | FileCoverage
    ) -> CoverageContainer | FileCoverage:
        """Set item."""
        self.data[key] = value
        return value

    def __delitem__(self, key: Path) -> None:
        """Delete item."""
        del self.data[key]

    def __len__(self) -> int:
        """Get number of items."""
        return len(self.data)

    def __contains__(self, key: Path) -> bool:
        """Check if item exists."""
        return key in self.data

    def clear(
        self,
    ) -> None:
        """Clear the file coverage data."""
        self.data.clear()

    def values(self) -> ValuesView[CoverageContainer | FileCoverage]:
        """Get the file coverage data objects."""
        return self.data.values()

    def filecov(self, *, recurse: bool = False) -> Iterator[FileCoverage]:
        """Get the file coverage data objects."""
        for value in self.values():
            if isinstance(value, FileCoverage):
                yield value
            elif recurse:
                yield from value.filecov(recurse=True)

    def dircov(self, *, recurse: bool = False) -> Iterator[CoverageContainer]:
        """Get the directory coverage data objects."""
        for value in self.values():
            if isinstance(value, CoverageContainer) and recurse:
                yield from value.dircov(recurse=True)
        yield self

    def traverse(self) -> Iterator[CoverageContainer | FileCoverage]:
        """Traverse the coverage data object tree."""
        for value in self.values():
            if isinstance(value, FileCoverage):
                yield value
            else:
                yield from value.traverse()
        yield self

    def collapse_directories_with_single_child(self) -> None:
        """Remove directory containers with only one file coverage item."""
        while True:
            children = list(self.values())
            if len(children) == 1 and isinstance(children[0], CoverageContainer):
                self.dirname = children[0].dirname
                self.clear()
                for grandchild_covdata in children[0].values():
                    if isinstance(grandchild_covdata, FileCoverage):
                        LOGGER.debug("      Move file %s.", grandchild_covdata.filename)
                        self[grandchild_covdata.filename] = grandchild_covdata
                    else:
                        LOGGER.debug(
                            "      Move directory %s.", grandchild_covdata.dirname
                        )
                        self[grandchild_covdata.dirname] = grandchild_covdata
                        grandchild_covdata.parent = self
                continue

            # Nothing changed, so we can stop collapsing directories
            break

        for value in self.values():
            if isinstance(value, CoverageContainer):
                value.collapse_directories_with_single_child()

    def serialize(self, options: Options) -> list[dict[str, Any]]:
        """Serialize the object."""
        data = list[dict[str, Any]]()
        for filecov in sorted(self.filecov(recurse=True)):
            data.append(filecov.serialize(options))
        return data

    @classmethod
    def deserialize(
        cls,
        data_sources: Path,
        data_dicts_files: list[dict[str, Any]],
        options: Options,
        merge_options: MergeOptions,
    ) -> CoverageContainer:
        """Serialize the object."""
        covdata = CoverageContainer(options.root_dir)
        for gcovr_file in data_dicts_files:
            if (
                filecov := FileCoverage.deserialize(
                    data_sources, gcovr_file, merge_options, options
                )
            ) is not None:
                covdata.insert_file_coverage(
                    filecov,
                    merge_options,
                )
        return covdata

    def is_compare_info_available(self) -> bool:
        """Check weather the data has compare information or not."""
        return any(
            filecov.is_compare_info_available()
            for filecov in self.filecov(recurse=True)
        )

    def update_diff(self) -> None:
        """Update the coverage difference."""
        if self.is_compare_info_available():
            for value in self.values():
                if isinstance(value, CoverageContainer):
                    value.update_diff()
            self.diff = summarize_coverage_diff(
                {covdata.diff for covdata in self.values()}
            )

    @overload
    @classmethod
    def __sorted(
        cls,
        *,
        covdata_list: list[FileCoverage],
        sort_key: Literal["filename", "uncovered-number", "uncovered-percent"],
        sort_reverse: bool,
        by_metric: Literal["line", "branch", "condition", "decision"],
        filename_uses_relative_pathname: bool,
    ) -> list[FileCoverage]:
        pass

    @overload
    @classmethod
    def __sorted(
        cls,
        *,
        covdata_list: list[CoverageContainer],
        sort_key: Literal["filename", "uncovered-number", "uncovered-percent"],
        sort_reverse: bool,
        by_metric: Literal["line", "branch", "condition", "decision"],
        filename_uses_relative_pathname: bool,
    ) -> list[CoverageContainer]:
        pass

    @overload
    @classmethod
    def __sorted(
        cls,
        *,
        covdata_list: list[FileCoverage | CoverageContainer],
        sort_key: Literal["filename", "uncovered-number", "uncovered-percent"],
        sort_reverse: bool,
        by_metric: Literal["line", "branch", "condition", "decision"],
        filename_uses_relative_pathname: bool,
    ) -> list[FileCoverage | CoverageContainer]:
        pass

    @classmethod
    def __sorted(
        cls,
        *,
        covdata_list: list[FileCoverage]
        | list[CoverageContainer]
        | list[FileCoverage | CoverageContainer],
        sort_key: Literal["filename", "uncovered-number", "uncovered-percent"],
        sort_reverse: bool,
        by_metric: Literal["line", "branch", "condition", "decision"],
        filename_uses_relative_pathname: bool,
    ) -> (
        list[FileCoverage]
        | list[CoverageContainer]
        | list[FileCoverage | CoverageContainer]
    ):
        """
        Sort a coverage dict.

        covdata_list (list[CoverageContainer | FileCoverage]): The coverage list
        sort_key ("filename", "uncovered-number", "uncovered-percent"): The values to sort by
        sort_reverse (bool): Reverse order if True
        by_metric ("line", "branch", "condition", "decision"): Select the metric to sort
        filename_uses_relative_pathname (bool): For HTML, we break down a pathname to the
            relative path, but not for other formats.

        returns: the sorted keys
        """
        LOGGER.debug(
            "Sorting coverage data by %s, reverse=%s, metric=%s, relative_pathname=%s",
            sort_key,
            sort_reverse,
            by_metric,
            filename_uses_relative_pathname,
        )

        if not covdata_list:
            return []

        basedir = commonpath([covdata.filename for covdata in covdata_list])

        def key_filename(covdata: CoverageContainer | FileCoverage) -> list[int | str]:
            def convert_to_int_if_possible(text: str) -> int | str:
                return int(text) if text.isdigit() else text

            key = (
                Path(
                    relpath(Path(covdata.filename).resolve(), Path(basedir).resolve())
                    if filename_uses_relative_pathname
                    else covdata.filename
                )
                .as_posix()
                .casefold()
            )

            return [
                convert_to_int_if_possible(part) for part in re.split(r"([0-9]+)", key)
            ]

        def coverage_stat(covdata: CoverageContainer | FileCoverage) -> CoverageStat:
            if by_metric == "branch":
                return covdata.branch_coverage()
            if by_metric == "condition":
                return covdata.condition_coverage()
            if by_metric == "decision":
                return covdata.decision_coverage().to_coverage_stat
            return covdata.line_coverage()

        def key_num_uncovered(covdata: CoverageContainer | FileCoverage) -> int:
            stat = coverage_stat(covdata)
            return stat.total - stat.covered

        def key_percent_uncovered(covdata: CoverageContainer | FileCoverage) -> float:
            stat = coverage_stat(covdata)

            # No branches are always put directly after (or before when reversed)
            # files with 100% coverage (by assigning such files 110% coverage)
            return stat.covered / stat.total if stat.total > 0 else 1.1

        if sort_key == "uncovered-number":
            # First sort filename alphabetical and then by the requested key
            return sorted(
                sorted(covdata_list, key=key_filename),
                key=key_num_uncovered,
                reverse=sort_reverse,
            )
        if sort_key == "uncovered-percent":
            # First sort filename alphabetical and then by the requested key
            return sorted(
                sorted(covdata_list, key=key_filename),
                key=key_percent_uncovered,
                reverse=sort_reverse,
            )

        # By default, we sort by filename alphabetically
        return sorted(covdata_list, key=key_filename, reverse=sort_reverse)

    def sorted_filecov(
        self,
        *,
        sort_key: Literal["filename", "uncovered-number", "uncovered-percent"],
        sort_reverse: bool,
        by_metric: Literal["line", "branch", "condition", "decision"],
        filename_uses_relative_pathname: bool = False,
        recurse: bool = False,
    ) -> list[FileCoverage]:
        """
        Sort a coverage dict.

        sort_key ("filename", "uncovered-number", "uncovered-percent"): the values to sort by
        sort_reverse (bool): reverse order if True
        by_metric ("line", "branch", "condition", "decision"): select the metric to sort
        filename_uses_relative_pathname (bool): for html, we break down a pathname to the
            relative path, but not for other formats.
        recurse (bool): whether to include file coverage from subdirectories

        returns: the sorted keys
        """
        return self.__sorted(
            covdata_list=list(self.filecov(recurse=recurse)),
            sort_key=sort_key,
            sort_reverse=sort_reverse,
            by_metric=by_metric,
            filename_uses_relative_pathname=filename_uses_relative_pathname,
        )

    def sorted_coverage(
        self,
        *,
        sort_key: Literal["filename", "uncovered-number", "uncovered-percent"],
        sort_reverse: bool,
        by_metric: Literal["line", "branch", "condition", "decision"],
        filename_uses_relative_pathname: bool = False,
    ) -> list[CoverageContainer | FileCoverage]:
        """
        Sort a coverage dict.

        sort_key ("filename", "uncovered-number", "uncovered-percent"): the values to sort by
        sort_reverse (bool): reverse order if True
        by_metric ("line", "branch", "condition", "decision"): select the metric to sort
        filename_uses_relative_pathname (bool): for html, we break down a pathname to the
            relative path, but not for other formats.

        returns: the sorted keys
        """
        return self.__sorted(
            covdata_list=list(self.values()),
            sort_key=sort_key,
            sort_reverse=sort_reverse,
            by_metric=by_metric,
            filename_uses_relative_pathname=filename_uses_relative_pathname,
        )

    @property
    def filename(self) -> Path:
        """Helpful function for when we use this DirectoryCoverage in a union with FileCoverage."""
        return self.dirname

    def merge_lines(self, options: Options) -> None:
        """Merge line coverage for same line number. Remove the function information on merged lines."""
        self._stats = None
        for value in self.values():
            if isinstance(value, FileCoverage):
                value.merge_lines(
                    activate_trace_logging=is_file_excluded(
                        "trace",
                        value.filename,
                        options.trace_include_filter,
                        options.trace_exclude_filter,
                    )
                )
            else:
                value.merge_lines(options)

    def _expand_root(self, dirname: Path) -> None:
        """Raise the root to the common ancestor, keeping existing subtrees."""
        # Compare like pathlib does on Windows, where drives and UNC shares ignore case.
        if self.dirname.anchor.lower() != dirname.anchor.lower():
            return
        # For Windows: Files from other drives stay directly on the root.
        keys_to_move = [key for key in self.data if key.is_relative_to(self.dirname)]
        while not dirname.is_relative_to(self.dirname):
            if keys_to_move:
                child = CoverageContainer(self.dirname, self)
                for key in keys_to_move:
                    item = self.data.pop(key)
                    if isinstance(item, CoverageContainer):
                        item.parent = child
                    child[key] = item
                self[child.dirname] = child
                # The next level only needs to move the new child.
                keys_to_move = [child.dirname]
            self.dirname = self.dirname.parent

    def merge(self, other: CoverageContainer, options: MergeOptions) -> None:
        """
        Merge CoverageContainer information.

        Do not use 'other' objects afterwards!
        """
        self._stats = None
        other._stats = None  # pylint: disable=protected-access
        # Parallel workers may have included files outside the original root.
        if self.dirname != other.dirname:
            self._expand_root(other.dirname)
            other._expand_root(self.dirname)
        # Set parent of items before merging them
        for item in other.values():
            if isinstance(item, CoverageContainer):
                item.parent = self
        self.data.merge(other.data, options)

    def insert_file_coverage(
        self, filecov: FileCoverage, options: MergeOptions
    ) -> None:
        """Add a file coverage item."""
        self._stats = None
        dirname = filecov.filename.parent
        if self.parent is None and not dirname.is_relative_to(self.dirname):
            self._expand_root(dirname)
        # The file is directly in this directory, or it is outside the root and the root
        # couldn't be expanded (e.g. other drive on Windows).
        if dirname == self.dirname or not dirname.is_relative_to(self.dirname):
            key = filecov.filename
            if key in self.data:
                value = self.data[key]
                if not isinstance(value, FileCoverage):
                    msg = f"Expected a FileCoverage object for key {key}, but got {type(value)}."
                    raise TypeError(msg)
                value.merge(filecov, options)
            else:
                self.data[key] = filecov
        else:
            covdata_dirname = self.dirname / dirname.relative_to(self.dirname).parts[0]
            if covdata_dirname in self.data:
                covdata = self[covdata_dirname]
            else:
                covdata = self[covdata_dirname] = CoverageContainer(
                    covdata_dirname,
                    self,
                )
            if not isinstance(covdata, CoverageContainer):
                msg = f"Expected a CoverageContainer object for key {covdata_dirname}, but got {type(covdata)}."
                raise TypeError(msg)
            covdata.insert_file_coverage(filecov, options)

    @property
    def properties(self) -> dict[str, Any]:
        """Get the user defined properties."""
        return self._properties

    @property
    def stats(self) -> SummarizedStats:
        """Create a coverage statistic from a coverage data object."""
        if self._stats is None:
            self._stats = SummarizedStats.new_empty()
            for value in self.filecov(recurse=True):
                self._stats += value.stats

        return self._stats

    def line_coverage(self) -> CoverageStat:
        """Get the accumulated line coverage statistics."""
        return self.stats.line

    def branch_coverage(self) -> CoverageStat:
        """Get the accumulated branch coverage statistics."""
        return self.stats.branch

    def condition_coverage(self) -> CoverageStat:
        """Get the accumulated condition coverage statistics."""
        return self.stats.condition

    def decision_coverage(self) -> DecisionCoverageStat:
        """Get the accumulated decision coverage statistics."""
        return self.stats.decision

    def function_coverage(self) -> CoverageStat:
        """Get the accumulated function coverage statistics."""
        return self.stats.function

    def call_coverage(self) -> CoverageStat:
        """Get the accumulated calls coverage statistics."""
        return self.stats.call
