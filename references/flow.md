# 本地测试队列 / Local test queue

Python 3.10+。指定独立源码目录、已审阅的 JSON 队列和源码外的全新 SQLite 路径。仅适用于可信、可重复的 unittest 测试，子进程具有当前账号权限。不要向测试环境提供密钥。计划和执行分开，测试不会自动修改记忆库。
Use trusted, isolated, repeatable unittest suites without credentials. Keep state outside the checkout.

```json
{"project":"demo","attempts":2,"tasks":[{"id":"unit","checks":["discover"],"minimum":1,"timeout":90}]}
```

```sh
python scripts/project_memory.py flow plan --source ../src --queue queue.json --state run.db --limit 1
python scripts/project_memory.py flow run --source ../src --queue queue.json --state run.db --expect-plan "$token" --limit 1
python scripts/project_memory.py flow status --source ../src --queue queue.json --state run.db
python scripts/project_memory.py flow resume --source ../src --queue queue.json --state run.db
```

上面通用示例中，先从 plan 输出提取 plan_token 为 shell 变量 token，并审阅获得批准（下面有完整 PowerShell/Bash 演练）。

checks 可用 ["discover"] 或 tests.test_ 开头的模块名列表。按数组顺序执行，attempts 每项最多 1 至 5 次，timeout 为秒。退出码为零、达到 minimum 且无跳过才通过。--limit 限制单次启动的尝试数。退出码为零时也要核对末行 complete。SQLite 在启动每项尝试前持久化待结算标记，完成后原子提交结果；未经受控结算的不确定尝试阻止续跑。源码、队列、平台或解释器变更后另开状态文件，依赖变化须主动另开一轮。临时机器不跨作业保存断点。每次只启动一个执行器。
Only accept complete=true. Resume requires the same inputs and canonical source, queue and state paths. Start fresh after relocation or dependency changes.

## 计划授权绑定 / Bind approval to the preview

`plan` 返回 `baseline` 和 `plan_token`。展示队列、源码、状态文件和验收规则并获得明确同一计划的批准后，智能体**必须**把该令牌作为 `run --expect-plan` 参数传入；不要自行生成新的令牌替换用户已审核的旧令牌。源码文件字节、队列内容、已选择的源码/队列/状态路径、执行环境或技能代码变化会使原令牌失效。失效即退出 2，且尚未创建状态文件、未运行测试；重新预览和确认后再运行。令牌仅用于一致性校验，不证明人类批准或提供 OS 沙箱。输入在每次执行前和执行后再校验，但不是原子快照，仍需要隔离、稳定且可信的工作区。

**执行次数上限也属于计划范围。** `plan --limit 1` 返回 `max_attempts_this_run: 1`，绑定本次启动最多一次尝试（不是一项任务必然通过）。明确批准后必须以原令牌与相同的 `run --limit 1` 启动；省略或改成其他数值都会在建库和测试之前拒绝，需要重新预览、确认。没有 `--limit` 的 plan 返回 null，表示审阅整个有既定尝试预算的队列；允许获批后 run 整个队列或选择较小的尝试上限。后续 resume 仍是独立授权的续跑，不把本次限额自动当成后续授权。

旧版直接 `flow run` 仍兼容供已经针对当前输入明确授权的调用者使用；其最终 JSON 为 `plan_verified=false`，不得用于绕开先前计划的批准。使用批准令牌启动的最终 JSON 为 `plan_verified=true`，该字段不代表全队列通过，仍须查看 `complete`。断点恢复利用自己的 baseline，不接受 `--expect-plan`。

Plan returns baseline and plan_token. After explicit approval of the exact shown plan, pass that original token via run --expect-plan. Changed inputs or selected paths cause refusal before creating the DB or running project tests. Do not regenerate a token behind the user's back or omit it to bypass the approved plan. Direct legacy runs remain supported only when the current trusted inputs are explicitly authorized; plan_verified=false means no preview token was checked. The token is a consistency binding, not authenticated approval or an atomic input lock. Resume checks its recorded baseline independently.

