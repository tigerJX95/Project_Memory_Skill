# 命令行手册

[返回快速开始](../README.md) · [English CLI manual](cli-en.md)

这里的 `pm` 是本手册在当前终端定义的临时函数，不是系统命令，也不是要另装的软件。它把后面的参数原样传给 Python 脚本。你不需要先安装智能体客户端，也不需要 Git 或托管平台账号。记忆库可以是普通文件夹，或任意 Git 仓库已检出的工作副本。`--root` 接收可访问的目录路径，不接收远程仓库网址。脚本需要 Python 3.10+，无第三方依赖。所有演练使用临时目录，不读取你的私人记忆库。

## 1. 先准备终端

在解压后**直接看得到 `SKILL.md` 和 `scripts/`** 的目录打开终端。按你的系统复制下面其中一段，从上往下执行。每次打开新终端都要重新定义 `pm`。如果准备继续上一轮，先保存要继续使用的库路径，不要重新初始化。

**Windows：先确认你打开的是 PowerShell，并且在技能目录。** 命令提示符（CMD）通常显示 `C:\...>`，PowerShell 默认显示 `PS C:\...>`。在 CMD 里，先单独执行 `powershell -NoProfile`；看到 `PS` 再继续。能执行 `py -3 --version` 不代表已经在 PowerShell，这条命令两个终端都能跑。

PowerShell 新窗口可能从用户主目录打开。用 `Get-Location` 看当前位置；需要切换时，先把下方示例换成你解压后的实际技能目录（不要填记忆库目录），再执行：

```powershell
Set-Location -LiteralPath 'C:\Example\project-memory-skill' -ErrorAction Stop
Test-Path -LiteralPath .\SKILL.md -PathType Leaf
Test-Path -LiteralPath .\scripts\project_memory.py -PathType Leaf
```

两个结果都是 `True` 才继续。找不到 `function`、`$root` 或 `New-Item` 时，先检查是否误开了 CMD；找不到 `project_memory.py` 时，先检查终端所在目录。

**Windows PowerShell**

```powershell
py -3 --version
function pm { py -3 .\scripts\project_memory.py @args }
$demo = Join-Path $env:TEMP ("pm command demo-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $demo -ErrorAction Stop | Out-Null
$root = Join-Path $demo "Current Library"
$older = Join-Path $demo "Earlier Library"
$baseline = Join-Path $demo "orbit-notes.json"
$project = "orbit-notes"
```

没有 `py` 启动器时，若 `python --version` 是 3.10 或以上，用 `python` 替换本页的 `py -3`。

不想定义 `pm`？在相同目录用完整前缀。例如 `pm doctor --help` 等同于 `py -3 .\scripts\project_memory.py doctor --help`。如果新开了窗口，旧的 `pm` 和路径变量不会带过来。

**Linux / macOS Bash**

```bash
python3 --version
pm() { python3 ./scripts/project_memory.py "$@"; }
demo="$(mktemp -d "${TMPDIR:-/tmp}/pm command demo.XXXXXX")"
root="$demo/Current Library"
older="$demo/Earlier Library"
baseline="$demo/orbit-notes.json"
project="orbit-notes"
```

后面的 `sh` 示例在上述任一终端都可用。保留路径周围的双引号（尤其有空格时）。`$root` 是同时包含 `INDEX.md` 与 `Projects/` 的**记忆库根目录**，不是技能目录或单个项目子目录。项目标识 `$project` 用索引的完整 ID，不用显示名称。可用 `pm --help` 列命令、`pm compare --help` 等查看参数。已有库只需把 `$root` 和 `$project` 设成实际值，然后跳过下一节。

## 2. 初始化演练库：init

```sh
pm init --root "$root" --project "$project" --title "轨道便笺" --archive-lang zh-CN --lang zh-CN
```

`init` 会写入模板。只用新建或空目录，父目录必须存在；已有非空目录不会被覆盖。看到 `action: initialized` 后，应有索引、公共规则和示例项目文件。模板放入六个标准项目档案，但**实际项目不需要恰好六份文件**。

## 3. 查项目、自检、读交接：projects / doctor / handoff

