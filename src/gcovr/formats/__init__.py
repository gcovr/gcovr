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

"""GCOVR report formats."""

from pathlib import Path
from typing import Callable, cast

from ..data_model.container import CoverageContainer
from ..data_model.coverage import FileCoverage
from ..data_model.merging import get_merge_mode_from_options
from ..exceptions import SanityCheckError
from ..filter import is_file_excluded
from ..formats.base import BaseHandler
from ..logging import LOGGER
from ..options import GcovrConfigOption, Options, OutputOrDefault
from ..utils import search_file

# the handler
from .clover import CloverHandler
from .cobertura import CoberturaHandler
from .coveralls import CoverallsHandler
from .csv import CsvHandler
from .gcov import GcovHandler
from .html import HtmlHandler
from .jacoco import JaCoCoHandler
from .json import JsonHandler
from .lcov import LcovHandler
from .llvm import LlvmHandler
from .markdown import MarkdownHandler
from .sonarqube import SonarQubeHandler
from .txt import TxtHandler

ALL_HANDLERS = list[type[BaseHandler]](
    [
        GcovHandler,
        LlvmHandler,
        TxtHandler,
        HtmlHandler,
        CsvHandler,
        JsonHandler,
        MarkdownHandler,
        CloverHandler,
        CoberturaHandler,
        CoverallsHandler,
        JaCoCoHandler,
        LcovHandler,
        SonarQubeHandler,
    ]
)


def get_option_groups() -> list[dict[str, str]]:
    """Validate the command line options of the format handlers."""
    return [handler.get_option_group() for handler in ALL_HANDLERS]


def get_options() -> list[GcovrConfigOption]:
    """Get the list of all options from the format handlers."""
    return [
        option
        for options in [handler.get_options() for handler in ALL_HANDLERS]
        for option in options
        if isinstance(option, GcovrConfigOption)
    ]


def validate_options(options: Options) -> None:
    """Validate the command line options of the format handlers."""
    for handler in ALL_HANDLERS:
        handler(options).validate_options()

    if options.json_tracefile or options.cobertura_tracefile:
        for option, key in [
            ("--exclude-directory", "exclude_directory"),
            ("--exclude-noncode-lines", "exclude_noncode_lines"),
            ("--exclude-throw-branches", "exclude_throw_branches"),
            ("--exclude-unreachable-branches", "exclude_unreachable_branches"),
            ("--exclude-function-lines", "exclude_function_lines"),
            ("--exclude-function", "exclude_function"),
            ("--exclude-lines-by-pattern", "exclude_lines_by_pattern"),
            ("--exclude-branches-by-pattern", "exclude_branches_by_pattern"),
            ("--warn-excluded-lines-with-hits", "warn_excluded_lines_with_hits"),
            (
                "--gcov-allowed-working-directory-root",
                "gcov_allowed_working_directory_roots",
            ),
        ]:
            if options.get(key):
                LOGGER.warning(
                    "Option %s has no effect when generating reports from tracefiles.",
                    option,
                )
        for option, key in [
            ("--include-internal-functions", "exclude_internal_functions"),
            ("--no-markers", "respect_exclusion_markers"),
        ]:
            if not options.get(key):
                LOGGER.warning(
                    "Option %s has no effect when generating reports from tracefiles.",
                    option,
                )


def read_reports(options: Options) -> tuple[CoverageContainer, set[str]]:
    """Read the reports from the given locations."""
    used_options = set[str](["include_search_filter"])
    covdata_list = list[CoverageContainer]()

    def __read_report(cls: type[BaseHandler]) -> None:
        handler = cls(options)
        covdata_list.append(handler.read_report())
        used_options.update(handler.get_option_names())

    if options.json_tracefile or options.cobertura_tracefile:
        if options.json_tracefile:
            __read_report(JsonHandler)
        if options.cobertura_tracefile:
            __read_report(CoberturaHandler)
    elif options.llvm_profdata_cmd:
        __read_report(LlvmHandler)
    else:
        __read_report(GcovHandler)

    covdata = covdata_list[0]
    if len(covdata_list) > 1:
        for item in covdata_list[1:]:
            covdata.merge(item, get_merge_mode_from_options(options))

    # Check if the diff information is available for all files, or for none of the files.
    # Otherwise, the report generation is not possible.
    if (
        len(
            {
                filecov.is_compare_info_available()
                for filecov in covdata.filecov(recurse=True)
            }
        )
        == 2  # noqa: PLR2004
    ):
        msg = "Some files have diff information, while others do not."
        raise SanityCheckError(msg)

    if options.include_search_filter:
        for search_path in options.search_paths:
            LOGGER.debug("Search for included files in %s", search_path)
            for fname in search_file(
                lambda fname: any(
                    f.match(fname) for f in options.include_search_filter
                ),
                search_path,
                exclude_directory=options.exclude_directory,
            ):
                # Return if the filename does not match the filter
                # Return if the filename matches the exclude pattern
                if is_file_excluded(
                    "source file", fname, options.include_filter, options.exclude_filter
                ):
                    continue

                filecov = FileCoverage(Path("option --include"), filename=fname)
                LOGGER.debug("Merge empty coverage data for %s", fname)
                covdata.insert_file_coverage(
                    filecov, get_merge_mode_from_options(options)
                )

    if not covdata:
        LOGGER.warning(
            "All coverage data is filtered out. Please check your paths and filters."
        )

    covdata.update_diff()

    LOGGER.debug("Removing directories with only one child...")
    covdata.collapse_directories_with_single_child()

    if options.merge_lines:
        covdata.merge_lines(options)

    return (covdata, used_options)


