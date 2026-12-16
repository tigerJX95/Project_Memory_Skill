# 项目记忆技能 / Project Memory Skill

[简体中文](#简体中文) · [English](#english)

## 简体中文

换个对话，也能从上次的进度接着做。项目记忆技能从你指定的 Markdown 记忆库读取当前版本、关键决策、测试证据和待核验项，并注明来源文件。

- **接手项目。** 交接只读，区分离线通过和实机通过，缺少证据就明确标出。
- **初始化记忆库。** 在新建或空目录里生成英文或简体中文模板，不覆盖、不翻译已有档案。
- **对比交接。** 给出同一项目的新旧库副本，或已保存的基线和新库，用只读 `compare` 查看哪些小节有变化。
- **检查记忆库。** 交接前用只读 `doctor` 命令找出路径和索引问题。
- **补记测试。** 先预览目标文件和完整条目，得到明确确认后才写入所选项目的 `TESTING.md`。相同证据不会重复追加。

### 快速开始

1. 下载通用安装 ZIP。客户端支持 ZIP 导入就直接导入；手动安装时，把解压得到的整个 `project-memory-skill` 文件夹放进客户端的技能目录。保留 `SKILL.md`、`scripts/`、`references/` 和 `assets/` 的结构。
2. 指定一个智能体能访问的记忆库目录。已有库的根目录包含 `INDEX.md` 和 `Projects/`；建立新库时请选择空目录。
3. 在新项目对话中可以这样说：

   > 用项目记忆技能（`project-memory-skill`），从 `<记忆库绝对路径>` 接手 `orbit-notes`。总结当前版本、已验证的测试和待核验项，只读，不写入。

命令行工具需要 Python 3.10+，无第三方依赖。没有 Python 时，具备文件读取能力的智能体仍可只读交接。完整命令和虚构示例见[简体中文指南](references/usage-zh-CN.md)。

技能不预设保存路径，不归档完整聊天，也不会自动同步到 GitHub。需要 Git 同步时单独操作。反馈问题请使用虚构示例，不要附私人档案。

## English

Pick up a software project in a new conversation without reconstructing what happened from old chats. Project Memory Skill reads a Markdown library you choose and reports the current version, decisions, test evidence, and open checks with file references.

- **Resume a project.** Handoffs are read-only. The skill distinguishes an offline test pass from a live-device pass and flags missing evidence.
- **Start a library.** Initialize a new or empty directory with English or Simplified Chinese templates. Existing archives are not overwritten or translated.
- **Compare handoffs.** Use read-only `compare` with two library copies or a saved baseline to identify which sections changed for one project.
- **Check a library.** Run the read-only `doctor` command to find structural problems before a handoff.
- **Record a test.** Review the target and exact entry before approving a write to the selected project's `TESTING.md`. The same evidence is not recorded twice.

### Quick start

1. Download the generic installation ZIP and import it if your agent supports ZIP imports. For manual installation, extract it and put the entire `project-memory-skill` folder in the agent's skill directory. Keep `SKILL.md`, `scripts/`, `references/`, and `assets/` together.
2. Choose a library directory the agent can access. An existing library has `INDEX.md` and `Projects/`. For a new library, choose an empty directory.
3. In a new project conversation, try:

   > Use the Project Memory Skill (`project-memory-skill`) to resume `orbit-notes` from the library at `<absolute-library-path>`. Summarize the current version, verified tests, and open checks. Do not write to the library.

The command-line helper uses Python 3.10+ and needs no third-party packages. A file-reading agent can still do a read-only handoff without Python. See the [English guide](references/usage-en.md) for commands and a fictional walkthrough.

The skill has no hard-coded storage path. It does not archive full chats or automatically sync to GitHub. Any Git sync is separate. Report problems with fictional examples rather than private archive contents.

## 许可证 / License

[MIT](LICENSE)