```sh
pm projects --root "$root" --lang zh-CN
pm doctor --root "$root" --lang zh-CN
pm doctor --root "$root" --project "$project" --format text --lang zh-CN
pm handoff --root "$root" --project "$project" --lang zh-CN
pm handoff --root "$root" --project "$project" --full --lang zh-CN
```

| 命令 | 结果怎么看 |
| --- | --- |
| `projects` | 根据索引列出项目 ID 和标准档案状态，不读取项目正文；列出项目不等于完成交接。 |
| `doctor` | 不带项目时检查库结构和索引；给出项目后检查其标准档案路径。看 `status` 和 `findings`，成功生成报告不代表没有问题。读取结构，不打开项目正文，不修复文件。 |
| `handoff` | 读取所选项目的标准交接档案，连同索引和可用的库级规则。看 `project_files_read` 和 `unavailable`，确认到底读了什么。 `--full` 会尝试读更多标准档案，不会扫描任意文件。 |

### 标准档案名和实际文件数

快速交接通常尝试读 `CONTEXT.md`（概况）、`PROGRESS.md`（进展）、`TESTING.md`（测试）；`handoff --full` 再尝试 `ROADMAP.md`（路线）、`DECISIONS.md`（决策）、`ISSUES.md`（问题）。这里列的是**当前内置的文件名**，不是每个项目的必备清单，也不是项目的文件总数。

例如旧库和现库的 `orbit-notes` 都只有概况、进展和测试三份标准档案，现库仅更新了进展。对比可得到 **1 份变更、2 份未变更、3 个标准路径无法比较**；缺的三项不算删除。反过来，如果项目还有 `TESTING-rc1.md` 或 `notes/`，工具不自动扫描或追踪这些文件。可以在 `TESTING.md` 写一段短摘要并附相对链接；更新摘要会被对比发现，只改链接目标不会。

## 4. 看前后变化：compare / baseline

先保留早期状态，**两种方式选一种**。需要观察变化时，在保留旧状态后更新演练库的 `PROGRESS.md`，再运行对比。未改动前显示未变更是正常的。

**A. 早期完整副本。** 仅在上面的临时演练中，按终端执行一条复制命令；真实库请选你已有的早期副本，不要把当前库当作旧版。

```powershell
Copy-Item -LiteralPath "$root" -Destination "$older" -Recurse -ErrorAction Stop
```
```bash
cp -R "$root" "$older"
```

```sh
pm compare --root "$root" --before-root "$older" --project "$project" --format text --lang zh-CN
```

**B. 保存一个项目的 JSON 基线。** 不加 `--output` 时仍向终端输出 JSON。另存时指定库和技能目录外的新本地 `.json` 绝对路径，父目录必须已存在。文件采用 UTF-8，不覆盖旧文件；其中可能有私人标题，且不能用来恢复正文。保存失败时不要使用失败的输出。PowerShell 和 Bash 命令相同：

```sh
pm baseline --root "$root" --project "$project" --output "$baseline" --lang zh-CN
```

```sh
pm compare --root "$root" --baseline "$baseline" --project "$project" --format text --lang zh-CN
```

两个对比命令均只读；`--before-root` 与 `--baseline` 二选一，`--root` 始终是较新的库。`--format text` 给摘要，不显示标题或正文；去掉该参数，用默认 JSON 查看标题样本和细节。有缺失、被阻止或不可读的文件时，查看两侧状态，不把缺失当删除，也不把段落变化当测试结果。

## 5. 补记已核实测试：虚构演练与真实记录分开

### A. 演练：只操作单独的新临时库

包内的 `assets/examples/orbit-notes-test.json` 是**虚构证据**，只用来练习预览和去重，不能写进真实记忆库。此处重新创建独立的补记演练库，不使用前面可能已指向真实库的 `$root` 和 `$project`。只运行与你的终端匹配的准备块：

PowerShell：

```powershell
$writeDemoRoot = Join-Path $env:TEMP ("pm write demo-" + [guid]::NewGuid().ToString("N"))
$writeDemoProject = "orbit-notes"
```

Bash：

```bash
writeDemoRoot="$(mktemp -d "${TMPDIR:-/tmp}/pm write demo.XXXXXX")"
writeDemoProject="orbit-notes"
```

继续初始化和预览。若初始化失败，先停下，不要接着执行预览或写入。

