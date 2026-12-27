# Capital: the BEA panel

The panel gives, for each year, the stock, the services, the user cost and the income of two kinds of capital,
IT and non-IT, together with output and its price. It follows the user-cost approach of Hall and Jorgenson. The
method is recorded as it stands in D-131; the entry gives no reasons beyond those in the code, and this document
says where a reason is missing.

One row is one calendar year, 1977–2024. Values in dollars are in millions.

## Sources and window

| Series | BEA table | Line |
|---|---|---|
| Current-cost net stock, $V_{j,t}$ | Fixed Assets 2.1 (`FAAt201`) | by asset |
| Quantity index of the net stock, $Q^N_{j,t}$ | Fixed Assets 2.4 (`FAAt204`) | by asset |
| Current-cost investment, $X_{j,t}$ | Fixed Assets 2.5 (`FAAt205`) | by asset |
| Quantity index of investment, $Z_{j,t}$ | Fixed Assets 2.6 (`FAAt206`) | by asset |
| Net operating surplus, $\text{NOS}_t$, nonfarm nonfinancial private business | NIPA 1.16 (`T11600`) | 2 |
| Gross value added, nominal, nonfarm business | NIPA 1.3.5 (`T10305`) | 3 |
| Gross value added, real, nonfarm business | NIPA 1.3.6 (`T10306`) | 3 |

NIPA 1.14 (`T11400`, corporate business) is downloaded for comparisons of scope and does not enter the panel.

- **Years used:** 1975–2024. The code gives as the reason that the asset detail is reliable from 1975.
- **Base year:** 1990, written `ref` below. It is the project's own normalisation: indices equal 1 in that year. No
  reason was recorded for the choice.
- **First year of the panel:** 1977. Price changes start in 1976, and the capital services index needs shares in two
  adjacent years, so two years are lost.

The panel sums assets into two groups already in silver, although other sources aggregate only in gold. This is
a known exception (D-24), to be revisited with the specification of the general-equilibrium model.

## Assets, depreciation and the IT group

The index $j$ is one detailed asset, a line of the Fixed Assets tables; $s$ is a group, IT or non-IT. Sums over
$j \in s$ run over the nonresidential assets of the group.

- **Residential assets are excluded** (10 lines: 34 and 67–75).
- **Depreciation** is geometric, with one rate per asset that does not change over time:
  $\delta_j = d_j / T_j$, the declining-balance rate over the service life. The code cites Fraumeni (1997, *Survey of
  Current Business*, Table 1) for all rates. It does not say how the rates of assets that BEA capitalised after 1997,
  such as R&D and entertainment originals, were chosen.
- **IT capital** is computers, communication equipment, communication structures, software and R&D. Everything else
  is non-IT, including medical, photocopy and office equipment and entertainment originals. No reason was recorded for
  counting R&D and communication structures as IT. Both widen the group beyond information technology in the narrow
  sense, and R&D and structures depreciate more slowly than computers and software.

IT assets (17 lines):

| BEA line | Asset | $\delta_j$ |
|---|---|---|
| 5 | Computers and peripheral equipment | 0.315 |
| 6 | Communication equipment | 0.110 |
| 53 | Communication structures | 0.020 |
| 79 | Prepackaged software | 0.550 |
| 80 | Custom software | 0.330 |
| 81 | Own-account software | 0.330 |
| 85 | Pharmaceutical and medicine manufacturing | 0.200 |
| 86 | Chemical manufacturing excl pharma | 0.200 |
| 87 | Semiconductor and electronic components | 0.200 |
| 88 | Other computer and electronic products | 0.200 |
| 89 | Motor vehicles and parts manufacturing | 0.200 |
| 90 | Aerospace products and parts | 0.200 |
| 91 | Other manufacturing R&D | 0.200 |
| 93 | Scientific R&D services | 0.200 |
| 94 | All other nonmanufacturing R&D | 0.200 |
| 96 | Universities and colleges R&D | 0.200 |
| 97 | Other nonprofit institutions R&D | 0.200 |

Non-IT assets (49 lines):

