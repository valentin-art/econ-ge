# `aa_clean/` cleaning procedures

`aa_clean/` is a self-contained set of Stata 7 `.do` files that clean March
CPS (ASEC) microdata for survey years 1962–2009 into a single harmonized
person-year panel of wage/self-employment workers, in the style of the
Autor–Katz–Kearney / Katz–Murphy (1992) wage-inequality literature (the
`km` suffix on the main files stands for **Katz–Murphy**). It reads a local,
pre-existing extract (`../../../march/source_data/marYY`, not itself part of
this repo) whose raw variable names and codes are **not stable across years**
— the whole point of `aa_clean/` is to absorb those year-to-year definitional
breaks into one consistent output schema.

**Files covered:**

| File | Role |
|---|---|
| `launcher.do` | Orchestrates the other three cleaning files, in the required order |
| `clean7678km.do` | Cleans 1976–1978 **and** builds two bridge tables 1962–75 depends on |
| `clean6275km.do` | Cleans 1962, 1964–1967, 1968–1975 (1963 is skipped — see below) |
| `clean7909km.do` | Cleans 1979–1987, 1988–1991, 1992–2009 |
| `cps_exper_post92.do` | Sub-routine: education→years-of-schooling bridge for 1992+, called from `clean7909km.do` |
| `cpi.do` | Sub-routine: CPI deflator lookup table (to 2008$), called from all three cleaners |
| `gdpmar.do` | Sub-routine: GDP personal-consumption-expenditure deflator lookup table (to 2008$), called from all three cleaners |

**Not covered here** (out of scope, not present in `aa_clean/`): the upstream
step that produces `march/source_data/marYY` from raw Census/NBER files.

> Guessed/inferred meanings are marked **[inferred]** throughout. Everything
> else is taken directly from in-file comments, variable names, or values
> that are unambiguous from the code itself (e.g. a `keep` list, a numeric
> threshold table). Inferences are grounded only in the `.do` files
> themselves, the raw-CPS field dictionaries at `data/reference/cps/mw/*.json`,
> and general (non-IPUMS, non-`src/`) knowledge of CPS/Census conventions —
> never in this repo's IPUMS extracts or `src/` code.

---

## 1. Execution order and data flow

```
launcher.do
  │
  ├─ 1) clean7678km.do   (MUST run first)
  │     marY (76,77,78 raw) ──▶ [initial assembly] ──▶ marY_hrswks (76,77,78)
  │                                                        │
  │                              ┌─────────────────────────┼─────────────────────────┐
  │                              ▼                                                    ▼
  │                   [collapse by female×race×bracket]                 [regress hrslyr on hours-bracket
  │                    ──▶ mar7678_wkslyr (bridge table:                   dummies, by female×race]
  │                        bracket-conditional mean weeks)                ──▶ mar7678_hrslyr (bridge table:
  │                              │                                            regression coefficients)
  │                              │                                                    │
  │                              └───────────────┐            ┌───────────────────────┘
  │                                               ▼            ▼
  │                                     used only by clean6275km.do (step 2)
  │                              │
  │                              ▼
  │                   [final assembly, using marY_hrswks]
  │                   ──▶ mar76, mar77, mar78 (cleaned output)
  │
  ├─ 2) clean6275km.do
  │     mar62 (raw) ──▶ [clean] ──▶ mar62 (cleaned)      uses mar7678_wkslyr, mar7678_hrslyr
  │     marY 64..67  ──▶ [clean] ──▶ marY  (cleaned)     uses mar7678_wkslyr, mar7678_hrslyr
  │     marY 68..75  ──▶ [clean] ──▶ marY  (cleaned)     uses mar7678_wkslyr, mar7678_hrslyr
  │     (1963 skipped entirely — no education variables that year)
  │
  └─ 3) clean7909km.do   (independent of the other two files)
        marY 79..87        ──▶ [clean] ──▶ marY (cleaned)
        marY 88,89,90,91   ──▶ [clean] ──▶ marY (cleaned)
        marY 92..09        ──▶ [clean] ──▶ marY (cleaned)   (calls cps_exper_post92.do)
```

`clean7678km.do` must run before `clean6275km.do` because the latter's
weeks-worked and hours-worked imputations for 1962–75 (§6.3, §6.4) are
literally regression/cell-mean statistics estimated from the 1976–78 sample
and saved to disk as `mar7678_wkslyr` and `mar7678_hrslyr`. `clean7909km.do`
has no such dependency and could run independently, but `launcher.do` runs it
last regardless.

`cpi.do` and `gdpmar.do` are called (`do cpi`, `do gdpmar`) from inside every
period block of all three cleaning files — they only build a `gdpyear`-keyed
lookup table (no CPS microdata variables touched) and are not separate
pipeline stages.

---

## 2. Period taxonomy

The cleaning logic is organized into seven distinct code blocks across the
three files. This document uses the following labels consistently:

| Label | Survey years | File | Notes |
|---|---|---|---|
| **1962** | 1962 | `clean6275km.do` | Handled alone — the raw file differs enough from 1964+ to need its own block |
| **1964–1967** | 1964, 1965, 1966, 1967 | `clean6275km.do` | Stata `for` loop over `Y in num 64/67`. **1963 is skipped entirely** — no education variables that year (file header comment) |
| **1968–1975** | 1968–1975 | `clean6275km.do` | Stata `for` loop over `Y in num 68/75` |
| **1976–1978** | 1976, 1977, 1978 | `clean7678km.do` | Also produces the two bridge tables §1 depends on |
| **1979–1987** | 1979–1987 | `clean7909km.do` | Stata `for` loop over `Y in num 79/87` |
| **1988–1991** | 1988, 1989, 1990, 1991 | `clean7909km.do` | Stata `for` loop over `Y in any 88 89 90 91` |
| **1992–2009** | 1992–2009 | `clean7909km.do` | Stata `for` loop over `Y in any 92 93 ... 09`; calls `cps_exper_post92.do` |

Three cross-cutting boundaries recur throughout the code and are worth
remembering, because most of the "why is this different" logic traces back
to them:

- **1976 boundary**: `hrslyr` (usual hours worked per week, last year) starts
  being directly collected. Before 1976, both `_wkslyr` (weeks last year) and
  `hrslyr` are unavailable in the same form and must be imputed from the
  1976–78 donor sample (§6.3–§6.4).
- **1988 boundary**: income fields are renamed/restructured
  (`_incwag`/`_incse`/`_incfrm` → `incwg1`/`incer1`), a per-year topcode
  scalar table replaces the fixed multi-year threshold table, and the
  allocation flag logic changes (`aincwag` → `aincwg1`/`aincer1` +
  `ernsrc`).
- **1992 boundary**: the education question is redesigned. `_grdhi`
  (highest grade attended) + `grdcom` (completed it?) is replaced by
  `grdatn`, a single categorical "educational attainment" recode, requiring
  the `cps_exper_post92.do` bridge.

---

## 3. Raw input variables required — pre-cleaning checklist

Everything in §4 onward documents what `aa_clean/` *does*; this section
answers the prior question — **what has to already exist in
`march/source_data/marYY` before any cleaning step can run at all.**

Two categories of "input" are easy to conflate and are kept separate below:

- **Raw source fields** — must be present in the `march/source_data/marYY`
  extract itself, for every year in that period. This is the checklist to
  use when deciding what to pull from the upstream data source.
- **Internal bridge files** (`mar7678_wkslyr`, `mar7678_hrslyr`) — not raw
  CPS fields at all. They are produced automatically on disk by
  `clean7678km.do`'s first pass and only need to exist as files (in the
  working directory) before `clean6275km.do` runs — see §1. Nothing needs
  to be sourced externally for these; they're listed here only so it's
  clear `clean6275km.do` cannot run standalone against raw 1962–75 data.

### 3.1 Master checklist, by period

✓ = raw field is read by that period's block. A blank cell means the field
is either not referenced at all, or the period uses a differently-named
field for the same concept (see §3.2).

