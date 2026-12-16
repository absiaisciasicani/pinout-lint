# pinout-lint

Audit, document, and compare STM32CubeMX pinouts from the command line or Python.

`pinout-lint` turns STM32CubeMX `.ioc` files into readable pinout tables, lint reports, and change summaries. It requires Python 3.9 or later and has no third-party runtime dependencies.

## Why pinout-lint?

A pin assignment can change in CubeMX long before anyone remembers to update the README. In a pull request, that same change can be difficult to spot among unrelated configuration edits.

For maintainers of open-source STM32 boards, firmware, and embedded libraries, `pinout-lint` makes three routine tasks easier:

- **Keep documentation current.** Generate a Markdown pinout table directly from the project's `.ioc` file.
- **Catch configuration mistakes early.** Audit pin assignments locally or in CI, with an optional strict mode that treats warnings as failures.
- **Review hardware-facing changes.** Compare two project revisions and give reviewers a focused pinout report alongside the raw Git diff.

## Features

| Command | Purpose | Output formats |
| --- | --- | --- |
| `lint` | Audit a CubeMX project | Markdown, JSON |
| `export` | Generate a pinout table or export project data | Markdown, CSV, JSON |
| `diff` | Compare the pinouts of two project revisions | Markdown, JSON |

All three commands write to standard output by default. The `export` and `diff` commands also support writing directly to a UTF-8 file.

The Python API exposes the parser, linter, comparison functions, and report formatters for use in custom documentation and automation workflows.

## Installation

**Requirements:** Python 3.9 or later and pip.

From the root of a checkout of this repository, run:

```sh
python -m pip install .
```

Verify the installation:

```sh
pinout-lint --help
```

For development, install the package in editable mode with the test dependencies:

```sh
python -m pip install -e ".[dev]"
python -m pytest
```

## Quick start

The examples below use `board.ioc` as the CubeMX project file. Substitute the filename used by your project.

```sh
# Audit the current configuration
pinout-lint lint board.ioc

# Generate a Markdown pinout table
pinout-lint export board.ioc --output PINOUT.md

# Compare an earlier revision with the current configuration
pinout-lint diff previous.ioc board.ioc
```

## Command-line usage

### Audit a pinout

```sh
pinout-lint lint board.ioc
```

By default, lint errors cause a nonzero exit status. Warnings are reported without failing the command.

Use `--strict` to make warnings fail the check as well:

```sh
pinout-lint lint board.ioc --strict
```

For a machine-readable report, use `--json`:

```sh
pinout-lint lint board.ioc --strict --json > lint-report.json
```

The JSON report contains an array of lint issues. The output format does not change the failure criteria.

### Generate pinout documentation

Markdown is the default export format:

```sh
pinout-lint export board.ioc
```

To maintain a dedicated pinout document, generate it directly from CubeMX configuration:

```sh
pinout-lint export board.ioc --format md --output PINOUT.md
```

Link the generated document from your README:

```md
See the [board pinout](PINOUT.md) for the current pin assignments.
```

Alternatively, copy the generated Markdown table into the relevant section of your README. The `--output` option replaces the contents of the destination file, so use a separate file when your README contains other documentation.

Export CSV for a spreadsheet or JSON for downstream tooling:

```sh
pinout-lint export board.ioc --format csv --output pinout.csv
pinout-lint export board.ioc --format json --output project.json
```

The JSON export contains the parsed project data.

### Review pinout changes

Pass the older project first and the newer project second:

```sh
pinout-lint diff previous.ioc board.ioc
```

To compare the working copy with the version on a Git branch named `main`, run these commands from the repository root:

```sh
git show main:board.ioc > previous.ioc
pinout-lint diff previous.ioc board.ioc --output pinout-diff.md
```

Include the Markdown report in a pull request to help reviewers assess the pinout changes. For automated processing, generate JSON instead:

```sh
pinout-lint diff previous.ioc board.ioc --json --output pinout-diff.json
```

A successful comparison exits with status `0` even when differences are found. Teams that need to block particular changes can evaluate the JSON report in a separate CI step.

### Exit status

| Status | Meaning |
| --- | --- |
| `0` | The command completed successfully and any applicable lint checks passed. |
| `1` | Lint found errors, strict mode found warnings, or the command encountered a file or value error. |
| `2` | The command-line arguments were invalid. |

