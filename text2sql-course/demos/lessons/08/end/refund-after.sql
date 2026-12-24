WITH sample_orders AS (SELECT 1 id,10000 paid_cents),
sample_refunds AS (SELECT 1 order_id,1000 amount_cents UNION ALL SELECT 1,2000),
refund_totals AS (SELECT order_id,SUM(amount_cents) amount_cents FROM sample_refunds GROUP BY order_id)
SELECT SUM(o.paid_cents-COALESCE(r.amount_cents,0)) value
FROM sample_orders o LEFT JOIN refund_totals r ON r.order_id=o.id;