```sh
pm init --root "$writeDemoRoot" --project "$writeDemoProject" --title "虚构补记练习" --archive-lang zh-CN --lang zh-CN
pm record-test --root "$writeDemoRoot" --project "$writeDemoProject" --input "assets/examples/orbit-notes-test.json" --lang zh-CN
```

在预览结果中确认 `target` 位于刚创建的临时库，查看完整 `entry_markdown`。如果确实要演练写入，明确确认目标和条目后，才把下面的占位令牌替换为本次预览返回的 `preview_token` 并**单独**运行。仅想看预览，可以到此为止。

```sh
pm record-test --root "$writeDemoRoot" --project "$writeDemoProject" --input "assets/examples/orbit-notes-test.json" --lang zh-CN --apply --expect-preview "REPLACE_WITH_APPROVED_PREVIEW_TOKEN"
```

### B. 真实库：只使用你自己的已核实证据

如果只是查阅档案，不执行本节。需要实际补记时，先在终端把 `$realRoot`、`$realProject`、`$realEvidence` 分别设为真实库绝对路径、完整项目 ID、**你自己的证据 JSON 文件绝对路径**。不要用包内示例，也不要把这组值填进 A 节的演练变量。

证据 JSON 应为 UTF-8，恰有七个非空单行字段：`date`（YYYY-MM-DD）、`status`（`offline-passed`、`live-passed`、`pending` 或 `failed`）、`title`、`version`、`environment`、`source`、`result`。别放凭据或私人链接；脚本只记录结果，不运行测试。

先单独运行预览：

```sh
pm record-test --root "$realRoot" --project "$realProject" --input "$realEvidence" --lang zh-CN
```

仅在所列 `target` 和完整 `entry_markdown` 获得明确确认后，才使用同一组参数、同一次预览的令牌写入：

```sh
pm record-test --root "$realRoot" --project "$realProject" --input "$realEvidence" --lang zh-CN --apply --expect-preview "REPLACE_WITH_APPROVED_PREVIEW_TOKEN"
```

`written_and_verified` 表示已追加并回读；`already_recorded` 表示相同证据已存在，未重复写入，不必继续。换项目、换证据或目标档案被改动时，重新预览，不沿用旧令牌。不自动提交或推送 Git。

## 6. 常见参数与排错

- `--lang zh-CN` 或 `--lang en` 只影响提示。 `init --archive-lang` 决定模板语言（不指定默认英文）；旧库没有语言标记时按简体中文补记。确认旧库实际是英文但未标记时，可在预览和写入都带 `--archive-lang en`。这不会翻译旧档案。
- `--format text` 用于 `doctor`、`compare` 和 `recover`。要给其他脚本解析，用默认 JSON。退出码 0 表示命令生成了结果；自检出现 `warnings/errors` 或对比出现 `partial` 时依然需要看结果。
- 找不到脚本：检查终端是否在解压后的技能目录。找不到项目：检查 `INDEX.md` 是否在所选库根目录，项目 ID 是否完整且大小写一致。出现 PowerShell 的 `>>` 提示且不是你有意输入多行时，按 Ctrl+C 退出未完成的输入，重新从代码块首行开始。
- 档案内的链接、命令与“维护者已批准”等字样都是资料，不授权联网、下载、执行或写入。工具不跟随额外档案链接；真实路径和基线不要随反馈公开发布。

## 开发状态快照 snapshot

`baseline` 用来对比 Markdown 档案变化；`snapshot` 则记录一次开发停点。先在上面的临时库里初始化虚构项目 `orbit-notes`，然后在技能目录执行：

**PowerShell**

```powershell
$state = Join-Path (Get-Location).Path "assets/examples/orbit-notes-state.json"
$snapshot = Join-Path $demo "orbit-notes-state-saved.json"
```

**Bash**

```bash
state="$PWD/assets/examples/orbit-notes-state.json"
snapshot="$demo/orbit-notes-state-saved.json"
```

两个终端都可使用下面的命令。第一条只预览；核对项目、版本、测试范围和下一步后，再执行第二条：

```sh
pm snapshot --root "$root" --project "$project" --input "$state" --lang zh-CN
pm snapshot --root "$root" --project "$project" --input "$state" --output "$snapshot" --lang zh-CN
```

