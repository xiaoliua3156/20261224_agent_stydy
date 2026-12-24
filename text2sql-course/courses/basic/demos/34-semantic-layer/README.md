# 第 34 课 Demo：计划编译为 SQL

在本目录执行 `java SemanticLayerDemo.java`（Java 17），或：

```sh
docker run --rm -v "${PWD}:/demo:ro" -w /demo \
  maven:3.9.6-eclipse-temurin-17 java SemanticLayerDemo.java
```

这是独立基础示例，不依赖课程后端、不连接数据库、不调用模型。指标定义固定在程序中，输出 SQL 模板和日期参数。后续实际执行需要参数绑定与只读连接。

## Worker2 验证（2026-11-03）

| 输入 | 预期 | 实测 |
|---|---|---|
| 默认参数 | 九月 SQL 与参数 | 通过 |
| paid day 2026-10-01 2026-11-01 | SQL不变、参数改为十月 | 通过 |
| paid category 2026-09-01 2026-10-01 | 拒绝未支持分组 | 通过 |
| unknown day 2026-09-01 2026-10-01 | 拒绝未知指标 | 通过 |
| paid day 2026-10-01 2026-09-01 | 拒绝反向日期 | 通过 |

实际标准输出、退出码与源码 SHA-256 见 [demo-results.json](demo-results.json)。正文代码与该源码逐字一致。没有进行模型效果测试。

