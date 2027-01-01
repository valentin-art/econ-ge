# PSID: sources and bronze

What is taken from the Panel Study of Income Dynamics (PSID) and how it is stored before any cleaning. Codes, samples
and variables built from these files belong to later phases. Agents write this code without access to the data, and
the user runs every check on them (D-134, D-135, D-138), so this document gives no figures from the data.

## Files

Bronze takes 44 files (D-136): the family files of the 43 waves 1968–2023 (yearly through 1997, every second year from
1999) and the cross-year individual file `IND2023ER`. Each is the archive that the PSID distributes, with the data as
text of fixed width and a Stata setup file. Column positions, types, labels and the expected number of rows are read
from the setup file in the same archive, so the layout and the data are of one release.

The Retrospective Occupation–Industry files are not used: the family files of 1968–1980 already hold their three-digit
codes for heads and wives.

The archives and everything built from them stay under `PSID_ROOT`, outside the repository and apart from the other data.

## Variables

Bronze keeps only the variables listed in `config/parsing/psid/variables.yaml` (D-136): 243 from the family files and 314
from the individual file. A later phase adds the variables that it needs, and bronze is built again.

| Group | File | Waves |
|---|---|---|
| Interview number | family | 1968–2023 |
| Family number `V3` | family | 1968 |
| Interview number, relation to the head or reference person | individual | 1968–2023 |
| Person number | individual | 1968 |
| Sequence number | individual | 1969–2023 |
| Individual weight (core; core and immigrant from 1997) | individual | 1968–2023 |
| Cross-section individual weight | individual | 1997–2023 |
| Latino sample weight, combined sample weight | individual | 1990–1995 |
| Sampling error stratum and cluster, sex, sample or nonsample | individual | one value per person |
| Age | individual | 1968–2023 |
| Birth year, for the repair between waves (D-148) | individual | 1983–2023 |
| Years of school | individual | 1968, 1972, 1975–2023 |
| Race and marital status of the reference person | family | 1968–2023 |
| Race of the spouse | family | 1985–2023 |
| New reference person or spouse, to find own answers on education (D-156) | family | 1976–2011, by variable |
| GED status of the reference person and the spouse (D-156, D-159) | family | 1985–1990 |
| Education module: grade, GED (D-156) | individual | 1995 |
| School dates for the repair of education (D-157) | both | 1985, 1995, 2009 |

The individual variables are chosen by their labels, and a test compares the list with the labels. The weight at birth
(`ER32014`) is not a sample weight and is left out.

## Types and missing values

- A variable that the setup file marks as a string stays a string, without outer spaces. The others are whole numbers,
  except the listed decimals (D-137). The width of each field is kept in the manifest, so a leading zero can be restored.
- A blank field is null. Codes such as 0, 9 and 999 stay as delivered: their meaning differs between variables and
  waves, and cleaning them is a rule of silver.
- Names, codes and rows are unchanged.

**Decimals.** The setup files do not say which variables have decimals. The codebook formats and the field widths show
that the point is written in the text, so the numbers are not scaled. The 55 decimal variables, all of them weights, are
marked in the list. If a marked variable had no point in any value, the point would be only implied and every value
wrong by a factor of 10 or 100; the check `decimal_point` stops such a file.

## Checks

A file is written only if all its checks pass. A failed file keeps its earlier version, and the others are still built.

| Check | Fails when | What to do |
|---|---|---|
| `archive_present` | the archive is missing | put it into `raw/` as `fam1970.zip`, in small letters |
| `archive_readable` | the archive is damaged or is not a zip file | download it again, logged in |
| `archive_members` | it does not hold exactly one data file and one setup file | download it again and do not unpack or repack it |
| `setup_identity` | the setup file belongs to another file | put the right archive under this name |
| `setup_syntax`, `setup_columns`, `setup_positions` | the setup file cannot be read in full, its columns or labels do not agree with its header, or the column positions leave a gap or overlap | download it again; if it stays, PSID changed the format: open an issue |
| `listed_variables` | a listed variable is not in the file | check the name and wave of a variable you added; otherwise download again; if it stays, open an issue |
| `decimal_type` | a listed decimal is a string | remove it from `decimals` |
| `record_length`, `row_count` | a record has another length than the layout, or the number of records is not that of the setup file | download it again; if it stays, open an issue |
| `numeric` | a number cannot be read | list a variable you added under `decimals` if the codebook shows decimals; otherwise download again; if it stays, open an issue |
| `decimal_point` | a decimal variable has no written point | remove it from `decimals` if the codebook shows whole numbers; otherwise open an issue |
| `written_file` | the file read back from disk differs from what was written | check the disk and the container, and run again |
| `bronze_manifest`, a warning | the list of finished files, `_MANIFEST.yaml`, is damaged | nothing: the requested files are built again; after `--file`, run once without it |

The job prints one line per file: `pass`, `unchanged`, the failed check with its variable, or the class and code line of
an unexpected error (D-138). Under the first line of each check it prints what happened and what to do (D-161). A mistake in
`variables.yaml` is named with its key or line (D-162). None of them holds a value.