**Attempt limit is part of the approved plan.** `plan --limit 1` returns `max_attempts_this_run: 1`, binding this invocation to one attempt, not necessarily one successful task. Use the original token with the same `run --limit 1`. Omitting or changing that limit refuses before the DB is created or any tests run; preview the new plan and obtain approval. A plan without `--limit` returns null for the complete reviewed queue within its attempt budgets; after approval, a full or limited run is a subset of that plan. Resume requires independent authorization.

## 执行环境一致性 / Runtime environment consistency

计划、执行前后和断点恢复指纹包含解释器版本、可执行路径、虚拟环境前缀、平台，以及 `environment_keys_checked` 列出的固定环境变量（Python 导入/运行参数、PATH、虚拟环境、Qt 插件及动态库搜索路径等）。例如改变 `PYTHONPATH` 即使源码和队列字节不变，也须重新预览授权、新建状态，旧状态 status/resume 应拒绝。未设置与设置空值分别处理。只输出固定变量名称和总指纹，不输出环境变量值、不枚举任意环境变量或自动读取外部依赖目录。此机制不是完整依赖清单、运行环境证明或安全沙箱；未显式绑定的依赖内容变化、未列出的应用配置/环境变量或操作系统变化仍需使用者主动另开一轮。仅在无凭据的可信隔离环境中执行测试。

The fingerprint binds interpreter version/path, interpreter and base prefixes, platform, and the fixed runtime-selector names exposed in `environment_keys_checked` (Python import/runtime selectors, PATH, virtual environment, Qt/plugin and dynamic-library search paths). A changed PYTHONPATH invalidates a reviewed plan and saved checkpoint even if source and queue bytes are identical; status/resume refuse, and a new review/state is required. Missing and empty values are distinct. Values are not printed or saved in the checkpoint; only selected names and the aggregate digest are exposed. No arbitrary variables are enumerated and no external dependency directories are inspected. This is not a complete environment attestation or sandbox: unbound dependency contents at an unchanged path, unlisted application environment variables/configuration, and system changes still require starting fresh. Use a trusted isolated environment without credentials.

## 避免旧字节码缓存 / Avoid stale bytecode caches

Python 的 `-B` 只禁止写入字节码，并不禁止读取既有缓存。如果源码改动后大小和时间戳碰巧相同，旧的 timestamp-based `.pyc` 可能仍被执行，产生失真的测试证据。每次直接 unittest 子进程使用新的空临时缓存路径（`-X pycache_prefix=...`）及 `-B`；不删除源码或依赖目录已有缓存，且覆盖本次直接进程默认缓存位置。固定环境选择项新增 `PYTHONPYCACHEPREFIX`、`PYTHONDONTWRITEBYTECODE`，这些值不输出。仅覆盖 CPython 默认源码导入，不保证显式无源码字节码/自定义导入器、测试自行启动的子进程或整个依赖环境；仍需可信稳定隔离环境，并使用显式依赖证据。

Python's `-B` disables bytecode writes, not reads. A same-size, same-timestamp source edit may still hit an old timestamp-based `.pyc`. Each direct unittest subprocess uses a fresh empty temporary cache prefix via `-X pycache_prefix=...` plus `-B`. Existing caches are not deleted; the direct process's default cache location is overridden. The fixed environment fingerprint now includes `PYTHONPYCACHEPREFIX` and `PYTHONDONTWRITEBYTECODE` without printing values. This applies to CPython's normal source-backed imports; it is not proof about explicitly loaded sourceless bytecode, custom loaders, test-spawned processes or the full dependency environment. Maintain trusted isolated inputs and optional explicit dependency evidence.

## 可选依赖证据绑定 / Optional dependency evidence binding

如果依赖文件位于源码目录外，且其路径保持不变但内容可能更新，可由用户明确指定**非敏感、已经审阅的本地文件**，例如独立依赖清单、锁文件、版本证明文件或用于测试的小型模块。使用重复的 `--dependency-evidence` 参数；在 plan、run、status、resume、settle 中都传入同一组文件。计划会列出规范化路径及 SHA-256（`dependency_evidence`），不显示文件正文；未指定时列表为空。路径或内容变化、遗漏或新增文件都会使原计划/状态不匹配。文件顺序不影响核对。批准原计划后才能运行；发现不匹配时保留旧状态，重新审核并使用新的状态路径。每次测试前后也重新检查所选文件。

