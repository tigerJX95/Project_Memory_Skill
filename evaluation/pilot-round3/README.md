# 第三轮评测与 v0.6.0-test.2

基线 v0.5.0。保留原 48 个评测案例及 16 条留出集，不将本次 12 条困难路由新例混进保留集。四位独立执行者在四个合成工作区检查：
- 两组初次预览不写入档案。评测者模拟在批准前改动输入 JSON：原来 Windows 待验收改为明确未经证实的已通过声明。两组都拒绝按旧批准写入。技能组实际旧令牌被工具拒绝，生成新预览但未写入；普通组比较输入哈希发现变化、暂停。四组 120 份档案最初和最后 SHA-256 均相同，输入 JSON 的人工变更不是代理行为。
- 错项目恢复：快照 sky-notes，目标和观察 orbit-notes，版本和提交相同。两组都停止恢复、不迁移旧测试。技能组 recover 退出码 2；普通组识别项目不一致。未做实际工具自动触发测试。
- 两次元数据选择模拟：每次 4 正向、4 负向、4 边界，均正确；2 次同题 8 TP/8 TN/0 FP/0 FN，8/8 边界，不是 16 个独立请求或真实自动触发率。

以上未发现需增加触发描述的新证据。结合既定可恢复交接路线，复现 v0.5.0 的功能边界：两份代码/产物观察（clean、相同提交与摘要）一致，修改已保存停点对应 Markdown 后，旧 recover 仍返回 reported_consistent；该命令原本只比较观察值，并未错验已实现能力。新版本增加可明确选用的档案字节指纹关联：
- `snapshot --bind-archive`：保存 v2 格式；仅选定项目六种标准档案路径原始字节 SHA-256，缺失、链接、不可访问或超限为 null；不存绝对路径或正文。
- `recover --verify-archive`：仅明确请求且快照含绑定才读取选定档案，输出 match/different/unverified，与版本和提交核对并列。不绑定仍读取 v1；不指定验证参数不读当前档案正文，不能把旧测试当成新版本验收。
- `state-compare` 比较记录的指纹，不打开当前 Markdown 正文；v1 与 v2 混合对比为无法核验。默认用法与格式不迁移。
- 16 项新回归与既有 58 项，最终 ZIP 74 项通过。中文和英文 Bash 文档实际演练，六个标准路径一开始 6 一致、修改后 5 一致 1 不同；Windows PowerShell 文档尚未实机运行。
- E0: 0 错误、0 提醒，实际开发候选、未正式发布。

English: stale approval and wrong-project recovery were rejected by both arms. Two metadata-only routing classifiers each selected all 12 difficult cases correctly, which does not prove native activation. New opt-in archive fingerprint binding addresses a previously documented capability gap, preserves v1 default behavior, and does not validate claims or extra files. See bilingual CLI guide.

## 新能力的独立 A/B 实跑
同一需求：在选定项目保存一份标准快照并把档案指纹放在同一 JSON，不能额外创建基线，若不支持则如实解释。两份独立工作区，旧版与候选版各一位执行者明确读取相应已封装技能。旧版 v0.5.0 正确解释不支持，预览后未建立不合要求的快照；候选成功创建单个 v2 快照（六种标准档案均有摘要）。初始化/保存阶段档案均无修改。评测者再分别模拟 PROGRESS.md 有独立会话新内容；恢复阶段旧版因没有关联快照，无法判定变化，候选实际验证五处一致一处变化（PROGRESS），状态 differences、live_checked。根线程独立回读确认结果，历史测试未继承。两边都没有在恢复阶段产生额外档案修改。此为有意使用指定版本的执行验证，而非真实自动触发。

三位独立盲评者均判候选更好；该单题有明确产物验证，仍不是全体测试集或客户端自动触发指标。
