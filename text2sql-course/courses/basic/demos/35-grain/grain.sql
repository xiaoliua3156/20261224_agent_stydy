-- 两笔金额相同的订单、三条明细，全部是只读CTE。
WITH orders AS (
 SELECT 101 id, 10000 paid_cents UNION ALL SELECT 102, 10000
), items AS (
 SELECT 1 id, 101 order_id UNION ALL SELECT 2,101 UNION ALL SELECT 3,102
)
SELECT (SELECT SUM(paid_cents) FROM orders) AS correct_total,
       SUM(o.paid_cents) AS duplicated_total,
       SUM(DISTINCT o.paid_cents) AS wrong_distinct
FROM orders o JOIN items i ON i.order_id=o.id;

-- 一笔订单两次退款：先观察错误的关联后计算。
WITH orders AS (SELECT 101 id, 10000 paid_cents),
refunds AS (SELECT 101 order_id, 1000 cents UNION ALL SELECT 101,2000)
SELECT SUM(o.paid_cents-r.cents) AS wrong_net
FROM orders o JOIN refunds r ON r.order_id=o.id;

-- 再把退款统一到订单粒度。
WITH orders AS (SELECT 101 id, 10000 paid_cents),
refunds AS (SELECT 101 order_id, 1000 cents UNION ALL SELECT 101,2000),
refund_by_order AS (SELECT order_id,SUM(cents) cents FROM refunds GROUP BY order_id)
SELECT SUM(o.paid_cents-COALESCE(r.cents,0)) AS correct_net
FROM orders o LEFT JOIN refund_by_order r ON r.order_id=o.id;