| Raw field | 1962 | 1964–67 | 1968–75 | 1976–78 | 1979–87 | 1988–91 | 1992–2009 |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| **Identifiers & weights** | | | | | | | |
| `_year` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `_popstat` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `wgt` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `_state` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `state` (2nd geography field, alongside `_state`) | | | | | ✓ | ✓ | ✓ |
| **Demographics** | | | | | | | |
| `age` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `sex` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `_race` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| **Education** | | | | | | | |
| `_grdhi` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | |
| `grdcom` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | |
| `grdatn` | | | | | | | ✓ |
| **Labor supply — weeks/hours** | | | | | | | |
| `_wkslyr` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `hours` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `hrslyr` | *(not required — imputed; see §6.3–§6.4)* | | | ✓ | ✓ | ✓ | ✓ |
| `ftpt` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `_esr` | ✓ | ✓ | ✓ | ✓ | | | |
| `_pyrsn` | ✓ | | | ✓ | ✓ | ✓ | ✓ |
| `wklkun` *(read but unused — see §3.3)* | | | | ✓ | ✓ | ✓ | |
| **Employment structure** | | | | | | | |
| `_clslyr` | ✓ | ✓ | ✓ | | | | |
| `clslyr` (no underscore) | | | | ✓ | ✓ | ✓ | ✓ |
| `indlyr` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `occ` | | | ✓ | ✓ | ✓ | ✓ | ✓ |
| **Income & allocation** | | | | | | | |
| `_incse` | ✓ | ✓ | ✓ | ✓ | ✓ | | |
| `_incfrm` | ✓ | ✓ | ✓ | ✓ | ✓ | | |
| `_incwag` | ✓ | ✓ | ✓ | ✓ | ✓ | | |
| `incwg1` | | | | | | ✓ | ✓ |
| `incer1` | | | | | | ✓ | ✓ |
| `aincwag` | | | ✓ | ✓ | ✓ | | |
| `aincwg1` | | | | | | ✓ | ✓ |
| `aincer1` | | | | | | ✓ | ✓ |
| `ernsrc` | | | | | | ✓ | ✓ |

### 3.2 Fields that are renamed, not new — don't double-count these

The table above deliberately keeps these as separate rows because the code
references them under different literal names, but each row-pair is the
same underlying concept carried across a definitional break already
described in §2:

| Concept | Pre-break name(s) | Post-break name | Break |
|---|---|---|---|
| Highest education | `_grdhi` + `grdcom` | `grdatn` | 1992 |
| Class of worker, last year | `_clslyr` (3-category) | `clslyr` (6-category) | 1976 |
| Wage & salary income | `_incwag` | `incwg1` | 1988 |
| Self-employment/farm income | `_incse` + `_incfrm` | `incer1` **[inferred merge — see §12]** | 1988 |
| Wage-income allocation flag | `aincwag` | `aincwg1` (+ new `aincer1`, `ernsrc`) | 1988 |

### 3.3 Per-period flat list (copy/paste checklist)

**1962**: `_year, _popstat, _wkslyr, age, wgt, sex, _race, hours, ftpt,
indlyr, _state, _grdhi, grdcom, _clslyr, _esr, _pyrsn, _incse, _incfrm,
_incwag`

