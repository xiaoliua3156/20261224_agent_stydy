WITH sample_orders AS (SELECT 1 id,10000 paid_cents)
SELECT SUM(paid_cents) value FROM sample_orders;
