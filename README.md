# retail-data-pipeline

[![tests](https://github.com/xfekrat/retail-data-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/xfekrat/retail-data-pipeline/actions/workflows/ci.yml)

Migrates one million raw retail transactions ([UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii)) into a PostgreSQL star schema, with every row accounted for.

**Highlights**

- **1,067,371 raw rows = 1,038,803 sales + 28,568 rejected**, each rejection with a reason.
- **22,523 double-counted lines** found: the two source sheets overlap in December 2010.
- **Charges separated from products:** postage, marketplace fees, manual adjustments and gift vouchers are not counted as product sales.
- **Checks that are tested to fail:** tests damage the data on purpose and expect the reconciliation to catch it.
- **Query tuning:** 16,688 → 13 buffers for a customer lookup ([details](docs/performance.md)).

Stack: PostgreSQL 16, SQL, Python 3.12, pytest, Docker Compose, GitHub Actions.

## Flow

```mermaid
flowchart LR
    A[UCI Online Retail II] -->|SHA-256 and control totals| B[(raw)]
    B --> D{staging rules}
    D --> S[(staging.sales)]
    D --> R[(staging.rejected)]
    C[Frankfurter API] --> E[(raw.exchange_rate)]
    S --> M[(mart star schema)]
    E --> M
    M --> Q[analysis queries]
```

## Run

```bash
# download, load, clean, model
docker compose up --build

# run an analysis
docker compose exec -T db psql -U retail -d retail < sql/analysis/01_monthly_revenue.sql

# tests
docker compose run --build --rm loader pytest -q
```

The first run downloads the dataset and the exchange rates into `data/`.

## What the data says

Product sales only.

| Question | Finding | SQL |
|---|---|---|
| How does revenue move? | Strongly seasonal: November is the peak in both years (£1.40M in 2010, £1.43M in 2011). | [monthly revenue](sql/analysis/01_monthly_revenue.sql): `lag`, running total |
| Who matters most? | 663 customers (11% of known buyers) bring 55% of their revenue. Another 1,074 who used to order often are at risk (14%). | [segments](sql/analysis/02_customer_segments.sql): RFM with `cume_dist`, `FILTER` |
| Do new customers return? | 16% to 26% of each 2010 cohort (January to November) buys again the next month. | [retention](sql/analysis/03_cohort_retention.sql): cohorts with window functions |

## Data quality rules

| Case | Handling | Rows |
|---|---|---|
| Missing customer ID | kept, `customer_id = 0` (unknown) | |
| Cancellation (`C` invoice) | kept as a negative sale | |
| Line present in both sheets | counted once | 22,523 |
| Price of zero or less | rejected | 6,021 |
| Test record (`TEST...` code) | rejected | 17 |
| Accounting adjustment (`A` invoice) | rejected | 6 |
| Quantity sign contradicts the invoice type | rejected | 1 |
| Required value missing, or not a valid number or date | rejected | 0 in this file |
| Repeated line inside one sheet | kept: the data cannot show it is an error | |

## How it is verified

| Step | Rolls back unless |
|---|---|
| Load | row count and quantity total per sheet match the published file |
| Staging | every raw row is in exactly one of `sales` or `rejected`, kept values equal the raw values, and every overlap rejection has a twin |
| Mart | each fact row equals its staging row, and each USD amount matches a fresh rate lookup |

The loader also checks the file's SHA-256 before reading it. A new load drops `staging` and `mart` first, so a failure later in the run never leaves old results next to new data.

## Model

`fact_sales` (one row per sales line, GBP and USD) with `dim_date`, `dim_customer` and `dim_product`.

| `dim_product.line_type` | Rows | Net GBP |
|---|---|---|
| product | 1,033,062 | 18,981,261.52 |
| shipping | 3,771 | 433,410.51 |
| gift_voucher | 78 | 1,686.61 |
| adjustment | 1,740 | -94,623.33 |
| fee | 152 | -264,936.18 |

- Exchange rates are ECB reference rates from the [Frankfurter API](https://frankfurter.dev). A day without a rate uses the latest one from the previous 5 days.
- Product codes that differ only in case or spaces are one product, named by its most frequent description.
- A customer with several countries keeps the latest; each fact row keeps the country of that sale.

## Limitations

- Every run rebuilds all layers; there is no incremental load.
- USD amounts use daily reference rates, not the rates the business was actually charged.
- A date with a valid shape but an impossible value (month 13) stops the run instead of being rejected.
- The data ends on 9 December 2011, so that month is partial.

## Data

Chen, D. (2012). *Online Retail II*. UCI Machine Learning Repository. Licensed CC BY 4.0.
The database password in `docker-compose.yml` is for local demo use only.