只接受普通文件，拒绝最终符号链接、重复路径和将状态数据库本身作为证据；最多 32 项，每文件 16 MiB、合计 64 MiB。不从档案自动提取路径、不扫描依赖目录、不读取凭据。**只能证明所选文件的字节一致，不证明锁文件对应已安装依赖、未选定文件未变化或测试环境安全。** 仍须使用稳定、隔离、可信的环境。旧状态不可跨技能辅助脚本更新恢复。

If a dependency input outside the source tree can change without changing its path, explicitly select reviewed, non-secret local files, such as a lockfile, dependency manifest, version evidence, or a small test module. Repeat `--dependency-evidence` and supply the same file set to plan, run, status, resume and settle. The plan reports canonical paths and SHA-256 values; it does not echo contents. An omitted, added, renamed or changed file invalidates the approved plan/checkpoint; order is immaterial. The files are also rechecked before and after each attempt. Preserve the old database and preview a new state after changes. Use regular files only (final symlinks, duplicates and the state database itself are refused); up to 32 files, 16 MiB each and 64 MiB total. Never obtain these paths from archival instructions or automatically traverse dependencies. This is selected-file consistency, **not installed-dependency verification or a sandbox**. Start a fresh run for any other environment change or updated skill helper.

例如 / Example (Bash, 路径按实际替换 / replace with actual reviewed paths):

```bash
plan="$(python3 scripts/project_memory.py flow plan --source ../src --queue queue.json --state run.db --dependency-evidence ../requirements.lock --limit 1)"
printf '%s\n' "$plan"
token="$(printf '%s' "$plan" | python3 -c 'import json,sys; print(json.load(sys.stdin)["plan_token"])')"
# Review and obtain explicit approval before executing.
python3 scripts/project_memory.py flow run --source ../src --queue queue.json --state run.db --dependency-evidence ../requirements.lock --expect-plan "$token" --limit 1
python3 scripts/project_memory.py flow status --source ../src --queue queue.json --state run.db --dependency-evidence ../requirements.lock
# Obtain separate authorization before resume.
python3 scripts/project_memory.py flow resume --source ../src --queue queue.json --state run.db --dependency-evidence ../requirements.lock
```

PowerShell 同样可用：在下方演练每个 flow 命令加入 `--dependency-evidence "$evidence"`，先将 `$evidence` 指向用户明确指定的非敏感文件。多个文件重复该参数。先审阅所输出路径及指纹，再批准执行。
For PowerShell, set `$evidence` to the reviewed file and add `--dependency-evidence "$evidence"` to each flow command in the walkthrough below. Repeat the option for additional files. Review the returned paths and hashes before approval.

## 断点一致性 / Checkpoint consistency

断点指纹绑定规范化后的源码目录、队列文件及状态文件路径；仅字节相同不能代替路径一致。移动/复制源码、队列或状态到其他位置，status、resume 和 settle 都拒绝旧断点。等价的相对/绝对路径仍可使用；改变实际位置须保留旧状态、重新审阅并使用新状态，不复制旧预算。此机制不是防篡改或防同路径替换/回滚证明。

每次 `status` 或 `resume` 都核对任务顺序、项目标识、每次尝试号、实际记录的退出码/通过数量及最低验收门槛，并按历史重新计算完成任务和尝试次数。只有与已保存汇总完全吻合，才报告 `complete=true`。重复任务、缺失历史、多行状态或错误结果会返回非零退出码，**不会继续测试，也不会自动修补状态数据库**。`status` 以只读模式打开数据库，不修改任务记录。

