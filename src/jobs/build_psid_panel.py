"""CLI entry point: build the PSID silver panel from bronze under `PSID_ROOT`.

Stdout holds no values (D-134). Pass on stdout only: a Polars panic may write its own text to
stderr.
    uv run python -m src.jobs.build_psid_panel
"""

import sys

import click

from src.config.settings import PsidRootError, settings
from src.parsers.psid.messages import failure_lines
from src.pipelines.psid_panel_pipeline import NOT_WRITTEN, build_psid_panel


@click.command()
def main() -> None:
    """Build the silver Parquet of every PSID wave, their manifest and the report."""
    try:
        passed = _run()
    except PsidRootError as error:
        raise click.ClickException(str(error)) from None
    except Exception as error:
        click.echo("\n".join(failure_lines("psid", error, set())))
        # The pipeline catches its own failures, so this one came before any write.
        click.echo(NOT_WRITTEN)
        passed = False
    if not passed:
        sys.exit(1)


def _run() -> bool:
    """Echo each line; True when everything passed."""
    config = settings.cleaning_config_root / "psid" / "panel.yaml"
    paths = settings.psid
    passed = True
    for line, ok in build_psid_panel(paths.bronze, paths.silver, paths.reports, config):
        click.echo(line)
        passed = passed and ok
    return passed


if __name__ == "__main__":
    main()
