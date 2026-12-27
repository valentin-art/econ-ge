# Occupation settings

Settings of the occupation table jobs; not a research folder. `crosswalk.yaml` belongs to the code
tables (`config/cleaning/crosswalks/README.md`), `tasks.yaml` to the task tables below.

## Task tables

```bash
uv run python -m src.jobs.build_occupation_tasks
```

What the measures mean and how they are built: [occupations.md](../../../docs/methodology/occupations.md#part-2-measures-of-an-occupation).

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
| `rti` | Float64 | [routineness](../../../docs/methodology/occupations.md#routineness), not standardized |

### `occ1990dd_task_distance.parquet`

All ordered pairs of the `occ1990dd` codes.

| Column | Type | Meaning |
|---|---|---|
| `occ1990dd_from`, `occ1990dd_to` | Int16 | occupation codes |
| `task_distance` | Float64 | [task distance](../../../docs/methodology/occupations.md#task-distance); null if either code lacks a feature |

Log events: `occupation_soc_dropped`, a SOC absent from `soc-census-weights.dta` (on the files above the
group codes 113040 and 191020, whose detailed codes are in the table); `occupation_onet_missing`, codes
without all features (349 and 415).

### `occ1990dd_entry.parquet`

One row per `occ1990dd` code.

| Column | Type | Meaning |
|---|---|---|
| `occ1990dd` | Int16 | occupation code |
| `required_education` | Float64 | [required education](../../../docs/methodology/occupations.md#entry-requirements), 1 to 12 |
| `job_zone` | Float64 | O*NET Job Zone, 2 to 5 |
| `required_education_filled`, `job_zone_filled` | Boolean | the value is taken from the successor (D-127), not measured for the code |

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

**Reading the files.** `required_education` is `Element ID` 2.D.1 of `education.csv`, `Category` 1-12
weighted by `Data Value`. O*NET gives it on the scale `RL` or `RQ`, never both for one occupation; the
categories mean the same, so both are read. `job_zone` is the `Job Zone` of `job_zones.csv`. A group code
of `occ2018_soc2018.csv` is read as a prefix, its trailing zeros and `X` cut (`11-2030`, `15-124X`,
`13-20XX`, `51-4XXX`); an SOC goes to the code with the longest matching prefix.

**Merged codes** ([rule](../../../docs/methodology/occupations.md#how-onet-311-reaches-the-occupations)). Workers of last year are `WKSWORK2` 1-6; NIU
(0, 9999) and missing `OCC10LY` do not count; a tie goes to the smaller code. Log events:
`occupation_successors`, for each measure and each code without its own score, the successor, its share and
whether the value was filled; `occupation_onet_missing`, codes still without a score (349 in every measure,
473 and 475 in `required_education`, whose SOC 11-9013 has no education data in 31.1).

### `occ1990dd_knowledge_distance.parquet`

All ordered pairs of the `occ1990dd` codes. The same command builds it, from the inputs of `occ1990dd_entry.parquet`.

| Column | Type | Meaning |
|---|---|---|
| `occ1990dd_from`, `occ1990dd_to` | Int16 | occupation codes |
| `knowledge_distance` | Float64 | [knowledge distance](../../../docs/methodology/occupations.md#knowledge-distance); null if either code has no vector |
| `filled` | Boolean | the vector of either code is taken from its successor (D-127); can be true where the distance is null |

The features are the `Element ID`s of `knowledge.csv` on the scale `onet_scale` (33 in 31.1). The log event
`occupation_successors` has the measure `knowledge` here.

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

What is compared: [Checks against other sources](../../../docs/methodology/occupations.md#checks-against-other-sources).

**`rti_onet`** = z(`r_cog` + `r_man`) - z(`nr_cog_anal` + `nr_cog_pers`) - z(`nr_man_phys`), z without weights
over the `occ1990dd` codes. The composites of the 2000 Census codes that have all features of the task
distance are averaged to `occ1990dd` as those features are; the file's own `occ1990dd` is not read.
`offshor` and `nr_man_pers` are not used.

**`dot_distance`.** The formula of `task_distance` over `math`, `dcp`, `sts`, `finger` and `ehf`,
averaged to `occ1990dd` with equal weights by Dorn's 1990 table, cleaned as for the code tables
(D-122). Codes without an `occ1990dd` there are dropped, and the log event
`occupation_occ1990_dropped` names them (633 and 863 on the files above).

**`onet31_distance`.** The formula of `task_distance` over the features of `task_domains` from
O*NET 31.1, mapped and filled by whole vector as the knowledge vectors (D-124, D-127).