**1964–1967**: `_year, _popstat, _wkslyr, age, wgt, sex, _race, hours,
ftpt, indlyr, _state, _grdhi, grdcom, _clslyr, _esr, _incse, _incfrm,
_incwag` — note: **no `_pyrsn`**, confirmed absent from this block (matches
the file's own "doesn't exist 1964–67" comment).

**1968–1975**: `_year, _popstat, _wkslyr, age, wgt, sex, _race, hours,
ftpt, indlyr, _state, _grdhi, grdcom, _clslyr, _esr, aincwag, _incse,
_incfrm, _incwag, occ` — `_pyrsn` still absent here too (grep-confirmed:
the only `_pyrsn` reference in `clean6275km.do` is inside the 1962 block);
`occ` and `aincwag` are new relative to 1964–67.

**1976–1978**: `_year, _popstat, _wkslyr, age, wgt, sex, _race, hours,
hrslyr, ftpt, indlyr, _state, _grdhi, grdcom, clslyr, _esr, _pyrsn,
wklkun, aincwag, _incse, _incfrm, _incwag, occ` — `hrslyr` becomes a raw
field here for the first time; `clslyr` drops its underscore and widens to
6 categories; `_pyrsn` reappears.

**1979–1987**: `_year, _popstat, _wkslyr, age, wgt, sex, _race, hours,
hrslyr, ftpt, indlyr, state, _state, _grdhi, grdcom, clslyr, _pyrsn,
wklkun, aincwag, _incse, _incfrm, _incwag, occ` — **no `_esr`**
(grep-confirmed absent from all of `clean7909km.do`, consistent with §6.2's
note that the hours-bracket/NILF imputation machinery doesn't exist from
1979 on); a second `state` field appears alongside `_state`.

**1988–1991**: `_year, _popstat, _wkslyr, age, wgt, sex, _race, hours,
hrslyr, ftpt, indlyr, state, _state, _grdhi, grdcom, clslyr, _pyrsn,
wklkun, aincwg1, aincer1, ernsrc, incwg1, incer1, occ` — income fields and
their allocation flags fully renamed per §3.2; `_year` is destrung with
`ignore("b")`, implying at least one blank/`"b"`-coded value can appear in
this period's raw `_year` field.

**1992–2009**: `_year, _popstat, _wkslyr, age, wgt, sex, _race, hours,
hrslyr, ftpt, indlyr, state, _state, grdatn, clslyr, _pyrsn, aincwg1,
aincer1, ernsrc, incwg1, incer1, occ` — `_grdhi`/`grdcom` replaced by
`grdatn`; **no `wklkun`** (grep-confirmed: the only two `wklkun` references
in the entire codebase are in the 1976–78 and 1979–87 `drop _pyrsn wklkun`
lines — it is not referenced anywhere in the 1988–91 or 1992–2009 blocks'
surrounding code, though it *is* still dropped in 1988–91).

### 3.3.1 `wklkun` — present in source, never used

`wklkun` is read in as part of `drop _pyrsn wklkun` in the 1976–78,
1979–87, and 1988–91 blocks — i.e. the extract must contain it (or the
`drop` would error), but no code anywhere ever reads its value first. If
building a *minimal* extract rather than matching the historical raw file
exactly, this field can be omitted for those three periods without changing
any result. **[inferred]** meaning: unclear from context alone; possibly
"weeks looked for work, unemployed" or a similar `wk`-prefixed labor-force
field from the same family as `wkslabo`/`wkunemp` in the raw-CPS
dictionary, but no confirming evidence is available in this repo.

### 3.4 Internal bridge files (not raw fields)

| File | Produced by | Consumed by | Contents |
|---|---|---|---|
| `mar7678_wkslyr` | `clean7678km.do`, "initial assembly" pass | `clean6275km.do` (1962, 1964–67, 1968–75) | Bracket-conditional mean `_wkslyr`, by `female`×`_race` — see §6.3 |
| `mar7678_hrslyr` | `clean7678km.do`, "initial assembly" pass | `clean6275km.do` (1962, 1964–67, 1968–75) | Regression coefficients for imputing `hrslyr`, by `female`×`_race` — see §6.4 |

Both are why `launcher.do` orders `clean7678km.do` before `clean6275km.do`
(§1) — 1962–75 processing is not self-contained and cannot run against raw
data alone.

---

## 4. Sample universe & filters

Defines who is in scope before any other variable is touched.

### Required variables

**Shared** (all periods):
- `_popstat` : population type flag used to exclude armed forces / children.
  **[inferred]** the raw-CPS dictionary field `populat` ("Population Type":
  1 = civilians 14+ [15+ from 1981], 2 = armed forces, 3 = children
  [1968+ only]) describes the same concept and is almost certainly the
  source of `_popstat==1`.
- `_wkslyr` : weeks worked last year (see §6 — continuous 1976+, imputed
  bracket-derived 1962–75).
- `age` : age at time of survey (not last year — `agely` is derived later,
  §5).
- `wgt` : person weight, raw units (two implied decimal places — see §7.4).
- `clslyr` / `_clslyr` : class of worker last year (drives the final
  `wageworker`/`selfemp` restriction applied at the end of each block —
  see §8.2).

**Period-specific:** none — the universe filter itself (`_popstat==1 &
_wkslyr>=1 & _wkslyr<=52 & age>=17`) is textually identical in every block.

### Procedures

**Shared** (all periods). Applied first, before anything else:

```
keep if _popstat==1 & _wkslyr>=1 & _wkslyr<=52 & age>=17
drop _popstat
```

Restricts to civilians (excludes armed forces, per the in-file comment
"exclude those individuals in the armed forces (AF) because in some years
certain variables are not asked of those in AF"), to people who worked at
least one week last year, and to people who were **at least age 16 last
year** — the comment explains the `age>=17` threshold this way explicitly:
since `age` is *age at survey time* (not age last year), age 17 at survey
time corresponds to age ≥16 a year earlier.

A second restriction is applied much later in every block, after
`wageworker`/`selfemp` are constructed (§8.2):

```
keep if wageworker==1 | selfemp==1
```

This drops unpaid family workers and anyone whose class-of-worker code
falls outside the wage/self-employment categories.

A weight-positivity filter (§7.4) is also effectively part of the universe
definition: `keep if wgt>=0 & wgt~=.` — excludes negative and missing
weights.

### Step outcomes

**Output variables**: none directly (this step only subsets rows).
**Temporary variables**: `_popstat` (dropped immediately after use).
**Propagated variables**: `_wkslyr`, `age`, `wgt`, `clslyr`/`_clslyr` — all
consumed by later steps.

---

## 5. Identifiers, weights, and allocation flags

Builds the row-identifying `year` variable, rescales the person weight, and
constructs the income-allocation (imputation) flag.

### Required variables

**Shared**:
- `_year` : character-valued survey year, destringed into numeric `year`.
- `wgt` : raw person weight (two implied decimal places).

**1962, 1964–1967**: allocation flag is hardcoded — no source variable
(imputed/allocated wage records did not yet exist as a tracked concept, or
the flag was not present in the source extract for these years).

**1968–1975, 1976–1978**: `aincwag` : wage-income allocation flag (0/1 for
1968–75, 1–3 for 1976–78 — see below).

**1988–1991, 1992–2009**: `aincwg1`, `aincer1` : wage / earnings allocation
flags; `ernsrc` : source-of-earnings code (used only in 1988–91 to restrict
the flag to wage-and-salary records).

### Procedures

**Shared**:

```
destring _year, gen(year)
drop _year
replace wgt=wgt/100          [see §7.4 for full detail]
```

**1962, 1964–1967** — allocation flag hardcoded to zero:

```
gen allocated = 0
```
Comment: *"no workers were allocated in this year[/these years]"* — i.e. the
Census imputation-for-nonresponse process either didn't exist yet for these
survey years or isn't flagged in the source extract, so nothing is excluded
on this basis.

**1968–1975** — first year the flag is populated, from a single 0/1 field:

```
gen allocated = 0
replace allocated = 1 if aincwag == 1
```

**1976–1978** — the underlying flag now takes multiple positive values
(1–3, not just 1), so the threshold widens to catch all of them:

```
gen allocated = 0
replace allocated = 1 if aincwag >= 1 & aincwag <= 3
```
A second, narrower flag `allocatedtemp` is also built here, restricted to
`aincwag==1` only — comment: *"generated for checking consistency with Katz
Autor"*, i.e. a diagnostic replica of the older (1968–75-style) single-value
definition, kept only for cross-checking against an external reference
calculation, not used to filter anything.

**1979–1987** — same widened `aincwag>=1 & aincwag<=3` logic and
`allocatedtemp` diagnostic carried over unchanged from 1976–78.

**1988–1991, 1992–2009** — the income fields themselves have been renamed
and split (`aincwg1`, `aincer1`; see §10), so the flag switches source
variables and adds a same-job-source restriction:

```
gen allocated = 0
replace allocated = 1 if (aincwg1 == 1 | aincer1 == 1) & ernsrc == 1
```
Comment: *"note that all workers with ernsrc > 1 will later be dropped out
by the selfemp flag"* — i.e. `ernsrc==1` **[inferred]** marks "primary
earnings source is wage-and-salary employment," consistent with the class-
of-worker restriction applied later (§8.2). `allocatedtemp` is **not**
carried into these two blocks.

**1966 weight anomaly** (nested inside 1964–1967 only):

```
replace wgt=wgt/2 if Y==66
```
Comment: *"Adjust weights in 1966 (1965 earnings) by dividing by two:
appears to be double-sample. This info roughly confirmed by Unicon, 6/1/03,
D. Autor."* — i.e. the 1966 March CPS sample was (or is believed to have
been) roughly double the usual size, so weights are halved to keep the
implied population total consistent with other years. Explicitly flagged in
the source as uncertain ("appears to be," "roughly confirmed").

### Step outcomes

**Output variables**: `year`, `allocated` (both saved in every final output);
`allocatedtemp` (saved only for 1976–78 and 1979–87).
**Temporary variables**: `_year`, `aincwag`/`aincwg1`/`aincer1`, `ernsrc`
(consumed at construction time; `ernsrc` alone is also carried to final
output for 1988–91 and 1992–2009 — see §12).
**Propagated variables**: `wgt` (rescaled, feeds §7.4, §9).

---

## 6. Labor supply: hours, weeks, and the pre-1976 imputations

This is the most structurally complex theme in `aa_clean/` — it's the reason
`clean7678km.do` must run first. Before 1976, the raw source data lacks a
usable continuous `hrslyr` and only offers `_wkslyr` in coarse brackets, so
both must be reconstructed from statistics estimated on the 1976–78 sample.

### 6.1 Hours-last-week and age topcode normalization

**Required variables — Shared**: `hours` (hours worked last week), `age`.

**Procedures**:

**1962**:
```
replace hours=0 if hours==100
replace hours=98 if hours==99
```
`100` is recoded to 0 (**[inferred]** likely a "not applicable/did not
work" code specific to the 1962 raw layout) and `99` is capped to 98 (a
topcode — comment: *"originally topcoded at 98 or 99 depending on year...
redefine topcode to be 98 for all years"*).

**1964–1967** — **differs from every other period**:
```
replace hours=0 if hours==99
```
Here `99` is treated as a **not-working / NIU code**, not a topcode — it
maps to 0, not 98. This is a genuine, easy-to-miss inconsistency in the
source coding across years (confirmed directly from the code, not
inferred), and the only period where `hours==99` does not mean "98 or
more."

**1968–1975, 1976–1978** — reverts to topcode treatment:
```
replace hours=98 if hours==99
```

**1979+ blocks**: `hours` topcoding is handled the same way
(`hours=98 if hours==99`), plus a companion line:
```
replace hrsly=98 if hrslyr==99
```
`hrsly` is a Stata variable-name abbreviation for `hrslyr` **[inferred]**
(Stata resolves any unambiguous truncated name to the full variable it
prefixes) — this is not a bug, just terse Stata syntax, but it means the
comment's claim that *"hours and hrslyr topcoded... redefine topcode to be
98 for all years"* is executed correctly despite looking like a typo.

**Age topcode — present in 1962 through 1988–1991, absent from 1992–2009**:
```
replace age=90 if age>=90
```
This line exists in every block **except 1992–2009**. **[inferred]** most
likely the 1992+ source extract no longer needs this normalization because
its own age topcode is already fixed at 90 (or the source data was already
harmonized upstream) — not stated in-file, and worth double-checking
against the source extract if precision matters here.

### 6.2 NILF, full-time flag, and the hours-bracket dummy set

This block exists **only** where `hrslyr` needs to be imputed by regression
— i.e. **1962, 1964–1967, 1968–1975** (target years) and **1976–1978**
(donor years, where the same dummies are built so the regression in
`clean7678km.do` can be estimated). It does **not** appear in any
1979+ block, because `hrslyr` is directly available from 1976 on and no
regression imputation is needed there.

**Required variables — Shared**: `_esr` (1962–1978 only), `ftpt`, `hours`.

**Procedures — Shared** (1962, 1964–1967, 1968–1975, 1976–1978):

```
gen byte NILF=_esr==7
replace hours=0 if NILF==1
```
`_esr` **[inferred]** = "Employment Status Recode." The raw-CPS field
dictionary's `employm` variable ("Employment Status Recode": 1=working,
2=with job not at work, 3=looking, 4=house keeping [NILF], 5=at school
[NILF], 6=unable [NILF], 7=other/retired [NILF]) documents the same concept
with code 7 as one of several NILF sub-categories. `_esr` in `aa_clean/`
likely uses a more collapsed scheme where all not-in-labor-force reasons
are folded into a single code 7 — plausible but not confirmed 1:1 against
`employm`.

Full-time flag — **coding differs by period, most likely reflecting a
genuine change in the underlying `ftpt` variable's category scheme**:

| Period | `fulltime` rule |
|---|---|
| **1962** | `ftpt==2` |
| **1964–1967** | `ftpt==1` |
| **1968–1975, 1976–1978** | `ftpt==1 \| ftpt==3` |

**[inferred]** From 1968 on, "full-time" is defined by **two** codes (1 and
3), which strongly suggests `ftpt` from 1968 onward is a 4-or-5-way
"full/part-time × full/part-year" recode where both the full-year and
part-year full-time cells are coded separately (e.g. 1=full-time/full-year,
2=part-time/full-year, 3=full-time/part-year, 4=part-time/part-year,
5=nonworker) — consistent with the `fptfpar` field documented in the
raw-CPS dictionary ("Full/Part Time, Full/Part Year Work": 1=full-time full
year, 2=part-time full year, 3=full-time part year, 4=part-time part year,
5=nonworker). The 1964–1967 single-code rule (`ftpt==1`) would then reflect
a simpler, un-split scheme in effect only for those years. The 1962 value
(`ftpt==2`) doesn't fit this pattern at all and may reflect yet another,
reversed-order category scheme specific to that year — **not confidently
resolved**, flagged here rather than guessed further.

Hours brackets and full-time interactions — **identical across all four
periods that build this block**:

```
gen byte fulltime=... [see table above]
gen NILF_fulltime=NILF*fulltime
gen byte hours0=hours==0
gen byte hours29=hours>=15 & hours<=29
gen byte hours34=hours>=30 & hours<=34
gen byte hours39=hours>=35 & hours<=39
gen byte hours40=hours==40
gen byte hours48=hours>=41 & hours<=48
gen byte hours59=hours>=49 & hours<=59
gen byte hours60=hours>=60
gen hours0_fulltime=hours0*fulltime
... [same interaction for every hoursNN dummy]
drop ftpt _esr
```
These dummies exist purely as regressors for the hours-last-year imputation
(§6.4) — they carry no independent meaning and are dropped from every
period's final output.

### 6.3 Weeks-worked-last-year bridging (1962–1975 only)

**Purpose**: `_wkslyr` for 1962–1975 is only observed in six brackets (per
the file's own header comment: *"the variable weeks worked last year
(_wkslyr) is only available in brackets of weeks"*). This step replaces
each person's bracket membership with the **empirical mean number of weeks
worked**, computed within the same bracket, separately by sex and race,
using the (continuous, individually-reported) 1976–78 sample as the donor.

**Required variables**:
- **From `clean7678km.do` (donor, "initial assembly" pass)**: `_wkslyr`
  (continuous, 1976–78), `female`, `_race`.
- **From `clean6275km.do` (target, 1962/1964–67/1968–75)**: `_wkslyr`
  (bracket-coded), `female`, `_race`.

**Procedures**:

**In `clean7678km.do`** ("initial assembly" pass, run once, before the
final 76–78 output is built):
```
by female _race, sort: egen X13=mean(_wkslyr) if _wkslyr>=1  & _wkslyr<=13
by female _race: egen X26=mean(_wkslyr) if _wkslyr>=14 & _wkslyr<=26
by female _race: egen X39=mean(_wkslyr) if _wkslyr>=27 & _wkslyr<=39
by female _race: egen X47=mean(_wkslyr) if _wkslyr>=40 & _wkslyr<=47
by female _race: egen X49=mean(_wkslyr) if _wkslyr>=48 & _wkslyr<=49
by female _race: egen X52=mean(_wkslyr) if _wkslyr>=50 & _wkslyr<=52
collapse X* year, by(female _race)
saveold mar7678_wkslyr, replace
```
The six week-ranges (1–13, 14–26, 27–39, 40–47, 48–49, 50–52) exactly match
the six-bracket structure documented for the raw-CPS field `wkslabo`
("Weeks in Labor Force": 6 bracket codes with these same boundaries) —
strong (though not variable-name-identical) evidence this is the intended
bracket scheme. **[inferred]** the pre-1976 `_wkslyr` field in the
`aa_clean/` source extract appears to already carry a numeric value that
falls within the correct bracket's boundaries (rather than a raw 1–6 bracket
code) — otherwise the `>=B & <=A` range tests here (using true week-count
boundaries, not codes 1–6) wouldn't select the right people.

**In `clean6275km.do`** (each of 1962, 1964–1967, 1968–1975):
```
append using mar7678_wkslyr
gen weeks=0
[for each bracket boundary pair (A,B) in {(13,1),(26,14),(39,27),(47,40),(49,48),(52,50)}:]
  sort female _race XA
  by female _race: replace weeks=XA[1] if _wkslyr>=B & _wkslyr<=A
drop X* _wkslyr
drop if year>=1976
rename weeks _wkslyr
```
Appends the donor table, then for each bracket, assigns every target-year
person in that bracket the corresponding sex/race cell's donor-sample mean
(`XA[1]`, the single collapsed row's value, broadcast across the group).
The donor rows themselves (`year>=1976`) are dropped afterward, leaving only
the target year with its newly imputed continuous `_wkslyr`.

### 6.4 Hours-worked-last-year regression imputation (1962–1975 only)

**Purpose**: `hrslyr` doesn't exist at all before 1976. This step estimates
a linear regression of `hrslyr` on the hours-bracket dummies + full-time
interactions (§6.2), separately for each of 6 sex×race cells, using
weighted 1976–78 data, and applies the resulting coefficients
out-of-sample to 1962–75 individuals.

**Required variables**:
- **From `clean7678km.do`**: `hrslyr` (1976–78, directly observed), all
  `hoursNN`/`hoursNN_fulltime` dummies + `fulltime`, `NILF`, `NILF_fulltime`
  (§6.2), `female`, `_race`, `wgt`.
- **From `clean6275km.do`**: the same set of `hoursNN`/interaction dummies
  for the target year, `female`, `_race`.

**Procedures**:

**In `clean7678km.do`**:
```
for A in num 1/3: regress hrslyr hours* fulltime NILF NILF_fulltime [pw=wgt]
    if female==0 & _race==A
  replace c_hours0=_b[hours0] if female==0 & _race==A
  ... [one replace per coefficient, for every hoursNN/interaction term]
  replace c_cons=_b[_cons] if female==0 & _race==A
[repeated for female==1]
collapse c_* year, by(female _race)
saveold mar7678_hrslyr, replace
```
Six separate weighted OLS regressions (male/female × white/black/other),
each producing one row of coefficients (`c_hours0`, `c_hours29`, ...,
`c_cons`) saved per sex/race cell. Note the coefficient for the NILF main
effect is captured slightly differently for men (`c_NILF=_b[NILF] +
_b[_cons]`) versus women (`c_NILF=_b[NILF]`) — **[inferred]** this looks
like it may be compensating for a collinearity or omitted-category
difference between the two regressions, but the code gives no comment and
the discrepancy is not explained in-file.

**In `clean6275km.do`** (each of 1962, 1964–1967, 1968–1975):
```
append using mar7678_hrslyr
gsort female _race -year
by female _race: gen hrslyr = c_cons[1] + c_hours0[1]*hours0 + ... + c_NILF_fulltime[1]*NILF_fulltime
drop if year>=1976
rename hours hrslwk
label variable hrslwk "Hours last week"
drop hours* NILF* c_*
```
Broadcasts each cell's coefficient row (`[1]`, the first/only row after
`gsort ... -year` puts the donor row first within each group) across all
target-year individuals in that sex/race cell, computing their predicted
`hrslyr` as a linear combination of their own hours-bracket dummies. The
original `hours` (hours last week) is renamed to `hrslwk` at this point —
in every period, not just the imputation years.

### Step outcomes (§6, combined)

**Output variables** (saved in final output, all periods):
`_wkslyr` (weeks last year — continuous, imputed for pre-1976), `hrslyr`
(hours/week last year — direct 1976+, imputed pre-1976), `hrslwk` (hours
last week, renamed from `hours`), `studently` (1962, 1976+ only — see §8.1).

**Temporary variables** (never leave the block that builds them):
`hours0`...`hours60` and their `_fulltime` interactions, `NILF`,
`NILF_fulltime`, `c_*` coefficient columns, `X13`...`X52` bracket means,
`weeks` (renamed into `_wkslyr` before drop).

**Propagated variables**: `_esr`, `ftpt` (consumed and dropped within §6.2,
1962–1978 only); `mar7678_wkslyr` and `mar7678_hrslyr` (propagated as
on-disk bridge tables from `clean7678km.do` into `clean6275km.do` — the
only inter-file data dependency in `aa_clean/`).

---

## 7. Demographics: race, sex, age, weight scaling

### Required variables

**Shared**: `_race`, `sex`, `age`, `wgt`.

### 7.1 Race

**Shared, all periods**:
```
gen byte white=_race==1
gen byte black=_race==2
gen byte other=_race==3
assert white+black+other==1
```
Codes 1/2/3 confirmed directly against the raw-CPS `race` field
("Race": 1=white, 2=black, 3=other) in `data/reference/cps/mw/*.json`.

**1962 only** — an additional, purely cosmetic label fix:
```
label define _race_label 1 "White" 2 "BlkNegro" 3 "Other"
label values _race _race_label
```
Comment: *"variable '_race' is mislabeled"* — this only corrects Stata
value-label metadata (display text), it does not change any data values.

**1988–1991**: `_race` is dropped after use (`drop _race`), unlike other
periods where it's implicitly retained via `_inc*`/other wildcard keeps —
in practice `_race` never appears in any final `keep` list, so this is
immaterial to the output schema.

### 7.2 Sex

**Shared, all periods**:
```
gen byte female=sex==2
drop sex
```

### 7.3 Age → `agely`

**Shared, all periods**:
```
gen agely=age-1 if age>=17 & age<=71
replace agely=71 if age>=72
drop age
```
Converts survey-time `age` into age-last-year (`agely`), consistent with
the universe filter's own `age>=17` (⇒ age-last-year ≥16) logic. Top-coded
at 71 for anyone 72+ at survey time.

### 7.4 Weight rescaling

**Shared, all periods**:
```
replace wgt=wgt/100
keep if wgt>=0 & wgt~=.
```
Comment: *"variable 'wgt' has two unwritten decimal places"* — i.e. the raw
weight field is stored as an integer that implicitly represents two decimal
places (e.g. raw `123456` represents weight `1234.56`), a common Census
fixed-format-file space-saving convention. Negative/missing weights are
dropped.

**1964–1967 only, nested exception**: `replace wgt=wgt/2 if Y==66` — see
§5 for the full explanation (1966 double-sample correction).

### Step outcomes

**Output variables**: `white`, `black`, `other`, `female`, `agely`, `wgt`
(all saved in every final output).
**Temporary variables**: none beyond the intermediate `_race`/`sex`/`age`
fields (dropped once their derived counterparts exist).
**Propagated variables**: `wgt` feeds §8's new weight variants
(`wgt_wks`, `wgt_hrs`, `wgt_hrs_ft`).

---

## 8. Education and experience

### Required variables

**Shared (1962 through 1988–1991)**: `_grdhi` (highest grade attended),
`grdcom` (completed that grade? — from the raw-CPS field `complet`,
"Complete High Grade Attended": 1=yes, 2=no).

**1992–2009 only**: `grdatn` (single categorical educational-attainment
recode, replacing `_grdhi`/`grdcom`).

### 8.1 `educomp` (years of schooling completed) and `school` category

**Shared, 1962 through 1988–1991**:
```
gen byte educomp = max(0, _grdhi - (grdcom==2))
assert educomp>=0 & educomp<=18

gen byte school=1 if (educomp<12)
replace school=2 if (educomp==12 & grdcom!=2)
replace school=3 if (educomp>=13 & educomp<=15) | (educomp==12 & grdcom==2)
replace school=4 if (educomp==16 | educomp==17)
replace school=5 if (educomp>=18)
label define school 1 "HSD" 2 "HSG" 3 "SMC" 4 "CLG" 5 "GTC"
label values school school
```
`educomp = _grdhi`, minus one year if the highest grade attended was **not
completed** (`grdcom==2`). The resulting five-way `school` category is
**[inferred]** a standard 4-year-college-centric education tier: **HSD**
= High School Dropout (<12 years), **HSG** = High School Graduate (exactly
12, completed), **SMC** = Some College (13–15 years, or 12 years attended
but not completed — an edge case treated as "some college" rather than
"HS graduate"), **CLG** = College graduate (16–17 years), **GTC** =
Graduate/post-college (18+ years). Label abbreviations are given directly
in the code (`label define`), so these four-letter codes are stated, not
guessed — only their English expansions above are inferred.

**1992–2009 — replaced by `cps_exper_post92.do`**:
```
gen byte school=1 if (grdatn<=37)
replace school=2 if (grdatn==38 | grdatn==39)
replace school=3 if (grdatn>=40 & grdatn<=42)
replace school=4 if grdatn==43
replace school=5 if grdatn>=44 & grdatn<=46
label define school 1 "HSD" 2 "HSG" 3 "SMC" 4 "CLG" 5 "GTC"
```
Same five labels, now keyed directly off `grdatn` code ranges.
**[inferred]** boundaries (37/38–39/40–42/43/44–46) are consistent with the
standard CPS post-1992 categorical education-attainment recode (grades
attended coded low-to-high, with 39≈high-school-diploma, 43≈bachelor's,
46≈doctorate) — this specific code-to-level mapping is corroborated
internally by `cps_exper_post92.do`'s own `educomp` lookup table (below),
whose values increase monotonically and land at intuitive milestones
(≈12.0 years at `grdatn==39`, ≈16.x years at `grdatn==43`, ≈17.7–18.0 years
at `grdatn==44/46`) exactly where the `school` cut points fall.

**`cps_exper_post92.do`** also rebuilds a fractional `educomp` for 1992+,
via a hardcoded lookup table of race×sex×`grdatn` cell means (14 `grdatn`
codes × 3 races × 2 sexes = 84 constants), e.g.:
```
gen educomp = 0
replace educomp = .32  if (_race==1 & female==0 & (grdatn==31 | grdatn==00))
replace educomp = 3.19 if (_race==1 & female==0 & grdatn==32)
...
replace educomp = 17.83 if (_race==1 & female==0 & grdatn==46)
[... same structure repeated for female==1, and for _race==2, _race==3]
```
**[inferred]** these are empirical mean years-of-schooling-completed values
for each attainment-code/demographic cell, estimated from an external
source outside `aa_clean/` (most plausibly a CPS wave that asked *both* the
old bracket-style and new categorical education questions in the same
survey, allowing a crosswalk to be estimated) — no such estimation code
exists inside this repo, so this table must be treated as an externally
supplied constant, not something `aa_clean/` derives itself. This bridging
approach (categorical → fractional years-of-schooling via empirically
estimated cell means) is a well-documented technique in the wage-inequality
literature for spanning the 1992 CPS education-question redesign, matching
the file's stated scope ("education and experience coding, 1992 on").

### 8.2 Experience (`exp`)

**Shared, all periods** (identical formula everywhere, including inside
`cps_exper_post92.do`):
```
gen exp = max(min(age - educomp - 7, age - 17), 0)
```
Comment: *"this calculation assumes that minors do not start working [or
accumulating experience] until age 16 regardless of education status."*
The classic Mincer potential-experience formula (`age - educomp - 6`,
assuming school starts at age 6 and workers enter the labor force
immediately after their last year of schooling) is here adjusted to `-7`
and capped by `age-17` (⇒ experience cannot start accruing before age 16),
preventing the formula from producing implausibly high experience for
people with very little schooling. A later comment (in the 1968–75 and
1988–91 blocks) notes: *"changed experience calculation from
max(age-educomp-7, 0) to the below calculation — M. Wasserman 10/2009"* —
i.e. the `age-17` cap was a documented, dated methodology revision, not
part of the original formula.

