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

"""GCOVR report definition base class."""

from abc import abstractmethod
from pathlib import Path

from ..data_model.container import CoverageContainer
from ..options import GcovrConfigOption, Options


class BaseHandler:
    """Base class for a format handler."""

    @classmethod
    @abstractmethod
    def get_option_group(cls) -> dict[str, str]:
        """Get the report options."""

    @classmethod
    @abstractmethod
    def get_options(cls) -> list[GcovrConfigOption | str]:
        """Get the report options."""

    def __init__(self, options: Options) -> None:
        """Initialize base class for report definition."""
        option_dict = {}
        for name in self.get_option_names():
            option_dict[name] = options.get(name)
        self.options = Options(**option_dict)

    def get_option_names(self) -> list[str]:
        """Get the used options."""
        return [
            "output",
            "timestamp",
            "root",
            "root_dir",
            "root_filter",
            "sort_branches",
            "sort_key",
            "sort_reverse",
            "search_paths",
            "source_encoding",
            "starting_dir",
            "include_filter",
            "exclude_filter",
            "trace_include_filter",
            "trace_exclude_filter",
            *[
                o if isinstance(o, str) else o.name
                for o in self.__class__.get_options()
            ],
        ]

    def validate_options(self) -> None:
        """Validate options."""

    def read_report(self) -> CoverageContainer:
        """Read report."""
        msg = "Function 'read_report' not implemented."
        raise AssertionError(msg)

    def write_report(
        self,
        covdata: CoverageContainer,  # pylint: disable=unused-argument # noqa: ARG002
        output_file: Path,  # pylint: disable=unused-argument # noqa: ARG002
    ) -> None:
        """Write report."""
        msg = "Function 'write_report' not implemented."
        raise AssertionError(msg)

    def write_summary_report(
        self,
        covdata: CoverageContainer,  # pylint: disable=unused-argument # noqa: ARG002
        output_file: Path,  # pylint: disable=unused-argument # noqa: ARG002
    ) -> None:
        """Write summary report."""
        msg = "Function 'write_summary_report' not implemented."
        raise AssertionError(msg)
