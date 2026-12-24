# 第16课成果演示

本目录为V16完成版，Java业务代码与冻结课程相同。先按包根README配置.env并启动本版，Docker已经打开无需反复打开。可以请原项目课的“小哲课程助手”导学Skill读取本目录与README协助启动。

访问 http://localhost:18323/ 使用本课正式问数工作台。启动说明在 /start.html。

切换版本前在旧目录运行 `docker compose down`（不加-v），再进入本目录 `docker compose up -d --build`。

## 复现第16课的三道公开示例

打开工作台，依次新建会话并提交：

1. 2026年9月支付金额按天统计
2. 2026年7月1日至2026年9月30日支付成功订单数按月统计
3. 2026年10月31日库存余额按品类统计

每题先核对确认卡，再确认查询。金额单位是分，库存单位是件。用本目录的独立 SQL 对照完整结果：

```sh
docker compose exec -T db mysql --default-character-set=utf8mb4 -ucourse_reader -pdemo-readonly-local text2sql_course < 验收对照.sql
```

`验收题与结果.json` 和 `/acceptance-record.html` 是本次录制的核对记录，不是点击后自动重跑测试的入口。你自己运行后，应保存自己的结果再核对。完整课程的自动测试请使用原课程工程与测试材料，本演示配套包不把“没有找到测试”的 Maven 成功当作验收通过。
