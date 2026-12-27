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
files below in `data/raw/occupations/`. The task scores are for the routineness table, the codes of
`occ1990dd-recode.csv` for both tables, the other files for the task distance.

| Source | Role | sha256 |
|---|---|---|
| `dorn/occ1990dd_task_alm/occ1990dd_task_alm.dta` | abstract, routine and manual task scores from DOT 1977 by `occ1990dd` | `dd03d1c717c5436f8e52f86a6b7d6e6a519b511b71d6d577adfd474e60edf340` |
| `acemoglu_autor_table5/occ1990dd-recode.csv` | the valid `occ1990dd` codes | in `config/cleaning/crosswalks/README.md` |
| `onet_acemoglu_autor/Abilities.txt` | O*NET Abilities by O*NET-SOC occupation | `ecda7b8cbf82c02f08dee137fea547e217de136466b8e6a2d4da052ee268623a` |
| `onet_acemoglu_autor/Work Activities.txt` | O*NET Work Activities by O*NET-SOC occupation | `8c278260cd48d8ddfe84b6f207975b4c861e89a3b068c5f5b786d64568ac8ae3` |
| `onet_acemoglu_autor/soc-census-weights.dta` | SOC 2000 -> 2000 Census code, weights `socwt` | `a7a82fe0a410374d350fb18b631099280135dbc7ca374e3fb975a16a97398f81` |
| `onet_acemoglu_autor/census-2000-1990dd-weights.dta` | employment weight `lswt` of each 2000 Census code | `46f60832bc0236b576f7d543db7c970d086c3a5ee56ffd16393e5b1661207bfa` |
| `dorn/occ2000_occ1990dd/occ2000_occ1990dd.dta` | 2000 Census code -> `occ1990dd` | in `config/cleaning/crosswalks/README.md` |

Cite the task scores: David Autor and David Dorn (2013), "The Growth of Low Skill Service Jobs and
the Polarization of the U.S. Labor Market", American Economic Review 103(5), 1553-1597. The file is
from https://www.ddorn.net/data.htm, as is Dorn's `occ2000_occ1990dd`.

The four files of `onet_acemoglu_autor/` are from the data archive of Acemoglu and Autor,
https://economics.mit.edu/people/faculty/david-h-autor/data-archive. Cite: Daron Acemoglu and David
Autor (2011), "Skills, Tasks and Technologies: Implications for Employment and Earnings", Handbook
of Labor Economics, vol. 4B. The O*NET scores are from the O*NET database of the U.S. Department of
Labor.

### `occ1990dd_tasks.parquet`

One row per `occ1990dd` code.

| Column | Type | Meaning |
|---|---|---|
| `occ1990dd` | Int16 | occupation code |
| `task_abstract`, `task_routine`, `task_manual` | Float64 | scores as published |
| `floored_abstract`, `floored_manual` | Boolean | the score is below the floor, so `rti` uses the floor |
| `rti` | Float64 | ln(routine) - ln(manual) - ln(abstract), manual and abstract after the floor (D-114); not standardized |

### `occ1990dd_task_distance.parquet`

All ordered pairs of the `occ1990dd` codes.

| Column | Type | Meaning |
|---|---|---|
| `occ1990dd_from`, `occ1990dd_to` | Int16 | occupation codes |
| `task_distance` | Float64 | (1 - cosine) / 2 of the two task vectors, in [0, 1], 0 for a code with itself; null if either code lacks a feature |

**Features (D-124).** The vector of an occupation is the scores on the scale `onet_scale` (`IM`,
importance) of the files named by `task_domains`, one feature per `Element ID`: 52 Abilities and
41 Work Activities. "Recommend Suppress" is ignored.

**Mapping (D-124).** Each step is a weighted mean over the units that have the feature.

1. O*NET-SOC (`11-1011.00`) to six-digit SOC (`111011`): detailed codes weighted equally.
2. SOC to 2000 Census code: `socwt` of `soc-census-weights.dta`.
3. 2000 Census code to `occ1990dd`: Dorn's `occ2000_occ1990dd` (cleaned as for the code tables,
   D-122), weighted by `lswt`. Codes without a target are dropped and logged.

The archive's own `occ1990dd` column is not read: Dorn's table replaces its mapping, which differs
in 7 of 471 codes (2.4% of the weight) and sends, among others, air traffic controllers (227) and
three groups of supervisors (303, 503, 803) to 22, "managers n.e.c.". The employment weights are
the archive's own.

**Formula (D-114).** Over the codes with all features, each feature is standardized without weights
(z = (x - mean) / sd). The distance of codes a and b is (1 - z_a'z_b / (|z_a| |z_b|)) / 2.

**Null codes.** On the archive's files 328 of 330 codes have all features. 349 (other telecom
operators) and 415 (supervisors of guards) are null, the diagonal included: their only SOC is a
residual one that O*NET does not score. The log event `occupation_onet_missing` lists such codes.

### The floor (D-125)

Some manual and abstract scores are zero, which has no logarithm. Following Autor and Dorn (2013,
footnote 27), the floor of each of the two indices is the smallest score at which the cumulative
employment share, over codes sorted by that score, reaches `floor_percentile`; lower scores are
raised to it. Employment is the weighted employed of CPS `floor_year` (`OCC`, `ASECWT`) with an
`occ1990dd`, in place of the 1980 Census of the paper. Codes without employment that year are
raised too. `routine` is not floored.

A very low manual floor gives the floored codes a very high `rti` from the manual term alone;
`floored_manual` marks them.
