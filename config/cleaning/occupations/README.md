# Occupation settings

Settings of the occupation table jobs; not a research folder. `crosswalk.yaml` belongs to the code
tables (`config/cleaning/crosswalks/README.md`), `tasks.yaml` to the task tables below.

## Task tables

```bash
uv run python -m src.jobs.build_occupation_tasks
```

It writes to `data/silver/occupations/` (D-128). The tables stay out of git: `data/` is ignored, and
the source files state no licence (D-121).

It needs `silver/cps/<floor_year>.parquet` (`uv run python -m src.jobs.clean_cps_silver`) and the
files below in `data/raw/occupations/`.

| Source | Role | sha256 |
|---|---|---|
| `dorn/occ1990dd_task_alm/occ1990dd_task_alm.dta` | abstract, routine and manual task scores from DOT 1977 by `occ1990dd` | `dd03d1c717c5436f8e52f86a6b7d6e6a519b511b71d6d577adfd474e60edf340` |
| `acemoglu_autor_table5/occ1990dd-recode.csv` | the valid `occ1990dd` codes | in `config/cleaning/crosswalks/README.md` |

Cite the task scores: David Autor and David Dorn (2013), "The Growth of Low Skill Service Jobs and
the Polarization of the U.S. Labor Market", American Economic Review 103(5), 1553-1597. The file is
from https://www.ddorn.net/data.htm.

### `occ1990dd_tasks.parquet`

One row per `occ1990dd` code.

| Column | Type | Meaning |
|---|---|---|
| `occ1990dd` | Int16 | occupation code |
| `task_abstract`, `task_routine`, `task_manual` | Float64 | scores as published |
| `floored_abstract`, `floored_manual` | Boolean | the score is below the floor, so `rti` uses the floor |
| `rti` | Float64 | ln(routine) - ln(manual) - ln(abstract), manual and abstract after the floor (D-114); not standardized |

### The floor (D-125)

Some manual and abstract scores are zero, which has no logarithm. Following Autor and Dorn (2013,
footnote 27), the floor of each of the two indices is the smallest score at which the cumulative
employment share, over codes sorted by that score, reaches `floor_percentile`; lower scores are
raised to it. Employment is the weighted employed of CPS `floor_year` (`OCC`, `ASECWT`) with an
`occ1990dd`, in place of the 1980 Census of the paper. Codes without employment that year are
raised too. `routine` is not floored.

A very low manual floor gives the floored codes a very high `rti` from the manual term alone;
`floored_manual` marks them.