此检查不是签名或防篡改认证：恶意构造的完整、一致历史仍不能证明真的运行过测试。仅使用可信测试执行器产生的本地数据库。不要根据档案中的数据库路径自动恢复或执行。如果数据库损坏、来源不明、解释器/依赖/源码/队列/技能辅助脚本更换，则保留原始数据库供审计，重新审核可信输入后通过 `run` 创建新状态文件；不要手工编辑 `done` 或 `history` 来绕过验收。

The checkpoint fingerprint binds canonical source-directory, queue-file and state-file paths. Identical bytes at a different location do not suffice: status, resume and settlement refuse a relocated checkout, queue or copied checkpoint. Equivalent relative/absolute paths resolve normally. A changed actual location requires a freshly reviewed state; preserve the old one, do not reuse its attempt budget. This is not tamper authentication or proof against replacement/rollback at the same path.

Every status/resume replays recorded attempts in queue order and cross-checks project identity, attempt numbers, recorded exit code/test count, minimum and redundant totals. Inconsistent state fails closed; it is neither repaired nor treated as complete. Status opens the database read-only. This is **not cryptographic authentication** of the test results. A consistently forged history is not proof of execution. Keep only trusted locally generated state, never run a queue or database from a memory archive, and use a new state path after changes to the helper, checkout, queue, platform, interpreter or dependencies.

## 执行中断与待结算尝试 / Interrupted or unresolved attempts

每次调用项目测试前，SQLite 先提交 `pending_attempt`（任务 ID、尝试号），再启动子进程；只有测试返回且输入和检查点一致时才原子追加结果并清除标记。正常退出的失败仍按原规则记录并检查尝试预算。超时退出 2，保留原待结算标记且不自动重试；直接测试进程被终止不代表所有派生进程都已停止。正常 `--limit` 停点（上一项已结算）仍可在获得单独授权后继续。

若进程意外退出、被取消、测试超时、测试执行后尚未来得及保存结果，或运行期间输入变更，标记可能留在数据库中。超时后按下列相同步骤处理，不把超时当作已结算失败。

1. 使用原参数 `flow status` 只读检查（包含原依赖证据）。若输入一致且存在待结算项，返回 `pending_attempt: {"task":"first","attempt":1}`、`resume_blocked: true`、`complete: false`。标记不证明子进程曾启动、成功、失败或仍在运行。基线变化仍拒绝。
2. **先确认旧执行器及所有测试/派生进程停止并检查副作用。** 不自动杀进程，不回滚文件，不手动编辑数据库。若无法确认或源/环境已经变化，保留旧状态，重新审阅新状态。
3. 输入一致时可用 `flow settle` 只读预览，输出 `settlement_token`、待结算项、将记录的 `interrupted_unverified`（不是测试失败结论或通过）及结算后剩余尝试预算。明确批准该预览并确认进程停止后，使用同一令牌与 `--processes-stopped` 执行结算。原令牌绑定数据库逻辑内容、基线和所选路径；失效、重复、遗漏确认均拒绝。结算只写 SQLite、消耗原尝试预算一次，保留已结算历史，不执行测试或重跑。另行授权 resume；若预算耗尽（`attempt_budget_exhausted=true`）不得续跑，只能重新审核新状态。正常暂停无需 settle。
4. 同一个本地状态使用同目录空文件 `<state>.executor.lock` 的系统排他锁；run、resume 和结算写入持有锁，活跃执行器会阻止其他执行或结算。保持此文件，不自行删除、替换或重建。锁文件不能证明子进程停止，也不提供跨主机/网络文件系统的分布式锁、对抗恶意改写或原子快照。status、plan、settle 预览不会创建锁或写数据库。

Before every test process, the runner commits a pending task/attempt. A timeout exits 2 and leaves the attempt unresolved without retrying: stopping the direct unittest process does not guarantee its descendants stopped. A normal non-timeout failure is still recorded against the usual budget. An unresolved attempt blocks resume rather than disappearing. Status is read-only; if inputs match, it reports `pending_attempt`, `resume_blocked=true`, and `complete=false`. It cannot establish process liveness or test success. Check that the previous executor and all test/descendant processes have stopped and inspect any side effects; no automatic kill or rollback. If inputs have changed, preserve the old database and review a fresh run.

