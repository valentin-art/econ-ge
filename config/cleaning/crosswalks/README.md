# Crosswalk tables

The committed tables are ours, by the decision each step in `pipeline.yaml` names;
`cps_occ_coarse_group.csv` and `cps_occly_coarse_group.csv` give the groups of the coarse occupation
codes of 1962-67 (D-119).

## Built occupation tables

Git ignores both: their sources state no licence (D-121).

- `cps_occ1990dd.csv`: CPS occupation code by survey-year range to `occ1990dd`, 1968-2025, with
  `route` and `ambiguous_routes`.
- `occ1990dd_group.csv`: `occ1990dd` to the five occupation categories (1-5).

```bash
uv run python -m src.jobs.build_occupation_crosswalk
```

It needs the files below in `data/raw/occupations/` and CPS bronze for 1968-2025.

| Source | Role |
|---|---|
| `dorn/occ{1960,1970,1980,1990,2000,2010}_occ1990dd/*.dta` | codes of 1968-70, 1971-82, 1983-91, 1992-2002, 2003-10 (Dorn's code x 10) and 2011-19 |
| `acemoglu_autor_table5/occ1990dd-recode.csv` | the valid `occ1990dd` codes and their groups |

Cite: David Autor and David Dorn (2013), "The Growth of Low Skill Service Jobs and the Polarization
of the U.S. Labor Market", American Economic Review 103(5), 1553-1597. Groups follow Acemoglu and
Autor (2011).

Rules:

- Dorn's target 874 is read as 873 (D-122).
- Codes of the data missing in 2003-10 and 2011-19 go through `OCC90LY` and the 1990 file
  (`route` = `occ90ly_fill`, D-117).
- 2020-25 codes go through `OCC10LY` and the 2011-19 rows, filled ones included (`route` =
  `occ10ly`). Codes left without a row are logged by the job.
- Known gaps: codes 659, 775 (1971-82) and 994 (1968-82), about 30 people in all, are in no table
  and stay without an occupation.
- `ambiguous_routes` is true if the `OCC90LY` route gives another `occ1990dd`. False means only "no
  disagreement found", and its level is not comparable across classifications (D-118).

## sha256 of the sources

Paths under `data/raw/occupations/`.

| File | sha256 |
|---|---|
| `dorn/occ1960_occ1990dd/occ1960_occ1990dd.dta` | `5c349c20e7a10f9baa7a9a93257aa818ef7131d055d3e29e3eec6c8d09529161` |
| `dorn/occ1970_occ1990dd/occ1970_occ1990dd.dta` | `8e1afb1d13d4f5410ed33d6889566b300222ef08ddaaf9568192754d6126988c` |
| `dorn/occ1980_occ1990dd/occ1980_occ1990dd.dta` | `75df088dc987dc37ab510114d4281042f2c9c93d9deb00de29a4dec5de153400` |
| `dorn/occ1990_occ1990dd/occ1990_occ1990dd.dta` | `96d2e5803be8456ca376669c615a09f796b2f989aa5b60a87c6956630bf3dee2` |
| `dorn/occ2000_occ1990dd/occ2000_occ1990dd.dta` | `eda5fc8b99bf0b6cb8e3096cfe225c6daf45f7ed28da86fb239bdb23f2e855ff` |
| `dorn/occ2010_occ1990dd/occ2010_occ1990dd.dta` | `7d6069da24344a294702650ddb8039bb8a845dbbeeb488a1f8b309d840d12a76` |
| `acemoglu_autor_table5/occ1990dd-recode.csv` | `1351c7bae9dc12808542c509dcafecfcfdc3a1974fd020d50a0329a12d7d6589` |
