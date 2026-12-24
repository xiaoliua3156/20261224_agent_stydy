SELECT DATE(paid_at) day, SUM(paid_cents) value
FROM orders WHERE status='paid' AND paid_at>='2026-09-01' AND paid_at<'2026-10-01'
GROUP BY DATE(paid_at) ORDER BY day;
