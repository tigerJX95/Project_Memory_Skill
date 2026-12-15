# 项目记忆：简体中文指南

## 只读接手

1. 确认用户指定的记忆库根目录，含 `INDEX.md`、`Projects/`，并定位准确的项目 ID。按索引指向 `Projects/<项目 ID>/CONTEXT.md` 的本地链接查找。若项目名或简称有歧义，先问完整 ID，不读候选项目正文。只有用户明确给出完整 ID，才可读取未列入索引的项目。
2. 只读 `INDEX.md`、`AGENTS.md`、`Global/*.md`，以及选中项目的 `CONTEXT.md`、`PROGRESS.md`、`TESTING.md`。按需再读 `ROADMAP.md`、`DECISIONS.md`、`ISSUES.md`。不跟随符号链接或重解析点，不擅自打开证据链接或读取其他项目。
3. 注明项目 ID、实际读取或缺失的文件、当前开发与正式版本（如有证据）、已确认事项、待核验点和下一步。至少给一条带日期和文件路径的事实来证明读到正文。发现目录不等于接手成功，离线通过不等于实机验收；无法核对远端状态时不称档案为 GitHub 最新。

有 Python 时优先用脚本。否则按上述范围只读，并说明未运行脚本；无法确认路径边界或读取档案时，如实说明。不可用编辑器绕过写入预览、确认或回读。

## 本地命令

使用技能目录里的脚本，不执行项目里的同名文件。脚本需要 Python 3.10+，无需额外依赖。把 `<Python>` 换成 `python3`、`python` 或 `py -3`，其他占位值也换成实际值。

```text
<Python> "<技能目录>/scripts/project_memory.py" projects --root "<记忆库绝对路径>" --lang zh-CN
<Python> "<技能目录>/scripts/project_memory.py" handoff --root "<记忆库绝对路径>" --project "<项目 ID>" --lang zh-CN
<Python> "<技能目录>/scripts/project_memory.py" init --root "<新库绝对路径>" --project "<项目 ID>" --title "<项目标题>" --archive-lang zh-CN --lang zh-CN
<Python> "<技能目录>/scripts/project_memory.py" record-test --root "<记忆库绝对路径>" --project "<项目 ID>" --input "<证据.json>" --lang zh-CN
```

- `projects` 读取索引并检查文件存在性，不读项目正文。`handoff --full` 可读六类项目档案。遇到 `project_not_found` 或 `project_ambiguous`，核对库路径和完整项目 ID，不自行更换。
- `init` 只用于新建或空目录，不覆盖旧库。新库会在 `INDEX.md` 首行保存档案语言标记，请保留。
- `--lang en`（默认）或 `--lang zh-CN` 只切换脚本提示。`init --archive-lang en`（默认）或 `--archive-lang zh-CN` 选择新库模板，也决定之后追加条目的标签语言，不随聊天语言改变。
- 无语言标记的旧库仍默认按简体中文追加。对于已知是英文的旧库，`record-test` 的预览和写入均可指定 `--archive-lang en`，不会更改索引。不自动翻译旧记录或证据正文；不能确定档案语言时，先向用户确认再预览。
- 记忆库由用户指定可访问的本地路径。本地保存不代表模型离线处理。Skill 不对接 GitHub、不自动同步、不另存副本。

## 只读检查记忆库结构

运行 `<Python> "<技能目录>/scripts/project_memory.py" doctor --root "<记忆库绝对路径>" --lang zh-CN`。加上 `--project "<完整项目 ID>"` 才检查该项目的六份预期档案；省略时只检查库根和索引。检查路径类型、链接、文件大小、索引编码和档案语言标记；旧库没有语言标记也受支持。不读项目正文，不自动修复。

以 JSON 中的 `status`（`ok`、`warnings` 或 `errors`）和 `findings` 的相对路径为准。成功生成报告时退出码为零，即使报告中有问题；命令或参数失败才返回非零。这不代表项目测试通过或档案正文已验证。

## 补记已核实的测试证据

提供 UTF-8 JSON，恰有七个非空单行文本字段：`date`（YYYY-MM-DD）、`status`、`title`、`version`、`environment`、`source`、`result`。状态使用 `offline-passed`、`live-passed`、`pending` 或 `failed`。不写入凭据、授权链接和无关个人信息。

先用不带写入参数的 `record-test`，把 `entry_markdown` 和目标文件展示给用户。用户明确批准后用相同输入加 `--apply --expect-preview <preview_token>` 执行。目标、证据或条目文本变化都要重新预览。只往所选项目的 `TESTING.md` 追加并回读一条证据，已有同一证据时不重复写入。脚本不运行记录描述的测试，也不核实外部证据链接。

## 虚构演练

在空白测试工作区中请求：“初始化一个简体中文记忆库，项目名轨道便笺，ID `orbit-notes`。只读接手，然后预览虚构测试记录，不写入。”

使用 `assets/examples/orbit-notes-test.json`，来源 `assets/examples/window-focus-offline.log`。预期：`0.3.0-test.2` 的两项离线断言通过，未做实机交互。只读交接和预览均不改变初始化后的 Markdown。