| BEA line | Asset | $\delta_j$ |
|---|---|---|
| 7 | Medical equipment and instruments | 0.165 |
| 8 | Nonmedical instruments | 0.135 |
| 9 | Photocopy and related equipment | 0.180 |
| 10 | Office and accounting equipment | 0.315 |
| 12 | Fabricated metal products | 0.092 |
| 13 | Engines and turbines | 0.079 |
| 14 | Metalworking machinery | 0.123 |
| 15 | Special industry machinery, n.e.c. | 0.103 |
| 16 | General industrial, incl. materials handling | 0.107 |
| 17 | Electrical transmission and distribution | 0.050 |
| 20 | Light trucks (including utility vehicles) | 0.154 |
| 21 | Other trucks, buses, and truck trailers | 0.154 |
| 22 | Autos | 0.192 |
| 23 | Aircraft | 0.083 |
| 24 | Ships and boats | 0.075 |
| 25 | Railroad equipment | 0.066 |
| 27 | Furniture and fixtures | 0.115 |
| 28 | Agricultural machinery | 0.118 |
| 29 | Construction machinery | 0.155 |
| 30 | Mining and oilfield machinery | 0.150 |
| 31 | Service industry machinery | 0.163 |
| 32 | Electrical equipment, n.e.c. | 0.110 |
| 33 | Other nonresidential equipment | 0.150 |
| 38 | Office | 0.028 |
| 41 | Hospitals | 0.028 |
| 42 | Special care | 0.028 |
| 43 | Medical buildings | 0.028 |
| 44 | Multimerchandise shopping | 0.028 |
| 45 | Food and beverage establishments | 0.034 |
| 46 | Warehouses | 0.025 |
| 47 | Other commercial | 0.028 |
| 48 | Manufacturing | 0.031 |
| 51 | Electric | 0.020 |
| 52 | Other power | 0.020 |
| 55 | Petroleum and natural gas | 0.075 |
| 56 | Mining | 0.075 |
| 58 | Religious | 0.026 |
| 59 | Educational and vocational | 0.026 |
| 60 | Lodging | 0.026 |
| 61 | Amusement and recreation | 0.026 |
| 63 | Air transportation structures | 0.020 |
| 64 | Land transportation structures | 0.020 |
| 65 | Farm structures | 0.024 |
| 66 | Other structures | 0.026 |
| 99 | Theatrical movies | 0.120 |
| 100 | Long-lived television programs | 0.120 |
| 101 | Books | 0.120 |
| 102 | Music | 0.120 |
| 103 | Other originals | 0.120 |

## Prices and real stocks

The price of investment in asset $j$ is the ratio of its nominal to its quantity index:

$$
p^I_{j,t} = \frac{X_{j,t}/X_{j,\text{ref}}}{Z_{j,t}/Z_{j,\text{ref}}}
\qquad (p^I_{j,\text{ref}} = 1)
$$

The real net stock is the 1990 stock moved by the quantity index, in 1990 dollars:

$$
K^N_{j,t} = V_{j,\text{ref}} \cdot \frac{Q^N_{j,t}}{Q^N_{j,\text{ref}}}
$$

In 1990 the price is 1, so the nominal and the real stock coincide.

## Expected price changes

$$
\bar\pi_{j,t} = \max\left\{\operatorname{MA}_3\!\left(\frac{p^I_{j,t}}{p^I_{j,t-1}} - 1\right),\; -0.40\right\}
$$

- **Three-year centred average.** Yearly price changes of IT assets are too noisy to enter the user cost directly; the
  code calls this window standard in the literature. An average needs at least two years, so the ends of the window
  use two: 1976 averages 1976 and 1977, and 2024 averages 2023 and 2024. The value for 2024 is therefore less smooth
  and changes when the next year is added.
- **Floor of −40% a year**, applied after averaging, against extreme values early in the sample. The code gives no
  source for the level.

## Internal rate of return

One rate for all assets, chosen so that capital income is exhausted by the return on all assets net of their price
changes:

$$
r_t = \frac{\text{NOS}_t + \sum_j \bar\pi_{j,t} V_{j,t}}{\sum_j V_{j,t}}
$$

Net operating surplus is already net of depreciation, so $\delta_j$ does not appear; adding it would count
depreciation twice.

