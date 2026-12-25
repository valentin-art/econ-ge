"""DerivedWeightsStep: derives wgt_wks/wgt_hrs/wgt_hrs_ft from weight."""

import polars as pl

from src.cleaning.base import Step, StepReport
from src.cleaning.context import CleaningContext


class DerivedWeightsStep(Step):
    """`wgt_wks = weight * weeks`, `wgt_hrs = weight * weeks * hours`,
    `wgt_hrs_ft = weight * hours` (D-32, D-71); a null input gives a null weight and
    a warning (D-52).
    """

    def __init__(
        self,
        name: str,
        weeks_column: str = "weeks_worked",
        hours_column: str = "usual_hours",
    ) -> None:
        super().__init__(name)
        self.weeks_column = weeks_column
        self.hours_column = hours_column
        self.required_columns = frozenset({"weight", weeks_column, hours_column})
        self.produced_columns = frozenset({"wgt_wks", "wgt_hrs", "wgt_hrs_ft"})

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        n_in = len(df)
        weeks = pl.col(self.weeks_column)
        hours = pl.col(self.hours_column)
        result = df.with_columns(
            (pl.col("weight") * weeks).alias("wgt_wks"),
            (pl.col("weight") * weeks * hours).alias("wgt_hrs"),
            (pl.col("weight") * hours).alias("wgt_hrs_ft"),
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
