"""CLI entry point: build the PSID silver panel from bronze under `PSID_ROOT`.

Stdout holds no values (D-134). Pass on stdout only: a Polars panic may write its own text to
stderr.
    uv run python -m src.jobs.build_psid_panel [--config psid]
"""

import sys

import click

from src.config.settings import PsidRootError, settings
from src.parsers.psid.messages import failure_lines
from src.pipelines.psid_panel_pipeline import NOT_WRITTEN, build_psid_panel


@click.command()
@click.option(
    "--config",
    "name",
    default="psid",
    show_default=True,
    help="A folder psid*/ of config/cleaning/ (D-163).",
)
def main(name: str) -> None:
    """Build the silver Parquet of every PSID wave, their manifest and the report."""
    _check_name(name)
    try:
        passed = _run(name)
    except PsidRootError as error:
        raise click.ClickException(str(error)) from None
    except Exception as error:
        click.echo("\n".join(failure_lines("psid", error, set())))
        # The pipeline catches its own failures, so this one came before any write.
        click.echo(NOT_WRITTEN)
        passed = False
    if not passed:
        sys.exit(1)


def _check_name(name: str) -> None:
    """Only an existing folder passes, so no name can reach a path outside (D-163)."""
    root = settings.cleaning_config_root
    available = sorted(path.parent.name for path in root.glob("psid*/pipeline.yaml"))
    if name not in available:
        raise click.ClickException(
            f"unknown config {name!r}; available: {available}\n"
            "What to do: Use one of these names. For a new PSID research, copy "
            "config/cleaning/psid/ to a folder whose name starts with psid. A CPS "
            "research is built by src.jobs.clean_cps_silver."
        )


def _run(name: str) -> bool:
    """Echo each line; True when everything passed."""
    paths = settings.psid
    lines = build_psid_panel(
        paths.bronze,
        paths.silver(name),
        paths.reports(name),
        settings.parsing_config_root / "psid" / "panel.yaml",
        settings.cleaning_config_root / name / "pipeline.yaml",
    )
    passed = True
    for line, ok in lines:
        click.echo(line)
        passed = passed and ok
    return passed


if __name__ == "__main__":
    main()
