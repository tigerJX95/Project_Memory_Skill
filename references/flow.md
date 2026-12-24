# 本地测试队列 / Local test queue

Python 3.10+。指定独立源码目录、已审阅的 JSON 队列和源码外的全新 SQLite 路径。仅适用于可信、可重复的 unittest 测试，子进程具有当前账号权限。不要向测试环境提供密钥。计划和执行分开，测试不会自动修改记忆库。
Use trusted, isolated, repeatable unittest suites without credentials. Keep state outside the checkout.

```json
{"project":"demo","attempts":2,"tasks":[{"id":"unit","checks":["discover"],"minimum":1,"timeout":90}]}
```

```sh
python scripts/project_memory.py flow plan --source ../src --queue queue.json --state run.db
python scripts/project_memory.py flow run --source ../src --queue queue.json --state run.db --limit 1
python scripts/project_memory.py flow status --source ../src --queue queue.json --state run.db
python scripts/project_memory.py flow resume --source ../src --queue queue.json --state run.db
```

checks 可用 ["discover"] 或 tests.test_ 开头的模块名列表。按数组顺序执行，attempts 每项最多 1 至 5 次，timeout 为秒。退出码为零、达到 minimum 且无跳过才通过。--limit 限制单次启动的尝试数。退出码为零时也要核对末行 complete。SQLite 按项原子提交，中断的尝试可能重跑。源码、队列、平台或解释器变更后另开状态文件，依赖变化须主动另开一轮。临时机器不跨作业保存断点。每次只启动一个执行器。
Only accept complete=true. Resume requires the same inputs and local database. Start fresh after dependency changes.
