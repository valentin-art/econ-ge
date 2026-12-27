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
`occ1990dd-recode.csv` for every table, the other files for the task distance. The entry
requirements and the knowledge distance have inputs of their own, listed with
`occ1990dd_entry.parquet` below.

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

A SOC absent from `soc-census-weights.dta` is dropped at step 2 and logged (`occupation_soc_dropped`):
on the files above these are the group codes 113040 and 191020. Their own scores are not used;
their detailed codes are in the table, and only 349 and 415 end without a vector.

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

### `occ1990dd_entry.parquet`

How hard it is to enter an occupation (D-126). One row per `occ1990dd` code, levels only.

| Column | Type | Meaning |
|---|---|---|
| `occ1990dd` | Int16 | occupation code |
| `required_education` | Float64 | mean of the 12 O*NET categories of required education, weighted by their frequency; 1 = less than a high school diploma, 12 = post-doctoral training |
| `job_zone` | Float64 | O*NET Job Zone, the preparation needed (education, experience and training on the job), averaged over occupations |
| `required_education_filled`, `job_zone_filled` | Boolean | the value is taken from the successor (D-127), not measured for the code |

The education categories and the zones are ordinal, so their means are an approximation: equal steps
between neighbouring levels are assumed. Job Zone runs from 1 to 5, but 31.1 merges 1 and 2, so it
has four levels, 2 to 5.

It needs `silver/cps/<year>.parquet` for every year 1968-2025,
`config/cleaning/crosswalks/cps_occ1990dd.csv`, `tasks.yaml`, and:

| Source | Role | sha256 |
|---|---|---|
| `data/raw/occupations/db_31_1_csv.zip` | O*NET 31.1: `education.csv`, `job_zones.csv`, `knowledge.csv`, `abilities.csv`, `work_activities.csv` in the folder `db_31_1_csv/` | `34cc83255d3b112094f404470b2b122dee955261c56fed4a5fc7271ec3edb9cf` |
| `data/reference/occupations/occ2018_soc2018.csv` | 2018 SOC codes of each 2018 Census code: `occ2018,soc2018` | `c8d414272948b2e6d9e2d05905be5e474639281dea167b10ed3c8e246855cce1` |

It also needs `data/reference/occupations/occ2010_occ2018.csv`, the 2010 -> 2018 Census code pairs
of the code tables (`config/cleaning/crosswalks/README.md`).

The zip is from https://www.onetcenter.org/dl_files/database/db_31_1_csv.zip. O*NET is licensed CC
BY 4.0 and asks for this attribution:

> O*NET 31.1 Database by the U.S. Department of Labor, Employment and Training Administration
> (USDOL/ETA), used under the CC BY 4.0 license. The data were modified: averaged to occ1990dd
> occupations.

`occ2018_soc2018.csv` is made by hand from the sheet "2018 Census Occ Code List" of
`data/raw/occupations/census/2018-occupation-code-list-and-crosswalk.xlsx` (sha256 in
`config/cleaning/crosswalks/README.md`): the rows with a four-digit Census code, columns "2018
Census Code" (as `occ2018`, an integer) and "2018 SOC Code" (as `soc2018`, as written there),
without the two codes whose SOC is "none" (9830, 9920). It has 568 rows, one per `occ2018`.

**Scores.** `required_education` comes from `Element ID` 2.D.1 of `education.csv`: the mean of
`Category` 1-12 weighted by `Data Value`, the share of each category. O*NET gives it on the scale
`RL` or `RQ`, never both for one occupation; the 12 categories mean the same, so both are read.
`job_zone` is the `Job Zone` of `job_zones.csv`.

**Mapping (D-126).** Each step is a weighted mean over the units that have the score.

1. O*NET-SOC (`11-1011.00`) to six-digit SOC (`11-1011`): detailed codes weighted equally.
2. SOC to 2018 Census code by `occ2018_soc2018.csv`, SOC codes weighted equally. A group code of
   the list is read as a prefix, its trailing zeros and `X` cut (`11-2030`, `15-124X`, `13-20XX`,
   `51-4XXX`); an SOC goes to the code with the longest matching prefix.
3. 2018 Census code to `occ1990dd` by the rows of `cps_occ1990dd.csv` with `start_year` = 2020,
   weighted by the weighted employed of CPS 2020-25 in each 2018 code (`OCC`, `ASECWT`). A code
   without a score or without employment does not count.

**Merged codes (D-127).** A code without a score after step 3, mostly one that the 2018
classification merged away, takes the score of its successor, each measure separately; a code's own
score is never replaced.

1. The successor is the `OCC10LY` with the largest weight (silver `weight`: `ASECWT`, adjusted in
   2014, D-71) among the workers of last year (`WKSWORK2` 1-6) of CPS 1968-2019 with that
   `occ1990dd_ly`. NIU (0, 9999) and missing `OCC10LY` do not count; a tie goes to the smaller
   code.
