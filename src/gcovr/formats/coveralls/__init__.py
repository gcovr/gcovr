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

"""GCOVR Coveralls report interface."""

from pathlib import Path

from ...data_model.container import CoverageContainer
from ...formats.base import BaseHandler
from ...options import GcovrConfigOption, OutputOrDefault

OPTION_GROUP_NAME = "Coveralls JSON options"
OPTION_GROUP = OPTION_GROUP_NAME.casefold().replace(" ", "_")


class CoverallsHandler(BaseHandler):
    """Class to handle Coveralls format."""

    @classmethod
    def get_option_group(cls) -> dict[str, str]:
        """Get the description of the option group."""
        return {
            "key": OPTION_GROUP,
            "name": OPTION_GROUP_NAME,
            "description": (
                "Options for report generation in Coveralls format, "
                "see <https://docs.coveralls.io/api-jobs-endpoint#the-coverage-report-json-objects>."
            ),
        }

    @classmethod
    def get_options(cls) -> list[GcovrConfigOption | str]:
        """Get the report options."""
        return [
            # JSON option use for validation
            "json_compare",
            # Global options used for merging.
            "merge_lines",
            # Local options
            GcovrConfigOption(
                "coveralls",
                ["--coveralls"],
                group=OPTION_GROUP,
                metavar="OUTPUT",
                help=(
                    "Generate Coveralls API coverage report in this file name. "
                    "OUTPUT is optional and defaults to --output."
                ),
                nargs="?",
                type=OutputOrDefault,
                default=None,
                const=OutputOrDefault(None),
            ),
            GcovrConfigOption(
                "coveralls_pretty",
                ["--coveralls-pretty"],
                group=OPTION_GROUP,
                help=("Pretty-print the Coveralls report. Implies --coveralls."),
                action="store_true",
            ),
        ]

    def validate_options(self) -> None:
        """Validate options."""
        if self.options.coveralls and self.options.json_compare:
            msg = "A Coveralls report is not possible with --json-compare."
            raise RuntimeError(msg)

    def write_report(self, covdata: CoverageContainer, output_file: Path) -> None:
        """Write report."""
        # Lazy loading is intended here
        from .write import (  # pylint: disable=import-outside-toplevel  # noqa: PLC0415
            write_report,
        )

        write_report(covdata, output_file, self.options)
