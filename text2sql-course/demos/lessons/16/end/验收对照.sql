SELECT DATE(paid_at),SUM(paid_cents) FROM orders WHERE status='paid' AND paid_at>='2026-09-01' AND paid_at<'2026-10-01' GROUP BY DATE(paid_at) ORDER BY DATE(paid_at);

SELECT DATE_FORMAT(paid_at,'%Y-%m'),COUNT(*) FROM orders WHERE status='paid' AND paid_at>='2026-07-01' AND paid_at<'2026-10-01' GROUP BY DATE_FORMAT(paid_at,'%Y-%m') ORDER BY 1;

SELECT p.category,SUM(b.on_hand) FROM inventory_balances b JOIN products p ON p.id=b.product_id WHERE b.snapshot_date='2026-10-31' GROUP BY p.category ORDER BY p.category;