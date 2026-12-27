# Index of rules

Every cleaning and sample rule, with the section that describes it, its decision and its place in the code. "—" means
that no decision was recorded (D-131). Paths are relative to the root of the repository.

## BEA capital

| Rule or constant | Section | D-n | Code |
|---|---|---|---|
| `YEAR_START`, `YEAR_END`, `YEARS`, `EFF_START` | [Sources and window](bea-capital.md#sources-and-window) | D-131 | `src/config/sources.py` |
| `REF_YEAR` | [Sources and window](bea-capital.md#sources-and-window) | D-131 | `src/config/sources.py` |
| `FA_TABLE_21`, `FA_TABLE_24`, `FA_TABLE_25`, `FA_TABLE_26` | [Sources and window](bea-capital.md#sources-and-window) | D-131 | `src/config/sources.py` |
| `NIPA_TABLE_1_14`, `NIPA_TABLE_1_16`, `NOS_LINE_TOTAL` | [Sources and window](bea-capital.md#sources-and-window) | D-131 | `src/config/sources.py` |
| `VA_TABLE_NOMINAL`, `VA_TABLE_REAL`, `VA_LINE_NONFARM` | [Sources and window](bea-capital.md#sources-and-window) | D-131 | `src/config/sources.py` |
| Asset list, depreciation rates, IT group, residential assets | [Assets](bea-capital.md#assets-depreciation-and-the-it-group) | D-131 | `src/parsers/bea/asset_dim.py` |
| Aggregation to two groups in silver | [Sources and window](bea-capital.md#sources-and-window) | D-24 | `src/pipelines/bea_silver_pipeline.py` |
| Investment price, real net stock | [Prices and real stocks](bea-capital.md#prices-and-real-stocks) | D-131 | `src/transforms/bea/deflators.py` |
| `PI_SMOOTH_WINDOW`, `PI_FLOOR` | [Expected price changes](bea-capital.md#expected-price-changes) | D-131 | `src/config/sources.py`, `src/transforms/bea/deflators.py` |
| Internal rate of return | [Internal rate of return](bea-capital.md#internal-rate-of-return) | D-131 | `src/transforms/bea/internal_return.py` |
| User cost, capital income, shares in a group | [User cost](bea-capital.md#user-cost-and-capital-income) | D-131 | `src/transforms/bea/rental_prices.py` |
| Depreciation rate of a group | [User cost](bea-capital.md#user-cost-and-capital-income) | D-131 | `src/transforms/bea/capital_services.py` |
| Törnqvist index | [Capital services](bea-capital.md#capital-services) | D-131 | `src/transforms/bea/capital_services.py` |
| Output, its price and inflation | [Columns of the panel](bea-capital.md#columns-of-the-panel) | D-131 | `src/transforms/bea/output_value.py` |
| Growth rates | [The gold table](bea-capital.md#the-gold-table) | — | `dbt/models/marts/economy/bea_capital_services.sql` |
| `capital_deepening` | [The gold table](bea-capital.md#the-gold-table) | — | `dbt/models/staging/stg_bea_nipa.sql` |
