-- 仅增加订单101的一条明细
WITH
sample_orders AS (
    SELECT 101 AS id, 10000 AS paid_cents
    UNION ALL
    SELECT 102, 10000
),
sample_items AS (
    SELECT 1 AS id, 101 AS order_id
    UNION ALL
    SELECT 2, 101
    UNION ALL
    SELECT 3, 102
    UNION ALL
    SELECT 4, 101
)
SELECT
    (SELECT SUM(paid_cents)
     FROM sample_orders) AS correct_total,

    (SELECT SUM(o.paid_cents)
     FROM sample_orders o
     JOIN sample_items i ON i.order_id = o.id) AS joined_total,

    (SELECT SUM(DISTINCT o.paid_cents)
     FROM sample_orders o
     JOIN sample_items i ON i.order_id = o.id) AS distinct_amount_total;
