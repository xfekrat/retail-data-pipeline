"""Build the star schema from staging and check it against staging."""
import os
from pathlib import Path

import psycopg

RECONCILE = """
SELECT (SELECT count(*) FROM staging.sales),
       (SELECT coalesce(sum(amount), 0) FROM staging.sales),
       (SELECT count(*) FROM mart.fact_sales),
       (SELECT coalesce(sum(amount_gbp), 0) FROM mart.fact_sales),
       (SELECT count(*) FROM mart.fact_sales WHERE amount_usd IS NULL)
"""


def build(conn: psycopg.Connection) -> dict:
    """Rebuild mart in one transaction; roll back if it does not reconcile."""
    with conn.transaction():
        conn.execute(Path("sql/003_mart.sql").read_text())
        staged, staged_amount, facts, amount, no_rate = conn.execute(RECONCILE).fetchone()
        if staged != facts or staged_amount != amount or no_rate:
            raise RuntimeError(
                f"Reconciliation failed: rows {staged} vs {facts}, "
                f"amount {staged_amount} vs {amount}, rows without a rate: {no_rate}")
    conn.commit()
    return {"sales": facts, "amount_gbp": amount}


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        result = build(conn)
        print("Mart reconciled: {sales} sales, {amount_gbp} GBP".format(**result))


if __name__ == "__main__":
    main()
