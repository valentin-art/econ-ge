# Crosswalk tables

The committed tables are ours, by the decision each step in `pipeline.yaml` names;
`cps_occ_coarse_group.csv` and `cps_occly_coarse_group.csv` give the groups of the coarse occupation
codes of 1962-67 (D-119).

## Built occupation tables

Git ignores both: their sources state no licence (D-121).

- `cps_occ1990dd.csv`: CPS occupation code by survey-year range to `occ1990dd`, 1968-2025, with
  `route`, the flags `ambiguous_routes`, `ambiguous_census2018`, `ambiguous_tp59`, `ambiguous_any`
  and `tp59_other_share`.
- `occ1990dd_group.csv`: `occ1990dd` to the five occupation categories (1-5).

```bash
uv run python -m src.jobs.build_occupation_crosswalk
```

It needs the files below in `data/raw/occupations/`, CPS bronze for 1968-2025 and two local files
in `data/reference/occupations/`. The threshold of `tp59` is in
`config/cleaning/occupations/crosswalk.yaml`.

| Source | Role |
|---|---|
| `dorn/occ{1960,1970,1980,1990,2000,2010}_occ1990dd/*.dta` | codes of 1968-70, 1971-82, 1983-91, 1992-2002, 2003-10 (Dorn's code x 10) and 2011-19 |
| `acemoglu_autor_table5/occ1990dd-recode.csv` | the valid `occ1990dd` codes and their groups |

| File in `data/reference/occupations/` | Role |
|---|---|
| `tp59_table1.csv` | 1970 categories by 1980 code, for `tp59`; made by `uv run python -m src.jobs.extract_tp59` from the words of `census/tp59.pdf` |
| `tp59_corrections.csv` | 47 categories that the scan spoils, typed from the page images; `extract_tp59` reads it, and without it these are missing from `tp59_table1.csv` |
| `occ2010_occ2018.csv` | `occ2010,occ2018`, one row per pair, for `census2018`; exported by hand |

The words come from `pdftotext -bbox -f 15 -l 45 tp59.pdf tp59_table1.bbox.html`, run in
`data/raw/occupations/census/`. Most corrections carry counts without percents, so only their count
sums are checked. The label 513 is a misread 613 that passes the sums; no CPS row has it, and the
right category comes from the corrections.

The pairs of `occ2010_occ2018.csv` come from `census/2018-occupation-code-list-and-crosswalk.xlsx`: the unchanged codes of
the sheet "2010 to 2018 Crosswalk" plus the sheet "Occ Code Changes", where a blank old code
continues a split and a blank new code continues a merge. Not from the row order of the crosswalk
sheet, which lists new codes away from their origin.

Cite: David Autor and David Dorn (2013), "The Growth of Low Skill Service Jobs and the Polarization
of the U.S. Labor Market", American Economic Review 103(5), 1553-1597. Groups follow Acemoglu and
Autor (2011).

The rules, the categories and the criteria of ambiguity are in
[occupations.md](../../../docs/methodology/occupations.md#part-1-codes-and-categories). Values of `route`: `dorn`, `occ90ly_fill` (2003-10 and
2011-19, through `OCC90LY`), `occ10ly` (2020-25). The job logs the codes left without a row.
`tp59_other_share`, 1971-82 only, is the share that `tp59_min_share` is compared with; it is null for a
category without a target or not extracted. `ambiguous_any` is null if all flags are.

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
| `census/2018-occupation-code-list-and-crosswalk.xlsx` | `fca2818d691c32777a4cd733a9ab77c8c5bd47adcacd7ac3aa149bebd45b5f7f` |
| `census/tp59.pdf` | `2160d33834d50eeb1fc802840acc1273d30fce4da912bed196158ce170a970fb` |

Made by hand, in `data/reference/occupations/`:

| File | sha256 |
|---|---|
| `tp59_corrections.csv` | `0c3d4942a940c1e2b744e279f86fbf2fab62178522ec6f338e8cdadf05682473` |
| `occ2010_occ2018.csv` | `f1b5dcf4c4d648f7418dedfaf6b3a9221a4d814ee7d3dc3a4f1f7531e26006a1` |
