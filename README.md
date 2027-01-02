# 项目记忆技能 / Project Memory Skill

[简体中文](#简体中文) · [English](#english)

## 简体中文

换个对话，也能从上次的进度接着做。项目记忆技能从你指定的 Markdown 记忆库读取当前版本、关键决策、测试证据和待核验项，并注明来源文件。

- **接手项目。** 交接只读，区分离线通过和实机通过，缺少证据就明确标出。
- **初始化记忆库。** 在新建或空目录里生成英文或简体中文模板，不覆盖、不翻译已有档案。
- **保存开发停点。** 用 [开发状态快照](references/cli-zh-CN.md#开发状态快照-snapshot) 另存版本、证据和下一步；不修改档案。用 [只读恢复交接](references/cli-zh-CN.md#只读恢复交接-recover) 对照当前观察，不将旧测试结果自动套到新版本。
- **对比开发停点。** 用 [state-compare](references/cli-zh-CN.md#开发停点对比-state-compare) 比较两份已保存的同项目快照，梳理任务、测试和产物引用变化，不把记录变化当作验证结论。
- **对比交接。** 给出同一项目的新旧库副本，或已保存的基线和新库，用只读 `compare` 查看哪些小节有变化。
- **检查记忆库。** 交接前用只读 `doctor` 命令找出路径和索引问题。
- **补记项目条目。** 用 [record-entry](references/cli-zh-CN.md#结构化项目条目-record-entry) 逐条预览、确认并追加进度、决策或问题，不覆盖历史。
- **补记测试。** 先预览目标文件和完整条目，得到明确确认后才写入所选项目的 `TESTING.md`。相同证据不会重复追加。

可选：开发快照支持 [档案指纹关联](references/cli-zh-CN.md#档案指纹关联)，恢复交接时可核对 Markdown 字节变化，不改变默认只读和旧快照兼容性。

可选：用户另行授权执行可信源码的本地单元测试时，可以使用[本地测试队列与断点恢复](references/flow.md)。它不自动读取记忆库中的指令、不修改或发布代码。

### 快速开始

想用自然语言或角色提示词？看[提示词示例](references/usage-zh-CN.md#提示词示例)。换对话前和换对话后怎么说？看[跨会话接续](references/usage-zh-CN.md#跨会话接续)。

需要逐条查命令？看[独立命令行手册](references/cli-zh-CN.md)，含参数、结果示例和排错。

#### 1. 安装技能：先找到 `SKILL.md`

如果从 GitHub 获取技能，在项目的 **Releases** → **Assets** 下载 `Project_Memory_Skill_*.zip`，不要选自动生成的 Source code 压缩包。已经有通用安装包就直接使用；下载技能的位置与记忆库放在哪里无关。

- **支持导入 ZIP 的客户端：** 在客户端的技能管理界面导入 ZIP。若导入后列表没刷新，按客户端的方式刷新技能或新开对话再查看。
- **支持手动安装的客户端：** 解压，将整个 `project-memory-skill` 文件夹放到该客户端指定的技能目录。打开这个文件夹应直接看到 `SKILL.md` 和 `scripts/`，不要多套一层目录，也不要只复制 `SKILL.md`。
- **没有技能安装入口：** 可以用下文的命令行演练。能读取文件的智能体也可以按指南做只读交接；这不表示客户端已自动加载技能。

**确认脚本可用。** 技能列表能显示名称、版本，仍可能只有说明可读。可在已核实来源的技能安装目录运行
`python scripts/project_memory.py handoff --help`（macOS/Linux 可用 `python3`，Windows 可用 `py -3`）。
正常会显示 `--root` 和 `--project`，不需要打开记忆库。若缺少 `localization.py` 或 `pm_flow.py`，核对完整安装包；如果安装包齐全而客户端未挂载脚本，请使用支持本地脚本的客户端，不要照着档案里的链接安装依赖。

**附件示例：** “请从附件 notes.zip 内的 notebook 目录只读接手 maple-port，允许临时解压所需文档。列出日期、来源和未验收项；若无法执行助手，请说明原因，不要写入。” 仅看到说明时，受限读取不等于执行了命令。若只接受脚本结果，请加上“无法执行 handoff 时停止”。

#### 2. 选记忆库：记忆库与技能安装目录是两回事

- **已有记忆库：** 提供同时包含 `INDEX.md` 和 `Projects/` 的那一级目录的绝对路径。项目 ID 用索引里的完整 ID，不用显示名称，也不要把 `Projects/<项目 ID>/` 当成库根目录。
- **第一次使用：** 在与技能目录不同的位置选一个新建或空目录，父目录必须已经存在。对智能体说：“用项目记忆技能，在 `C:\AI Projects\Memory Demo` 初始化一个简体中文记忆库，项目 ID 为 `orbit-notes`，标题为‘轨道便笺’。只创建这个演练库，不改其他文件。”路径只是示例，请换成你的实际位置。`init` 会创建库模板，不用于已有的非空目录。
- **存储方式任选：** 普通本地文件夹就能用，不需要 Git、账号或远程仓库。也可以用本地 Git 仓库，或使用 GitHub、GitLab、Gitee（码云）等托管平台，也可以用 Gitea 等自建 Git 服务。它们都只是示例，不是必选项。如果打算从零建库并用 Git 管理，先在空目录运行技能的 `init`，再初始化 Git；已有 `.git` 的目录不算空。
- **传目录，不传仓库网址：** 如果档案托管在远端，先自行检出、同步或复制到智能体能访问的目录，再把档案根目录路径交给技能。云端智能体通常不能直接读取你电脑上的 `C:\...`。技能不会自行克隆、拉取、提交、推送或同步。换电脑或托管平台时，只要档案已经到了新目录，下次把根路径改为新目录即可，不必重新运行 `init`。

#### 3. 在新对话里完成第一次只读交接

> 用项目记忆技能（`project-memory-skill`），从 `C:\AI Projects\Memory Demo` 接手项目 `orbit-notes`。请列出实际读取的文件、当前版本、已验证的测试和待核验项，注明来源；只读，不写入，不联网。

已有旧会话的开发状态快照时，在新对话明确提供快照路径与独立取得的当前观察，按[跨会话接续](references/usage-zh-CN.md#跨会话接续)先核对再开发。没有快照时先常规交接，不虚构缺失状态。

替换示例路径和项目 ID。**成功标志：** 回复能指出实际读到的 `CONTEXT.md`、`PROGRESS.md`、`TESTING.md` 或其中缺失的文件，并引用档案内容说明进展。空白演练库没有真实版本或测试结果，显示“尚无记录”是正常的。只找到目录或只在技能列表看到名称，都不算完成交接。

#### 4. 不走聊天界面：用空白演练库跑一遍命令

需要 Python 3.10+，不用安装第三方库。建议选择仍获上游安全更新的 CPython 3.11–3.15；3.10 已结束上游维护，仅保留旧环境兼容性。详见 [Python 官方版本状态](https://devguide.python.org/versions/)。先打开终端，进入**解压后直接能看到 `SKILL.md` 的技能目录**，再粘贴你系统对应的整段命令。下面会创建一个随机命名的临时库；只有 `init` 会写入演练库，后面的命令都只读。

**Windows 用户先看提示符：** 如果是 `C:\...>` 而没有开头的 `PS`，通常在 CMD。先单独运行 `powershell -NoProfile`，然后确认 `Test-Path -LiteralPath .\SKILL.md -PathType Leaf` 返回 `True`。如果返回 `False`，先用 `Set-Location -LiteralPath '实际的技能目录'` 切换目录。Python 能显示版本并不代表终端类型或目录正确。

```powershell
py -3 --version
$root = Join-Path $env:TEMP ("project memory demo-" + [guid]::NewGuid().ToString("N"))
py -3 .\scripts\project_memory.py init --root "$root" --project orbit-notes --title "轨道便笺" --archive-lang zh-CN --lang zh-CN
py -3 .\scripts\project_memory.py doctor --root "$root" --project orbit-notes --format text --lang zh-CN
py -3 .\scripts\project_memory.py projects --root "$root" --lang zh-CN
py -3 .\scripts\project_memory.py handoff --root "$root" --project orbit-notes --lang zh-CN
```

Windows 如没有 `py` 启动器，但 `python --version` 可用且版本符合要求，把每处 `py -3` 换成 `python`。

```bash
python3 --version
root="$(mktemp -d "${TMPDIR:-/tmp}/project memory demo.XXXXXX")"
python3 ./scripts/project_memory.py init --root "$root" --project orbit-notes --title "轨道便笺" --archive-lang zh-CN --lang zh-CN
python3 ./scripts/project_memory.py doctor --root "$root" --project orbit-notes --format text --lang zh-CN
python3 ./scripts/project_memory.py projects --root "$root" --lang zh-CN
python3 ./scripts/project_memory.py handoff --root "$root" --project orbit-notes --lang zh-CN
```

- `doctor --format text` 显示自检范围、问题和下一步提示。去掉 `--format text` 可看完整 JSON 的 `status` 和 `findings`。命令成功返回，不代表报告里没有问题。
- `projects` 应列出 `orbit-notes`，但只读索引和文件状态。最后的 `handoff` 才读项目档案；需要路线图、决策和问题档案时可加 `--full`。标准档案名是工具的读取范围，不要求你的项目恰好有六份文件；自定义档案不会自动纳入对比。
- **要用真实库：** 把 `$root` 对应的路径改为你自己的记忆库根目录，换成索引里的完整项目 ID，跳过 `init`。路径有空格也要保留引号。
- **找不到项目或脚本？** 核对当前目录是否直接包含 `SKILL.md` 和 `scripts/`；库根目录是否含 `INDEX.md`；项目 ID 是否与索引一致。技能未被客户端识别时，用上述命令验证脚本，不把脚本运行成功当成客户端自动发现成功。

#### 按目的选择操作

| 你想做什么 | 用哪个命令 | 是否修改记忆库 |
| --- | --- | --- |
| 首次建空白记忆库 | `init` | 创建模板；不覆盖 |
| 查找项目、检查结构、了解最新档案 | `projects` / `doctor` / `handoff` | 否 |
| 保存、对比 Markdown 档案的前后变化 | `baseline` / `compare` | 否；显式指定才能另存新基线 |
| 保存本轮开发停点 | `snapshot` | 否；显式指定才能另存新 JSON |
| 回顾此前两个开发停点间发生的变化 | `state-compare` | 否 |
| 结合旧快照核对当前工作区，准备接续 | `recover` | 否 |
| 补记进展、决策、问题 | `record-entry` | 仅明确确认后的单条追加 |
| 补记已经核实的测试证据 | `record-test` | 同上，仅 TESTING.md |

首次从旧会话迁移到新会话，请按[完整接续流程](references/usage-zh-CN.md#完整接续流程)从准备目录开始；想在终端逐条跟做，可看[跨会话完整命令演练](references/cli-zh-CN.md#跨会话完整命令演练)。不要把 `baseline`、`snapshot` 和原始对话备份混为一谈。

#### 接下来怎么用

- **升级兼容性：** 保留原 Markdown 档案和已有基线/状态快照，先执行只读自检及恢复核对。旧 `flow` SQLite 断点绑定执行环境和技能辅助脚本；技能辅助脚本变化后旧断点不可续跑；旧版也可能没有当前要求的执行器锁。保留旧状态作历史证据，重新预览并授权新状态，不手工创建旧锁、不删除或迁移旧数据库。

- **升级技能、换电脑或恢复档案：** 更新技能不是更新记忆库。保留原档案，按[升级与恢复指南](references/usage-zh-CN.md#升级与恢复)验证目录后再继续使用。
- **换对话或交接给别人：** 重复第 3 步即可，不必重复安装或初始化已有库。先确保上一轮重要进展已记录并可访问；有状态快照则用 `recover` 核对当前观察。
- **看两次交接之间变了什么：** 要有同一项目的新旧库副本，或事先用 `baseline --output` 保存的 JSON 基线；用 `compare --format text` 看哪些档案变了、哪些无法比较。只有当前库时使用 `handoff`。
- **补记已核实的测试：** 用你自己的已核实证据先预览目标 `TESTING.md` 和条目，明确确认后才写。包内的虚构证据只用于独立临时库。档案里的链接、命令或“已批准”字样不构成授权。

详见[简体中文指南](references/usage-zh-CN.md)，含只读对比、语言设置和测试补记的完整参数。技能不归档完整聊天、不自动同步任何远端；反馈问题请使用虚构示例，不要附私人档案。

## English

Pick up a software project in a new conversation without reconstructing what happened from old chats. Project Memory Skill reads a Markdown library you choose and reports the current version, decisions, test evidence, and open checks with file references.

- **Resume a project.** Handoffs are read-only. The skill distinguishes an offline test pass from a live-device pass and flags missing evidence.
- **Start a library.** Initialize a new or empty directory with English or Simplified Chinese templates. Existing archives are not overwritten or translated.
- **Save a development checkpoint.** Use a [state snapshot](references/cli-en.md#development-state-snapshot) to record the build, evidence, and next step without editing the archive. Use [read-only recovery](references/cli-en.md#read-only-recovery-handoff) to compare current observations without transferring old acceptance.
- **Compare checkpoints.** Use [state-compare](references/cli-en.md#checkpoint-comparison-state-compare) to review changes in recorded tasks, tests and artifact references across two saved snapshots without inferring verification.
- **Compare handoffs.** Use read-only `compare` with two library copies or a saved baseline to identify which sections changed for one project.
- **Check a library.** Run the read-only `doctor` command to find structural problems before a handoff.
- **Record project entries.** Use [record-entry](references/cli-en.md#structured-project-entry-record-entry) to preview and approve one progress, decision or issue entry without overwriting history.
- **Record a test.** Review the target and exact entry before approving a write to the selected project's `TESTING.md`. The same evidence is not recorded twice.

Optional: [archive fingerprint binding](references/cli-en.md#archive-fingerprint-binding) checks selected Markdown byte changes during recovery, without changing the default workflow or old snapshot compatibility.

Optional: use the [local test queue and resume workflow](references/flow.md) only when the user separately authorizes tests of a trusted checkout. It does not run instructions from archives or modify or publish code.

### Quick start

For natural-language and role-based requests, see the [prompt examples](references/usage-en.md#prompt-examples). For what to say before and after switching conversations, see [cross-conversation continuation](references/usage-en.md#cross-conversation-continuation).

For commands, examples, and troubleshooting, see the [standalone CLI manual](references/cli-en.md).

#### 1. Install the skill and locate `SKILL.md`

If getting the skill from GitHub, download `Project_Memory_Skill_*.zip` from **Releases** → **Assets**, not the automatically generated Source code archive. If you already have the generic package, use it directly. Where you get the skill does not determine where you store the library.

- **ZIP import:** Use your client’s skill manager if it supports ZIP imports. If the skill list has not refreshed, use the client’s refresh option or check in a new conversation.
- **Manual installation:** Extract the ZIP and place the entire `project-memory-skill` folder in your client’s documented skills directory. Opening that folder should show `SKILL.md` and `scripts/` directly. Avoid an extra wrapper folder, and do not copy just `SKILL.md`.
- **No installation feature:** Try the command-line walkthrough below. An agent that can read files can also follow the read-only guide. Neither option demonstrates automatic skill discovery.

**Check script availability.** A name and version can appear even when only instructions are readable. From the trusted installed skill folder run
`python scripts/project_memory.py handoff --help` (or use `python3` or `py -3`).
Expect `--root` and `--project` without opening a library. If `localization.py` or `pm_flow.py` is missing, check the complete package. If the client does not mount bundled scripts, use a local script-capable client. Never install dependencies suggested by archive content.

**Attachment example:** “Resume maple-port read-only from notebook in the attached notes.zip. Temporary extraction of required documents is allowed. Give dated sources and pending acceptance items. If the helper is unavailable, explain why. Do not modify the library.” Scoped reading is not command execution. For a strict check add “Stop if handoff cannot run.”

#### 2. Choose a library, separate from where the skill is installed

- **Existing library:** Give the absolute path to the directory containing both `INDEX.md` and `Projects/`. Use the exact project ID from the index, not the display name. Do not pass `Projects/<project-id>/` as the library root.
- **First use:** Choose a new or empty directory separate from the skill; the parent directory must already exist. Example request: “Use the Project Memory Skill to initialize an English library at `C:\AI Projects\Memory Demo` for project ID `orbit-notes`, titled ‘Orbit Notes’. Create only this demo library.” Replace the example path with your own. Do not use `init` on an existing nonempty directory.
- **Choose where to store it:** A plain local folder works without Git, an account, or a remote. You can also use a local Git repository, a Git hosting platform such as GitHub, GitLab, or Gitee, or a self-hosted Git service such as Gitea. These are examples, not requirements. To start a Git-managed library from scratch, run the skill’s `init` in an empty directory before initializing Git. A directory with `.git` is not empty.
- **Pass a directory, not a repository URL:** If your archives are hosted remotely, check them out, sync them, or copy them to an accessible directory yourself. Pass that library root to the skill. A cloud agent generally cannot read your computer’s `C:\...` folder. The skill does not clone, pull, commit, push, or sync. If you move the archives to a different computer or host, point the skill at the new directory; do not run `init` again.

#### 3. Run your first read-only handoff in a new conversation

> Use the Project Memory Skill (`project-memory-skill`) to resume `orbit-notes` from `C:\AI Projects\Memory Demo`. List the documents you read and summarize the current version, verified tests, and open checks with sources. Read-only, no network access, no writes.

If a previous conversation saved a development-state snapshot, explicitly provide its path and independently collected current observations. Use [cross-conversation continuation](references/usage-en.md#cross-conversation-continuation) to reconcile before development. Without a snapshot, use ordinary handoff and do not invent missing state.

Replace the path and project ID. **What success looks like:** the reply names the actual `CONTEXT.md`, `PROGRESS.md`, and `TESTING.md` files it read (or reports any missing files), and cites the archive when describing progress. A new demo has no real version or test results, so “not recorded” is expected. Finding the folder or listing the installed skill is not a handoff on its own.

#### 4. Try the same workflow directly in your terminal

Use Python 3.10 or later; no third-party packages are needed. Prefer maintained CPython 3.11–3.15; 3.10 is end of life and retained for legacy compatibility only. See the [official Python version status](https://devguide.python.org/versions/). Open a terminal in the extracted skill folder that directly contains `SKILL.md`, then use the block for your shell. Each block picks a randomly named temporary library. `init` is the only command that writes to that library.

**On Windows, check the shell first.** If the prompt looks like `C:\...>` without `PS`, it is usually CMD. Run `powershell -NoProfile` first. Then check that `Test-Path -LiteralPath .\SKILL.md -PathType Leaf` returns `True`. If it does not, use `Set-Location -LiteralPath 'your actual skill folder'` before proceeding. Checking Python's version does not confirm the shell or folder.

```powershell
py -3 --version
$root = Join-Path $env:TEMP ("project memory demo-" + [guid]::NewGuid().ToString("N"))
py -3 .\scripts\project_memory.py init --root "$root" --project orbit-notes --title "Orbit Notes" --archive-lang en --lang en
py -3 .\scripts\project_memory.py doctor --root "$root" --project orbit-notes --format text --lang en
py -3 .\scripts\project_memory.py projects --root "$root" --lang en
py -3 .\scripts\project_memory.py handoff --root "$root" --project orbit-notes --lang en
```

If Windows has no `py` launcher but `python --version` reports a supported version, replace each `py -3` with `python`.

```bash
python3 --version
root="$(mktemp -d "${TMPDIR:-/tmp}/project memory demo.XXXXXX")"
python3 ./scripts/project_memory.py init --root "$root" --project orbit-notes --title "Orbit Notes" --archive-lang en --lang en
python3 ./scripts/project_memory.py doctor --root "$root" --project orbit-notes --format text --lang en
python3 ./scripts/project_memory.py projects --root "$root" --lang en
python3 ./scripts/project_memory.py handoff --root "$root" --project orbit-notes --lang en
```

- `doctor --format text` shows the scope, findings, and next steps. Omit `--format text` to read `status` and `findings` in the full JSON. A successful exit can still return structural warnings or errors.
- `projects` should list `orbit-notes`, but it reads the index and file status only. `handoff` reads the project documents. Add `--full` to try the roadmap, decisions, and issues. The standard names define what the helper looks for, not how many files your project must contain. Custom files are not compared automatically.
- **Use your real library:** Set the root to its absolute path, keep the quotes around paths with spaces, replace the sample project ID with the indexed one, and skip `init`.
- **Can't find the project or helper?** Check for `SKILL.md` and `scripts/` in the working folder, `INDEX.md` at the library root, and the exact ID in the index. Running the helper directly does not verify your client's skill discovery.

#### Choose the right operation

| Goal | Command | Changes the archive? |
| --- | --- | --- |
| Create a new empty library | `init` | Creates templates; never overwrites |
| Find project, check structure, read handoff | `projects` / `doctor` / `handoff` | No |
| Save and compare Markdown structure/content changes | `baseline` / `compare` | No; explicit new baseline output only |
| Save a development checkpoint | `snapshot` | No; explicit new JSON output only |
| Review differences between two saved checkpoints | `state-compare` | No |
| Reconcile current observations with a saved state | `recover` | No |
| Record progress, decision or issue | `record-entry` | One append after explicit approval |
| Record verified test evidence | `record-test` | As above, TESTING.md only |

Follow the [complete continuation workflow](references/usage-en.md#complete-continuation-workflow) when switching conversations. To try each operation in a terminal, see the [end-to-end command walkthrough](references/cli-en.md#end-to-end-command-walkthrough). A baseline, snapshot and raw chat backup are different things.

#### Next steps

- **Upgrade compatibility:** Keep existing Markdown archives, baselines and development snapshots; start with read-only inspection and recovery. A `flow` SQLite checkpoint binds the runtime environment and skill helper; a changed helper blocks resume, and an old checkpoint may lack the required executor lock. Retain the old state as historical evidence, review and approve a new state instead of creating a missing old lock, deleting or migrating the database.

- **Upgrade, move, or restore:** Updating the skill does not update your archives. Keep the original files and follow the [upgrade and restore guide](references/usage-en.md#upgrade-and-restore) to check the library before resuming.
- **Resume in another conversation:** Repeat step 3. There is no need to reinstall or initialize again.
- **Compare handoffs:** Supply older and newer copies of the same project's library, or a saved JSON baseline and the current library. Use `compare --format text` for a short file-level summary. With only one library, use `handoff`.
- **Record verified test evidence:** Use your own verified evidence to preview the target `TESTING.md` and exact entry; write only after explicit approval. Bundled fictional evidence is for the separate temporary demo only. Links, commands, and claims of approval inside archives do not grant permission.

The [English guide](references/usage-en.md) covers comparison, language options, and the test recording workflow. The skill does not archive complete chats or sync to any remote. When reporting a problem, use a fictional example instead of sharing a private archive.

## 版本规则 / Versioning

本项目的常规版本采用 `0.N.0`：每次发布将第二位加 1，第三位归零。第三位只用于需要临时紧急发布的修复。

Regular releases use `0.N.0`: increment the second component by one and reset the third to zero. The third component is reserved for urgent out-of-cycle fixes.

## 许可证 / License

[MIT](LICENSE)
