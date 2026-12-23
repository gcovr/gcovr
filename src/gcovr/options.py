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

"""GCOVR option handling."""

from __future__ import annotations

import argparse
import os
import platform
import re
from abc import abstractmethod
from argparse import ArgumentParser, ArgumentTypeError, Namespace
from dataclasses import dataclass
from glob import glob
from pathlib import Path
from typing import Any, Callable

from .filter import AbsoluteFilter, Filter, RelativeFilter
from .logging import LOGGER
from .utils import relpath


def check_percentage(value: str) -> float:
    r"""Check that the percentage is within a reasonable range and if so return it."""
    # strip trailing percent sign if present, useful for config files
    value = value.removesuffix("%")

    try:
        x = float(value)
        if not (0.0 <= x <= 100.0):  # noqa: PLR2004
            raise ValueError
    except ValueError:
        msg = f"{value} not in range [0.0, 100.0]"
        raise ArgumentTypeError(msg) from None
    return x


def check_input_file(value: str, basedir: Path | None = None) -> Path:
    r"""Check that the input file is present. Return the full path."""
    if basedir is None:
        basedir = Path.cwd()

    path_value = Path(value)
    if not path_value.is_absolute():
        path_value = basedir / value

    if not path_value.is_file():
        msg = f"Should be a file that already exists: {path_value}"
        raise ArgumentTypeError(msg) from None

    return path_value


def relative_path(value: str, basedir: Path | None = None) -> Path:
    r"""Make a relative path to basedir or cwd."""
    if not value:
        msg = "Should not be set to an empty string."
        raise ArgumentTypeError(msg) from None

    if basedir is None:
        basedir = Path.cwd()

    path_value = Path(value)
    if not path_value.is_absolute():
        path_value = basedir / value

    return relpath(path_value, Path.cwd())


@dataclass(frozen=True)
class TracefilePattern:
    """A tracefile glob relative to the directory containing the config file."""

    pattern: str
    basedir: Path

    def __str__(self) -> str:
        """Show the full pattern in error messages."""
        return str(self.basedir / self.pattern)


def expand_tracefiles(value: str | Path | TracefilePattern) -> list[Path]:
    """Expand wildcards in the pattern, keeping the config directory literal."""
    if isinstance(value, TracefilePattern):
        basedir, pattern = value.basedir, value.pattern
    else:
        basedir, pattern = Path(), str(value)
    matches = glob(pattern, root_dir=basedir, recursive=True)  # noqa: PTH207
    return [basedir / match for match in sorted(matches)]


class FilterOption:
    """Argparse type for filter options."""

    def __init__(self, regex: str, path_context: Path | None = None) -> None:
        """Initialize the FilterOption instance."""
        self.regex = regex
        self.path_context = Path.cwd() if path_context is None else path_context

    def build_filter(self) -> Filter:
        """Return the filter object depending on the given RegEx."""
        # Try to detect unintended backslashes and warn.
        # Later, the regex engine may or may not raise a syntax error.
        # An unintended backslash is a literal backslash r"\\",
        # or a regex escape that doesn't exist.
        (suggestion, bs_count) = re.subn(
            r"\\\\|\\(?=[^\WabfnrtuUvx0-9AbBdDsSwWZ])", "/", self.regex
        )
        if bs_count:
            LOGGER.warning(
                "Filters must use forward slashes as path separators, your filter >>%s<<.",
                self.regex,
            )
            LOGGER.warning("Did you mean >>%s<<?", suggestion)

        if self.regex.startswith("/") or (
            (platform.system() == "Windows") and re.match(r"^[A-Za-z]:/", self.regex)
        ):
            return AbsoluteFilter(self.regex)

        return RelativeFilter(self.path_context, self.regex)


class NonEmptyFilterOption(FilterOption):
    """Argparse type to check filters."""

    def __init__(self, regex: str, path_context: Path | None = None) -> None:
        """Initialize the NonEmptyFilterOption instance."""
        if not regex:
            msg = "filter cannot be empty"
            raise ArgumentTypeError(msg)
        super().__init__(regex, path_context)


