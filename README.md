# SysIdentPy Docs Validation

External validation harness for executable SysIdentPy Markdown documentation.

This repository is intentionally separate from the main SysIdentPy repository so
the library stays focused on source code and rendered documentation while this
project owns release-time executable docs checks.

## Usage

From this repository, with the SysIdentPy repository checked out as a sibling:

```bash
uv run sysidentpy-docs-check lint --repo ../sysidentpy
uv run sysidentpy-docs-check inventory --repo ../sysidentpy
uv run sysidentpy-docs-check run --repo ../sysidentpy --profile smoke
uv run sysidentpy-docs-check run --repo ../sysidentpy --profile full
uv run sysidentpy-docs-check run --repo ../sysidentpy --profile smoke --installed-package
```

The manifest in `examples.yml` classifies every canonical English Markdown page
that contains Python blocks. New canonical Python blocks must be added to the
manifest so they cannot pass unnoticed.

## Release workflow

Before publishing SysIdentPy, build and install the wheel in a clean environment,
then run at least the smoke profile with `--installed-package`. After publishing,
install `sysidentpy==<version>` from PyPI and run the smoke profile again.
