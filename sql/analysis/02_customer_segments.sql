-- Recency / frequency / monetary segmentation of known customers, products only.
-- Recency counts purchases, not returns. cume_dist keeps equal values in one
-- quartile (ntile would split them arbitrarily).
WITH per_customer AS (
    SELECT customer_id,
           (SELECT max(date) FROM mart.fact_sales)
             - max(date) FILTER (WHERE NOT is_cancellation)           AS recency_days,
           count(DISTINCT invoice) FILTER (WHERE NOT is_cancellation) AS orders,
           sum(amount_gbp)                                            AS net_gbp
    FROM mart.fact_sales
    JOIN mart.dim_product USING (stock_code)
    WHERE customer_id <> 0 AND line_type = 'product'
    GROUP BY customer_id
    HAVING sum(amount_gbp) > 0 AND count(*) FILTER (WHERE NOT is_cancellation) > 0
), scored AS (
    SELECT *,
           ceil(4 * cume_dist() OVER (ORDER BY recency_days DESC)) AS r,
           ceil(4 * cume_dist() OVER (ORDER BY orders))            AS f,
           ceil(4 * cume_dist() OVER (ORDER BY net_gbp))           AS m
    FROM per_customer
)
SELECT CASE
           WHEN r = 4 AND f = 4 AND m = 4 THEN '1 best'
           WHEN r >= 3 AND f >= 3         THEN '2 loyal'
           WHEN r >= 3                    THEN '3 recent'
           WHEN f >= 3                    THEN '4 at risk'
           ELSE '5 lapsed'
       END                                                        AS segment,
       count(*)                                                   AS customers,
       round(avg(recency_days))                                   AS avg_recency_days,
       round(avg(orders), 1)                                      AS avg_orders,
       round(sum(net_gbp))                                        AS net_gbp,
       round(100 * sum(net_gbp) / sum(sum(net_gbp)) OVER (), 1)   AS revenue_share_pct
FROM scored
GROUP BY 1
ORDER BY 1;