class OutputOrDefault:
    """
    An output path that may be empty.

    - ``None``: the option is not set
    - ``OutputOrDefault(None)``: fall back to some default value
    - ``OutputOrDefault(path)``: use that path
    """

    def __init__(self, value: str | None, basedir: Path | None = None) -> None:
        """Initialize the OutputOrDefault instance."""
        self.value = value
        self.abspath = self._check_output_and_make_abspath(
            Path.cwd() if basedir is None else basedir
        )

    def __repr__(self) -> str:
        """Get a string representation of the OutputOrDefault instance."""
        name = self.__class__.__name__
        value = self.value
        return f"{name}({value!r})"

    def _check_output_and_make_abspath(self, basedir: Path) -> Path:
        r"""Check if the output file can be created."""
        if self.value in (None, "-"):
            self.is_dir = False
            path_value = Path("-")
        else:
            # Replace / and \ with the os path separator.
            value = self.value.replace("\\", os.sep).replace("/", os.sep)
            # Save if it is a directory
            path_value = Path(value)
            if not path_value.is_absolute():
                path_value = basedir / path_value
            self.is_dir = value.endswith(os.sep) or path_value.is_dir()
            value = str(path_value)

            if self.is_dir:
                if not path_value.is_dir():
                    try:
                        path_value.mkdir()
                    except OSError as e:
                        msg = f"Could not create output directory {path_value}: {e.strerror}"
                        raise ArgumentTypeError(msg) from None
            else:
                try:
                    path_value.write_bytes(b"")
                except OSError as e:
                    msg = f"Could not create output file {path_value}: {e.strerror}"
                    raise ArgumentTypeError(msg) from None
                if path_value.is_file():
                    path_value.unlink()

        return path_value

    @classmethod
    def choose(
        cls,
        choices: list[OutputOrDefault | None],
        default: OutputOrDefault | None = None,
    ) -> OutputOrDefault | None:
        """
        Select the first choice that contains a value.

        Examples, chooses a truthy value over None:
        >>> OutputOrDefault.choose([None, OutputOrDefault('42')])
        OutputOrDefault('42')

        Examples, chooses a truthy value over empty value:
        >>> OutputOrDefault.choose([OutputOrDefault(None), OutputOrDefault('x')])
        OutputOrDefault('x')

        Examples, chooses default when given empty list
        >>> OutputOrDefault.choose([], default=OutputOrDefault('default'))
        OutputOrDefault('default')

        Examples, chooses default when only given false values:
        >>> OutputOrDefault.choose(
        ...     [None, OutputOrDefault(None)],
        ...     default=OutputOrDefault('default'))
        OutputOrDefault('default')

        Examples, throws when given other value
        >>> OutputOrDefault.choose([True])
        Traceback (most recent call last):
          ...
        TypeError: ...
        """
        for choice in choices:
            if choice is None:
                continue
            if not isinstance(choice, OutputOrDefault):
                msg = f"expected OutputOrDefault instance, got: {choice}"
                raise TypeError(msg)
            if choice.value is not None:
                return choice
        return default


class Options:
    """Wrapper for holding the configuration."""

    def __init__(self, **kwargs: Any) -> None:
        """Initialize the Options instance."""
        self.__dict__.update(kwargs)

    def get(self, name: str) -> Any:
        """Get option by name."""
        return self.__dict__.get(name)


class GcovrConfigOptionAction(argparse.Action):  # pylint: disable=abstract-method
    """Abstract class for our own actions."""

    @abstractmethod
    def store_config_key(
        self, namespace: dict[str, Any], values: Any, config: str | None
    ) -> None:
        """Store the configuration key in the namespace."""


class GcovrDeprecatedConfigOptionAction(GcovrConfigOptionAction):
    """Argparse action for deprecated options to map on new option with a deprecation warning."""

    def __init__(self, option_strings: list[str], dest: str, **kwargs: Any) -> None:
        """Initialize the deprecated option action."""
        super().__init__(option_strings, dest, **kwargs)

    def __call__(
        self,
        _parser: ArgumentParser,
        namespace: Namespace,
        values: Any,
        option_string: str | None = None,
    ) -> None:
        """Store the values."""
        LOGGER.warning(
            "Deprecated option '%s' used, please use '%s' instead.",
            f"{option_string}{('=' + values) if values else ''}",
            "' and '".join(
                f"{option}{('=' + self.value) if self.value is not None else ''}"
                for option in self.options
            ),
        )
        for dest in self.destinations:
            setattr(namespace, dest, self.value)

    def store_config_key(
        self, namespace: dict[str, Any], values: Any, config: str | None
    ) -> None:
        """Store the configuration key with a deprecation warning."""
        if config is not None:
            if values not in self.config_mapping:
                msg = f"Unknown configuration value {config}={values}."
                raise ArgumentTypeError(msg)
            new_value = self.config_mapping[values]
            LOGGER.warning(
                "Deprecated config key '%s = %s' used, please use '%s' instead.",
                config,
                values,
                "' and '".join(
                    f"{config_key} = {new_value}" for config_key in self.config_keys
                ),
            )
            values = new_value

        for dest in self.destinations:
            namespace[dest] = values


