"""DerivedWeightsStep: derives wgt_wks/wgt_hrs/wgt_hrs_ft from ASECWT."""

import polars as pl

from src.cleaning.base import Step, StepReport
from src.cleaning.context import CleaningContext


class DerivedWeightsStep(Step):
    """Derives three ASECWT-scaled weight columns: `wgt_wks = ASECWT *
    weeks_column`, `wgt_hrs = ASECWT * weeks_column * UHRSWORKLY`, and
    `wgt_hrs_ft = ASECWT * UHRSWORKLY` (no weeks term); `hours_column`
    replaces UHRSWORKLY (D-52: the cleaned `usual_hours`, so 999 cannot
    leak). `weeks_column` defaults to `weeks_worked` (the output of `bridge_weeks_pre_1976`, not
    the raw `WKSWORK1`) so pre-1976 rows get a weight instead of a silent
    null; pass `weeks_column="WKSWORK1"` to skip the bridge deliberately.
    """

    def __init__(
        self,
        name: str,
        weeks_column: str = "weeks_worked",
        hours_column: str = "UHRSWORKLY",
    ) -> None:
        super().__init__(name)
        self.weeks_column = weeks_column
        self.hours_column = hours_column
        self.required_columns = frozenset({"ASECWT", weeks_column, hours_column})
        self.produced_columns = frozenset({"wgt_wks", "wgt_hrs", "wgt_hrs_ft"})

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        n_in = len(df)
        weeks = pl.col(self.weeks_column)
        hours = pl.col(self.hours_column)
        result = df.with_columns(
            (pl.col("ASECWT") * weeks).alias("wgt_wks"),
            (pl.col("ASECWT") * weeks * hours).alias("wgt_hrs"),
            (pl.col("ASECWT") * hours).alias("wgt_hrs_ft"),
        )

        warnings = [
            f"{n} rows have null {c}"
            for c, n in result.select(
                pl.col(["wgt_wks", "wgt_hrs", "wgt_hrs_ft"]).is_null().sum()
            )
            .row(0, named=True)
            .items()
            if n
        ]
        return result, StepReport(
            step_name=self.name, n_in=n_in, n_out=n_in, warnings=warnings
        )
