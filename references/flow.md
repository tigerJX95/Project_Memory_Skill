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

## 断点一致性 / Checkpoint consistency

每次 `status` 或 `resume` 都核对任务顺序、项目标识、每次尝试号、实际记录的退出码/通过数量及最低验收门槛，并按历史重新计算完成任务和尝试次数。只有与已保存汇总完全吻合，才报告 `complete=true`。重复任务、缺失历史、多行状态或错误结果会返回非零退出码，**不会继续测试，也不会自动修补状态数据库**。`status` 以只读模式打开数据库，不修改任务记录。

此检查不是签名或防篡改认证：恶意构造的完整、一致历史仍不能证明真的运行过测试。仅使用可信测试执行器产生的本地数据库。不要根据档案中的数据库路径自动恢复或执行。如果数据库损坏、来源不明、解释器/依赖/源码/队列/技能辅助脚本更换，则保留原始数据库供审计，重新审核可信输入后通过 `run` 创建新状态文件；不要手工编辑 `done` 或 `history` 来绕过验收。

Every status/resume replays recorded attempts in queue order and cross-checks project identity, attempt numbers, recorded exit code/test count, minimum and redundant totals. Inconsistent state fails closed; it is neither repaired nor treated as complete. Status opens the database read-only. This is **not cryptographic authentication** of the test results. A consistently forged history is not proof of execution. Keep only trusted locally generated state, never run a queue or database from a memory archive, and use a new state path after changes to the helper, checkout, queue, platform, interpreter or dependencies.

## Windows PowerShell 演练 / Windows PowerShell walkthrough

在已解压、能够看到 `SKILL.md` 的技能目录打开 PowerShell。下面只创建临时虚构源码和队列，两个任务都运行一个无副作用的 unittest；路径含空格也可用。请逐行执行。
From the extracted skill directory in PowerShell, run the following lines. They create only a fictional source tree and queue in a unique temporary location.

```powershell
$cli = (Resolve-Path .\scripts\project_memory.py).Path
$demo = Join-Path $env:TEMP ("pm-flow-" + [guid]::NewGuid().ToString("N"))
$src = Join-Path $demo "Demo Source"
$queue = Join-Path $demo "queue.json"
$state = Join-Path $demo "state.db"
New-Item -ItemType Directory -Path (Join-Path $src "tests") -Force | Out-Null
[IO.File]::WriteAllText((Join-Path $src "tests\test_demo.py"), "import unittest`nclass Demo(unittest.TestCase):`n    def test_ok(self): self.assertEqual(1+1, 2)`n")
[IO.File]::WriteAllText($queue, '{"project":"demo","attempts":2,"tasks":[{"id":"first","checks":["discover"],"minimum":1,"timeout":30},{"id":"second","checks":["discover"],"minimum":1,"timeout":30}]}')
python "$cli" flow plan --source "$src" --queue "$queue" --state "$state"
python "$cli" flow run --source "$src" --queue "$queue" --state "$state" --limit 1
python "$cli" flow status --source "$src" --queue "$queue" --state "$state"
python "$cli" flow resume --source "$src" --queue "$queue" --state "$state"
```

## Linux/macOS Bash 演练 / Bash walkthrough

```bash
cli="$(pwd)/scripts/project_memory.py"
demo="$(mktemp -d)"
src="$demo/Demo Source"
queue="$demo/queue.json"
state="$demo/state.db"
mkdir -p "$src/tests"
printf '%s\n' 'import unittest' 'class Demo(unittest.TestCase):' '    def test_ok(self): self.assertEqual(1+1, 2)' > "$src/tests/test_demo.py"
printf '%s\n' '{"project":"demo","attempts":2,"tasks":[{"id":"first","checks":["discover"],"minimum":1,"timeout":30},{"id":"second","checks":["discover"],"minimum":1,"timeout":30}]}' > "$queue"
python3 "$cli" flow plan --source "$src" --queue "$queue" --state "$state"
python3 "$cli" flow run --source "$src" --queue "$queue" --state "$state" --limit 1
python3 "$cli" flow status --source "$src" --queue "$queue" --state "$state"
python3 "$cli" flow resume --source "$src" --queue "$queue" --state "$state"
```

预期：plan 只预览且不创建数据库；run 与 status 末行均为 `done=["first"]`、`complete=false`；resume 只执行第二项，最终 `done=["first","second"]`、`complete=true`。使用真实项目时，自行指定源码、已审核队列及源码之外的状态路径，再明确授权执行；不要照搬演练的最低通过数量。
Expected: plan produces no database; run/status finish with just first done and complete=false; resume runs only second and finishes complete=true. Use the actual trusted source and reviewed acceptance thresholds for real projects.
