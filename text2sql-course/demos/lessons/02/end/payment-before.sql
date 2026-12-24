WITH sample_orders AS (SELECT 1 id,10000 paid_cents),
sample_items AS (SELECT 1 id,1 order_id UNION ALL SELECT 2,1)
SELECT SUM(o.paid_cents) value
FROM sample_orders o JOIN sample_items i ON i.order_id=o.id;
