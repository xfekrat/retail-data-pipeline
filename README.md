# retail-data-pipeline

Loads the public [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii)
transactions into PostgreSQL cleans them and models them as a star schema.

## Flow

```mermaid
flowchart LR
    A[UCI Online Retail II] --> B[(raw)]
    C[Frankfurter API] --> E[(raw.exchange_rate)]
    B --> D{staging rules}
    D --> S[(staging.sales)]
    D --> R[(staging.rejected)]
    S --> M[(mart star schema)]
    E --> M
```

Query tuning results: [docs/performance.md](docs/performance.md).

## Run

```bash
docker compose up --build
```

The first run downloads the dataset into `data/`. The loader exits when done; the database keeps running.

```bash
docker compose exec db psql -U retail -d retail -c "select count(*) from raw.online_retail"
```

## Test

```bash
docker compose run --rm loader pytest -q
```

## Design so far

- `raw` stores every value as text, uncleaned, with its source sheet and row number.
- Loading replaces the table in one transaction: re-running does not duplicate rows, and a failed run keeps the previous data.
- A changed sheet header stops the load.

## Staging rules

| Case | Handling |
|---|---|
| Missing customer ID | kept, `customer_id = 0` (unknown) |
| Cancellation (`C` invoice) | kept as a negative sale |
| Line present in both sheets (December 2010 overlap) | counted once |
| Accounting adjustment (`A` invoice) | rejected |
| Price of zero or less | rejected |
| Quantity sign contradicts the invoice type | rejected |
| Repeated line inside one sheet | kept: the data cannot show it is an error |

Every raw row ends up in `staging.sales` or `staging.rejected`. The transform rolls back unless row counts and amounts reconcile.

## Reconciliation result

| | Rows |
|---|---|
| Raw | 1,067,371 |
| Sales | 1,038,817 |
| Rejected: overlap between sheets | 22,523 |
| Rejected: non-positive price | 6,024 |
| Rejected: accounting adjustment | 6 |
| Rejected: quantity sign mismatch | 1 |

## Mart

`fact_sales` (one row per sales line, GBP and USD) with `dim_date`, `dim_customer` and `dim_product`.

- Exchange rates are ECB reference rates from the [Frankfurter API](https://frankfurter.dev), cached in `data/`. A day without a rate uses the latest one from the previous 5 days.
- Product codes that differ only in case or spaces are one product, named by its most frequent description.
- A customer with several countries keeps the latest; each fact row keeps the country of that sale.
- The build rolls back unless row count and GBP amount match staging and every row has a USD amount.

| Year | Sales rows | GBP | USD |
|---|---|---|---|
| 2009 (December) | 44,972 | 799,847.11 | 1,309,675.51 |
| 2010 | 496,661 | 9,247,284.54 | 14,354,980.21 |
| 2011 (to 9 December) | 497,184 | 9,009,870.97 | 14,416,877.26 |

## Raw layer (1,067,371 rows)

| Finding | Rows |
|---|---|
| Missing customer ID | 243,007 |
| Invoice number starting with `C` (cancellation) | 19,494 |

## Data

Chen, D. (2012). *Online Retail II*. UCI Machine Learning Repository. Licensed CC BY 4.0.
The database password in `docker-compose.yml` is for local demo use only.