2. It is used only if it holds at least `successor_min_share` (`tasks.yaml`) of those workers.
3. The value is the mean over the 2018 codes of that 2010 code (`occ2010_occ2018.csv`) that have the
   score, weighted by their employment in 2020-25 as in step 3 above.

This is imputation: in these measures a filled occupation cannot be told from its successor. The log
event `occupation_successors` gives, for each measure and each code without its own score, the
successor, its share and whether the value was filled. A code still without a score is null, with the
flag false; the log event `occupation_onet_missing` lists such codes. On 31.1 these are 349 in every
measure, and 473 and 475 in `required_education` (31.1 has no education data for their SOC 11-9013).

### `occ1990dd_knowledge_distance.parquet`

How far apart the knowledge of two occupations is (D-126). All ordered pairs of the `occ1990dd`
codes. The same command builds it, from the inputs of `occ1990dd_entry.parquet`.

| Column | Type | Meaning |
|---|---|---|
| `occ1990dd_from`, `occ1990dd_to` | Int16 | occupation codes |
| `knowledge_distance` | Float64 | (1 - cosine) / 2 of the two knowledge vectors, in [0, 1], 0 for a code with itself; null if either code has no vector |
| `filled` | Boolean | the vector of either code is taken from its successor (D-127); can be true where the distance is null |

**Features.** The vector of an occupation is the scores on the scale `onet_scale` (`IM`,
importance) of `knowledge.csv`, one feature per `Element ID` (33 in 31.1). They are mapped to
`occ1990dd` as the entry requirements are (steps 1-3 of **Mapping (D-126)**).

**Merged codes (D-127).** The successor is chosen as above, but the vector is filled whole: a code
keeps its own scores only if it has every feature, otherwise all of them come from the successor. If
the successor lacks a feature too, the code is null. The log event `occupation_successors` has the
measure `knowledge` here, and `occupation_onet_missing` lists the null codes.

**Formula (D-114, D-126).** As for `task_distance`. Filled codes enter the mean and sd of the
standardization, so their successors count twice.

## Report: each measure on the other source

```bash
uv run python -m src.jobs.report_occupation_tasks
```

It compares the task measures with the same measures from other sources, writes
`data/outputs/occupations/tasks/correlations.csv` and prints it. It needs the two tables of
`src.jobs.build_occupation_tasks`, the inputs of the task distance and of
`occ1990dd_entry.parquet` (O*NET 31.1 adds `abilities.csv` and `work_activities.csv` of
`db_31_1_csv.zip`), and:

| Source in `data/raw/occupations/` | Role | sha256 |
|---|---|---|
| `dot_alm/dot77-8090.dta` | DOT 1977 variables of Autor, Levy and Murnane (2003) by 1990 Census code (`occ8090`) | `65561fbf5bd32ca145e40a5befc84c754fc489f73623f92f9c594c38089e1536` |
| `onet_acemoglu_autor/onet-task-occ2000.dta` | composites of Acemoglu and Autor (2011) by 2000 Census code | `ced3c6d8e8cf912bc39792c4d1d371f56d00999d9e18e9bdf226c21459688e1e` |
| `dorn/occ1990_occ1990dd/occ1990_occ1990dd.dta` | 1990 Census code -> `occ1990dd` | in `config/cleaning/crosswalks/README.md` |

**Output.** One row per check.

| Column | Type | Meaning |
|---|---|---|
| `measure` | String | the measure that is checked |
| `left` | String | its column in silver |
| `right` | String | the check |
| `n` | Int64 | codes, or unordered pairs of different codes, with both values |
| `correlation` | Float64 | Pearson, unweighted |

| `left` | `right` |
|---|---|
| `rti` | `rti_onet` |
| `task_routine` | `r_cog`, `r_man` |
| `task_abstract` | `nr_cog_anal`, `nr_cog_pers` |
| `task_manual` | `nr_man_phys` |
| `task_distance` | `dot_distance`, `onet31_distance` |

No threshold is applied. The check columns and distances are not stored in silver.

**Composites and `rti_onet` (D-125).** The composites of the 2000 Census codes that have all features
of the task distance are averaged to `occ1990dd` as those features are (step 3 of
**Mapping (D-124)**; the file's own `occ1990dd` is not read). Then `rti_onet` =
z(`r_cog` + `r_man`) - z(`nr_cog_anal` + `nr_cog_pers`) - z(`nr_man_phys`), z without weights over
the `occ1990dd` codes. `offshor` and `nr_man_pers` are not used.

**`dot_distance`.** The formula of `task_distance` over `math`, `dcp`, `sts`, `finger` and `ehf`,
averaged to `occ1990dd` with equal weights by Dorn's 1990 table, cleaned as for the code tables
(D-122). Codes without an `occ1990dd` there are dropped, and the log event
`occupation_occ1990_dropped` names them (633 and 863 on the files above).

**`onet31_distance`.** The formula of `task_distance` over the features of `task_domains` from
O*NET 31.1, mapped and filled by whole vector as the knowledge vectors (D-124, D-127).
