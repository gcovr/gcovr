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

"""GCOVR classic text report interface."""

from pathlib import Path

from ...data_model.container import CoverageContainer
from ...formats.base import BaseHandler
from ...options import (
    GcovrConfigOption,
    OutputOrDefault,
)

OPTION_GROUP_NAME = "GCOVR text options"
OPTION_GROUP = OPTION_GROUP_NAME.casefold().replace(" ", "_")


class TxtHandler(BaseHandler):
    """Class to handle text format."""

    @classmethod
    def get_option_group(cls) -> dict[str, str]:
        """Get the description of the option group."""
        return {
            "key": OPTION_GROUP,
            "name": OPTION_GROUP_NAME,
            "description": "Options for GCOVR classic text reports.",
        }

    @classmethod
    def get_options(cls) -> list[GcovrConfigOption | str]:
        """Get the report options."""
        return [
            # Global options needed for report
            "show_calls",
            "show_decision",  # Only for summary report
            "json_compare",  # Only for validation of options
            # Global options used for merging.
            "merge_lines",
            # Local options
            GcovrConfigOption(
                "txt_metrics",
                ["--txt-metric"],
                config="txt-metrics",
                group=OPTION_GROUP,
                help=(
                    "The metric type to report. If option is given multiple times the "
                    "reports are printed in the given order. Default is 'line'."
                ),
                choices=("line", "branch", "condition", "decision"),
                action="append",
            ),
            GcovrConfigOption(
                "txt_report_covered",
                ["--txt-report-covered"],
                config="txt-covered",
                group=OPTION_GROUP,
                help="Report the covered lines instead of the uncovered.",
                action="store_true",
            ),
            GcovrConfigOption(
                "txt",
                ["--txt"],
                group=OPTION_GROUP,
                metavar="OUTPUT",
                help="Generate a text report. OUTPUT is optional and defaults to --output.",
                nargs="?",
                type=OutputOrDefault,
                default=None,
                const=OutputOrDefault(None),
            ),
            GcovrConfigOption(
                "txt_summary",
                ["-s", "--txt-summary", "--print-summary"],
                group=OPTION_GROUP,
                help=(
                    "Print a small report to stdout "
                    "with line & function & branch percentage coverage "
                    "optional parts are decision & call coverage. "
                    "This is in addition to other reports. "
                ),
                action="store_true",
            ),
        ]

    def validate_options(self) -> None:
        """Validate options."""
        if (self.options.txt_metrics is not None) and (
            len(self.options.txt_metrics) > 1 and self.options.json_compare
        ):
            msg = (
                "A txt report with several metrics is not possible with --json-compare."
            )
            raise RuntimeError(msg)

    def write_report(self, covdata: CoverageContainer, output_file: Path) -> None:
        """Write report."""
        # Lazy loading is intended here
        from .write import (  # pylint: disable=import-outside-toplevel  # noqa: PLC0415
            write_report,
        )

        write_report(covdata, output_file, self.options)

    def write_summary_report(
        self, covdata: CoverageContainer, output_file: Path
    ) -> None:
        """Write summary report."""
        # Lazy loading is intended here
        from .write import (  # pylint: disable=import-outside-toplevel  # noqa: PLC0415
            write_summary_report,
        )

        write_summary_report(covdata, output_file, self.options)
