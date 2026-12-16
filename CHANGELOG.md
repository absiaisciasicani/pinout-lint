# Changelog

All notable changes to `pinout-lint` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.1.0]

Initial release.

### Added

- Parser for STM32CubeMX `.ioc` project files.
- `lint` command to audit pin assignments and generate Markdown or JSON reports. The `--strict` option treats warnings as failures.
- `export` command to generate Markdown and CSV pinout tables or export parsed project data as JSON.
- `diff` command to compare pin assignments between two project revisions and report changes in Markdown or JSON.
- `--output` option for `export` and `diff` to write reports directly to UTF-8 files.
- Python API for parsing projects, linting pin assignments, comparing pinouts, and formatting reports.
- Support for Python 3.9 and later with no third-party runtime dependencies.