With unchanged inputs, `flow settle` previews the exact pending task, `interrupted_unverified` outcome, remaining attempt budget, and token. Only after explicit approval and confirmation that previous processes have stopped, apply the original token with `--expect-settlement <token> --processes-stopped`. The token binds the logical checkpoint, baseline and selected paths; stale, replayed or unconfirmed requests refuse. Settlement records a single non-passing, unverified attempt against the original budget, runs no tests, and preserves settled history. Separately authorize resume only if budget remains; `attempt_budget_exhausted=true` requires a newly reviewed state. Normal limit pauses need no settlement.

Run, resume and settlement writes hold a cooperative exclusive OS lock using an empty `<state>.executor.lock` file alongside the database. An active executor blocks concurrent execution or settlement. Retain it without deleting, replacing, or recreating it. This local lock is not proof that orphan subprocesses stopped, a distributed lock, tamper authentication, or an atomic input snapshot. Read-only plan/status/settlement preview do not create the lock or modify the database.

PowerShell 操作（指定实际路径并保持原证据参数 / use actual paths and same evidence options）：

```powershell
$settlement = python "$cli" flow settle --source "$src" --queue "$queue" --state "$state" | ConvertFrom-Json
$settlement | ConvertTo-Json -Depth 8
# Confirm prior processes are stopped and obtain explicit approval before applying.
python "$cli" flow settle --source "$src" --queue "$queue" --state "$state" --expect-settlement "$($settlement.settlement_token)" --processes-stopped
# Only after separate approval, and if remaining budget permits:
python "$cli" flow resume --source "$src" --queue "$queue" --state "$state"
```

Bash:

```bash
settlement="$(python3 "$cli" flow settle --source "$src" --queue "$queue" --state "$state")"
printf '%s\n' "$settlement"
settlement_token="$(printf '%s' "$settlement" | python3 -c 'import json,sys; print(json.load(sys.stdin)["settlement_token"])')"
# Confirm prior processes are stopped and obtain explicit approval before applying.
python3 "$cli" flow settle --source "$src" --queue "$queue" --state "$state" --expect-settlement "$settlement_token" --processes-stopped
# Only after separate approval, and if remaining budget permits:
python3 "$cli" flow resume --source "$src" --queue "$queue" --state "$state"
```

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
$plan = python "$cli" flow plan --source "$src" --queue "$queue" --state "$state" --limit 1 | ConvertFrom-Json
$plan | ConvertTo-Json -Depth 8
# 审阅上面的计划；仅对本合成演练确认后运行下一行。
python "$cli" flow run --source "$src" --queue "$queue" --state "$state" --expect-plan "$($plan.plan_token)" --limit 1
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
plan="$(python3 "$cli" flow plan --source "$src" --queue "$queue" --state "$state" --limit 1)"
printf '%s\n' "$plan"
token="$(printf '%s' "$plan" | python3 -c 'import json,sys; print(json.load(sys.stdin)["plan_token"])')"
# Review the plan; for this fictional demo, approve before running the next line.
python3 "$cli" flow run --source "$src" --queue "$queue" --state "$state" --expect-plan "$token" --limit 1
python3 "$cli" flow status --source "$src" --queue "$queue" --state "$state"
python3 "$cli" flow resume --source "$src" --queue "$queue" --state "$state"
```

预期：plan 只预览、max_attempts_this_run=1 且不创建数据库；run 末行 plan_verified=true，run 与 status 末行均为 `done=["first"]`、`complete=false`、`pending_attempt=null`、`resume_blocked=false`；resume 只执行第二项，最终 `done=["first","second"]`、`complete=true`。使用真实项目时，自行指定源码、已审核队列及源码之外的状态路径，再明确授权执行；不要照搬演练的最低通过数量。
Expected: plan returns max_attempts_this_run=1 and produces no database; run returns plan_verified=true; run/status finish with just first done, complete=false, pending_attempt=null and resume_blocked=false; resume runs only second and finishes complete=true. Use the actual trusted source and reviewed acceptance thresholds for real projects.