Use `pinout-lint <command> --help` to inspect the options for an individual command.

## Python API

Use the public `pinout_lint` package to integrate pinout checks into a build script or documentation generator.

```python
from pathlib import Path

from pinout_lint import (
    diff_projects,
    lint_project,
    parse_ioc_file,
    render_diff_markdown,
    render_lint_markdown,
    render_pinout_markdown,
)

previous = parse_ioc_file(Path("previous.ioc"))
current = parse_ioc_file(Path("board.ioc"))

# Audit the current configuration.
issues = lint_project(current)
print(render_lint_markdown(issues))

# Generate documentation from the same parsed project.
Path("PINOUT.md").write_text(
    render_pinout_markdown(current),
    encoding="utf-8",
)

# Summarize changes between revisions.
changes = diff_projects(previous, current)
print(render_diff_markdown(changes))

# Apply the default CLI failure policy.
if any(issue.severity == "error" for issue in issues):
    raise SystemExit(1)
```

Use `parse_ioc_text()` when the configuration is already available as a string, or `render_pinout_csv()` when generating spreadsheet-compatible output.

## GitHub Actions

The following workflow audits `board.ioc` in strict mode, checks that the committed `PINOUT.md` is current, and publishes a pinout comparison in the pull request workflow summary.

This example assumes that the repository contains the `pinout-lint` Python package, `board.ioc`, and a tracked `PINOUT.md` at its root. For a separate firmware repository, replace the installation step with the package source or distribution used by your project.

Save the workflow as `.github/workflows/pinout.yml`:

```yaml
name: Pinout checks

on:
  push:
  pull_request:

permissions:
  contents: read

jobs:
  pinout:
    runs-on: ubuntu-latest
    steps:
      - name: Check out repository
        uses: actions/checkout@v4
        with:
          fetch-depth: 0
          ref: ${{ github.event.pull_request.head.sha || github.sha }}

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: Install pinout-lint
        run: python -m pip install .

      - name: Summarize pinout changes
        if: github.event_name == 'pull_request'
        env:
          BASE_SHA: ${{ github.event.pull_request.base.sha }}
        run: |
          if git cat-file -e "${BASE_SHA}:board.ioc" 2>/dev/null; then
            git show "${BASE_SHA}:board.ioc" > "$RUNNER_TEMP/previous.ioc"
            pinout-lint diff "$RUNNER_TEMP/previous.ioc" board.ioc >> "$GITHUB_STEP_SUMMARY"
          else
            echo 'No board.ioc found in the base revision. Skipping comparison.' >> "$GITHUB_STEP_SUMMARY"
          fi

      - name: Audit pin assignments
        run: pinout-lint lint board.ioc --strict

      - name: Check generated documentation
        run: |
          pinout-lint export board.ioc --output PINOUT.md
          git diff --exit-code -- PINOUT.md
```

Before enabling the documentation check, generate and commit `PINOUT.md`. Whenever the pinout changes, regenerate the file and include it in the same pull request as the `.ioc` update.

If your project allows warnings, remove `--strict` from the audit step.

## Scope

`pinout-lint` analyzes the configuration recorded in STM32CubeMX `.ioc` files. A passing report cannot establish that the configuration matches the physical board, its schematic, or the electrical requirements of attached devices. Review hardware-facing changes against the relevant board documentation and MCU datasheet.

## License

`pinout-lint` is released under the [MIT License](https://opensource.org/license/mit).

---

## 中文简介

`pinout-lint` 是一款面向 STM32 开源项目维护者的引脚配置检查工具，支持直接解析 STM32CubeMX `.ioc` 文件。需要 Python 3.9 或更高版本，无第三方运行时依赖。

- **检查配置**：使用 `lint` 发现潜在配置问题，启用 `--strict` 后，警告也会导致检查失败。
- **生成文档**：使用 `export` 导出 Markdown 引脚表、CSV 或 JSON，方便维护 README 和板级文档。
- **审查变更**：使用 `diff` 比较两个版本的引脚配置，帮助审查 Pull Request。

在本仓库根目录执行以下命令即可安装并使用：

```sh
python -m pip install .
pinout-lint lint board.ioc --strict
pinout-lint export board.ioc --output PINOUT.md
pinout-lint diff previous.ioc board.ioc
```

支持 Python API 和 GitHub Actions 集成，采用 MIT 许可证。
