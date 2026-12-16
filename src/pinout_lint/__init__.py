"""Parse, lint, compare, and export STM32CubeMX pinouts."""

from .parser import IocProject, PinConfig, parse_ioc_file, parse_ioc_text
from .linter import LintIssue, diff_projects, lint_project
from .formatter import (
    render_diff_markdown,
    render_lint_markdown,
    render_pinout_csv,
    render_pinout_markdown,
)

__version__ = '0.1.0'

__all__ = [
    "IocProject",
    "PinConfig",
    "parse_ioc_file",
    "parse_ioc_text",
    "LintIssue",
    "diff_projects",
    "lint_project",
    "render_diff_markdown",
    "render_lint_markdown",
    "render_pinout_csv",
    "render_pinout_markdown",
    "__version__",
]
