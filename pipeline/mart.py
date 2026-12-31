"""Build the star schema from staging and check it against staging."""
import os
from pathlib import Path

import psycopg

# Each query counts violations; all must return zero.
CHECKS = {
    "fact rows that differ from staging": """
        SELECT count(*) FROM staging.sales s
        FULL JOIN mart.fact_sales f USING (source_sheet, source_row)
        WHERE s.source_row IS NULL OR f.source_row IS NULL
           OR (s.invoice, s.invoiced_at, s.customer_id, upper(btrim(s.stock_code)),
               s.country, s.quantity, s.unit_price, s.amount)
              IS DISTINCT FROM
              (f.invoice, f.invoiced_at, f.customer_id, f.stock_code,
               f.country, f.quantity, f.unit_price_gbp, f.amount_gbp)""",
    # Looks the rate up again from raw instead of trusting dim_date.
    "rows with a wrong or missing USD amount": """
        WITH daily AS (
            SELECT d.date,
                   (SELECT gbp_usd FROM raw.exchange_rate
                    WHERE rate_date BETWEEN d.date - 5 AND d.date
                    ORDER BY rate_date DESC LIMIT 1) AS rate
            FROM (SELECT DISTINCT date FROM mart.fact_sales) d
        )
        SELECT count(*) FROM mart.fact_sales f
        JOIN daily USING (date)
        WHERE f.date <> f.invoiced_at::date
           OR f.amount_usd IS NULL
           OR f.amount_usd IS DISTINCT FROM round(f.amount_gbp * daily.rate, 4)""",
}

TOTALS = "SELECT count(*), coalesce(sum(amount_gbp), 0) FROM mart.fact_sales"


def problems(conn: psycopg.Connection) -> list[str]:
    found = []
    for name, query in CHECKS.items():
        violations = conn.execute(query).fetchone()[0]
        if violations:
            found.append(f"{name}: {violations}")
    return found


def build(conn: psycopg.Connection) -> dict:
    """Rebuild mart in one transaction; roll back if a check fails."""
    with conn.transaction():
        conn.execute(Path("sql/003_mart.sql").read_text())
        found = problems(conn)
        if found:
            raise RuntimeError("Reconciliation failed: " + "; ".join(found))
        facts, amount = conn.execute(TOTALS).fetchone()
    conn.commit()
    return {"sales": facts, "amount_gbp": amount}


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        result = build(conn)
        print("Mart reconciled: {sales} sales, {amount_gbp} GBP".format(**result))


if __name__ == "__main__":
    main()
