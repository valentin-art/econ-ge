# TICKETS.md

Tickets of the open phases of `implementation-plan.md`. A closed phase moves to
`docs/tickets/EP-n.md`. Mark the checkboxes as work lands; the file is committed with the
phase (D-12).

Ticket format:

```markdown
- [ ] **n.M** *(S | M | L)* Title.
      Files: ...
      Rules:
      - ...
      Tests: ...
      Methodology: unchanged | updated: <config/... files, with the D-n that allows it>
```

After the work: **Done (YYYY-MM-DD):** what was done, assumptions, the hand mutations.

---

## Phase EP-100 — PSID labour supply

Commit prefix: `EP-100`. Branch `EP-100-psid-labour-supply`. Decisions: D-165 (annual hours), D-166 (assigned hours), D-167 (weeks and weekly hours),
D-168 (full-time), D-169 (employment status), D-170 (self-employment), D-171 (limits on hours), D-172 and D-174 (check of the total), D-173 (for whom hours are counted), D-175 (spouses not asked); D-134, D-135 and D-138
for the data. The user makes every commit. Tests are written by the agents (`TESTS=agent`).

Every ticket: no PSID data is opened; tests use synthetic records only. No check or error prints a value or a count. Each ticket updates the
methodology files it touches: `docs/methodology/psid-labour-supply.md`, `psid-panel.md` (options, checks) and `rule-index.md`.
Order: 100.1 first, 100.4 after 100.2, 100.5 after 100.3, 100.6, then 100.7.

- [x] **100.0** *(S)* Recorded the decisions, the phase, its tickets and the methodology.
      Files: DECISIONS.md, implementation-plan.md, TICKETS.md, BACKLOG.md, docs/methodology/

- [x] **100.1** *(M, ~140 lines)* Annual hours of reference persons and spouses.
      Files: `config/parsing/psid/variables.yaml`, `config/parsing/psid/panel.yaml`, `config/cleaning/psid/pipeline.yaml`, `src/config/psid_panel.py`, `src/config/psid_options.py`, `src/cleaning/psid_labor.py` (new), `src/cleaning/psid_panel.py`, `src/schemas/silver/psid_silver.py`, `tests/unit/psid/{test_labor,test_variables,test_panel_config,test_options}.py`, `default_options.py`.
      Rules:
      - Bronze gets **all** variables of the phase, so the user rebuilds it once, with the overtime and extra-job hours that 100.5 reads. `decimals`: weeks of 1994–2023 without 2019.
      - `panel.yaml`: new section `labor` (class `LaborRules`) with `annual_hours.{reference_person,spouse}`, every wave required for both. `add_annual_hours` writes `annual_hours` (Int64, 0–8760): reference persons from their variable, spouses with a `spouse_record` code (D-151) from theirs, all others null. 0 stays 0 (D-165).
      - Above `labor.max_annual_hours` → null. Equal to a code in `labor.wild_codes` (wave → variable → code; here 1994 ER4107 6730, 1996 ER9187 7800) → null. A wild code must name a variable listed under `labor` for that wave.
      - `_prov_annual_hours_missing` (Boolean): true where the person has a source but no value; false for persons without a source. New names go into `LABOR_COLUMNS`, reserved in `check_person`.

      Tests: 0, 1, 5840, 5841, 8760, 8761 and 9999 under both limits; each wild code nulls only its own wave and role; spouse codes 2, 9, 20, 22, 88, 90, 92; null `role`; a missing or non-integer variable fails; option out of range; config gaps. Label test (skipped without local setup files): each listed variable's label fits its measure. The pattern for the individual file is `^1980 EMPL STATUS|^EMPLOYMENT STAT`, which leaves out 1979.
      Methodology: updated: `variables.yaml`, `panel.yaml`, `config/cleaning/psid/pipeline.yaml`, `src/schemas/silver/psid_silver.py` (D-165)
      **Done (2027-01-01):** `annual_hours` and `_prov_annual_hours_missing`, the section `labor` of `panel.yaml`, the option `labor.max_annual_hours`. `variables.yaml` holds all variables of the phase: 685 family and 345 individual names, 32 weeks variables in `decimals`.
      Assumptions: the accuracy of overtime and extra jobs in 1993 is not in bronze, because the accuracy of the total is `unknown` there. Codes of self-employment and of the main-job indicator are checked in 100.4. 16 files instead of 15: three existing test files needed the new columns and option.
      Mutations (each made a test fail): the wild code ignored; the limit fixed at 8,760; every spouse counted, with a record or not; the flag set without a source; the check of all waves removed.