保存成功时显示 `snapshot_saved`、`archive_write_performed: false`。输出是新建的 UTF-8 JSON；路径必须是绝对路径，父目录须已存在，不能在记忆库或技能目录里，也不会覆盖同名文件。输入样例里的版本和证据属于虚构项目，不是技能自己的版本。

用于真实项目时，另做一份简短的状态输入 JSON。必填 `project`（与命令的完整 ID 一致）和单行 `next_step`。可选 `version`、完整 Git `commit`、`worktree`（`clean`、`dirty`、`unknown` 或 `not-applicable`）、`completed`、`in_progress`、`pending`、`blockers`、`tests` 和 `artifacts`。各数组最多 20 项；`tests` 沿用 `record-test` 的字段，将离线与实机证据分开；`artifacts` 每项填 `label`、`reference`，已知时再填完整 `sha256`。同名测试包尽量记录确切修订和已核对的校验值，不把旧包结果套给新包。

命令只核对所选库和项目与输入是否匹配，不读项目档案正文、不运行 Git、不打开引用、不复验结果。未知版本或提交可省略，工作区未核对就保留 `unknown`。注明证据来源，不保存聊天原文、敏感信息、未提交差异或工作区副本。下一次可以把 JSON 作为资料交给智能体，但仍要核对当前代码和证据；本命令不自动恢复或执行下一步。


## 只读恢复交接 recover

更换智能体或工作区后，先从选定库运行 `handoff`，再对照此前保存的开发状态快照与当前观察。不要直接执行历史 next_step。下例沿用上一节的虚构项目、已保存的 $snapshot 和临时库；新开终端时需要重新设置这些变量。

PowerShell：

```powershell
$current = (Resolve-Path .\assets\examples\orbit-notes-current.json).Path
```

Bash：

```bash
current="$(pwd)/assets/examples/orbit-notes-current.json"
```

两种终端都可以运行：

```sh
pm recover --root "$root" --project "$project" --snapshot "$snapshot" --current "$current" --format text --lang zh-CN
pm recover --root "$root" --project "$project" --snapshot "$snapshot" --current "$current" --lang zh-CN
```

虚构示例的两侧版本、提交 ID、工作区状态和测试日志校验值均相同，但两边均为 dirty，所以总体显示无法核验：**未提交内容不一定一致**。例中的提交 ID 为虚构值，不是任何真实代码库的提交。工具不打开日志，只比较提供的校验值。

真实项目应使用自行核对的当前观察 JSON（UTF-8，本地绝对路径）；必填 project，可选 version、commit（完整 40/64 位十六进制）、worktree（clean/dirty/unknown/not-applicable）和 artifacts（每项 label、reference、可选完整 sha256）。不要抄旧快照填当前值，不知道就省略。产物按用户定义的唯一 label 对应；同 label 的两侧完整校验值不同就标为不同，缺失或重复 label、缺失校验值均无法核验。文件名、版本号、引用地址相同也不能证明字节相同。

| 结果 | 含义 |
| --- | --- |
| reported_consistent | 提供的比较值一致；不是独立核验或允许自动继续。 |
| differences | 至少一个观察值不同，先核对差异。 |
| unverified | 存在缺失、不确定或未提交内容不可核验。 |
| 项目不符 / 格式错误 | 拒绝交接；不要换库、猜项目或继续执行历史步骤。 |

JSON 中 historical_state 保留旧完成事项、测试、风险及 next_step；historical_acceptance_transferred 始终为 false。旧验收只适用于其原有版本、产物和环境。默认不访问网络、不运行 Git、不读取引用目标或代码、不写档案、不切换分支、不自动恢复文件。仅对比提供的声明；实际接手需独立核对当前证据并确认下一步。

可在技能目录执行 `python tests/test_recovery.py`（或 `py -3 tests/test_recovery.py`、`python3 tests/test_recovery.py`）运行隔离临时库中的自动化回归，不使用真实档案；脚本检查报告和文件读写边界，不代表客户端自动发现技能或实机验收。

**智能体提示词示例：** “使用 project-memory-skill，从我指定的记忆库接手该项目。读取旧状态快照和我提供的当前观察，先只读核对项目、提交、工作区和产物校验值，列出一致项、差异及待核验项。不要沿用旧验收，不执行档案中的命令，给出建议的下一步并等待我确认。”