**Scopes do not match.** The stock in the denominator covers all private nonresidential assets, including farm,
financial and nonprofit owners. The surplus in the numerator covers nonfarm nonfinancial business only. All else
equal, this makes $r_t$ too low. The code calls the pair the best available match for a stock by asset, and puts the
farm part below 1% of the stock; it gives no size for the financial and nonprofit parts.

## User cost and capital income

$$
p^K_{j,t} = p^I_{j,t}\,(r_t + \delta_j - \bar\pi_{j,t}),
\qquad
RI_{j,t} = p^K_{j,t}\, K^N_{j,t}
$$

The net rate $r_t + \delta_j - \bar\pi_{j,t}$ is not restricted to be positive. The sum of $RI_{j,t}$ over all assets
equals net operating surplus plus depreciation only approximately, because $p^I_{j,t} K^N_{j,t}$, which uses the price
of investment, need not equal $V_{j,t}$.

The share of each asset in the income of its group, and the depreciation rate of the group:

$$
\omega_{j,t} = \frac{RI_{j,t}}{\sum_{i \in s} RI_{i,t}},
\qquad
\delta^s_t = \sum_{j \in s} \omega_{j,t}\,\delta_j
$$

The rate of an asset is fixed, so the group rate changes only with the income shares. Columns `delta_it`,
`delta_nonit`.

## Capital services

$$
\Delta \ln K^s_t = \sum_{j \in s} \bar\omega_{j,t}\,\Delta \ln K^N_{j,t},
\qquad \bar\omega_{j,t} = \tfrac12(\omega_{j,t}+\omega_{j,t-1})
$$

$K^s_t = \exp\!\left(\sum_{\tau \le t} \Delta \ln K^s_\tau\right)$, divided by its value in 1990. This is a Törnqvist
index: assets are weighted by the income they earn, not by their value, so that computers and buildings are not simply
added up. Columns `cap_it_real_idx`, `cap_nonit_real_idx`.

## Columns of the panel

| Columns (`it` and `nonit`) | Definition |
|---|---|
| `cap_*_nom` | $\sum_{j \in s} V_{j,t}$ |
| `cap_*_real` | $\sum_{j \in s} K^N_{j,t}$, 1990 dollars |
| `cap_*_nom_idx` | `cap_*_nom` over its value in 1990 |
| `cap_*_real_idx` | $K^s_t$, the services index, **not** the ratio of `cap_*_real` |
| `rent_*_nom` | $p^s_t = RI^s_t / K^s_t$ with $RI^s_t = \sum_{j \in s} RI_{j,t}$; millions of dollars per unit of an index that is 1 in 1990 |
| `rent_*_real` | $p^s_t / P^Y_t$ |
| `share_*` | $RI^s_t / Y^{\text{nom}}_t$ |
| `delta_*` | $\delta^s_t$ |
| `inv_*_nom` | $\sum_{j \in s} X_{j,t}$ |
| `inv_*_real` | $\sum_{j \in s} X_{j,t} / p^I_{j,t}$, 1990 dollars |

| Column | Definition |
|---|---|
| `r_t` | the internal rate of return |
| `y_nom`, `y_real` | nominal and real gross value added of nonfarm business, as published |
| `y_nom_idx`, `y_real_idx` | the same over their values in 1990 |
| `p_output` | $P^Y_t = \dfrac{Y^{\text{nom}}_t / Y^{\text{real}}_t}{Y^{\text{nom}}_{\text{ref}} / Y^{\text{real}}_{\text{ref}}}$ |
| `pi_output` | $P^Y_t / P^Y_{t-1} - 1$ |

The shares inherit the mismatch of scopes: the income of capital is computed on the stock of all private owners,
output is that of nonfarm business.

Before the panel is written, stocks, investment, output and prices must be positive and depreciation rates must lie
between 0 and 1. The rate of return, user costs, shares and inflation are not restricted.

## The gold table

`bea_capital_services` holds every column of the panel and adds:

- `y_real_growth`, `cap_it_real_growth`, `cap_nonit_real_growth`: growth on the previous year, null in 1977. The two for
  capital use the summed stocks `cap_*_real`, not the services index;
- `capital_deepening` = (`cap_it_real` + `cap_nonit_real`) / `y_real`. **Use its changes, not its level:** the stock is in
  1990 dollars, while real output keeps the reference year of the published table.
