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

"""GCOVR Cobertura report."""

from glob import glob
from pathlib import Path

from lxml import etree  # nosec # We only write XML files

from ...data_model.container import CoverageContainer
from ...data_model.coverage import (
    BranchCoverage,
    FileCoverage,
    LineCoverage,
)
from ...data_model.merging import MergeOptions, get_merge_mode_from_options
from ...filter import is_file_excluded
from ...logging import LOGGER
from ...options import Options


#
#  Get coverage from already existing gcovr JSON files
#
def read_report(options: Options) -> CoverageContainer:
    """Merge a coverage from multiple reports in the format compatible with Cobertura."""
    covdata = CoverageContainer(options.root_dir)
    if len(options.cobertura_tracefile) == 0:
        return covdata

    datafiles = list[Path]()

    for tracefile_glob in options.cobertura_tracefile:
        root_dir = tracefile_glob.parent
        tracefiles = [
            (root_dir / e)
            for e in sorted(
                glob(  # noqa: PTH207
                    tracefile_glob.name,
                    root_dir=str(root_dir),
                    recursive=True,
                )
            )
        ]
        if not tracefiles:
            msg = (
                "Bad --cobertura-add-tracefile option.\n"
                "\tThe specified file does not exist."
            )
            raise RuntimeError(msg)

        for tracefile in tracefiles:
            if tracefile not in datafiles:
                datafiles.append(tracefile)

    for data_source in datafiles:
        LOGGER.debug("Processing XML file: %s", data_source)

        try:
            root: etree._Element = etree.parse(data_source).getroot()  # nosec # We parse the file given by the user
        except Exception as e:  # noqa: BLE001
            msg = f"Bad --cobertura-add-tracefile option.\n{e}"
            raise RuntimeError(msg) from None

        source_dirs = [
            Path(str(source_elem.text))
            for source_elem in root.iterfind("./sources/source")
        ]
        if not source_dirs:
            msg = f"No source directory defined in file {data_source}"
            raise AssertionError(msg)

        gcovr_file: etree._Element
        for gcovr_file in root.xpath("./packages//class"):  # type: ignore [assignment, union-attr]
            filename_str = gcovr_file.get("filename")
            if filename_str is None:  # pragma: no cover
                LOGGER.warning(
                    "Missing filename attribute in class element at %s:%s",
                    data_source,
                    gcovr_file.sourceline,
                )
                continue

            filename = _get_source_file(source_dirs, filename_str)
            if is_file_excluded(
                "source file", filename, options.include_filter, options.exclude_filter
            ):
                continue

            filecov = FileCoverage(data_source, filename=filename)
            merge_options = get_merge_mode_from_options(options)
            xml_line: etree._Element
            for xml_line in gcovr_file.xpath("./lines//line"):  # type: ignore [assignment, union-attr]
                _insert_line_from_xml(filecov, data_source, merge_options, xml_line)

            covdata.insert_file_coverage(filecov, merge_options)

    return covdata


def _get_source_file(source_dirs: list[Path], filename: str) -> Path:
    """
    Get the path of a file relative to one of the source directories.

    A report can have several source directories (e.g. coverage.py with
    several source packages), use the first one containing the file.
    """
    for source_dir in source_dirs:
        if (source_dir / filename).is_file():
            return source_dir / filename

    return source_dirs[0] / filename


def _insert_line_from_xml(
    filecov: FileCoverage,
    data_sources: Path,
    merge_options: MergeOptions,
    xml_line: etree._Element,
) -> None:
    try:
        lineno = int(xml_line.get("number", ""))
    except Exception:  # pragma: no cover  # noqa: BLE001
        msg = (
            "Bad --cobertura-add-tracefile option.\n"
            f"'number' attribute is required and must be an integer: {etree.tostring(xml_line).decode()}\n"
        )
        raise RuntimeError(msg) from None

    try:
        count = int(xml_line.get("hits", ""))
    except Exception:  # pragma: no cover  # noqa: BLE001
        msg = (
            "Bad --cobertura-add-tracefile option.\n"
            f"'hits' attribute is required and must be an integer: {etree.tostring(xml_line).decode()}\n"
        )
        raise RuntimeError(msg) from None

    # .NET tools (coverlet, dotnet-coverage) write "True"
    is_branch = xml_line.get("branch", "").lower() == "true"
    branch_msg = xml_line.get("condition-coverage")
    linecov = filecov.insert_line_coverage(
        data_sources, merge_options, lineno=lineno, count=count, function_name=None
    )

    if is_branch and branch_msg is not None:
        try:
            [covered, total] = branch_msg[branch_msg.rfind("(") + 1 : -1].split("/")
            for i in range(int(total)):
                _branch_from_json(linecov, data_sources, i, is_covered=i < int(covered))
        except AssertionError as exc:  # pragma: no cover
            LOGGER.warning(
                "Invalid branch information for line %s: %s", linecov.lineno, exc
            )


def _branch_from_json(
    linecov: LineCoverage, data_sources: Path, branchno: int, *, is_covered: bool
) -> BranchCoverage:
    return linecov.insert_branch_coverage(
        data_sources,
        branchno=branchno,
        count=1 if is_covered else 0,
    )
