-- 教学模拟：一张10000分订单发生两笔退款，直接连接会重复累计实付。
WITH sample_orders AS (SELECT 1 id,10000 paid_cents),
sample_refunds AS (SELECT 1 order_id,1000 amount_cents UNION ALL SELECT 1,2000)
SELECT SUM(o.paid_cents-r.amount_cents) value
FROM sample_orders o JOIN sample_refunds r ON o.id=r.order_id;