- [x] **100.2** *(M, ~70 lines)* Hours assigned by the PSID.
      Files: `panel.yaml`, `src/config/psid_panel.py`, `src/cleaning/psid_labor.py`, `src/cleaning/psid_panel.py`, `psid_silver.py`, `src/pipelines/psid_panel_pipeline.py`, `src/parsers/psid/messages.py`, `test_labor.py`, `test_panel_config.py`, `test_pipeline.py`.
      Rules:
      - `labor.accuracy.{role}`: wave → list of variables: one in 1968–1984, three in 1985–1992 and 2009–2023, none in 1993–2007. `labor.accuracy_codes`: bands `first`, `last`, `assigned`: 1968 [1, 2, 5]; 1969–1992 [1, 2]; 2009–2023 [1, 2, 3, 4, 5].
      - `_prov_annual_hours` (String): `assigned` if any variable has an assigned code; `reported` if all are 0; otherwise `unknown`. `unknown` in 1993–2007. Null where `annual_hours` is null (D-166).
      - An undocumented or empty code prints the warning `unknown_labor_code` with wave and variable, no value (D-160), with advice text (D-161). `_warnings` now takes the check name.

      Tests: each code per band; one assigned component among three; 5 in 1968 and in 1969; the borders 1984/85, 1992/93, 2007/09; 0 hours stays `reported`; the job still writes silver after the warning.
      Methodology: updated: `panel.yaml`, `psid_silver.py` (D-166)
      **Done (2027-01-01):** `_prov_annual_hours`, the sections `labor.accuracy` and `labor.accuracy_codes` of `panel.yaml`, the warning `unknown_labor_code`. The code lists of every wave were compared with the codebooks.
      Assumptions: the bands hold for both roles, though the 1968 codebook lists code 5 only for the reference person (V48), so a 5 on V54 would be `assigned` without a warning. The warning also covers a family record without hours. A patito field cannot start with `_`, so `psid_silver.py` checks the column among its cross-column rules. `test_messages.py`, `test_panel.py` and `test_panel_job.py` changed too.
      Mutations (each made a test fail): `assigned` only if all parts are; `reported` if any part is 0; 5 left out of 1968; the status kept without hours; the warning not printed.

- [x] **100.3** *(M, ~85 lines)* Weeks, usual hours and full-time flags.
      Files: `panel.yaml`, `config/cleaning/psid/pipeline.yaml`, `src/config/psid_panel.py`, `src/config/psid_options.py`, `src/cleaning/psid_labor.py`, `src/cleaning/psid_panel.py`, `psid_silver.py`, `test_labor.py`, `test_options.py`, `default_options.py`.
      Rules:
      - `labor.weeks.{role}`, `labor.weekly_hours.{role}`, every wave from 1994. `weeks_worked` (Float64, 0–52): above 52 → null (99.9 is missing). The input check allows Float64 or Int64 for weeks only, because 2019 is whole.
      - `usual_hours` (Float64, 1–112): 0 → null with the flag false, as in the CPS; above 112 → null (999 is missing). Flags `_prov_weeks_worked_missing`, `_prov_usual_hours_missing` (D-167).
      - `hours_scheme` (String): `psid_main_jobs` 1994–2001, `psid_all_jobs` from 2003, null before 1994 and for persons without a source.
      - `full_time_year` = `annual_hours` ≥ `labor.full_time_hours`, all waves; `full_year` = `weeks_worked` ≥ 40; `full_time` = `usual_hours` ≥ 35; null where the input is null (D-168).

      Tests: 1819/1820, 39.9/40, 34/35, 52/99.9, 112/999; 0 weeks; whole weeks in 2019; borders 1993/94 and 2001/03; the option changes values, not columns or types.
      Methodology: updated: `panel.yaml`, `config/cleaning/psid/pipeline.yaml`, `psid_silver.py` (D-167, D-168)
      **Done (2027-01-01):** `weeks_worked`, `usual_hours`, their two flags, `hours_scheme`, `full_time_year`, `full_year`, `full_time` and the option `labor.full_time_hours`. The 68 variables were compared with the codebooks: label, role, decimals and codes.
      Assumptions: the codebooks list 99.9 and 999 only in 1994 and 1995; the range rules hold in every wave. Whole weeks are accepted in any wave, not only 2019. The border 2003 of `hours_scheme` is in the code. Five existing test files needed the new columns or option.
      Mutations (each made a test fail): the upper bounds of weeks and hours; 0 hours kept or flagged; each of the three thresholds; all jobs from 2001; the source counted in every wave, or for every spouse; weeks only as whole numbers; the checks of waves and of repeated variables removed; the option allowed up to 8,760.