class GcovrConfigOption:
    # pylint: disable=too-many-instance-attributes
    # pylint: disable=too-few-public-methods
    # pylint: disable=redefined-builtin
    r"""
    Represents a single setting for a gcovr runtime parameter.

    Gcovr can be extensively configured through a series of options,
    representing these options as a simple class object allows them to be
    portability re-used in multiple configuration schemes. This is implemented
    in a way similar to how options are defined in argparse. The converter
    keyword argument is expected to return a valid conversion of a string
    value or throw an error.

    Arguments:
        name (str):
            Destination (options object field),
            must be valid Python identifier.
        flags (list of str, optional):
            Any command line flags.

    Keyword Arguments:
        action (str, optional):
            What to do when the option is parsed:
            - store (default): store the option argument
            - store_const: store the const value
            - store_true, store_false: shortcuts for store_const
            - append: append the option argument
            (Compare also the *argparse* documentation.)
        choices (list, optional):
            Value must be one of these after conversion.
        config (str or bool, optional):
            Configuration file key.
            If absent, the first ``--flag`` is used without the leading dashes.
            If explicitly set to False,
            the option cannot be set from a config file.
        const (any, optional):
            Assigned by the "store_const" action.
        const_negate (any, optional):
            Generate a "--no-foo" negation flag with the given "const" value.
        default (any, optional):
            Default value if the option is not found, defaults to None.
        group (str, optional):
            Name of the option group in GCOVR_CONFIG_OPTION_GROUPS.
            Only relevant for documentation purposes.
        help (str):
            Help message.
            Must display well on terminal *and* render as Restructured Text.
            Any named curly-brace placeholders
            are filled in from the option attributes via ``str.format()``.
        metavar (str, optional):
            Name of the value in help messages, defaults to the name.
        nargs (int or '+', '*', '?', optional):
            How often the option may occur.
            Special case for "?": if the option exists but has no value,
            the const value is stored.
        positional (bool, optional):
            Whether this is a positional option, defaults to False.
            A positional argument cannot have flags.
        required (bool, optional):
            Whether this option is required, defaults to False.
        type (function, optional):
            Check and convert the option value, may throw exceptions.

    Constraint: an option must be either have a flag or be positional
    or have a config key, or a combination thereof.

    """

    def __init__(
        self,
        name: str,
        flags: list[str] | None = None,
        *,
        help: str,
        action: str | type[GcovrConfigOptionAction] = "store",
        choices: tuple[int, ...] | tuple[str, ...] | None = None,
        const: Any = None,
        const_negate: Any = None,
        config: str | bool = True,
        default: Any = None,
        group: str | None = None,
        metavar: str | None = None,
        nargs: int | str | None = None,
        positional: bool = False,
        required: bool = False,
        type: Callable[[str], Any] | type[FilterOption] | None = None,
        always_used: bool = False,
    ) -> None:
        """Initialize a GcovrConfigOption instance."""
        if flags is None:
            flags = []

        if flags and positional:
            msg = "Option cannot have flags and be positional"
            raise AssertionError(msg)

        config_keys = _derive_configuration_key(config=config, flags=flags)
        del config

        if not (flags or positional or config_keys):
            msg = "Option must be named, positional, or config argument."
            raise AssertionError(msg)

        negate = list[str]()
        if flags and const_negate is not None:
            negate = [f"--no-{f[2:]}" for f in flags if f.startswith("--")]
            if not negate:
                msg = "Cannot autogenerate negation"
                raise AssertionError(msg)

        if not help:
            msg = "help required"
            raise AssertionError(msg)
        if negate:
            help += f" Negation: {', '.join(negate)}."
        if (flags or positional) and config_keys:
            help += f" Config key(s): {', '.join(config_keys)}."

        # the store_true and store_false actions have hardcoded boolean
        # constants in their definitions so they need switched to the generic
        # store_const in order for the logic here to work correctly.
        if action == "store_true":
            if const is not None:
                msg = "action=store_true and const conflict"
                raise AssertionError(msg)
            if default is not None:
                msg = "action=store_true and default conflict"
                raise AssertionError(msg)
            action = "store_const"
            const = True
            default = False
        elif action == "store_false":
            if const is not None:
                msg = "action=store_false and const conflict"
                raise AssertionError(msg)
            if default is not None:
                msg = "action=store_false and default conflict"
                raise AssertionError(msg)
            action = "store_const"
            const = False
            default = True

        if not (
            action in ("store", "store_const", "append")
            or issubclass(action, GcovrConfigOptionAction)  # type: ignore [arg-type]
        ):
            msg = f"Unknown action {action!r}"
            raise AssertionError(msg)

        self.name = name
        self.flags = flags

        self.action = action
        self.choices = choices
        self.config_keys = config_keys
        self.const = const
        self.const_negate = const_negate
        self.default = default
        self.group = group
        self.help = ""  # assigned later
        self.metavar = metavar
        self.nargs = nargs
        self.negate = negate
        self.positional = positional
        self.required = required
        self.type = type
        self.always_used = always_used

        # format the help
        self.help = help.format(**self.__dict__)

    def __repr__(self) -> str:
        r"""
        Representation of config instance.

        >>> GcovrConfigOption('foo', ['-f', '--foo'], help="foo text.")
        GcovrConfigOption('foo', [-f, --foo], ..., help='foo text. Config key(s): foo.', ...)
        """
        name = self.name
        flags = ", ".join(self.flags)
        kwargs = ", ".join(
            f"{k}={v!r}"
            for k, v in sorted(self.__dict__.items())
            if k not in ("name", "flags")
        )

        return f"GcovrConfigOption({name!r}, [{flags}], {kwargs})"


def _derive_configuration_key(
    *,
    config: str | bool,
    flags: list[str],
) -> list[str] | None:
    if config is True:
        config_keys = [flag.lstrip("-") for flag in flags if flag.startswith("--")]
        if not config_keys:
            msg = "Could not autogenerate config key from {flags!r}."
            raise AssertionError(msg)
        return config_keys
    if config is False:
        return None
    if isinstance(config, str):
        return [config]

    msg = f"Unexpected config entry type {config!r}"
    raise AssertionError(msg)
