"""Tables declared in `config/gold/` (D-100): YAML content in, a SELECT out.

Plain SQL: how the source relation is written is the caller's business (D-103).
"""

from collections import Counter
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")]


class Block(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    weight: Identifier
    include: list[Identifier] = []
    exclude: list[Identifier] = []
    mean: list[Identifier] = []
    mean_log: list[Identifier] = []
    total: bool = False

    def condition(self) -> str:
        """The rows of the block: `include` needs true, `exclude` drops only true
        (D-101); a null or zero weight or a null value leaves the block (D-104)."""
        return " and ".join(
            [f'src."{flag}"' for flag in self.include]
            + [f'src."{flag}" is not true' for flag in self.exclude]
            + [f'src."{self.weight}" != 0']
            + [
                f'src."{column}" is not null'
                for column in dict.fromkeys(self.mean + self.mean_log)
            ]
        )


class Table(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    # None: the rows of the file's `silver` folder
    source: Identifier | None = None
    cells: list[Identifier] = Field(min_length=1)
    blocks: dict[Identifier, Block] = Field(min_length=1)
    rows_from: Identifier | None = None

    def used_columns(self) -> list[str]:
        """The source columns the table reads."""
        result = list(self.cells)
        for block in self.blocks.values():
            result += [block.weight, *block.include, *block.exclude]
            result += block.mean + block.mean_log
        return result

    def flag_columns(self) -> list[str]:
        """The source columns that `include` and `exclude` read."""
        result = []
        for block in self.blocks.values():
            result += block.include + block.exclude
        return result

    def outputs(self) -> list[tuple[str, str]]:
        """(column name, expression) of everything after the cells."""
        result = []
        for name, block in self.blocks.items():
            kept = f"filter (where {block.condition()})"
            weight = f'src."{block.weight}"'
            weight_sum = f"sum({weight}) {kept}"
            for column in block.mean:
                total = f'sum({weight} * src."{column}") {kept}'
                result.append((f"{column}_mean", f"{total}\n    / {weight_sum}"))
            for column in block.mean_log:
                # `filter` does not stop ln from seeing the rows outside the block
                value = f'case when {block.condition()} then src."{column}" end'
                total = f"sum({weight} * ln({value})) {kept}"
                result.append((f"ln_{column}_mean", f"{total}\n    / {weight_sum}"))
            result.append((f"n_obs_{name}", f"count(*) {kept}"))
            sum_name = f"{name}_total" if block.total else f"weight_sum_{name}"
            result.append((sum_name, weight_sum))
        return result

    @model_validator(mode="after")
    def _rows_from_names_a_block(self) -> Self:
        if self.rows_from is not None and self.rows_from not in self.blocks:
            raise ValueError(f"rows_from: no block named {self.rows_from}")
        return self

    @model_validator(mode="after")
    def _output_names_are_unique(self) -> Self:
        names = self.cells + [name for name, _ in self.outputs()]
        # without case: DuckDB renames the second `a` or `A` to `a_1` in silence
        counts = Counter(name.lower() for name in names)
        repeated = sorted({name for name in names if counts[name.lower()] > 1})
        if repeated:
            raise ValueError(f"columns written twice: {', '.join(repeated)}")
        return self


class GoldFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    silver: Identifier
    tables: dict[Identifier, Table] = Field(min_length=1)


def parse_gold_file(content: object, origin: str) -> GoldFile:
    """Raises:
    ValueError: an unknown or missing key or a bad name, with `origin` and the key.
    """
    try:
        return GoldFile.model_validate(content)
    except ValueError as exc:
        raise ValueError(f"{origin}: {exc}") from exc


def select_sql(table: Table, relation: str) -> str:
    """One row per cell in which any block has a row, or the `rows_from` block."""
    # qualified, so a missing column fails by name and is not read as an output alias
    cells = [f'src."{cell}"' for cell in table.cells]
    columns = cells + [f'{expr}\n    as "{name}"' for name, expr in table.outputs()]
    rows = "\n    or ".join(f"({block.condition()})" for block in table.blocks.values())
    sql = (
        "select\n    "
        + ",\n    ".join(columns)
        + f"\nfrom {relation} as src\nwhere\n    {rows}\n"
        + "group by\n    "
        + ",\n    ".join(cells)
        + "\n"
    )
    if table.rows_from is not None:
        # on the cell: the other blocks keep their rows outside this one (D-104)
        condition = table.blocks[table.rows_from].condition()
        sql += f"having\n    count(*) filter (where {condition}) > 0\n"
    return sql
