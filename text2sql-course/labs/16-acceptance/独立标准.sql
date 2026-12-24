-- 公开课程验收题的独立参考 SQL，不调用 SemanticSqlCompiler。
-- A01：九月支付金额按天。金额单位为分。
SELECT DATE(paid_at) AS dimension, SUM(paid_cents) AS value
FROM orders
WHERE status='paid' AND paid_at>='2026-09-01' AND paid_at<'2026-10-01'
GROUP BY DATE(paid_at) ORDER BY dimension;

-- A02：7—9月支付成功订单数按月。orders.id 是订单主键。
SELECT DATE_FORMAT(paid_at,'%Y-%m') AS dimension, COUNT(*) AS value
FROM orders
WHERE status='paid' AND paid_at>='2026-07-01' AND paid_at<'2026-10-01'
GROUP BY DATE_FORMAT(paid_at,'%Y-%m') ORDER BY dimension;

-- A03：指定日库存快照按品类，数量单位为件。
SELECT p.category AS dimension, SUM(b.on_hand) AS value
FROM inventory_balances b JOIN products p ON p.id=b.product_id
WHERE b.snapshot_date='2026-10-31'
GROUP BY p.category ORDER BY p.category;