### Step outcomes

**Output variables**: `school`, `exp`, `educomp` (saved everywhere
**except** the 1962 block — see the discrepancy noted in §11);
`_grdhi`, `grdcom` (saved through 1988–1991, dropped from 1992–2009's
output since `grdatn` replaces them there); `grdatn` (saved 1992–2009 only).
**Temporary variables**: none beyond the raw inputs, once `educomp`/`school`
are built.
**Propagated variables**: `age`, `_race`, `female` (all consumed by
`cps_exper_post92.do`'s lookup, 1992–2009 only).

---

## 9. Employment structure: class of worker, industry, occupation

### Required variables

**Shared**: `clslyr` / `_clslyr` (class of worker, last year), `indlyr`
(industry, last year).

**1968–1975 onward**: `occ` (occupation, last year) — first retained
starting in the 1968–1975 block; **absent** from 1962 and 1964–1967 output.

### 9.1 Wage-worker / self-employed classification

**1962, 1964–1967, 1968–1975** (three-category source coding):
```
gen byte wageworker=_clslyr==1 | _clslyr==2
gen byte selfemp=_clslyr==3
keep if wageworker==1 | selfemp==1
```
The raw-CPS field `cowlast` ("Class of Worker Last Year": 0=NIU, 1=private
wage or salary, 2=government, 3=self-employed, 4=without pay in family
farm/business) documents the same concept with matching code semantics for
1 (private), 2 (government), and 3 (self-employed) — strong corroboration
that codes 1/2 jointly mean "wage and salary worker" (private + government)
and 3 means self-employed, with the unused code 4 ("without pay") being the
unpaid-family-worker category this filter implicitly excludes.

**1976–1978 onward** (wider, six-category source coding):
```
gen byte wageworker=clslyr>=1 & clslyr<=4
gen byte selfemp=clslyr>=5 & clslyr<=6
keep if wageworker==1 | selfemp==1
```
**[inferred]** the expanded 1–4 wage-worker range likely splits private
for-profit / private nonprofit / government-federal / government-state-
local into four separate codes, and 5–6 likely splits self-employed
incorporated / unincorporated — a standard finer-grained "class of worker"
scheme, but this specific 6-category breakdown is not confirmed against any
dictionary available in this repo (the raw-CPS `cowlast` field only
documents a 5-category, `aa_clean`-name-mismatched scheme, so it cannot be
used to confirm the exact 1976+ code boundaries).

### 9.2 Industry → private-household flag (`phh`)

**Purpose**: flags workers in the "private households" industry (i.e.
domestic service — the file's own comment reads *"drop agriculture/create
private HH main industry last year,"* though no agriculture-specific drop
is actually present in the code — likely a stale/copy-pasted comment).

| Period | Industry code(s) for `phh==1` |
|---|---|
| **1962** | `indlyr==32` |
| **1964–1967** | `indlyr==33` |
| **1968–1970** | `indlyr==816` |
| **1971–1975, 1976–1978** | `indlyr==769` |
| **1979–1982** | `indlyr==769` |
| **1983–1987, 1988–1991** | `indlyr==761` |
| **1992–2009** | `indlyr==761` |

**[inferred]** this step-function pattern (a single 2–3 digit code that
changes at 1968, 1971, 1983) tracks the well-known history of the Census
industry (and occupation) classification system being revised roughly
every decade (major revisions around 1970, 1980/1983, and 1990/1992) — the
"private households" industry code shifting as the whole classification
scheme was periodically renumbered is a standard, expected artifact of
that history, not something specific to this repo's data. The exact numeric
values themselves are stated directly in the code, not guessed; only the
*reason* they change at these particular boundaries is inferred.

### Step outcomes

**Output variables**: `wageworker`, `selfemp`, `phh` (all saved in every
final output); `occ` (saved from 1968–1975 onward only).
**Temporary variables**: none.
**Propagated variables**: `clslyr`/`_clslyr` are dropped implicitly (never
appear in any `keep` list); `indlyr` likewise never appears in a `keep`
list — both are fully consumed by this step.

---

## 10. Weeks/hours-derived flags and aggregation weights

### Required variables

**Shared**: `_wkslyr` (weeks last year — final, post-imputation for
pre-1976), `hrslyr` (hours/week last year — final, post-imputation for
pre-1976), `wgt`.

### Procedures

**Shared, all periods**:
```
gen byte fullyear=_wkslyr>=40 & _wkslyr<=52
label variable fullyear "worked 40 to 52 weeks last year"

gen wgt_wks=wgt*_wkslyr
gen wgt_hrs=wgt*_wkslyr*hrslyr
gen wgt_hrs_ft=wgt*hrslyr
```
`fullyear` is a standalone full-year-worker flag (independent of the
`fulltime` hours-based flag built in §6.2/§9.1's period tables). The three
derived weights are person-weight × labor-supply measures, intended for use
as analysis weights when aggregating to weeks- or hours-weighted statistics
(e.g. total hours worked, rather than head-count).

**1979+ blocks only** — `fulltime` (hours ≥35/week, full-time-last-year
flag) is (re-)built here directly from `ftpt`, rather than inside the §6.2
hours-bracket-dummy block (which doesn't exist in 1979+ blocks since no
regression imputation is needed there):
```
gen byte fulltime=ftpt==1 | ftpt==3
label variable fulltime "usually worked 35+ hours per week last year"
```
Same `ftpt==1|3` rule as 1968–1978 (§6.2), just relocated in the file since
the hours-bracket machinery it used to sit alongside is gone.

### Step outcomes

**Output variables**: `fullyear`, `wgt_wks`, `wgt_hrs`, `wgt_hrs_ft`,
`fulltime` (all saved in every final output).
**Temporary variables**: none.
**Propagated variables**: `_wkslyr`, `hrslyr`, `wgt` (all already
propagated from §6/§7, reused here without modification).

---

## 11. Price deflators (`cpi.do`, `gdpmar.do`) and the income-year shift

### Required variables

**Shared**: `year` (survey year, before the final `year=year-1` shift — see
below).

### Procedures

**Shared, all periods, immediately before the topcode/wage steps**:
```
gen gdpyear = year-1
do gdpmar
do cpi
drop gdpyear
```
Both sub-routines build a `gdpyear`-keyed lookup (`gen gdp=0` /
`gen cpi=0`, then a long list of `replace ... if gdpyear==YYYY`), producing
two deflator variables:

- **`gdp`** (`gdpmar.do`): GDP personal-consumption-expenditure price
  index, rebased to 2008 dollars, i.e. `gdp = 109.031 / <raw PCE index for
  gdpyear>`, where `109.031` is the file's own 2008 index value (comment:
  *"convert prices to 2008$ using personal consumption expenditure
  deflator... taken from BEA website... Table 1.1.4"*).
- **`cpi`** (`cpi.do`): Consumer Price Index, similarly rebased to 2008$,
  i.e. `cpi = 215.3 / <raw CPI for gdpyear>`, where `215.3` is the file's
  own 2008 CPI value.

Comment: *"the indexes are for the year prior to the CPS year i.e. the year
income variables refer to"* — since March CPS income questions ask about
the **prior calendar year's** earnings, `gdpyear = year-1` correctly aligns
the deflator to the income reference period, not the survey date. Both
tables have **no entry for `gdpyear==1962`**, consistent with 1963 being
skipped entirely (§2) — 1963's income year would be 1962, which is never
needed.

Later in every block, **after** the wage/topcode steps (§12) are complete:
```
replace year=year-1
label variable year "year income earned"
```
This is a **destructive, permanent redefinition** of `year` itself — the
value saved to the final output is the **income-earned year**, not the CPS
survey year (e.g. survey year 1962 is saved with `year==1961`). Anyone
consuming the cleaned output needs to know `year` means "year the income
was earned," not "year the interview happened."

### Step outcomes

**Output variables**: `gdp`, `cpi`, `year` (all saved — `year` now means
income-earned year, not survey year).
**Temporary variables**: `gdpyear` (dropped immediately after use).
**Propagated variables**: none new — `gdp`/`cpi` feed directly into §12.

---

## 12. Income topcoding and wage construction

The single most intricate theme, because Census-published income topcodes
change nearly every few years and the multiplier convention (see below) is
applied consistently across all of them.

### Required variables

**Shared through 1979–1987**: `_incse` (self-employment income),
`_incfrm` (farm income), `_incwag` (wage & salary income) — three separate
income source fields.

**1988–1991, 1992–2009**: `incwg1` (wage income), `incer1` ("earnings" —
self-employment/farm combined **[inferred]**, based on the naming pattern
and its co-occurrence with `ernsrc` in §5), replacing the three-field
scheme above.

**Shared**: `_wkslyr`, `hrslyr`, `wageworker`, `gdp` (§11).

### 12.1 The topcode multiplier (1.5×)

**Shared concept, all periods, applied to whichever income fields exist**:
values sitting exactly at that year's published Census topcode are
multiplied by 1.5 — e.g.:
```
replace _incse=_incse*1.5  if _incse==90000  & year>=1962 & year<=1964
replace _incfrm=_incfrm*1.5 if _incfrm==90000 & year>=1962 & year<=1964
replace _incwag=_incwag*1.5 if _incwag==90000 & year>=1962 & year<=1964
```
repeated for each historical topcode/year-range pair:

| Years (income-earned, i.e. `year` **before** the §11 shift) | Topcode value |
|---|---|
| 1962–1964 | 90,000 |
| 1965–1967 | 99,900 |
| 1968–1981 | 50,000 |
| 1982–1984 | 75,000 |
| 1985–1987 | 99,999 |

**[inferred]** the `*1.5` rule is the standard convention (attributed
explicitly, elsewhere in-file, to Katz–Murphy 1992 — see §12.3) for
approximating the true value of a topcoded observation, on the assumption
that the mean value of incomes above the topcode is roughly 1.5× the
topcode itself. This is asserted in the file via the "following Katz-Murphy
(1992)" comment attached to the *bottom*-code flags (§12.3), and applied
consistently to the topcode-multiplier step even though that specific step
carries no citation of its own.

*Port status (EP-83):* the Polars pipeline multiplies only where the file holds the topcode
itself and applies `threshold × multiplier` (D-59, D-63, D-64); this section describes aa_clean, not the port.

**1988–1991, 1992–2009** — same concept, restructured as per-year scalars
rather than a fixed multi-year table, since the topcode itself now changes
almost annually:
```
if year==1988 {scalar MAXER = 99999}
if year==1989 {scalar MAXER = 99999}
...
if year==1996 {scalar MAXWG = 25000}
...
replace incer1=MAXER*1.5 if incer1!=. & incer1>=MAXER
replace incwg1=MAXWG*1.5 if incwg1!=. & incwg1>=MAXWG
```
`MAXER` (earnings/self-employment topcode) and `MAXWG` (wage topcode) are
set per calendar year via a long `if year==YYYY {scalar ...}` chain,
covering both a 1988–1991 copy (with entries as far out as 2003, dead code
in that block since the loop only ever reaches `year<=1991`) and a fuller
1992–2009 copy (entries through 2009). **[inferred]** `MAXWG` visibly drops
from 99,999 to 25,000 starting in 1996 — this is a real, Census-documented
change in how wage topcodes are published from that point on (not a data
error). `MAXWG` tops only `incwg1`, the wage outside the longest job, while
`incer1` has its own `MAXER`; the anomaly came from applying `MAXWG` to all of
`INCWAGE` (D-59, `docs/cleaning_known_issues.md`).

### 12.2 Topcode flags (`tcwkwg`, `tchrwg`)

**Shared concept, coded differently depending on the income-field split**:

**Through 1979–1987** (three-field era):
```
gen tcwkwg=0
replace tcwkwg=1 if (_incwag/_wkslyr) > (99900*1.5/40)   & year>=1962 & year<=1967
replace tcwkwg=1 if (_incwag/_wkslyr) > (50000*1.5/40)   & year>=1968 & year<=1981
replace tcwkwg=1 if (_incwag/_wkslyr) > (75000*1.5/40)   & year>=1982 & year<=1984
replace tcwkwg=1 if (_incwag/_wkslyr) > (99999*1.5/40)   & year>=1985 & year<=1987

gen tchrwg=0
replace tchrwg=1 if (_incwag/(_wkslyr*hrslyr)) > (99900*1.5/1400) & year>=1962 & year<=1967
[... analogous thresholds for the other year ranges, divisor 1400 instead of 40]
```
`tcwkwg` / `tchrwg` **[inferred]** = "topcoded weekly wage" / "topcoded
hourly wage" — flags raised when the *implied* wage rate (annual wage
income ÷ weeks, or ÷ weeks×hours) would itself exceed what the topcode
implies for a full-time worker, i.e. these flag individuals whose
*computed* wage rate is topcode-contaminated even before the wage variables
themselves are constructed. The `/40` and `/1400` divisors **[inferred]**
convert an annual topcode into an implied weekly (÷40 weeks) or hourly
(÷1400 = 40 weeks × 35 hours, roughly a full-time-year denominator) rate
ceiling.

**1988–1991, 1992–2009** — collapsed onto the combined `incer1+incwg1`,
using the per-year `MAXER`/`MAXWG` scalars:
```
gen tcwkwg = ((incer1+incwg1)/_wkslyr) > ((MAXER+MAXWG)*1.5/40)
gen tchrwg = ((incer1+incwg1)/(hrslyr*_wkslyr)) > ((MAXER+MAXWG)*1.5/1400)
```

### 12.3 Wage measures and bottom-code flags

**Shared, all periods** (income-field names vary as above):
```
gen winc_ws = _incwag/_wkslyr if wageworker==1 & _incwag>0
label variable winc_ws "weekly wage of wage and salary workers"

gen hinc_ws = winc_ws/hrslyr if wageworker==1 & _incwag>0
label variable hinc_ws "hourly wage of wage and salary workers"

gen byte bcwkwg=(winc_ws*gdp)<(40*(109.031/53.615))
label variable bcwkwg "wkwage<$40/wk in 1982$, using GDP PCE deflator"

gen byte bchrwg=(winc_ws*gdp/hrslyr)<(1*(109.031/53.615))
label variable bchrwg "hrwage<$1/hr in 1982$ following Katz-Murphy (1992), using GDP PCE deflator"

gen byte bcwkwgkm=(winc_ws*gdp)<(67*(109.031/53.615))
label variable bcwkwgkm "wkwage<$67/wk in 1982$, using GDP PCE deflator"

gen byte bchrwgkm=(winc_ws*gdp/hrslyr)<(1.675*(109.031/53.615))
label variable bchrwgkm "hrwage<$1.675/hr in 1982$ following Katz-Murphy (1992), using GDP PCE deflator"
```
`winc_ws`/`hinc_ws` (weekly / hourly wage, wage-and-salary workers) are
constructed only for `wageworker==1` records with positive wage income —
comment: *"flag those who earn below $1/hr using PCE deflator... flag their
hourly AND weekly wage since both implicitly depend on $1 per hour."*
`bcwkwg`/`bchrwg` **[inferred]** = "bottom-coded weekly/hourly wage" —
flags implausibly low wages (below $40/week or $1/hour, expressed in 1982
dollars via the `gdp` PCE deflator built in §11; `109.031/53.615` is the
ratio of the file's own 2008 and 1982 GDP-PCE index values, i.e. converting
a 1982-dollar threshold into the 2008-dollar units the rest of the pipeline
uses). The `...km` variants use a second, higher threshold ($67/week,
$1.675/hour) — **[inferred]** "km" = **Katz–Murphy**, matching both the
file's own naming (`clean6275km.do` etc.) and the explicit in-code citation
"following Katz-Murphy (1992)" on the non-`km` variant — most likely two
alternative bottom-code conventions from the same or a closely related
paper, kept side by side for sensitivity comparison rather than one being a
correction of the other.

**1988–1991, 1992–2009** — same formulas, using `incer1+incwg1` in place of
`_incwag`:
```
gen winc_ws=(incer1 + incwg1)/_wkslyr if wageworker==1 & incer1+incwg1>0
```

### 12.4 Wage windsorizing

**Introduced in 1968–1975** (comment: *"Windsorize Final Wages; Tal Gross;
August 10, 2004"*), and repeated with period-appropriate thresholds in
1976–1978 and 1979–1987/1988–1991/1992–2009:
```
replace hinc_ws=(99900*1.5/1400) if tchrwg & year>=1962 & year<=1967
replace hinc_ws=(50000*1.5/1400) if tchrwg & year>=1968 & year<=1981
replace hinc_ws=(75000*1.5/1400) if tchrwg & year>=1982 & year<=1984
replace hinc_ws=(99999*1.5/1400) if tchrwg & year>=1985 & year<=1987
```
Caps `hinc_ws` (hourly wage) at the implied topcode-derived ceiling for
anyone flagged `tchrwg` (§12.2) — comment (in `clean7678km.do`): *"We must
'windsorize' the final wages (in the cleaning code above, [an earlier
author] 'windsorizes' the raw wages (incwag, etcetera), but not the final
wages)"* — i.e. this is a deliberate second pass, added later than the
original cleaning logic, to also cap the *derived* wage measure
(`hinc_ws`), not just the raw income inputs (§12.1) that feed it. In
`clean7909km.do`'s 1988–1991/1992–2009 blocks, the same idea is applied
using the `MAXER+MAXWG` per-year scalars instead of the fixed thresholds.
**Absent from 1962 and 1964–1967** — those two blocks predate the 2004
addition and were apparently never retrofitted with it.

### Step outcomes (§12, combined)

**Output variables**: `winc_ws`, `hinc_ws`, `tcwkwg`, `tchrwg`, `bcwkwg`,
`bchrwg`, `bcwkwgkm`, `bchrwgkm` (all saved in every final output);
`_incse`/`_incfrm`/`_incwag`/`inc*` (raw income fields, saved via wildcard
`_inc*`/`inc*` in every `keep` list — the topcode-adjusted, but not
otherwise transformed, raw income values are retained alongside the
constructed wage measures).
**Temporary variables**: `MAXER`, `MAXWG` (Stata scalars, not variables —
exist only within a single loop iteration, not saved).
**Propagated variables**: `gdp` (from §11), `_wkslyr`/`hrslyr` (from §6),
`wageworker` (from §9).

---

## 13. Final variable selection

Every period block ends with an explicit `keep` list restricting the saved
dataset to a fixed schema, followed by `saveold <name>, replace`. The lists
are **not identical** across periods — tracking exactly which variables
survive to output is often the fastest way to tell what changed structurally
between two adjacent blocks.

| Variable | 1962 | 1964–67 | 1968–75 | 1976–78 | 1979–87 | 1988–91 | 1992–2009 |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| `wgt*`, `agely`, `exp`, `female`, `year`, `school`, `fulltime`, `fullyear`, `wageworker`, `selfemp`, `gdp`, `cpi`, `white`, `black`, `other`, `_wkslyr`, `hrslyr`, `hrslwk`, `phh`, `winc_ws`, `hinc_ws`, `tchrwg`, `tcwkwg`, `bchrwg`, `bcwkwg`, `bchrwgkm`, `bcwkwgkm`, `allocated` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `_grdhi`, `grdcom` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | — |
| `grdatn` | — | — | — | — | — | — | ✓ |
| `educomp` | — | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `studently` | ✓ | — | — | ✓ | ✓ | ✓ | ✓ |
| `occ` | — | — | ✓ | ✓ | ✓ | ✓ | ✓ |
| `_state` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| `state` (in addition to `_state`) | — | — | — | — | ✓ | ✓ | ✓ |
| `allocatedtemp` | — | — | — | ✓ | ✓ | — | — |
| `ernsrc` | — | — | — | — | — | ✓ | — |
| `_inc*` (wildcard: `_incse`,`_incfrm`,`_incwag`) | ✓ | ✓ | ✓ | ✓ | ✓ | — | — |
| `inc*` (wildcard: `incwg1`,`incer1`) | — | — | — | — | — | ✓ | ✓ |

Notable discrepancies worth flagging explicitly (both directly evident from
the `keep` lists, not inferred):

- **1962 uniquely drops `educomp`** from final output, even though every
  other period keeps it — `_grdhi`/`grdcom` are still saved, so `educomp`
  could be reconstructed downstream, but it isn't carried forward as-is.
- **Two parallel state fields** (`state` and `_state`) coexist from 1979
  onward with no apparent deduplication — both are saved unchanged.
- **`ernsrc`** (source-of-earnings) is saved only for 1988–1991, despite
  being referenced (and consumed, via `allocated`, §5) in both 1988–1991
  and 1992–2009 — it is not retained in the 1992–2009 output.

---

## Appendix A — Glossary of inferred / guessed meanings

Consolidated from the sections above, for quick reference. Everything here
is flagged **[inferred]** in its originating section; nothing here is
stated explicitly, with certainty, in an `aa_clean/` comment.

| Symbol | Guessed meaning | Basis |
|---|---|---|
| `_popstat` | Population type: civilian / armed forces / child | Matches raw-CPS `populat` field |
| `_esr` | Employment Status Recode, collapsed so code 7 = catch-all NILF | Matches raw-CPS `employm` field's code 7 (one of several NILF sub-codes there) |
| `ftpt` (1968+) | Full/part-time × full/part-year recode, codes 1 & 3 both "full-time" | Matches raw-CPS `fptfpar` field's coding exactly |
| `ftpt` (1962, 1964–67) | Same concept, different/simpler code scheme per year | Pattern doesn't fit the 1968+ scheme; not resolved |
| `hours==100` (1962) | "Not applicable / did not work" sentinel | Recoded to 0 in-file; no explicit comment |
| `clslyr` 1976+ (6-category) | Private for-profit / nonprofit / govt-federal / govt-state-local (wage) + self-employed inc./uninc. (self-employed) | Pattern inference from category-count expansion; not confirmed against any on-disk dictionary |
| `indlyr` code changes at 1968/1971/1983 for `phh` | Track periodic Census industry-classification revisions | General knowledge of Census classification history, not this repo's data |
| `school` tier labels (HSD/HSG/SMC/CLG/GTC) | High School Dropout / Graduate, Some College, College graduate, Graduate/post-college | Label abbreviations are literal in-code; expansions inferred from context |
| `cps_exper_post92.do` educomp table | Externally estimated mean years-of-schooling per (race, sex, `grdatn`) cell, sourced outside `aa_clean/` | No estimation code present in-repo; values are hardcoded constants |
| `incer1` | Combined self-employment + farm "earnings" (post-1988 field, replacing `_incse`+`_incfrm`) | Naming pattern + co-occurrence with `ernsrc` |
| `ernsrc==1` | "Primary earnings source is wage-and-salary employment" | Matches in-file comment's stated filtering logic |
| `tcwkwg` / `tchrwg` | "Topcoded weekly/hourly wage" flags | Naming pattern + threshold construction |
| `bcwkwg` / `bchrwg` | "Bottom-coded weekly/hourly wage" flags | Naming pattern + threshold construction + explicit "wkwage<$X" labels |
| `...km` suffix (`bcwkwgkm`, `bchrwgkm`, and the `clean*km.do` filenames) | Katz–Murphy (1992) | Matches the explicit in-code citation on the sibling non-`km` flags |
| `109.031/53.615`, `109.031/109.031` etc. | 2008-dollar / 1982-dollar (or other year) GDP-PCE index ratios, used to convert fixed 1982$ thresholds into the pipeline's 2008$ units | Directly computable from `gdpmar.do`'s own table — not really a guess, just unstated arithmetic |

## Appendix B — Notable code quirks (observed, not inferred)

- **`hrsly=98 if hrslyr==99`** (1976+ blocks): looks like a typo but is
  valid Stata variable-name abbreviation, resolving to `hrslyr`.
- **1964–1967's `hours==99` → 0** (not 98, unlike every other period):
  a genuine, easy-to-miss inconsistency directly visible in the code.
- **`109.031/3.615`** (`clean7678km.do:334`, the lone `bcwkwg` there): a
  copy-paste typo for `109.031/53.615`; `cps_tables.KM_1982_DEFLATOR_REF`
  does not replicate it.
- **Dead scalar branches**: the 1988–1991 block's `MAXER`/`MAXWG`
  `if year==YYYY` chain includes entries through 2003 even though that
  loop only ever processes 1988–1991 — harmless (never triggered) but
  carried over from a later revision without trimming.
- **Stale comment**: §9.2's *"drop agriculture/create private HH main
  industry last year"* — no agriculture-specific drop is actually present
  in the code near this comment.
- **`allocatedtemp`** exists only in 1976–1978 and 1979–1987, explicitly
  described as a diagnostic ("checking consistency with Katz Autor"), never
  used to filter anything.
- **1963 is skipped entirely** (no education variables that year) — visible
  both in the file header comment and in the deflator tables' missing
  `gdpyear==1962` entry.
