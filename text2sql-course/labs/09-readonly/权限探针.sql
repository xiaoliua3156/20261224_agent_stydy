-- 仅对课程数据库使用。确认当前应用账号的实际授权。
SHOW GRANTS FOR CURRENT_USER;
-- 不修改正常订单；预期为 1142 权限错误，而不是“0 行受影响”。
UPDATE orders SET paid_cents=paid_cents WHERE id=-1;
