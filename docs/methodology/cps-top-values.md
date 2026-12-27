# CPS: topcoded wages

The public files do not show the highest earnings. A *threshold* (topcode) is the value above which earnings are
hidden; a *hit* is a wage at it. All years are survey years. The two researches treat hits differently, and this is the
main difference between them.

## What the file holds

| Survey years | Value of a wage above the threshold |
|---|---|
| to 1995 | the threshold itself |
| 1996–2010 | a replacement by the Census Bureau, the mean of similar persons |
| from 2011 | a value swapped between persons of similar rank |

Through 1987 the variable is `INCWAGE`; from 1988 `INCLONGJ` and `OINCWAGE` have separate thresholds and are treated
separately, before they are added into the [annual wage](cps-wages.md#annual-wage). In both researches a hit is flagged, and
the source variable stays unchanged beside the new one (D-33).

## `cps`

`cps` replicates Katz and Murphy with the rules of `aa_clean`.

### Annual wage

| Survey years | Variable | Threshold | Hit |
|---|---|---|---|
| 1962–1964 | `INCWAGE` | 90,000 | equal |
| 1965–1967 | `INCWAGE` | 99,900 | equal |
| 1968–1981 | `INCWAGE` | 50,000 | equal |
| 1982–1984 | `INCWAGE` | 75,000 | equal |
| 1985–1987 | `INCWAGE` | 99,999 | equal |
| 1988–1995 | `INCLONGJ` | 99,999 | at or above |
| 1996–2002 | `INCLONGJ` | 150,000 | at or above |
| 2003–2009 | `INCLONGJ` | 200,000 | at or above |
| 1988, 1990, 1992–1995 | `OINCWAGE` | 99,999 | at or above |
| 1989 | `OINCWAGE` | 95,000 | at or above |
| 1991 | `OINCWAGE` | 90,000 | at or above |
| 1996–2002 | `OINCWAGE` | 25,000 | at or above |
| 2003–2009 | `OINCWAGE` | 35,000 | at or above |

- **A hit becomes 1.5 × threshold in every year through 2009** (D-59, D-63, D-107). This is the factor of Katz and Murphy: mean
  earnings above the threshold are taken to be about one and a half times the threshold.
- **The factor is kept where it does not fit the file.** From 1996 the file already holds a replacement above the threshold,
  and the factor discards it. D-59 first planned to switch it off in such years. D-107 keeps it, because `cps` is a
  replication and better top values are the purpose of `inequality`. With 1.0 or 2.0 instead of 1.5 the coefficient on relative supply
  moved by 0.02–0.03 and fitted the published one worse.
- **From 2010 nothing is adjusted** (D-132): `cps` has no thresholds and no cap, and wages are as delivered. The flags of hits and
  of high weekly and hourly wages are null, which means not checked, not "not topcoded". Means may
  jump between 2009 and 2010, most of all for college graduates; the college premium did not (0.678, 0.677 and 0.675 in survey
  years 2009–2011, EP-87).
- **1962–1964.** Only a wage of exactly 90,000 is a hit, so one of 99,900 would stay as it is.

### Weekly and hourly wages

Short work can turn a wage below the annual threshold into an implausible weekly or hourly wage. With $L$ equal to
1.5 × threshold, and from 1988 to 1.5 × the sum of both thresholds (D-62):

- a weekly wage above $L / 40$ is flagged (`_prov_wage_rate_topcode_wk`) but not changed;
- an hourly wage above $L / 1400$ is flagged (`_prov_wage_rate_topcode_hr`) and **set to** $L / 1400$. The 1,400 hours are 40
  weeks of 35 hours.

This holds in every year through 2009, also in 1962 and 1964–67, where `aa_clean` has no cap. In
1962–64 $L$ uses the annual threshold of 90,000, where `aa_clean` uses 99,900.

## `inequality`

`inequality` replaces a hit by a plausible value for that person (D-107). It serves research on inequality, where the shape of
the top matters.

| Survey years | Value of a hit |
|---|---|
| 1962–1993 | a draw from a Pareto tail fitted to that year |
| 1994–2010 | the person's own swap value from the Census Bureau; the Pareto tail if there is none |
| 2011–2025 | as delivered, since the file is already swapped |

For each variable two more columns keep the threshold and the method (`delivered`, `swap` or `pareto`), so a model can
treat the value as censored.

### Thresholds

The thresholds are the official ones of the IPUMS table "Income Top Codes" (D-109).

| Survey years | `INCWAGE` | Hit |
|---|---|---|
| 1962–1967 | 99,999 | at or above |
| 1968–1981 | 50,000 | at or above |
| 1982–1984 | 75,000 | at or above |
| 1985–1987 | 99,999 | at or above |

| Survey years | `INCLONGJ` | Hit |
|---|---|---|
| 1988–1995 | 99,999 | at or above |
| 1996–2002 | 150,000 | above |
| 2003–2010 | 200,000 | above |
| 2011–2014 | 250,000 | at or above |
| 2015 | 280,000 | at or above |
| 2016–2018 | 300,000 | at or above |
| 2019 | 310,000 | at or above |
| 2020 | 360,000 | at or above |
| 2021 | 350,000 | at or above |
| 2022–2023 | 400,000 | at or above |
| 2024 | 415,000 | at or above |
| 2025 | 458,000 | at or above |

| Survey years | `OINCWAGE` | Hit |
|---|---|---|
| 1988–1995 | 99,999 | at or above |
| 1996–2002 | 25,000 | above |
| 2003–2010 | 35,000 | above |
| 2011 | 47,000 | at or above |
| 2012–2013 | 50,000 | at or above |
| 2014 | 46,000 | at or above |
| 2015 | 56,000 | at or above |
| 2016–2017 | 55,000 | at or above |
| 2018 | 56,000 | at or above |
| 2019 | 60,000 | at or above |
| 2020 | 70,000 | at or above |
| 2021 | 65,000 | at or above |
| 2022 | 75,000 | at or above |
| 2023 | 83,991 | at or above |
| 2024 | 85,000 | at or above |
| 2025 | 90,000 | at or above |

- **Exception: 1968–1975.** IPUMS prints 99,999, marked as inferred. The data have 34–154 persons a year at exactly 50,000 and
  none above, as in 1976, where 50,000 is official.
- **1962–1967 have no hits.** The data stop at 99,900.
- **1989 and 1991.** The values 95,000 and 90,000 of `aa_clean` for `OINCWAGE` are the largest values in the file, not
  thresholds.
- **"Above" in 1996–2010.** The Census Bureau then replaced only values above the threshold, so a wage equal to it is a true
  report. With this rule the number of hits in `INCLONGJ` equals that of the Census swap file in 1997–2003 and 2006–10.
- **From 2011** the flag also marks true reports equal to the threshold (117 of 931 in 2012). Wages are not affected.
- **A year without a threshold is an error.**

### Pareto tail

Above a value $x_0$ wages are taken to follow $\Pr(X > x) = (x_0 / x)^{\alpha}$. One $\alpha$ is estimated for each year and group (D-108).

- **Population of the fit:** persons with a positive wage in a wage and salary job, allocated wages included.
- **Start of the tail:** $x_0$ is the weighted 90th percentile of these wages. From there the mean above the threshold,
  relative to it, is close to the means published by the Census Bureau (1.36 against 1.33 in 1981, 1.50 against 1.48 in 1988); from
  the 80th percentile it is larger.
- **Estimator:** weighted maximum likelihood, with hits as censored at the threshold $T$:

$$
\hat\alpha = \frac{\sum_{i \notin C} w_i}{\sum_{i \notin C} w_i \ln(x_i / x_0) + \ln(T / x_0) \sum_{i \in C} w_i}
$$

  where $C$ is the set of hits, $w_i$ the person weight, and the sums run over wages from $x_0$ up.
- **Value of a hit:** a random draw $T\, U^{-1/\alpha}$, with $U$ uniform on (0, 1). The draw is fixed for a person: it depends only on
  a seed, the survey year, the person and the variable. The mean of the tail, $T \alpha / (\alpha - 1)$, would overstate mean log
  wages, and with them the college gap by up to 0.0035 in 1993, while the noise of the draws is at most 0.0009. Mean and mean log
  are available as settings.

Groups from 1988:

| Variable | Group | $\alpha$ |
|---|---|---|
| `INCLONGJ` | longest job is a wage job | own |
| `INCLONGJ` | longest job is not a wage job | own, fitted on all persons of the group, as in Heathcote et al. (2023) |
| `OINCWAGE` | everybody | that of the first group |

`OINCWAGE` borrows its $\alpha$ because few of its values lie near the threshold. This departs from Heathcote et al., who fit each
component; it concerns 13 persons in 1988–93, and in 1994–95 the 30 without a usable swap value.

Estimates of $\alpha$ are 3.3–4.0 through 1987 and 3.0–3.4 in 1988–93 for wage earners, and 2.0–2.2 in 1988–93 for the
self-employed.

### Census swap values

For 1994–2010 the Census Bureau published the values that its later method, swapping between persons of similar rank, would
have given. They replace the hits (D-107).

- **Link:** the household number `HSEQ` and the person number, where the Census number equals `PERNUM` + 40.
- **A hit without a swap value, or with one below the threshold,** takes the Pareto tail of its year. No published rule for such
  persons was found. The delivered value was rejected as a fallback: it is the threshold itself in 1994–95 and wrong in 2000.
- **Limit:** if more than 3% of the hits of a year have no usable value, the cleaning stops.
- **Not used before 1994,** although values exist, because they rest on data that the Census Bureau had itself
  censored. Hoffmann, Lee and Lemieux see a jump at 1993/94.

### Hourly cap

There is no cap on the hourly wage by default (D-110). The cap of `cps` equals 2.14 thresholds a year at 2,000 hours, and the mean
swap values are 2.0–2.2 thresholds, so it would cut genuine wages. A setting applies the cap of `cps` through 2009, with the
thresholds of `inequality`.

Without a cap the hourly table keeps some outliers of persons with very few hours. This is accepted for now: the models use
weekly wages.
