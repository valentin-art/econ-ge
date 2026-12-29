"""CLI entry point: parse the PSID archives under `PSID_ROOT` into bronze parquet.

No network: the archives are put into `raw/` by hand. Stdout holds no values (D-134). Pass on
stdout only: a Polars panic may write its own text to stderr.
    uv run python -m src.jobs.parse_psid_bronze [--file FAM1968] [--force]
"""

import sys

import click

from src.config.psid_parsing import load_psid_variables
from src.config.settings import PsidRootError, settings
from src.pipelines.psid_bronze_pipeline import build_psid_bronze, unexpected_line


@click.command()
@click.option("--file", "files", multiple=True, help="Only this file (repeatable).")
@click.option("--force", is_flag=True, help="Rebuild unchanged files too.")
def main(files: tuple[str, ...], force: bool) -> None:
    """Build the bronze Parquet and manifest entry of each PSID file."""
    try:
        passed = _run(files, force)
    except click.ClickException:
        raise
    except PsidRootError as error:
        raise click.ClickException(str(error)) from None
    except Exception as error:
        click.echo(unexpected_line("psid", error))
        passed = False
    if not passed:
        sys.exit(1)


def _run(files: tuple[str, ...], force: bool) -> bool:
    """Echo one line per file; True when every file passed."""
    config = settings.parsing_config_root / "psid" / "variables.yaml"
    variables = load_psid_variables(config)
    for file in files:
        if file not in variables:
            raise click.UsageError(f"unknown --file: {file}")
    if files:
        variables = {name: v for name, v in variables.items() if name in files}

    passed = True
    paths = settings.psid
    for line, ok in build_psid_bronze(paths.raw, paths.bronze, variables, force):
        click.echo(line)
        passed = passed and ok
    return passed


if __name__ == "__main__":
    main()