def write_reports(covdata: CoverageContainer, options: Options) -> set[str]:
    """Write the reports to the given locations."""
    generators: list[
        tuple[
            list[OutputOrDefault | None],
            BaseHandler,
            str,
            Callable[[], None],
        ]
    ] = []

    if options.clover or options.clover_pretty:
        generators.append(
            (
                [options.clover],
                CloverHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "Clover output skipped - "
                    "consider providing an output file with `--clover=OUTPUT`."
                ),
            )
        )

    if options.cobertura or options.cobertura_pretty:
        generators.append(
            (
                [options.cobertura],
                CoberturaHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "Cobertura output skipped - "
                    "consider providing an output file with `--cobertura=OUTPUT`."
                ),
            )
        )

    if options.coveralls or options.coveralls_pretty:
        generators.append(
            (
                [options.coveralls],
                CoverallsHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "Coveralls output skipped - "
                    "consider providing an output file with `--coveralls=OUTPUT`."
                ),
            )
        )

    if options.csv:
        generators.append(
            (
                [options.csv],
                CsvHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "CSV output skipped - "
                    "consider providing an output file with `--csv=OUTPUT`."
                ),
            )
        )

    if options.html or options.html_details or options.html_nested:
        generators.append(
            (
                [options.html, options.html_details, options.html_nested],
                HtmlHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "HTML output skipped - "
                    "consider providing an output file with `--html=OUTPUT`."
                ),
            )
        )

    if options.jacoco or options.jacoco_pretty:
        generators.append(
            (
                [options.jacoco],
                JaCoCoHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "JaCoCo output skipped - "
                    "consider providing an output file with `--jacoco=OUTPUT`."
                ),
            )
        )

    if options.json or options.json_pretty:
        generators.append(
            (
                [options.json],
                JsonHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "JSON output skipped - "
                    "consider providing an output file with `--json=OUTPUT`."
                ),
            )
        )

    if options.json_summary or options.json_summary_pretty:
        generators.append(
            (
                [options.json_summary],
                JsonHandler(options),
                "write_summary_report",
                lambda: LOGGER.warning(
                    "JSON summary output skipped - "
                    "consider providing an output file with `--json-summary=OUTPUT`."
                ),
            )
        )

    if options.lcov:
        generators.append(
            (
                [options.lcov],
                LcovHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "LCOV output skipped - "
                    "consider providing an output file with `--lcov=OUTPUT`."
                ),
            )
        )

    if options.markdown:
        generators.append(
            (
                [options.markdown],
                MarkdownHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "Markdown output skipped - "
                    "consider providing an output file with `--markdown=OUTPUT`."
                ),
            )
        )

    if options.markdown_summary:
        generators.append(
            (
                [options.markdown_summary],
                MarkdownHandler(options),
                "write_summary_report",
                lambda: LOGGER.warning(
                    "Markdown summary output skipped - "
                    "consider providing an output file with `--markdown-summary=OUTPUT`."
                ),
            )
        )

    if options.sonarqube or options.sonarqube_pretty:
        generators.append(
            (
                [options.sonarqube],
                SonarQubeHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "SonarQube output skipped - "
                    "consider providing an output file with `--sonarqube=OUTPUT`."
                ),
            )
        )

    if options.txt:
        generators.append(
            (
                [options.txt],
                TxtHandler(options),
                "write_report",
                lambda: LOGGER.warning(
                    "Text output skipped - "
                    "consider providing an output file with `--txt=OUTPUT`."
                ),
            )
        )

    writer_errors = []
    reports_were_written = False
    default_output_used = False
    default_output: OutputOrDefault | None = (
        OutputOrDefault(None)
        if options.output is None
        else cast("OutputOrDefault", options.output)
    )

    used_options = set[str]()
    for output_choices, handler, function, on_no_output in generators:
        output = OutputOrDefault.choose(output_choices, default=default_output)
        if output is not None and output is default_output:
            default_output_used = True
            if not output.is_dir:
                default_output = None
        if output is not None:
            try:
                # Clear the properties before calling each writer
                for data in covdata.traverse():
                    data.properties.clear()
                getattr(handler, function)(covdata, output.abspath)
                used_options.update(handler.get_option_names())
            except RuntimeError as e:
                writer_errors.append(str(e))
            reports_were_written = True
        else:
            on_no_output()

    if not reports_were_written:
        output_path = Path("-") if default_output is None else default_output.abspath
        default_output = None
        try:
            handler = TxtHandler(options)
            handler.write_report(covdata, output_path)
            used_options.update(handler.get_option_names())
        except RuntimeError as e:
            writer_errors.append(str(e))

    if (
        default_output is not None
        and default_output.value is not None
        and not default_output_used
    ):
        LOGGER.warning(
            "--output=%s option was provided but not used.", repr(default_output.value)
        )

    if options.txt_summary:
        try:
            handler = TxtHandler(options)
            handler.write_summary_report(covdata, Path("-"))
            used_options.update(handler.get_option_names())
        except RuntimeError as e:
            writer_errors.append(str(e))

    if writer_errors:
        errors_as_string = "\n".join(writer_errors)
        msg = f"Not all output files were written successfully:\n{errors_as_string}"
        raise RuntimeError(msg)

    return used_options
