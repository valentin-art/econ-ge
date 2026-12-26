"""CLI entry point: plan or download the IPUMS extract of a research.

uv run python -m src.jobs.extract_ipums --config cps [--submit]
"""

import click

from src.config.settings import settings
from src.extractors.ipums.ipums_request import load_extract_request
from src.pipelines.ipums_extract_pipeline import (
    extract_ipums_extracts,
    plan_ipums_extract,
)
from src.utils.logging import configure_logging


@click.command()
@click.option(
    "--config", "name", required=True, help="A folder of config/cleaning/ (D-96)."
)
@click.option(
    "--submit",
    is_flag=True,
    help="Download what is missing. Spends the IPUMS extract quota.",
)
def main(name: str, submit: bool) -> None:
    """Print what the extract still lacks; with --submit, download it."""
    configure_logging()
    root = settings.cleaning_config_root
    available = sorted(path.parent.name for path in root.glob("*/extract.yaml"))
    if name not in available:
        raise click.ClickException(f"unknown config {name!r}; available: {available}")

    try:
        request = load_extract_request(root / name / "extract.yaml")
        missing = plan_ipums_extract(request, settings.paths.raw / "ipums")
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc

    click.echo(
        f"{name}: {len(missing)} of {len(request.samples)} sample(s) of "
        f"{request.collection} lack data."
    )
    for sample, plan in missing.items():
        if plan.request_kind == "new_samples":
            click.echo(f"  {sample}: new, all {len(plan.variables)} variables")
        else:
            click.echo(f"  {sample}: add {', '.join(plan.variables)}")

    if not missing:
        return
    if not submit:
        click.echo("Nothing submitted; pass --submit to download.")
        return

    records = extract_ipums_extracts(settings.ipums_api_key, [request])
    click.echo(f"{name}: downloaded {len(records)} extract(s).")


if __name__ == "__main__":
    main()