- [x] **100.4** *(M, ~115 lines)* Employment status and self-employment at the interview.
      Files: `panel.yaml`, `src/config/psid_panel.py`, `src/cleaning/psid_labor.py`, `src/cleaning/psid_panel.py`, `psid_silver.py`, `test_labor.py`, `test_panel_config.py`.
      Rules:
      - `by_wave.individual.employment_code`, 1980–2023: everyone in the family unit. `labor.employment_code.{role}`: reference persons 1968–1979, spouses with a record 1976 and 1979. Silver `employment_code` (Int64, as delivered).
      - `employment_status` (Int8, 1–6). 1968–1975: as delivered. From 1976: 1, 2 → 1; 3 → 2; 4, 5 → 3; 6 → 4; 7 → 5; 8 → 6. `nilf` (Boolean) = 3–6. 0 → null, flag false; 9 → null, `_prov_employment_status_missing` true (D-169).
      - `labor.self_employment.{role}`: reference persons all waves, spouses 1976 and from 1979. `labor.current_main_job.{role}` from 2003: `self_employment` only where it is 1. Silver `self_employment` (Int8): 1 someone else only, 2 both, 3 self only. 0 → null, flag false; 8, 9 → null, `_prov_self_employment_missing` true (D-170).
      - `labor.wild_codes` gets 1997 ER10086 4: null, flag true, no warning. Other undocumented codes in the three variables: the same, with `unknown_labor_code`.

      Tests: both lists at 1975/76; code 3 in 1975 and 1976; the source switch 1979/80; spouse gaps 1975, 1977, 1978; indicator 0, 1, 2, 3; 2001/03; a child with code 0; persons outside the family unit are null.
      Methodology: updated: `panel.yaml`, `psid_silver.py` (D-169, D-170)
      **Done (2027-01-01):** `employment_code`, `employment_status`, `nilf`, `self_employment` and the two flags; `unknown_labor_code` also covers these variables and the individual file. All variables were compared with the codebooks: label, role and codes. The six-code list holds in 1968–1975 and the eight-code list from 1976; codes 1 to 8 keep their meaning to 2023.
      Assumptions: 8 and 9 of self-employment give no warning in any wave, though 8 is listed only from 1994. An undocumented or empty main-job indicator gives null, flag true and a warning. A status of 0 on a reference person gives null without a warning. `test_panel.py`, `test_panel_job.py` and `test_panel_report.py` changed too.
      Mutations (each made a test fail): the later list from 1975; code 2 as unemployed from 1976; code 0 flagged; `nilf` from status 4; the spouse source in every wave; the code kept outside the family unit; the indicator ignored or not flagged; the wild code warned of; 9 codes accepted before 1976; no warning for the individual file; the checks of waves and of repeated variables removed.

- [x] **100.5** *(S, ~50 lines)* The PSID total agrees with its parts.
      Files: `panel.yaml`, `src/config/psid_panel.py`, `src/cleaning/psid_labor.py`, `src/cleaning/psid_panel.py`, `src/pipelines/psid_panel_pipeline.py`, `src/parsers/psid/messages.py`, `test_labor.py`, `test_panel_config.py`, `test_pipeline.py`.
      Rules:
      - `labor.overtime.{role}` for every wave from 1994, `labor.extra_hours.{role}` for 1994–2001 (bronze has them from 100.1).
      - Warning `hours_identity` with wave and variable, no value (D-172): weeks × weekly hours + overtime (+ extra jobs to 2001) must match the PSID total within 0.5 × weeks + 0.05 × weekly hours + 1, for at least 95 percent of the persons of that role with a total between 1 and 5,839. Persons with a missing part or a wild code are left out; a wave without such persons passes.
      - It never stops the job and changes no value. Advice text included.

      Tests: the formula to 2001 and from 2003; just inside and outside the tolerance; 95 and 94 percent; a swapped variable warns; the missing codes 99.9, 999 and 9999, and a total of 5,840, are left out; an empty wave; the warning holds no value.
      Methodology: updated: `panel.yaml`, `config/cleaning/psid/pipeline.yaml` (D-172, D-174)
      **Done (2027-01-01):** the check and its warning, `labor.overtime`, `labor.extra_hours`, and the option `labor.hours_match_share` (added by the user during the ticket, D-174). The formula was read in every wave from 1994 for both roles; only the spouse text of 1994 differs.
      Assumptions: `wild_codes` takes one code or a list and now names the wild codes of overtime and extra jobs too. The spouse overtime code 1920 of 2005 is called legitimate in the codebook and is counted. In 2019 weeks are whole, so the tolerance has 0.5 × weekly hours there. Persons with 0 weeks and a positive total are checked.
      Mutations (each made a test fail): extra jobs not added; the tolerance without 1, or with 0.05 in 2019; wild codes of parts counted; the option ignored; a warning exactly at the share.

