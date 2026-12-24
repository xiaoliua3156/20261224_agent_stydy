-- 先按订单聚合退款，再计算净额。预期7000分。
WITH sample_orders AS (SELECT 1 id,10000 paid_cents),
sample_refunds AS (SELECT 1 order_id,1000 amount_cents UNION ALL SELECT 1,2000),
refund_totals AS (SELECT order_id,SUM(amount_cents) amount FROM sample_refunds GROUP BY order_id)
SELECT SUM(o.paid_cents-r.amount) value
FROM sample_orders o JOIN refund_totals r ON o.id=r.order_id;
