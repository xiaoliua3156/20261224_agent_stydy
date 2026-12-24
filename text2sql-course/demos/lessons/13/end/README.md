# 第13课成果演示

本目录为V13完成版，Java业务代码与冻结课程相同。先按包根README配置.env并启动本版，Docker已经打开无需反复打开。可以请原项目课的“小哲课程助手”导学Skill读取本目录与README协助启动。

访问 http://localhost:18323/demo.html 查看会话恢复观察页。点击恢复会话前请保留会话编号。应用重建使用 `docker compose up -d --force-recreate app`；Redis保留卷重建使用 `docker compose up -d --force-recreate redis`，不要加 `-v`。

切换版本前在旧目录运行 `docker compose down`（不加-v），再进入本目录 `docker compose up -d --build`。