- [x] **100.6** *(S, ~70 lines)* Labour supply reports.
      Files: `src/cleaning/psid_reports.py`, `src/cleaning/psid_labor.py`, `src/pipelines/psid_panel_pipeline.py`, `src/parsers/psid/messages.py`, `test_reports.py`, `test_pipeline.py`, `notebooks/psid/ep100_labor_supply.ipynb`.
      Rules:
      - `labor_supply.csv`: one line per wave and sex: reference persons and spouses aged 25–64, in the family unit and the sample for analysis (`_analysed`). Columns `survey_year`, `income_year`, `sex`, `persons`, `mean_hours`, `mean_hours_workers` (hours above 0), `share_worked`, `share_employed` (status 1), `share_hours_missing`, and `_long` versions of the means and the first two shares, weighted by `weight_long`. Each mean and share leaves out nulls of its own variable.
      - `labor_provenance.csv`: `_statuses` of `annual_hours` for the same persons.
      - Warning `hours_without_spouse` with wave and variable: spouse hours above 0, neither wild nor above the limit, in a family without a spouse who owns a record (D-142). Advice text included.

      Tests: means by hand; an empty group and a wave without status give empty cells, not 0; nothing printed but the check line.
      Methodology: unchanged
      **Done (2027-01-02):** both reports, the warning with its advice, and the phase notebook (local, gitignored). All cells of the notebook ran on synthetic data only; the charts were not looked at.
      Assumptions: a spouse without a record counts in `persons` but not in `share_hours_missing`, and is `missing` in `labor_provenance.csv`. `hours_without_spouse` looks at every record of the family file, also of families with no person in the individual file. The tests are in `test_labor.py`, `test_panel_job.py` and `test_panel_report.py`; the synthetic families of `test_panel_job.py` now have spouse hours 0.
      Mutations (each made a test fail): ages 16–64; any role kept; no filter of the sample; workers with 0 hours; `_long` unweighted; no guard for an empty weighted group; zero weights kept; weights of null values kept; `share_hours_missing` always 0; the warning at 0 hours, above the limit or for wild codes; any spouse as owner of the hours; a fixed limit of 8,760; the warning not passed on; the provenance file renamed.

- [x] **100.7** *(S, ~40 lines)* Spouses the interview did not ask about, 1994–1996.
      Files: `variables.yaml`, `panel.yaml`, `src/config/psid_panel.py`, `src/cleaning/psid_labor.py`, `src/cleaning/psid_panel.py`, `test_labor.py`, `test_panel_config.py`.
      Rules:
      - Bronze gets ER3475 (1994), ER6476 (1995), ER8593 (1996), the checkpoint G49; `panel.yaml` names them by wave under `labor`.
      - A spouse with a record (codes 20, 22) in a family with G49 = 5: 0 in `annual_hours` and in `weeks_worked` is null, with `_prov_annual_hours_missing` and `_prov_weeks_worked_missing` true (D-175). Values above 0 stay; `full_time_year` and `full_year` follow.
      - Reference persons, other waves and G49 = 1 are unchanged, also the wild code 0 of 1996.

      Tests: G49 5 and 1, hours 0 and above 0, each of the three waves, 1997 without the variable, the reference person of the same family, code 88.
      Methodology: updated: `panel.yaml`, `variables.yaml` (D-175)
      **Done (2027-01-02):** `labor.spouse_in_fu_checkpoint` and the rule for the zeros of annual hours and weeks; `_prov_usual_hours_missing` is true in the same case. The methodology also says where `hours_without_spouse` is expected, and that `full_time_year` is not comparable with the CPS in level.
      Assumptions: only code 5 changes a value; an empty or undocumented code keeps the zero and gives no warning. `test_panel.py`, `test_panel_job.py` and `test_variables.py` changed too, for the three new variables.
      Mutations (each made a test fail): zeros of hours kept; zeros of weeks kept; usual hours not flagged; the rule applied to reference persons; every code other than 1 treated as 5.

- [x] **100.R** *(S)* Review fixes of phase EP-100.
      Rules: the methodology says that `share_employed` covers reference persons only in 1968–1975, 1977 and 1978; a bound of a share taken from a run of the user is removed from it (D-138); a test fails if the variables of head and spouse are swapped in employment status, self-employment or the main-job indicator; the advice of `hours_without_spouse` says in which waves the warning is expected (D-175); `labor_supply.csv` gets `persons_with_status`; the pipeline passes its warnings as a dict from check to variables, with the same output.
      Methodology: wording only, no rule changes
      **Done (2027-01-02):** all of it. `_warnings` takes the dict of a wave, because the loop in `build_psid_panel` would pass the complexity limit.
      Updated tests: `test_panel_config.py` (new test of head and spouse), `test_panel_report.py` (the new column), `test_messages.py` (reads the check names from the dict in `_build`).
      Mutations (each made a test fail): the self-employment variables of 2009 swapped; `persons_with_status` counting all persons; a check renamed without its advice.
      Deferred: `add_self_employment` does not read `wild_codes`; the one known wild code, 4 in 1997, is missing because it is not 1 to 3. Needed at the first wild code of 1 to 3.
